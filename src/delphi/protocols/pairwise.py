"""Comparacao pareada, com swap de posicao.

Um juiz LLM prefere a resposta apresentada primeiro com frequencia medivel, e
esse vies nao aparece em nenhum numero se cada par for julgado uma unica vez.
O swap pergunta o MESMO par nas duas ordens: quando os dois vereditos batem, a
preferencia e pelo conteudo; quando se invertem, era pela posicao, e o par sai
como `inconsistente` em vez de entrar na taxa de vitoria como se fosse dado.

**O espaco de resposta do juiz nao e o espaco dos modelos.** O juiz sempre fala
de "Resposta A" e "Resposta B", que sao POSICOES no prompt. Na ordem invertida a
posicao A e ocupada pelo modelo B. Traduzir de volta e a unica coisa realmente
delicada deste modulo — ver `unswap`.
"""

from __future__ import annotations

from delphi.protocols.base import (
    INCONSISTENT,
    ORDER_AB,
    ORDER_BA,
    TIE,
    WINNER_A,
    WINNER_B,
    JudgeReply,
    JudgeRequest,
    Verdict,
    mean_scores,
)
from delphi.rubric import Rubric

#: O que o juiz pode dizer. Qualquer outra coisa nao e voto (ver `_voto`).
VENCEDORES_VALIDOS = {WINNER_A, WINNER_B, TIE}

#: Sinonimos aceitos para empate. Modelo pequeno responde "tie" em ingles com
#: alguma frequencia, e recusar isso jogaria fora um julgamento legitimo.
SINONIMOS_EMPATE = {"empate", "tie", "draw", "igual"}


def unswap(winner: str, order: str) -> str:
    """Traduz o veredito do juiz para o espaco dos MODELOS.

    PUBLICA de proposito. A rota do juri ao vivo precisa desta traducao para
    mandar o vencedor ja desinvertido no stream — a alternativa era a tela
    reimplementar a regra em TypeScript, e uma regra em duas linguagens com o
    SINAL invertido numa delas faria todo jurado consistente parecer
    inconsistente. Bug plausivel, do pior tipo.

    O juiz sempre fala em "primeira" e "segunda" resposta, rotuladas A e B no
    prompt. Na ordem `ba`, a primeira e o modelo B. Sem esta traducao, o
    veredito da ordem invertida sai trocado — e o erro e invisivel: produz um
    vies de posicao perfeito com numeros plausiveis.
    """
    if order == ORDER_AB or winner == TIE:
        return winner
    return WINNER_B if winner == WINNER_A else WINNER_A


def _voto(reply: JudgeReply) -> str | None:
    """O voto de um reply no espaco das POSICOES, ou `None` se nao houve voto.

    Abstencao e vencedor fora do vocabulario caem no mesmo lugar de proposito:
    um juiz que respondeu "Resposta A, claramente" parou de seguir o schema, e
    tratar isso como voto contaria ruido como decisao.
    """
    if reply.abstained or reply.judgment is None:
        return None
    bruto = (reply.judgment.winner or "").strip().lower()
    if bruto in SINONIMOS_EMPATE:
        return TIE
    return bruto if bruto in VENCEDORES_VALIDOS else None


