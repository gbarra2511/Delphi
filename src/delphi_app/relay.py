"""O turno do roteador ao vivo: local responde, juiz avalia, remoto talvez.

Existe porque a curva de deferral responde "quanto se economiza a cada taxa de
escalacao" e nao responde "o que acontece com ESTA mensagem". As duas perguntas
sao diferentes, e a segunda e a que se olha antes de confiar na primeira.

## DOIS momentos, e a ordem dos passos MUDA entre eles

Esta docstring dizia "o local responde, SEMPRE" e listava tres tempos fixos. Era
falso desde que o modo `antes` passou a existir neste mesmo arquivo — e um
comentario que afirma o contrario do codigo e pior que nenhum, porque quem le
para de conferir.

**`antes` — o roteador decide primeiro.** O juiz le a MENSAGEM, preve se o local
da conta, e so entao UM modelo gera: o escolhido. E o unico modo em que escalar
economiza tambem a geracao local, e e o que a palavra "roteador" descreve.

**`depois` — o local responde e a resposta e medida.** O sinal de confianca e um
julgamento da RESPOSTA, entao ele so existe depois dela. Custa sempre uma geracao
local mais uma chamada de juiz; escalar acrescenta a remota. Em troca, decide
sobre o que de fato aconteceu em vez de sobre uma previsao — e e exatamente esta
a regra que `SlmConfidencePolicy` aplica sobre o run congelado, entao e este o
modo que a curva de deferimento do estudo mede.

Os dois sao legitimos e medem coisas diferentes. A tela precisa dizer qual esta
ativo, porque "33% de confianca" significa uma previsao num caso e uma medicao no
outro.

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
    #: `depois` mede a resposta; `antes` preve a partir da mensagem. Ver
    #: `routing/live.py:MOMENTOS`.
    momento: str = "depois"


def _sem_remoto(base: str, motivo: str | None) -> str:
    """A mensagem do turno que escalou sem destino, com o MOTIVO junto.

    O motivo pode faltar — quem chama nem sempre o tem —, e a garantia que
    importa continua a mesma nos dois casos: dizer que a resposta local foi
    ENTREGUE sem passar no limiar. Silenciar deixaria parecer que ela passou.
    """
    return f"{base} {motivo}" if motivo else base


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


def payload_da_previsao(
    rubric: Rubric,
    mensagem: str,
    historico: list[dict],
    descricao_do_local: str,
) -> JudgePayload:
    """O que sai da maquina no modo `antes`: a mensagem, sem resposta nenhuma.

    A instrucao da rubrica de suficiencia e reaproveitada como BASE do que
    "dar conta" significa — os criterios sao os mesmos —, mas o enunciado troca
    o tempo do verbo. Reusar a instrucao pareada intacta pediria ao juiz para
    avaliar uma resposta que ainda nao existe, e ele responderia alguma coisa:
    juiz sempre responde, e e por isso que o enunciado errado nao falha, mente.

    O modelo local e DESCRITO em vez de nomeado. "morada-base" nao diz nada a
    um juiz externo; "um assistente pequeno, ajustado para atendimento
    imobiliario" e o que permite a previsao ser sobre este modelo e nao sobre
    modelos de linguagem em geral.
    """
    linhas = [
        f"{m.get('role', '?')}: {m.get('content', '')}"
        for m in historico
        if isinstance(m, dict)
    ]
    contexto = ("# Historico da conversa\n" + "\n".join(linhas) + "\n\n") if linhas else ""
    return JudgePayload(
        system=(
            f"{rubric.instructions}\n\n"
            "IMPORTANTE — esta tarefa e uma PREVISAO, nao uma avaliacao. Nenhuma "
            "resposta foi gerada ainda. Voce vai estimar, para cada criterio, a "
            "nota que a resposta do modelo abaixo PROVAVELMENTE receberia se ele "
            "respondesse a mensagem agora. Baixe a nota quando a mensagem exigir "
            "conhecimento especifico, calculo, dado externo ou varias etapas; "
            "mantenha alta quando ela for do escopo declarado do modelo e "
            "resolvivel com o que ele sabe."
        ),
        user=(
            f"# O modelo que vai responder\n{descricao_do_local}\n\n"
            f"# Mensagem do cliente\n{mensagem}\n\n"
            f"{contexto}"
            f"# Criterios\n{rubric.render_criteria()}"
        ),
    )


def prever(
    juiz,
    rubric: Rubric,
    turno: Turno,
    descricao_do_local: str,
) -> Decisao:
    """A decisao do modo `antes`. Mesma aritmetica, outro tempo do verbo."""
    from delphi.judge_schema import RoutePrediction

    payload = payload_da_previsao(
        rubric, turno.message, turno.historico, descricao_do_local
    )
    try:
        previsao = juiz.judge(payload, RoutePrediction)
    except Exception as exc:  # noqa: BLE001 — falha do juiz e abstencao
        return decidir(
            notas=None,
            rotulo="",
            justificativa=f"O juiz nao respondeu: {exc}",
            limiar=turno.limiar,
        )

    notas = {s.criterion: s.score for s in previsao.scores} if previsao else None
    return decidir(
        notas=notas,
        rotulo=getattr(previsao, "label", "") or "",
        justificativa=getattr(previsao, "rationale", "") or "",
        limiar=turno.limiar,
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
    local_descricao: str,
    juiz,
    rubric: Rubric,
    remoto,
    remoto_label: str,
    system_prompt: str,
    seed: int,
    #: POR QUE nao ha remoto, quando `remoto is None`.
    #:
    #: `_remoto` ja distinguia as duas ausencias — perfil sem `remote` declarado
    #: contra credencial ausente — e a propria docstring dele diz que colapsa-las
    #: "manda a pessoa procurar no lugar errado". O motivo era calculado e
    #: JOGADO FORA, porque nao havia por onde entrar aqui. As duas situacoes
    #: exigem acoes opostas: editar `profile.yaml` ou exportar uma variavel.
    motivo_do_remoto: str | None = None,
) -> AsyncIterator[str]:
    """Emite os frames SSE do turno inteiro, nos dois momentos.

    Devolve texto ja serializado em vez de objetos de evento porque os eventos
    deste fluxo carregam ESTAGIO, e reaproveitar `StreamEvent` obrigaria a
    enfiar "de qual perna do roteador isto veio" num tipo que nao tem esse
    conceito.
    """
    from delphi_app.runtime.base import (
        DoneEvent,
        ErrorEvent,
        TokenEvent,
        ToolCallEvent,
        ToolResultEvent,
    )

    yield _evento("mode", mode=turno.momento, threshold=turno.limiar)

    # ── modo ANTES: decidir, e so entao gerar uma vez ──────────────────────
    if turno.momento == "antes":
        yield _evento("stage", stage="judge", state="start")
        inicio = time.monotonic()
        decisao = prever(juiz, rubric, turno, local_descricao)
        yield _evento(
            "route",
            **decisao.to_dict(),
            ms=round((time.monotonic() - inicio) * 1000),
            predicted=True,
        )

        if decisao.escalar and remoto is not None:
            yield _evento("stage", stage="remote", state="start", model=remoto_label)
            inicio = time.monotonic()
            try:
                texto = remoto.generate(
                    payload_do_remoto(system_prompt, turno.message, turno.historico),
                    max_tokens=MAX_TOKENS_REMOTO,
                )
            except Exception as exc:  # noqa: BLE001
                yield _evento("error", stage="remote", message=str(exc))
            else:
                yield _evento("token", stage="remote", text=texto)
                yield _evento(
                    "stage", stage="remote", state="end",
                    ms=round((time.monotonic() - inicio) * 1000),
                )
                yield _evento("delivered", stage="remote")
                return

        if decisao.escalar and remoto is None:
            yield _evento(
                "error",
                stage="remote",
                message=_sem_remoto(
                    "This turn escalated, but no remote target is available. The "
                    "local model answered instead — without having been chosen.",
                    motivo_do_remoto,
                ),
            )

        # Ou nao escalou, ou escalou e nao havia para onde: o local responde, e
        # esta e a UNICA geracao do turno. E aqui que o modo `antes` economiza.
        yield _evento("stage", stage="local", state="start", model=local_key)
        async for frame in _rodar_local(
            orquestrador, turno, local_key, seed, TokenEvent, DoneEvent, ErrorEvent,
            ToolCallEvent, ToolResultEvent,
        ):
            yield frame
        yield _evento("delivered", stage="local")
        return

    # ── modo DEPOIS: o local responde, e a resposta e medida ───────────────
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
        elif isinstance(evento, ToolCallEvent):
            # A chamada de ferramenta E parte do processo que a tela existe
            # para mostrar. Descarta-la fazia o turno parecer parado enquanto o
            # modelo buscava um imovel, e a resposta aparecia do nada citando
            # dados que ninguem viu de onde vieram.
            yield _evento(
                "tool_call", stage="local", tool=evento.tool_name,
                arguments=evento.arguments,
            )
        elif isinstance(evento, ToolResultEvent):
            yield _evento(
                "tool_result", stage="local", tool=evento.tool_name,
                result=evento.result,
            )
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
            message="The local model produced no text. With no answer there is nothing to judge.",
        )
        return

    yield _evento("stage", stage="judge", state="start")
    inicio = time.monotonic()
    decisao, _ = avaliar(juiz, rubric, turno, local_texto)
    yield _evento(
        "route",
        **decisao.to_dict(),
        ms=round((time.monotonic() - inicio) * 1000),
        predicted=False,
    )

    if not decisao.escalar:
        yield _evento("delivered", stage="local")
        return

    if remoto is None:
        # Escalou e nao ha para onde. A resposta local vai, e a tela precisa
        # dizer que ela foi ENTREGUE sem ter passado no limiar — o contrario de
        # silenciar e deixar parecer que passou.
        yield _evento(
            "error",
            stage="remote",
            message=_sem_remoto(
                "This turn escalated, but no remote target is available. The local "
                "answer was delivered without meeting the threshold.",
                motivo_do_remoto,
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
    # como um token so e honesto — fatiar em pedacos falsos daria a impressao de
    # streaming que nao houve, e a leitura de tok/s ficaria inventada.
    yield _evento("token", stage="remote", text=texto)
    yield _evento(
        "stage", stage="remote", state="end",
        ms=round((time.monotonic() - inicio) * 1000),
    )
    yield _evento("delivered", stage="remote")


async def _rodar_local(
    orquestrador, turno: Turno, local_key: str, seed: int,
    TokenEvent, DoneEvent, ErrorEvent, ToolCallEvent, ToolResultEvent,
) -> AsyncIterator[str]:
    """A geracao local como sequencia de frames. Usado pelo modo `antes`."""
    timings: dict = {}
    inicio = time.monotonic()
    async for evento in orquestrador.run_turn(
        turno.message, [local_key], turno.historico, seed
    ):
        if isinstance(evento, TokenEvent):
            yield _evento("token", stage="local", text=evento.text)
        elif isinstance(evento, ToolCallEvent):
            yield _evento(
                "tool_call", stage="local", tool=evento.tool_name,
                arguments=evento.arguments,
            )
        elif isinstance(evento, ToolResultEvent):
            yield _evento(
                "tool_result", stage="local", tool=evento.tool_name,
                result=evento.result,
            )
        elif isinstance(evento, DoneEvent):
            timings = evento.timings.to_dict()
        elif isinstance(evento, ErrorEvent):
            yield _evento("error", stage="local", message=evento.message)
            return
    yield _evento(
        "stage", stage="local", state="end", timings=timings,
        ms=round((time.monotonic() - inicio) * 1000),
    )
