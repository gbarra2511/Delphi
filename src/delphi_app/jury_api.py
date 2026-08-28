"""O juri AO VIVO: um par, N jurados, os vereditos chegando um a um.

## Esta rota nao e um segundo juiz

Ela nao monta prompt, nao decide swap e nao agrega voto. Tudo isso e
`delphi.protocols`, o MESMO codigo que o lote usa: `JuryProtocol.render()`
devolve as requisicoes com as ordens ja invertidas, e `aggregate()` devolve o
`Verdict` com `position_consistent` e `juror_agreement`.

Isso nao e economia de codigo — e o que faz o numero da sala ter relacao com o
numero do relatorio. Um prompt proprio aqui mediria outra coisa, e a sala
passaria a ser uma demonstracao bonita de nada.

O que a rota faz e o que o lote nao precisa: DESPACHAR AO VIVO e contar o que
esta acontecendo enquanto acontece.

## O painel e anunciado ANTES de gastar

Um juri de tres com swap sao seis chamadas. O primeiro evento diz quem senta,
qual a familia de cada assento, se o painel se sustenta e quantas chamadas vai
custar — enquanto ainda da para desistir. Descobrir o custo pela conta do
provedor e o desfecho que esse evento evita.

## Nunca recusar, sempre etiquetar

Painel que nao se sustenta julga do mesmo jeito. Recusar bloquearia o caso mais
comum — uma chave so —, e um juiz unico e instrumento legitimo, so nao e painel.
O que nao pode acontecer e o veredito sair PARECENDO painel: `panel_holds` e
`panel_reason` viajam com ele, para que nada a jusante afirme uma concordancia
entre jurados que nao existe.

E a mesma divisao que o resto da plataforma usa: `compare_slots` avisa, e
`delphi generate` e quem barra.

## Dois jurados locais nao disputam a VRAM

Num notebook, dois modelos nao ficam residentes ao mesmo tempo: o Ollama
descarrega um para carregar o outro. Sem serializar, seis chamadas viram seis
trocas de modelo, e cada troca custa mais que a inferencia toda. O sintoma nao e
erro — e uma sala que leva minutos onde levaria segundos, e a conclusao de quem
esta olhando e que juri local nao presta.

Uma tranca so, compartilhada por todos os assentos locais. Assento remoto nao a
pega: ele nao ocupa VRAM nenhuma.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Callable

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from delphi.backends import JudgeError, build_backend
from delphi.familias import Assento, familia, painel_se_sustenta
from delphi.judge_schema import Judgment
from delphi.protocols.base import ORDER_AB, TIE, JudgeReply
from delphi.protocols.jury import JuryProtocol
from delphi.protocols.pairwise import (
    SINONIMOS_EMPATE,
    VENCEDORES_VALIDOS,
    PairwiseProtocol,
    unswap,
)
from delphi.rubric import DEFAULT_RUBRIC, load_rubric

#: Provedores cujo peso mora nesta maquina. So estes pegam a tranca de VRAM.
_LOCAIS = {"ollama"}

#: Nome no CATALOGO -> nome no SDK, quando os dois divergem.
#:
#: Os dois existem por razoes diferentes e nenhum ganha do outro: a tabela de
#: `delphi.provedores` fala a lingua da TELA — o que aparece no chip, onde a
#: chave nasce, qual a familia — e `build_backend` fala a lingua do SDK. Sem a
#: traducao, um assento Foundry escolhido na tela morreria com "provedor
#: desconhecido: 'foundry'", acusando a pessoa de ter escolhido algo que a
#: propria tela ofereceu.
#:
#: A familia continua vindo do catalogo, e no Foundry ela e `anthropic`: ele e um
#: DEPLOYMENT de Claude, e sentado ao lado da Claude API seria um jurado contado
#: duas vezes.
_NOME_NO_SDK = {"foundry": "foundry-claude"}


class AssentoEntrada(BaseModel):
    provider: str = Field(min_length=1)
    model: str | None = None
    #: A familia que a FONTE declarou. Para local, o que o Ollama respondeu em
    #: `details.family` — nunca um palpite nosso a partir do nome.
    family: str | None = None


class PedidoDeJuri(BaseModel):
    message: str = Field(min_length=1)
    title: str = ""
    #: Exatamente duas. O protocolo pareado compara um par.
    responses: dict[str, str]
    jurors: list[AssentoEntrada] = Field(min_length=1)
    #: Quem esta sendo julgado. Entra para a lei da familia: jurado da familia
    #: de um candidato mede afinidade com o proprio treino junto com qualidade.
    candidates: list[AssentoEntrada] = []
    swap: bool = True


def _rotulo(a: AssentoEntrada) -> str:
    """O nome do assento na tela. Sem modelo, o provedor basta."""
    return f"{a.provider}:{a.model}" if a.model else a.provider


def _para_familia(a: AssentoEntrada) -> Assento:
    return Assento(rotulo=_rotulo(a), provedor=a.provider, declarada=a.family)


def create_jury_router(
    rubrica_path: Path,
    construir_backend: Callable[..., object] = build_backend,
) -> APIRouter:
    """`construir_backend` e injetavel para o teste nao precisar de rede."""
    router = APIRouter(prefix="/api")

    @router.post("/jury")
    async def convocar(pedido: PedidoDeJuri) -> StreamingResponse:
        if len(pedido.responses) != 2:
            raise HTTPException(
                422,
                "O juri pareado compara exatamente duas respostas, veio "
                f"{len(pedido.responses)}: {sorted(pedido.responses)}.",
            )

        # A MESMA regra de `load_profile`: arquivo ausente cai na rubrica padrao,
        # arquivo QUEBRADO e erro. As duas situacoes parecem iguais e nao sao —
        # sem perfil configurado a sala ainda deve funcionar, e uma rubrica com
        # erro de sintaxe silenciosamente trocada pela padrao faria o juri julgar
        # por criterios que ninguem escreveu.
        try:
            rubrica = (
                load_rubric(rubrica_path) if rubrica_path.exists() else DEFAULT_RUBRIC
            )
        except (OSError, ValueError) as exc:
            raise HTTPException(
                503,
                f"A rubrica em {rubrica_path} nao carrega, e o juri julgaria por "
                f"criterios que ninguem escreveu: {exc}",
            )

        # OS BACKENDS SAO CONSTRUIDOS ANTES DO STREAM.
        #
        # Provedor com erro de nome, ou sem credencial, precisa ser 422 aqui — e
        # nao um evento de erro depois de meia bateria de chamadas ja paga.
        # Depois de a resposta comecar a sair, nao ha mais status HTTP para dar.
        assentos: list[tuple[AssentoEntrada, object]] = []
        for entrada in pedido.jurors:
            try:
                backend = construir_backend(
                    _NOME_NO_SDK.get(entrada.provider, entrada.provider),
                    model=entrada.model,
                )
            except JudgeError as exc:
                raise HTTPException(422, str(exc))
            except KeyError:
                raise HTTPException(
                    422, f"Provedor desconhecido: {entrada.provider!r}"
                )
            assentos.append((entrada, backend))

        # A familia tambem valida antes: provedor inexistente levanta `KeyError`
        # em `familia()`, e um 422 e melhor que um 500 no meio do stream.
        try:
            jurados_f = [_para_familia(e) for e, _ in assentos]
            candidatos_f = [_para_familia(c) for c in pedido.candidates]
            for a in jurados_f + candidatos_f:
                familia(a)
        except KeyError as exc:
            raise HTTPException(422, f"Provedor desconhecido: {exc.args[0]!r}")

        sustenta, motivo = painel_se_sustenta(jurados_f, candidatos_f)

        # UM protocolo por jurado, dentro de um `JuryProtocol`. A chave do jurado
        # e o que roteia a resposta de volta para quem perguntou — `JuryProtocol`
        # recusa chaves repetidas, e por isso dois assentos do mesmo provedor
        # precisam de rotulos distintos.
        chaves = chaves_dos_assentos([e for e, _ in assentos])
        membros = [
            PairwiseProtocol(rubrica, swap=pedido.swap, juror=chave)
            for chave in chaves
        ]
        juri = JuryProtocol(membros)

        # UM ASSENTO E UM JUIZ, e o quorum do painel nao se aplica a ele.
        #
        # `JuryProtocol.aggregate` exige `QUORUM_MINIMO = 2` consistentes, e o
        # motivo esta escrito na constante: "com um voto nao existe maioria, e
        # chamar o voto unico de veredito do juri esconderia que os outros
        # assentos falharam". Isso e sobre um painel que PERDEU assentos por
        # inconsistencia — nao sobre um juri deliberadamente montado com um.
        #
        # Aplicado a um assento so, o efeito era mentir: um jurado que concordou
        # consigo nas duas ordens saia como `inconsistente`. Achado rodando com
        # credencial de verdade, e a tela mostrava a contradicao — "nao e painel"
        # ao lado de "veredito: inconsistente" — jogando fora a unica informacao
        # que o turno produziu.
        #
        # Com um assento, o veredito e o DAQUELE JUIZ. `juror_agreement` continua
        # `None`, porque concordancia entre jurados nao existe com um; e
        # `panel_holds` ja diz que nao e painel.
        agregar = membros[0].aggregate if len(membros) == 1 else juri.aggregate

        caso = SimpleNamespace(
            id="ao-vivo",
            title=pedido.title,
            message=pedido.message,
            history=None,
        )
        pedidos = juri.render(caso, pedido.responses)

        por_chave = {chave: b for chave, (_, b) in zip(chaves, assentos)}
        locais = {
            chave
            for chave, (e, _) in zip(chaves, assentos)
            if e.provider in _LOCAIS
        }

        async def stream():
            fila: asyncio.Queue = asyncio.Queue()
            # A tranca da VRAM. Ver a nota do modulo.
            vram = asyncio.Lock()

            async def perguntar(indice: int, req) -> JudgeReply:
                chave = req.meta["juror"]
                backend = por_chave[chave]

                async def executar() -> JudgeReply:
                    await fila.put(
                        {
                            "type": "asked",
                            "juror": chave,
                            "order": req.meta["order"],
                            "index": indice,
                        }
                    )
                    try:
                        # `judge` e sincrono: os backends usam clientes de
                        # bloqueio. Numa thread para nao travar o loop e para os
                        # jurados remotos correrem de fato em paralelo.
                        julgamento = await asyncio.to_thread(
                            backend.judge, _payload(req), Judgment
                        )
                        resposta = JudgeReply(request=req, judgment=julgamento)
                    except Exception as exc:
                        # Qualquer falha do provedor vira ABSTENCAO, nunca
                        # empate: empurrar erro de rede para o meio esconderia
                        # quantos julgamentos aconteceram de verdade.
                        resposta = JudgeReply(request=req, error=str(exc))

                    await fila.put(
                        {
                            "type": "replied",
                            "juror": chave,
                            "order": req.meta["order"],
                            "index": indice,
                            # A palavra CRUA do juiz. A tela mostra o que ele
                            # de fato disse.
                            "winner": (
                                resposta.judgment.winner if resposta.judgment else None
                            ),
                            # E QUEM ganhou, ja desinvertido aqui.
                            #
                            # Na ordem `ba` as respostas sao apresentadas
                            # trocadas, entao um juiz que diz "A" esta dizendo
                            # que o modelo B ganhou. `unswap` mora em
                            # `protocols.pairwise`, num lugar so — deixar a tela
                            # desinverter poria a regra em duas linguagens, e com
                            # o sinal trocado numa delas todo jurado consistente
                            # pareceria inconsistente. Nao ha erro nem teste
                            # vermelho: sai um vies de posicao perfeito com
                            # numeros plausiveis.
                            "winner_model": _vencedor_do_modelo(resposta),
                            "rationale": (
                                resposta.judgment.rationale
                                if resposta.judgment
                                else None
                            ),
                            "error": resposta.error,
                        }
                    )
                    return resposta

                if chave in locais:
                    async with vram:
                        return await executar()
                return await executar()

            async def orquestrar() -> None:
                try:
                    await fila.put(
                        {
                            "type": "panel",
                            "seats": [
                                {
                                    "juror": chave,
                                    "label": _rotulo(e),
                                    "provider": e.provider,
                                    "model": e.model,
                                    "family": familia(_para_familia(e)),
                                    "local": e.provider in _LOCAIS,
                                }
                                for chave, (e, _) in zip(chaves, assentos)
                            ],
                            "holds": sustenta,
                            "reason": motivo,
                            # Antes de gastar. Ver a nota do modulo.
                            "requests": len(pedidos),
                            "rubric": rubrica.id,
                            "rubric_sha256": rubrica.sha256,
                        }
                    )

                    respostas = await asyncio.gather(
                        *(perguntar(i, r) for i, r in enumerate(pedidos))
                    )
                    veredito = agregar(list(respostas))

                    saida = veredito.to_dict()
                    # As requisicoes inteiras nao entram no evento: sao o prompt
                    # completo vezes seis, e o que a sala precisa ja saiu nos
                    # eventos `replied`.
                    saida.pop("replies", None)
                    saida["type"] = "verdict"
                    saida["panel_holds"] = sustenta
                    saida["panel_reason"] = motivo
                    await fila.put(saida)
                except Exception as exc:  # pragma: no cover - rede
                    await fila.put({"type": "error", "error": str(exc)})
                finally:
                    await fila.put(None)

            tarefa = asyncio.create_task(orquestrar())
            try:
                while True:
                    evento = await fila.get()
                    if evento is None:
                        break
                    yield f"data: {json.dumps(evento, ensure_ascii=False)}\n\n"
            finally:
                # Fechar a aba nao pode deixar seis chamadas rodando orfas.
                tarefa.cancel()

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return router


def chaves_dos_assentos(entradas: list[AssentoEntrada]) -> list[str]:
    """Uma chave UNICA por assento, legivel no caso comum.

    `JuryProtocol` recusa chave repetida, e com razao: a resposta de um jurado
    cairia na conta do outro, e a exclusao por inconsistencia apontaria o jurado
    errado. Mas o painel repetido tem de ser POSSIVEL — dois assentos da mesma
    familia julgam de todo jeito, com o veredito etiquetado —, entao a chave
    desempata em vez de a rota recusar.

    O sufixo `#n` entra so na colisao: `anthropic` continua sendo `anthropic`
    quando ha um so, e e esse nome que aparece na tela.
    """
    vistas: dict[str, int] = {}
    saida: list[str] = []
    for e in entradas:
        base = f"{e.provider}:{e.model}" if e.model else e.provider
        n = vistas.get(base, 0)
        vistas[base] = n + 1
        saida.append(base if n == 0 else f"{base}#{n + 1}")
    return saida


def _vencedor_do_modelo(resposta: JudgeReply) -> str | None:
    """Quem ganhou, no espaco dos MODELOS. `None` quando nao houve voto.

    Vocabulario fora do esperado tambem e `None`: um juiz que respondeu
    "Resposta A, claramente" parou de seguir o schema, e tratar isso como voto
    contaria ruido como decisao. E a mesma regra que `_voto` aplica no lote.
    """
    if resposta.judgment is None:
        return None
    bruto = (resposta.judgment.winner or "").strip().lower()
    if bruto in SINONIMOS_EMPATE:
        bruto = TIE
    if bruto not in VENCEDORES_VALIDOS:
        return None
    return unswap(bruto, resposta.request.meta.get("order", ORDER_AB))


def _payload(request):
    """O mesmo adaptador do estagio `judge` — uma forma so de virar payload."""
    from delphi.judge_schema import JudgePayload

    return JudgePayload(system=request.system, user=request.user)
