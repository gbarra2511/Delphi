"""O turno do roteador ao vivo: local responde, juiz avalia, remoto talvez.

Existe porque a curva de deferral responde "quanto se economiza a cada taxa de
escalacao" e nao responde "o que acontece com ESTA mensagem". As duas perguntas
sao diferentes, e a segunda e a que se olha antes de confiar na primeira.

## Os tres tempos, e por que nesta ordem

1. **O local responde.** Sempre. O sinal de confianca E um julgamento da
   resposta local, entao decidir antes de te-la exigiria um classificador
   treinado — que nao existe aqui. O que a escalacao economiza e a chamada
   REMOTA, nao as duas.
2. **O juiz pontual avalia** essa resposta contra `rubrica-suficiencia.yaml`:
   basta, nao basta, ou ambiguo. A nota normalizada e a confianca.
3. **O remoto responde**, se a confianca ficou abaixo do limiar.

## O contexto e compartilhado, e ele carrega o ENTREGUE

O historico que os dois modelos recebem tem, em cada turno, a resposta que foi
de fato **entregue** — local quando ficou, remota quando escalou. E a mesma
regra de `stages/remote.py`: o historico e o real, nunca o que um dos dois
gerou e nao foi usado.

Sem isso, uma conversa que escala no turno 2 daria ao local no turno 3 um
contexto em que ele proprio respondeu algo que o usuario nunca viu — e a
conversa passaria a medir para onde cada modelo derivou, em vez de continuar
sendo uma conversa.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import AsyncIterator

from delphi.judge_schema import JudgePayload, PointwiseJudgment
from delphi.routing.live import LIMIAR_PADRAO, Decisao, decidir
from delphi.rubric import Rubric

#: Teto de tokens da resposta remota. O mesmo de `stages/remote.py`, e pelo
#: mesmo motivo: truncar faria o juiz rotular como insuficiente algo que era so
#: cortado.
MAX_TOKENS_REMOTO = 1024


@dataclass(frozen=True)
class Turno:
    """O que o cliente manda. `historico` traz APENAS respostas entregues."""

    message: str
    historico: list[dict]
    limiar: float = LIMIAR_PADRAO


def _evento(tipo: str, **campos) -> str:
    """Um frame SSE. JSON garante escape de quebra de linha."""
    return f"data: {json.dumps({'type': tipo, **campos}, ensure_ascii=False)}\n\n"


def payload_do_juiz(rubric: Rubric, mensagem: str, historico: list[dict], resposta: str) -> JudgePayload:
    """O que sai da maquina para o juiz — montado aqui para poder ser mostrado.

    Espelha `PointwiseProtocol.render`: mesma ordem de secoes, mesma rubrica,
    mesma instrucao. Nao reusa a classe porque ela exige um `case` congelado, e
    aqui nao existe caso — existe uma mensagem que acabou de ser digitada.
    """
    linhas = [
        f"{m.get('role', '?')}: {m.get('content', '')}"
        for m in historico
        if isinstance(m, dict)
    ]
    contexto = ("# Historico da conversa\n" + "\n".join(linhas) + "\n\n") if linhas else ""
    return JudgePayload(
        system=rubric.instructions,
        user=(
            f"# Mensagem do cliente\n{mensagem}\n\n"
            f"{contexto}"
            f"# Criterios\n{rubric.render_criteria()}\n\n"
            f"# Resposta a julgar\n{resposta}"
        ),
    )


def payload_do_remoto(system: str, mensagem: str, historico: list[dict]) -> JudgePayload:
    """O prompt do destino remoto, com o historico REAL renderizado.

    Identico ao de `stages/remote.py` de proposito: o remoto ao vivo tem que
    receber o mesmo formato que recebeu no run medido, senao a resposta que a
    tela mostra nao e a resposta que a curva mediu.
    """
    linhas = [
        f"{m.get('role', '?')}: {m.get('content', '')}"
        for m in historico
        if isinstance(m, dict)
    ]
    contexto = ("# Historico da conversa\n" + "\n".join(linhas) + "\n\n") if linhas else ""
    return JudgePayload(system=system, user=f"{contexto}# Mensagem\n{mensagem}")


def avaliar(
    juiz,
    rubric: Rubric,
    turno: Turno,
    resposta_local: str,
) -> tuple[Decisao, PointwiseJudgment | None]:
    """Chama o juiz e converte o veredito em decisao.

    Falha do juiz NAO derruba o turno: ela vira abstencao, que escala. Um erro
    de rede no juiz nao e razao para a pessoa perder a conversa — mas tambem
    nao pode virar "a resposta local esta boa", que e o que aconteceria se
    abstencao ficasse local.
    """
    payload = payload_do_juiz(rubric, turno.message, turno.historico, resposta_local)
    try:
        julgamento = juiz.judge(payload, PointwiseJudgment)
    except Exception as exc:  # noqa: BLE001 — qualquer falha do juiz e abstencao
        return (
            decidir(
                notas=None,
                rotulo="",
                justificativa=f"O juiz nao respondeu: {exc}",
                limiar=turno.limiar,
            ),
            None,
        )

    notas = {s.criterion: s.score for s in julgamento.scores} if julgamento else None
    return (
        decidir(
            notas=notas,
            rotulo=getattr(julgamento, "label", "") or "",
            justificativa=getattr(julgamento, "rationale", "") or "",
            limiar=turno.limiar,
        ),
        julgamento,
    )


async def rodar_turno(
    turno: Turno,
    *,
    orquestrador,
    local_key: str,
    juiz,
    rubric: Rubric,
    remoto,
    remoto_label: str,
    system_prompt: str,
    seed: int,
) -> AsyncIterator[str]:
    """Emite os frames SSE do turno inteiro.

    Devolve texto ja serializado em vez de objetos de evento porque os eventos
    deste fluxo nao sao os do chat: eles carregam ESTAGIO, e reaproveitar
    `StreamEvent` obrigaria a enfiar "de qual perna do roteador isto veio" num
    tipo que nao tem esse conceito.
    """
    from delphi_app.runtime.base import DoneEvent, ErrorEvent, TokenEvent

    # ── 1. o local responde ────────────────────────────────────────────────
    yield _evento("stage", stage="local", state="start", model=local_key)
    local_texto = ""
    local_timings: dict = {}
    inicio = time.monotonic()

    async for evento in orquestrador.run_turn(
        turno.message, [local_key], turno.historico, seed
    ):
        if isinstance(evento, TokenEvent):
            local_texto += evento.text
            yield _evento("token", stage="local", text=evento.text)
        elif isinstance(evento, DoneEvent):
            local_timings = evento.timings.to_dict()
        elif isinstance(evento, ErrorEvent):
            yield _evento("error", stage="local", message=evento.message)
            return

    yield _evento(
        "stage", stage="local", state="end", timings=local_timings,
        ms=round((time.monotonic() - inicio) * 1000),
    )

    if not local_texto.strip():
        yield _evento(
            "error",
            stage="local",
            message="O modelo local nao produziu texto. Sem resposta nao ha o que julgar.",
        )
        return

    # ── 2. o juiz avalia ───────────────────────────────────────────────────
    yield _evento("stage", stage="judge", state="start")
    inicio = time.monotonic()
    decisao, _ = avaliar(juiz, rubric, turno, local_texto)
    yield _evento(
        "route",
        **decisao.to_dict(),
        ms=round((time.monotonic() - inicio) * 1000),
    )

    if not decisao.escalar:
        yield _evento("delivered", stage="local")
        return

    # ── 3. o remoto responde ───────────────────────────────────────────────
    if remoto is None:
        # Escalou e nao ha para onde. A resposta local vai, e a tela precisa
        # dizer que ela foi ENTREGUE sem ter passado no limiar — o contrario
        # de silenciar e deixar parecer que passou.
        yield _evento(
            "error",
            stage="remote",
            message=(
                "This turn escalated, but no remote target is available. The local "
                "answer was delivered without meeting the threshold."
            ),
        )
        yield _evento("delivered", stage="local")
        return

    yield _evento("stage", stage="remote", state="start", model=remoto_label)
    inicio = time.monotonic()
    try:
        texto = remoto.generate(
            payload_do_remoto(system_prompt, turno.message, turno.historico),
            max_tokens=MAX_TOKENS_REMOTO,
        )
    except Exception as exc:  # noqa: BLE001 — falha remota entrega o local
        yield _evento("error", stage="remote", message=str(exc))
        yield _evento("delivered", stage="local")
        return

    # O backend remoto nao streama: `generate` devolve o texto inteiro. Emitir
    # como um token so e honesto — fatiar em pedacos falsos daria a impressao
    # de streaming que nao houve, e a leitura de tok/s ficaria inventada.
    yield _evento("token", stage="remote", text=texto)
    yield _evento(
        "stage", stage="remote", state="end",
        ms=round((time.monotonic() - inicio) * 1000),
    )
    yield _evento("delivered", stage="remote")
