"""Geracao das respostas remotas.

O destino remoto responde as MESMAS mensagens que o local respondeu, no MESMO
contexto. Sem isso, comparar as duas respostas mediria o desvio acumulado entre
elas em vez da diferenca de capacidade.

**Teacher forcing** (spec de roteamento §7.3): o historico usado e sempre o
REAL, o que de fato aconteceu na conversa — nunca o gerado. A alternativa, dar
ao remoto o historico que ele proprio produziu, tornaria as duas respostas
incomparaveis a partir da primeira divergencia, e a comparacao passaria a medir
para onde cada uma derivou.

A resposta remota vira uma `Sample` como qualquer outra, com `model_key`
proprio. Por isso o estagio de julgamento, o store e a analise funcionam sobre
ela sem uma linha de alteracao.
"""

from __future__ import annotations

import asyncio
import time
from typing import AsyncIterator, Protocol

from delphi.judge_schema import JudgePayload
from delphi.run.schema import Sample
from delphi.run.store import RunStore

#: Teto de requisicoes simultaneas. Baixo pelo mesmo motivo do julgamento: o
#: gargalo e limite de taxa da API, e estourar custa a bateria em backoff.
DEFAULT_CONCURRENCY = 4

#: Teto de tokens da resposta. Generoso: truncar a resposta remota faria o juiz
#: rotular como insuficiente algo que era so cortado, e o rotulo errado entraria
#: no treino do classificador.
DEFAULT_MAX_TOKENS = 1024


class GeneratorLike(Protocol):
    """O que o estagio precisa do destino remoto. Estrutural, como o resto."""

    model: str

    def generate(self, payload: JudgePayload, *, max_tokens: int = ...) -> str: ...


def _payload(case, system: str) -> JudgePayload:
    """Monta o prompt com o historico REAL da conversa.

    O historico vem do caso congelado no run — o que aconteceu de verdade — e
    nao de nada que os modelos tenham gerado. E aqui que o teacher forcing
    acontece na pratica.
    """
    historico = getattr(case, "history", None) or []
    linhas = [
        f"{m.get('role', '?')}: {m.get('content', '')}"
        for m in historico
        if isinstance(m, dict)
    ]
    contexto = ("# Historico da conversa\n" + "\n".join(linhas) + "\n\n") if linhas else ""
    return JudgePayload(system=system, user=f"{contexto}# Mensagem\n{case.message}")


async def generate_remote(
    store: RunStore,
    backend: GeneratorLike,
    *,
    model_key: str,
    system: str,
    concurrency: int = DEFAULT_CONCURRENCY,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    sample_index: int = 0,
) -> AsyncIterator[dict]:
    """Gera a resposta remota de cada mensagem do run.

    Uma amostra por mensagem (`sample_index`, 0 por padrao): o remoto nao entra
    na medicao de variancia de geracao, que e propriedade dos modelos LOCAIS
    sendo comparados. Gerar `n` amostras remotas multiplicaria o custo sem
    responder pergunta nenhuma.

    Retomavel: o que ja esta em disco nao e refeito. Julgamento e geracao remota
    sao os dois estagios que custam dinheiro, e interromper nao pode cobrar de
    novo.
    """
    casos = store.read_cases()
    ja_feitas = {
        s.case_id
        for s in store.read_samples()
        if s.model_key == model_key and s.index == sample_index
    }
    pendentes = [c for c in casos if c.id not in ja_feitas]

    yield {
        "type": "start",
        "total": len(casos),
        "already_done": len(casos) - len(pendentes),
        "model_key": model_key,
        "model": getattr(backend, "model", "?"),
    }

    limite = asyncio.Semaphore(max(1, concurrency))
    feitas = 0

    for case in pendentes:
        amostra = await _gerar_uma(
            backend, case, system, model_key, sample_index, max_tokens, limite
        )
        store.append_sample(amostra)
        feitas += 1
        yield {
            "type": "sample",
            "case_id": case.id,
            "model_key": model_key,
            "error": amostra.error,
            "done": feitas,
            "total": len(pendentes),
        }

    yield {"type": "done", "generated": feitas, "total": len(casos)}


async def _gerar_uma(
    backend: GeneratorLike,
    case,
    system: str,
    model_key: str,
    sample_index: int,
    max_tokens: int,
    limite: asyncio.Semaphore,
) -> Sample:
    """Uma mensagem. Erro do provedor vira amostra COM erro, nao excecao.

    A amostra com erro sai do agrupamento no estagio de julgamento, entao ela
    nao contamina a curva — mas fica registrada, e a contagem de falhas do
    remoto e informacao sobre o destino, nao ruido a esconder.
    """
    inicio = time.perf_counter()
    async with limite:
        try:
            texto = await asyncio.to_thread(
                backend.generate, _payload(case, system), max_tokens=max_tokens
            )
        except Exception as exc:  # noqa: BLE001 — erro do provedor vira dado
            return Sample(
                case_id=case.id,
                model_key=model_key,
                index=sample_index,
                seed=0,
                text="",
                error=str(exc),
            )

    decorrido_ms = (time.perf_counter() - inicio) * 1000
    return Sample(
        case_id=case.id,
        model_key=model_key,
        index=sample_index,
        seed=0,
        text=texto,
        # `prompt_tokens` e `tokens_generated` ficam FORA quando o provedor nao
        # os devolve: o modulo de custo trata ausencia como "sem preco" em vez
        # de estimar, e estimar por comprimento erraria por um fator dependente
        # do idioma.
        timings={"total_ms": round(decorrido_ms, 1)},
    )
