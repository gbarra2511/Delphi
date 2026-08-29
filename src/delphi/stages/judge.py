"""Estagio de julgamento: o caro em dinheiro.

O protocolo diz O QUE perguntar; este modulo cuida de COMO. Cache, concorrencia
e retry vivem aqui e em lugar nenhum mais — e por isso que trocar o protocolo
nao mexe em nada disto, e vice-versa.

**A chave do cache inclui o protocolo e a ORDEM.** Sem a ordem, o veredito da
apresentacao `ab` seria devolvido para a consulta `ba`, e o swap passaria a
medir zero inconsistencia sempre. E o pior modo de falha que este estagio pode
ter: silencioso, barato e na direcao que confirma que esta tudo bem.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
from typing import AsyncIterator, Protocol

from delphi.protocols.base import JudgeReply, JudgeRequest, Verdict
from delphi.run.schema import Sample, VerdictRecord
from delphi.run.store import RunStore

#: Teto de requisicoes simultaneas ao provedor. Baixo de proposito: o gargalo
#: e limite de taxa da API, nao CPU local, e estourar limite custa a bateria
#: inteira em backoff.
DEFAULT_CONCURRENCY = 4

#: Quantos pares entram num bloco quando os assentos sao LOCAIS.
#:
#: Dentro do bloco o laco e por JURADO, entao cada modelo carrega uma vez por
#: bloco em vez de uma vez por chamada. Oito e o equilibrio: reduz as trocas por
#: um fator de oito e mantem a granularidade de retomada em oito pares — uma
#: queda perde no maximo isso, e nao a bateria.
LOTE_LOCAL = 8


class JudgeBackendLike(Protocol):
    """O que o estagio precisa de um backend. Estrutural, como todo o resto."""

    name: str
    model: str

    def judge(self, payload) -> object: ...


def cache_key(request: JudgeRequest, model: str, protocol: str, rubric_sha: str) -> str:
    """Identidade de uma pergunta ao juiz.

    Os quatro componentes existem por um motivo cada:

    - `request` (system + user) — o conteudo perguntado
    - `model` — trocar de juiz sem trocar a chave devolveria em silencio os
      julgamentos do juiz anterior
    - `protocol` — pareado e pontual perguntam coisas diferentes sobre o mesmo par
    - `rubric_sha` — rubrica editada invalida julgamento antigo por construcao

    A `order` ja viaja dentro de `request.meta` e entra pelo serializado.
    """
    bruto = json.dumps(
        {"r": request.to_dict(), "m": model, "p": protocol, "s": rubric_sha},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()


class VerdictCache:
    """Cache de julgamentos em disco.

    Duas razoes, e as duas importam: nao pagar de novo pela mesma pergunta, e
    manter o resultado ESTAVEL entre execucoes. Um juiz consultado de novo
    responde diferente, e um relatorio que muda sozinho entre duas rodadas
    identicas nao serve para comparar nada.
    """

    def __init__(self, path: Path | None = None) -> None:
        self._path = Path(path) if path else None
        self._data: dict = {}
        if self._path and self._path.exists():
            try:
                self._data = json.loads(self._path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                # Cache corrompido nao pode derrubar a bateria: no pior caso
                # paga-se de novo, que e caro mas correto.
                self._data = {}

    def get(self, key: str) -> dict | None:
        return self._data.get(key)

    def put(self, key: str, judgment: dict) -> None:
        self._data[key] = judgment
        if self._path:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text(
                json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8"
            )


def group_samples(
    samples: list[Sample], model_keys: list[str], *, arity: int = 2
) -> list[tuple[str, int, dict]]:
    """Agrupa amostras em unidades de julgamento.

    Devolve `[(case_id, index, {model_key: texto}), ...]`.

    A ARIDADE vem do protocolo e muda o que e uma unidade:

    - **2 (pareado):** uma unidade por `(caso, indice)`, com os dois modelos.
      Apenas pares COMPLETOS — se um modelo falhou na amostra 2 daquele caso, o
      par 2 nao existe. Julgar contra texto vazio produziria uma vitoria que
      mede falha de geracao, nao qualidade.
    - **1 (pontual):** uma unidade por amostra. Nao exige par: se um modelo
      falhou, o outro continua rotulavel, e descartar a boa junto perderia
      rotulo por nada.

    A diferenca importa para roteamento, onde cada modelo — inclusive o remoto —
    e rotulado separadamente.
    """
    if arity not in (1, 2):
        raise ValueError(f"arity deve ser 1 ou 2, veio {arity}")

    validas = [s for s in samples if not s.error and s.text]

    if arity == 1:
        interessa = set(model_keys)
        return [
            (s.case_id, s.index, {s.model_key: s.text})
            for s in sorted(validas, key=lambda x: (x.case_id, x.index, x.model_key))
            if s.model_key in interessa
        ]

    por_chave: dict[tuple[str, int], dict[str, str]] = {}
    for s in validas:
        por_chave.setdefault((s.case_id, s.index), {})[s.model_key] = s.text

    completos = []
    for (case_id, index), respostas in sorted(por_chave.items()):
        if all(k in respostas for k in model_keys):
            completos.append((case_id, index, respostas))
    return completos


def pair_samples(samples: list[Sample], model_keys: list[str]) -> list[tuple[str, int, dict]]:
    """Alias historico de `group_samples(..., arity=2)`.

    O nome esta em uso na aplicacao e nas rotas de anotacao; mante-lo evita
    tocar em codigo que nao mudou de comportamento.
    """
    return group_samples(samples, model_keys, arity=2)


def _chave_do_veredito(registro, aridade: int) -> tuple:
    """A chave de retomada de um veredito ja gravado.

    Com aridade 1 o modelo entra na chave, e ele e lido do `meta` da primeira
    reply — nao de `scores`. `scores` fica VAZIO numa abstencao, e ler dali
    levantaria `StopIteration` exatamente no caso em que o julgamento falhou.
    """
    if aridade != 1:
        return (registro.case_id, registro.sample_index)

    for reply in (registro.verdict or {}).get("replies", []):
        modelo = (reply.get("request", {}).get("meta") or {}).get("model")
        if modelo:
            return (registro.case_id, registro.sample_index, modelo)
    # Veredito sem meta nao e retomavel; deixar fora faz o estagio rejulgar,
    # que e caro mas correto — o contrario perderia o rotulo em silencio.
    return (registro.case_id, registro.sample_index, None)


async def judge(
    store: RunStore,
    protocol,
    backends: dict[str, JudgeBackendLike],
    *,
    model_keys: list[str],
    rubric_sha: str,
    cache: VerdictCache | None = None,
    concurrency: int = DEFAULT_CONCURRENCY,
) -> AsyncIterator[dict]:
    """Julga todos os pares completos do run e grava os vereditos.

    `backends` mapeia chave de jurado -> backend. O protocolo marca cada
    requisicao com `meta["juror"]`; o estagio so roteia.

    Emite `{"type": "start"|"verdict"|"done", ...}`.
    """
    casos = {c.id: c for c in store.read_cases()}
    # A aridade vem do protocolo; 2 e o default para todo protocolo que nao a
    # declara, que e o comportamento anterior.
    aridade = int(getattr(protocol, "arity", 2))
    pares = group_samples(store.read_samples(), model_keys, arity=aridade)

    # Com aridade 1, duas unidades compartilham `(caso, indice)` e diferem
    # apenas pelo modelo. Sem o modelo na chave, a segunda pareceria ja julgada
    # e o run sairia com metade dos rotulos — silenciosamente.
    def _chave_da_unidade(case_id: str, index: int, respostas: dict) -> tuple:
        if aridade == 1:
            return (case_id, index, next(iter(respostas)))
        return (case_id, index)

    ja_julgados = {
        _chave_do_veredito(v, aridade) for v in store.read_verdicts()
    }
    pendentes = [p for p in pares if _chave_da_unidade(*p) not in ja_julgados]

    yield {
        "type": "start",
        "total": len(pares),
        "already_done": len(pares) - len(pendentes),
        "protocol": protocol.name,
        "jurors": sorted(backends),
    }

    limite = asyncio.Semaphore(max(1, concurrency))
    feitos = 0

    # O TAMANHO DO BLOCO DEPENDE DE ONDE OS PESOS MORAM.
    #
    # Com assento remoto, um par por bloco e o certo: o gargalo e latencia, e
    # disparar as seis requisicoes juntas paga.
    #
    # Com assento LOCAL e o oposto. Dois modelos nao ficam residentes ao mesmo
    # tempo: o Ollama descarrega um para carregar o outro, e cada troca custa
    # mais que a inferencia. Intercalando tres jurados, uma bateria de 40 casos
    # dava 240 chamadas com troca em quase todas — horas onde levaria minutos, e
    # a conclusao de quem esperou e que juri local nao presta.
    #
    # Em bloco, com o laco por JURADO dentro dele, cada modelo carrega uma vez
    # por bloco. O veredito continua sendo gravado por PAR ao fim do bloco: uma
    # queda perde no maximo um bloco, e nao a bateria. Inverter o laco por
    # completo carregaria cada modelo uma unica vez e nao gravaria nada ate o
    # ultimo jurado terminar — otimizacao paga com resumibilidade.
    tamanho = LOTE_LOCAL if _todos_locais(backends) else 1

    for inicio in range(0, len(pendentes), tamanho):
        bloco = [
            (cid, idx, resp)
            for cid, idx, resp in pendentes[inicio : inicio + tamanho]
            if casos.get(cid) is not None
        ]
        if not bloco:
            continue

        # Todas as requisicoes do bloco, com o par de origem preso a cada uma.
        pedidos: list[tuple[int, JudgeRequest]] = []
        for i, (cid, _, resp) in enumerate(bloco):
            for pedido in protocol.render(casos[cid], resp):
                pedidos.append((i, pedido))

        # AGRUPA POR JURADO. `render` ja emite por jurado dentro de um par; o que
        # falta e nao intercalar os pares. Ordem estavel para o despacho ser
        # reproduzivel — e o `sorted` mantem a ordem relativa de cada grupo.
        pedidos.sort(key=lambda t: str(t[1].meta.get("juror", "")))

        respostas_do_bloco: dict[int, list[JudgeReply]] = {i: [] for i in range(len(bloco))}
        replies = await asyncio.gather(
            *(
                _dispatch(p, backends, protocol.name, rubric_sha, cache, limite)
                for _, p in pedidos
            )
        )
        for (i, _), reply in zip(pedidos, replies):
            respostas_do_bloco[i].append(reply)

        for i, (case_id, index, _) in enumerate(bloco):
            veredito: Verdict = protocol.aggregate(respostas_do_bloco[i])
            store.append_verdict(
                VerdictRecord(
                    case_id=case_id,
                    sample_index=index,
                    protocol=protocol.name,
                    verdict=veredito.to_dict(),
                )
            )
            feitos += 1

            yield {
                "type": "verdict",
                "case_id": case_id,
                "sample_index": index,
                "winner": veredito.winner,
                "position_consistent": veredito.position_consistent,
                "done": feitos,
                "total": len(pendentes),
            }

    yield {"type": "done", "judged": feitos, "total": len(pares)}


def _todos_locais(backends: dict[str, JudgeBackendLike]) -> bool:
    """Todos os assentos rodam nesta maquina?

    A pergunta e sobre TODOS, e nao sobre algum: com um assento remoto no meio, o
    bloco nao ajuda — o remoto nao tem custo de troca e passa a esperar o local
    terminar o grupo dele. Misturar as duas estrategias e trabalho de outro dia; o
    caso que doi hoje e o juri inteiro local, que e o unico que roda sem cartao.

    A deteccao e pela base URL apontando para o Ollama. Ela vem do dono do
    endereco, entao `OLLAMA_HOST` e respeitado aqui de graca.
    """
    from delphi.backends import ollama_host

    if not backends:
        return False
    host = ollama_host()
    return all(
        str(getattr(b, "base_url", "") or "").startswith(host) for b in backends.values()
    )


async def _dispatch(
    request: JudgeRequest,
    backends: dict[str, JudgeBackendLike],
    protocol_name: str,
    rubric_sha: str,
    cache: VerdictCache | None,
    limite: asyncio.Semaphore,
) -> JudgeReply:
    """Uma requisicao: cache, depois provedor. Erro vira abstencao."""
    juror = request.meta.get("juror", "default")
    backend = backends.get(juror)
    if backend is None:
        return JudgeReply(request=request, error=f"Juror '{juror}' has no registered backend.")

    chave = cache_key(request, backend.model, protocol_name, rubric_sha)
    if cache is not None:
        guardado = cache.get(chave)
        if guardado is not None:
            from delphi.judge_schema import Judgment

            return JudgeReply(
                request=request, judgment=Judgment.model_validate(guardado), from_cache=True
            )

    async with limite:
        try:
            # O backend e sincrono (SDK da Anthropic e httpx bloqueante); vai
            # para thread para nao travar o loop enquanto os outros correm.
            julgamento = await asyncio.to_thread(backend.judge, _payload(request))
        except Exception as exc:  # noqa: BLE001 — erro do provedor vira abstencao
            return JudgeReply(request=request, error=str(exc))

    if cache is not None:
        cache.put(chave, julgamento.model_dump())
    return JudgeReply(request=request, judgment=julgamento)


def _payload(request: JudgeRequest):
    """Adapta a requisicao ao formato que os backends existentes esperam."""
    from delphi.judge_schema import JudgePayload

    return JudgePayload(system=request.system, user=request.user)
