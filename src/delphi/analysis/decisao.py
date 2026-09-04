"""A resposta em uma frase — e quando a resposta e "nao confie neste run".

## Por que este modulo existe

O `report.json` tinha mais de trinta chaves, e **todas eram medicao**:
`observed`, `bootstrap`, `confusion_matrix`, `positional_bias`, `verbosity`,
`alpha`, `judge_kappa`, `order_table`, `n_ab`, `n_ba`. Nenhuma decisao, nenhum
proximo passo.

Nao faltava informacao — faltava HIERARQUIA. Quem abriu a tela tinha uma
pergunta, e recebia um instrumento inteiro para operar sozinho.

Um oraculo responde. Este modulo produz a resposta; o resto do relatorio vira
auditoria, que e para quem foi conferir e nao para quem foi decidir.

## Os quatro desfechos, e a ordem entre eles importa

1. **`untrustworthy`** — o instrumento esta degradado. Vem PRIMEIRO, sempre:
   dizer "B e melhor" com um juiz viesado e pior que nao dizer nada, porque a
   frase e lembrada e a ressalva nao.
2. **`control`** — o run declarou um controle de identidade. Nenhum dos dois
   assentos pode ser anunciado como melhor; os diagnosticos sao o resultado.
3. **`inconclusive`** — o intervalo atravessa o nulo. NAO e fracasso: e o
   desfecho honesto de quase todo estudo pequeno, e a plataforma nasceu para
   dize-lo sem constrangimento.
4. **`decisive`** — o intervalo exclui o nulo E o instrumento esta saudavel.

## A frase nao carrega o numero, e isso e deliberado

"Vence em 3 de cada 4 conversas" em vez de "77,7% [65,1-89,0]".

O colchete e informacao para quem sabe le-lo, e ruido para quem nao sabe — e
quem nao sabe e a maioria de quem abre a tela. A fracao arredondada carrega a
mesma ordem de grandeza SEM sugerir precisao de tres casas que o dado nao tem:
com 103 pares decididos, o terceiro digito de 77,7% e ficcao.

O numero exato continua no relatorio, um clique abaixo, para quem for conferir.
"""

from __future__ import annotations

from dataclasses import dataclass, field

__all__ = [
    "CONTROL",
    "DECISIVE",
    "INCONCLUSIVE",
    "UNCALIBRATED",
    "UNTRUSTWORTHY",
    "Decisao",
    "decidir",
]

DECISIVE = "decisive"
INCONCLUSIVE = "inconclusive"
UNTRUSTWORTHY = "untrustworthy"
UNCALIBRATED = "uncalibrated"
CONTROL = "control"

#: Fracoes que a frase pode usar, e o alvo de cada uma.
#:
#: Uma lista curta de proposito. "7 de cada 11" seria mais fiel ao ponto e
#: ilegivel; a fracao existe para dar a ORDEM DE GRANDEZA, e ordem de grandeza
#: nao precisa de denominador primo.
_FRACOES = (
    (0.50, 1, 2),
    (0.60, 3, 5),
    (0.67, 2, 3),
    (0.75, 3, 4),
    (0.80, 4, 5),
    (0.90, 9, 10),
)

#: Vies de posicao com p abaixo disto e significativo. O juiz muda de opiniao
#: quando as respostas trocam de lugar, e a taxa mede a ordem tanto quanto o
#: conteudo.
P_VIES = 0.01

#: Abaixo deste kappa o juiz concorda com o humano pouco acima do acaso, e
#: corrigir por um instrumento assim amplifica o ruido do gold set mais do que
#: remove o vies do juiz — a mesma razao do `MIN_INFORMATIVENESS` da correcao.
KAPPA_MINIMO = 0.4
ALPHA_MINIMO = 0.667


@dataclass(frozen=True)
class Decisao:
    """O desfecho, e o que sustenta a frase."""

    verdict: str
    #: `(numerador, denominador)` para a frase. `None` quando nao ha frase de
    #: vitoria a fazer — inconclusivo ou instrumento degradado.
    fraction: tuple[int, int] | None = None
    #: Qual modelo vence, quando ha vencedor.
    winner: str | None = None
    #: Por que nao dava para confiar. Lista, porque pode haver mais de um
    #: motivo e esconder o segundo faria a pessoa consertar um e voltar.
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "verdict": self.verdict,
            "fraction": list(self.fraction) if self.fraction else None,
            "winner": self.winner,
            "reasons": list(self.reasons),
        }


def _fracao(taxa: float) -> tuple[int, int]:
    """A maior fracao legivel que NAO passa da taxa observada.

    Nao e a mais proxima, e a diferenca e uma escolha de honestidade. `0,777`
    esta matematicamente mais perto de `0,80` que de `0,75` — e dizer "4 de cada
    5" afirmaria mais do que foi medido. A frase do topo e a unica coisa que
    muita gente vai ler, e ela nao pode inflar para cima por arredondamento.

    A fracao **cede para o lado do nulo**, sempre. E a mesma regra que faz o
    resto da plataforma preferir a leitura conservadora quando ha duas
    defensaveis: intervalo que atravessa o nulo e inconclusivo, dimensao
    ilegivel e `None`, familia desconhecida nao passa.

    Abaixo da menor fracao da lista devolve `1, 2` — "metade", que e o proprio
    nulo e portanto nao afirma nada.
    """
    cabem = [f for f in _FRACOES if f[0] <= taxa + 1e-9]
    _, num, den = max(cabem, key=lambda f: f[0]) if cabem else _FRACOES[0]
    return (num, den)