class PairwiseProtocol:
    """Pareado: duas respostas, um vencedor, nas duas ordens quando `swap`.

    `juror` e a etiqueta que o juri usa para rotear a resposta de volta para
    quem perguntou; fora do juri ela e so um rotulo.
    """

    name = "pairwise"

    def __init__(self, rubric: Rubric, swap: bool = True, juror: str = "default") -> None:
        self.rubric = rubric
        self.swap = swap
        self.juror = juror

    # -- render ---------------------------------------------------------------

    def render(self, case, responses: dict[str, str]) -> list[JudgeRequest]:
        """Monta 1 requisicao (sem swap) ou 2 (com swap). NAO dispara nada."""
        chave_a, chave_b = self._assentos(responses)
        texto_a, texto_b = responses[chave_a], responses[chave_b]

        pedidos = [self._pedido(case, chave_a, chave_b, texto_a, texto_b, ORDER_AB)]
        if self.swap:
            pedidos.append(self._pedido(case, chave_a, chave_b, texto_b, texto_a, ORDER_BA))
        return pedidos

    def _assentos(self, responses: dict[str, str]) -> tuple[str, str]:
        """Decide qual modelo ocupa o assento `a` e qual o `b`.

        O framework inteiro — veredito, notas, analise — fala em `a` e `b`, mas
        o run guarda chaves de modelo reais (`base`, `tuned`). A traducao e
        aqui, e e por ordem alfabetica: precisa ser ESTAVEL entre execucoes,
        senao o mesmo par mudaria de assento entre rodadas e a taxa de vitoria
        somaria coisas diferentes. Qual modelo cai em qual assento nao introduz
        vies porque o swap pergunta as duas ordens de todo jeito.
        """
        if len(responses) != 2:
            raise ValueError(
                "O protocolo pareado compara exatamente duas respostas, veio "
                f"{len(responses)}: {sorted(responses)}."
            )
        if set(responses) == {WINNER_A, WINNER_B}:
            return WINNER_A, WINNER_B
        return tuple(sorted(responses))  # type: ignore[return-value]

    def _pedido(
        self,
        case,
        chave_a: str,
        chave_b: str,
        primeira: str,
        segunda: str,
        order: str,
    ) -> JudgeRequest:
        partes = [f"# Caso\n{getattr(case, 'title', '')}"]
        historico = _render_history(getattr(case, "history", None))
        if historico:
            partes.append(f"# Historico da conversa\n{historico}")
        partes.append(f"# Mensagem\n{getattr(case, 'message', '')}")
        partes.append(f"# Criterios\n{self.rubric.render_criteria()}")
        partes.append(f"# Resposta A\n{primeira}")
        partes.append(f"# Resposta B\n{segunda}")

        return JudgeRequest(
            system=self.rubric.instructions,
            user="\n\n".join(partes),
            meta={
                "order": order,
                "juror": self.juror,
                "protocol": self.name,
                "case_id": getattr(case, "id", None),
                "rubric_sha256": self.rubric.sha256,
                # Quem ocupou cada assento. Sem isto o veredito seria um par de
                # letras sem dono.
                "model_a": chave_a,
                "model_b": chave_b,
            },
        )

    # -- aggregate ------------------------------------------------------------

    def aggregate(self, replies: list[JudgeReply]) -> Verdict:
        """Dobra as ordens num veredito, traduzindo posicao para modelo.

        Consistente exige as DUAS ordens quando ha swap: se uma delas se
        perdeu numa abstencao, nao ha como saber se o juiz mudaria de lado, e
        afirmar consistencia ali seria inventar a informacao que falta.
        """
        abstencoes = 0
        votos: list[str] = []
        ordens: set[str] = set()
        notas: dict[str, list[dict]] = {WINNER_A: [], WINNER_B: []}

        for reply in replies:
            voto = _voto(reply)
            if voto is None:
                abstencoes += 1
                continue
            order = reply.request.meta.get("order", ORDER_AB)
            ordens.add(order)
            votos.append(unswap(voto, order))
            por_modelo = _notas_por_modelo(reply, order)
            notas[WINNER_A].append(por_modelo[WINNER_A])
            notas[WINNER_B].append(por_modelo[WINNER_B])

        consistente = self._consistente(votos, ordens)
        return Verdict(
            winner=votos[0] if consistente else INCONSISTENT,
            scores=mean_scores(notas),
            position_consistent=consistente,
            abstentions=abstencoes,
            replies=list(replies),
        )

    def _consistente(self, votos: list[str], ordens: set[str]) -> bool:
        if not votos:
            return False
        if self.swap and not {ORDER_AB, ORDER_BA} <= ordens:
            return False
        return len(set(votos)) == 1


def _notas_por_modelo(reply: JudgeReply, order: str) -> dict[str, dict[str, float]]:
    """As notas sofrem a mesma inversao que o vencedor.

    Na ordem `ba` o campo `a` do julgamento e a nota de quem foi apresentado
    primeiro, que e o modelo B. Desinverter o vencedor e esquecer as notas
    produziria um veredito coerente com notas trocadas — pior que errar os dois,
    porque parece conferido.
    """
    saida: dict[str, dict[str, float]] = {WINNER_A: {}, WINNER_B: {}}
    assert reply.judgment is not None  # garantido por `_voto`
    for score in reply.judgment.scores:
        primeira, segunda = float(score.a), float(score.b)
        if order == ORDER_AB:
            saida[WINNER_A][score.criterion] = primeira
            saida[WINNER_B][score.criterion] = segunda
        else:
            saida[WINNER_A][score.criterion] = segunda
            saida[WINNER_B][score.criterion] = primeira
    return saida


def _render_history(history) -> str:
    """Historico no prompt: julgar um turno fora de contexto julga outra coisa."""
    if not history:
        return ""
    linhas = []
    for turno in history:
        if isinstance(turno, dict):
            linhas.append(f"{turno.get('role', '?')}: {turno.get('content', '')}")
        else:
            linhas.append(str(turno))
    return "\n".join(linhas)


__all__ = ["PairwiseProtocol"]
