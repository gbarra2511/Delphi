"""Protocolo pontual: uma resposta, um rotulo de suficiencia.

Responde outra pergunta que o pareado. Lá: "qual das duas e melhor?". Aqui:
"esta resposta resolve esta mensagem?". A diferenca importa porque o pareado
sempre produz um vencedor mesmo quando as duas respostas sao ruins, e para
roteamento o que se precisa saber e se a resposta BASTA — nao se ela ganha de
outra.

E o alvo de treino do roteador (spec de roteamento §6): o classificador aprende
a prever este rotulo. Por isso o rotulo e ternario e a instrucao da rubrica
proibe comparacao: um juiz que compara com uma resposta imaginaria produz rotulo
que mede a imaginacao dele.

**Nao ha swap.** Nao existe posicao a inverter com uma resposta so, entao
`position_consistent` e `True` por definicao. Ha teste registrando isso para
ninguem tentar "consertar" depois.
"""

from __future__ import annotations

from delphi.judge_schema import POINTWISE_LABELS, PointwiseJudgment
from delphi.protocols.base import JudgeReply, JudgeRequest, Verdict, mean_scores
from delphi.rubric import Rubric

SUFFICIENT = "suficiente"
INSUFFICIENT = "insuficiente"
AMBIGUOUS = "ambiguo"

#: Sinonimos aceitos. Um juiz que devolve "sufficient" em ingles seguiu o
#: espirito do schema; jogar isso fora perderia julgamento legitimo.
_ALIASES = {
    "sufficient": SUFFICIENT,
    "insufficient": INSUFFICIENT,
    "ambiguous": AMBIGUOUS,
    "ambíguo": AMBIGUOUS,
}


def _normalize(label: str) -> str | None:
    """Traduz o rotulo para o vocabulario, ou `None` se estiver fora dele.

    `None` vira abstencao, nao `ambiguo`. Um juiz que responde fora do
    vocabulario parou de seguir o schema, e contar isso como indecisao faria a
    taxa de ambiguidade — que decide se a rubrica e operacionalizavel — medir
    falha de formato.
    """
    limpo = (label or "").strip().lower()
    if limpo in POINTWISE_LABELS:
        return limpo
    return _ALIASES.get(limpo)


class PointwiseProtocol:
    """Julga uma resposta contra a mensagem que a motivou."""

    name = "pointwise"
    #: O estagio usa a aridade para agrupar amostras: 1 = cada amostra e uma
    #: unidade propria, em vez de par.
    arity = 1

    def __init__(self, rubric: Rubric, juror: str = "default") -> None:
        self.rubric = rubric
        self.juror = juror

    def render(self, case, responses: dict[str, str]) -> list[JudgeRequest]:
        """Uma requisicao. Nao dispara nada.

        `responses` traz UM par modelo→texto. Mais de um seria a mesma pergunta
        repetida, e o estagio ja separa as amostras antes de chegar aqui.
        """
        if len(responses) != 1:
            raise ValueError(
                f"The pointwise protocol judges one answer at a time, got "
                f"{len(responses)}: {sorted(responses)}"
            )
        model_key, texto = next(iter(responses.items()))

        historico = _render_history(getattr(case, "history", None))
        user = (
            f"# Mensagem do cliente\n{case.message}\n\n"
            f"{historico}"
            f"# Criterios\n{self.rubric.render_criteria()}\n\n"
            f"# Resposta a julgar\n{texto}"
        )
        return [
            JudgeRequest(
                system=self.rubric.instructions,
                user=user,
                # `model` e o que permite a rotulagem saber de quem e o rotulo.
                # Sem ele, um run com dois modelos produz o dobro de vereditos
                # sem dono.
                meta={"juror": self.juror, "model": model_key, "order": "unica"},
            )
        ]

    def aggregate(self, replies: list[JudgeReply]) -> Verdict:
        """Dobra as respostas num veredito. Sem swap, sem maioria."""
        rotulos: list[str] = []
        notas: list[dict] = []
        abstencoes = 0

        for reply in replies:
            julgamento = reply.judgment
            if julgamento is None:
                abstencoes += 1
                continue

            rotulo = _normalize(getattr(julgamento, "label", ""))
            if rotulo is None:
                abstencoes += 1
                continue

            rotulos.append(rotulo)
            if isinstance(julgamento, PointwiseJudgment):
                notas.append({s.criterion: float(s.score) for s in julgamento.scores})

        if not rotulos:
            # Vencedor VAZIO, nao `ambiguo`: sem rotulo nenhum o juiz nao
            # decidiu nada, e `ambiguo` afirmaria que ele decidiu que a
            # mensagem e indecidivel — que e uma decisao.
            return Verdict(
                winner="",
                scores={},
                position_consistent=True,
                abstentions=abstencoes,
                replies=list(replies),
            )

        # Com mais de um jurado, o rotulo mais frequente. Empate resolve para
        # `ambiguo`: dois jurados discordando sobre suficiencia E ambiguidade.
        contagem = {r: rotulos.count(r) for r in set(rotulos)}
        maximo = max(contagem.values())
        vencedores = sorted(r for r, n in contagem.items() if n == maximo)
        rotulo = vencedores[0] if len(vencedores) == 1 else AMBIGUOUS

        model_key = _model_of(replies)
        return Verdict(
            winner=rotulo,
            scores=mean_scores({model_key: notas}) if notas else {},
            position_consistent=True,
            juror_agreement=maximo / len(rotulos) if len(rotulos) > 1 else None,
            abstentions=abstencoes,
            replies=list(replies),
        )


def _model_of(replies: list[JudgeReply]) -> str:
    for reply in replies:
        modelo = reply.request.meta.get("model")
        if modelo:
            return str(modelo)
    return "?"


def _render_history(history) -> str:
    """O historico entra quando existe: julgar mensagem fora de contexto julga
    outra coisa."""
    if not history:
        return ""
    linhas = [
        f"{m.get('role', '?')}: {m.get('content', '')}" for m in history if isinstance(m, dict)
    ]
    return "# Historico da conversa\n" + "\n".join(linhas) + "\n\n" if linhas else ""