def _motivos_de_desconfianca(
    *,
    quick: bool,
    positional_bias: dict | None,
    judge_kappa: float | None,
    human_alpha: float | None,
) -> list[str]:
    """O que torna o run inutilizavel para afirmar, com o codigo do motivo.

    Sao CODIGOS e nao frases: a tela escolhe o idioma, e prosa vinda do servidor
    nao traduz — a mesma licao do painel de prontidao.
    """
    motivos = []
    if quick:
        motivos.append("quick-mode")

    p = (positional_bias or {}).get("p_value")
    if p is not None and p < P_VIES:
        motivos.append("position-bias")

    # `None` NAO entra: sem gold set nao ha kappa, e ausencia de medida nao e
    # medida ruim. Um run sem anotacao humana e menos calibrado, nao suspeito —
    # e trata-lo como suspeito faria a plataforma desconfiar de todo primeiro run.
    if isinstance(judge_kappa, (int, float)) and judge_kappa < KAPPA_MINIMO:
        motivos.append("judge-at-chance")

    # Quando ha mais de um anotador, desacordo humano baixo deixa o consenso
    # seletivo demais para sustentar uma manchete de vencedor. Ausencia de
    # medida continua neutra: o primeiro run ainda pode ser lido, mas sem
    # fingir que uma calibracao inexistente falhou.
    if human_alpha is not None and human_alpha < ALPHA_MINIMO:
        motivos.append("human-disagreement")

    return motivos


def decidir(
    *,
    bootstrap: dict | None,
    positive_model: str | None,
    other_model: str | None = None,
    quick: bool = False,
    positional_bias: dict | None = None,
    judge_kappa: float | None = None,
    human_alpha: float | None = None,
    study_design: str = "comparison",
    null: float = 0.5,
) -> Decisao:
    """O desfecho do run, a partir do que a analise ja mediu.

    Nao recalcula nada: le o intervalo que o bootstrap hierarquico produziu e a
    saude do juiz que os diagnosticos produziram. Uma segunda conta aqui
    divergiria da primeira algum dia, e a divergencia apareceria como a tela
    afirmando o contrario do relatorio.
    """
    motivos = _motivos_de_desconfianca(
        quick=quick,
        positional_bias=positional_bias,
        judge_kappa=judge_kappa,
        human_alpha=human_alpha,
    )
    if motivos:
        return Decisao(verdict=UNTRUSTWORTHY, reasons=motivos)

    # Um controle de identidade nao e uma disputa. Mesmo que o intervalo exclua
    # 0,5 por ruido do runtime, amostra pequena ou comportamento inesperado do
    # juiz, anunciar um dos aliases como "melhor" seria uma contradicao: os dois
    # assentos apontam para o mesmo peso. O resultado mora na auditoria — empates,
    # inconsistência e vies de posicao — e nao num vencedor.
    if study_design == "identity_control":
        return Decisao(verdict=CONTROL)

    # Se a calibracao humana produziu um intervalo corrigido, e ELE que governa
    # a decisao. Mostrar a barra corrigida e anunciar um vencedor pelo intervalo
    # bruto faria o topo contradizer a propria medicao exibida logo abaixo.
    intervalo = (bootstrap or {}).get("corrected", bootstrap or {})
    baixo = intervalo.get("ci_low")
    alto = intervalo.get("ci_high")
    ponto = intervalo.get("estimate")
    if baixo is None or alto is None or ponto is None:
        # Sem intervalo nao ha o que afirmar, e isso e inconclusivo e nao
        # suspeito: e o estado de um run que ainda nao foi analisado.
        return Decisao(verdict=INCONCLUSIVE)

    if baixo <= null <= alto:
        return Decisao(verdict=INCONCLUSIVE)

    # Um intervalo bruto decisivo ainda nao e uma decisao calibrada. Sem pares
    # de consenso humano nao sabemos o erro do juiz e, portanto, nao anunciamos
    # vencedor nem deixamos o run parecer publicavel.
    if judge_kappa is None:
        return Decisao(verdict=UNCALIBRATED, reasons=["no-human-calibration"])

    # O intervalo exclui o nulo. Quem vence depende do LADO em que ele ficou:
    # `positive_model` diz de quem e a TAXA, nao quem ganhou. Um intervalo
    # [0,10 - 0,35] e tao decisivo quanto [0,65 - 0,89] — so que a favor do
    # outro modelo, e devolver `winner=None` ali jogaria fora metade dos
    # desfechos conclusivos.
    vence_o_positivo = ponto > null
    return Decisao(
        verdict=DECISIVE,
        fraction=_fracao(ponto if vence_o_positivo else 1 - ponto),
        winner=positive_model if vence_o_positivo else other_model,
    )
