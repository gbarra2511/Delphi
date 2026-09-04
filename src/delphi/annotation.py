"""Anotacao humana: o gold set que calibra o juiz.

Tres coisas saem daqui, e a terceira e a que dita o desenho (spec §7):

1. Concordancia entre anotadores — a rubrica e operacionalizavel?
2. Confiabilidade intra-anotador, do reteste — a tarefa tem teto?
3. **A matriz de confusao** que corrige a taxa de vitoria observada.

A terceira obriga o humano a rotular no MESMO espaco de rotulos e sobre
EXATAMENTE o mesmo texto que o juiz viu. Por isso a anotacao nao e planilha a
parte: le as amostras do run e grava no mesmo run.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

#: Os tres niveis de confianca. Custam um clique e permitem refazer a analise
#: sem os casos duvidosos, mostrando que a conclusao nao depende deles.
CONFIDENCE_LEVELS = ("baixa", "media", "alta")

#: O mesmo espaco de rotulos do juiz. Sem isso a matriz de confusao nao fecha.
WINNERS = ("a", "b", "empate")

ORDER_AB = "ab"
ORDER_BA = "ba"


@dataclass(frozen=True)
class Assignment:
    """Um par para anotar. E isto que chega na tela.

    Note o que NAO esta aqui: nenhuma chave de modelo, nenhum veredito do juiz,
    nenhuma marca de reteste. Os tres contaminariam o rotulo — o modelo por
    preferencia previa, o veredito por ancoragem, o reteste por memoria
    deliberada.
    """

    assignment_id: str
    case_id: str
    sample_index: int
    annotator: str
    message: str
    #: `first` e `second` sao o que a pessoa ve, nesta ordem. Qual modelo e
    #: cada um so o servidor sabe.
    first: str
    second: str
    #: Ordem sorteada POR ANOTADOR, gravada para a analise desinverter.
    presented_order: str
    criteria: list[str] = field(default_factory=list)
    #: Estado somente do servidor. `to_screen` deliberadamente nao o emite:
    #: revelar que o item e repetido destruiria a medida intra-anotador.
    is_retest: bool = False

    def to_screen(self) -> dict:
        """O que vai para a interface. Deliberadamente menos que o objeto."""
        return {
            "assignment_id": self.assignment_id,
            "message": self.message,
            "first": self.first,
            "second": self.second,
            "criteria": list(self.criteria),
        }


@dataclass(frozen=True)
class Annotation:
    """O rotulo humano, ja no espaco dos MODELOS."""

    case_id: str
    sample_index: int
    annotator: str
    winner: str
    scores: dict = field(default_factory=dict)
    confidence: str = "media"
    presented_order: str = ORDER_AB
    is_retest: bool = False
    note: str | None = None

    def __post_init__(self) -> None:
        if self.winner not in WINNERS:
            raise ValueError(f"winner deve ser um de {WINNERS}, veio {self.winner!r}")
        if self.confidence not in CONFIDENCE_LEVELS:
            raise ValueError(
                f"confidence deve ser um de {CONFIDENCE_LEVELS}, veio {self.confidence!r}"
            )
        if self.presented_order not in (ORDER_AB, ORDER_BA):
            raise ValueError(f"presented_order invalida: {self.presented_order!r}")

    def to_dict(self) -> dict:
        return {
            "case_id": self.case_id,
            "sample_index": self.sample_index,
            "annotator": self.annotator,
            "winner": self.winner,
            "scores": self.scores,
            "confidence": self.confidence,
            "presented_order": self.presented_order,
            "is_retest": self.is_retest,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, d: dict) -> Annotation:
        return cls(
            case_id=d["case_id"],
            sample_index=d["sample_index"],
            annotator=d["annotator"],
            winner=d["winner"],
            scores=d.get("scores", {}),
            confidence=d.get("confidence", "media"),
            presented_order=d.get("presented_order", ORDER_AB),
            is_retest=bool(d.get("is_retest", False)),
            note=d.get("note"),
        )


def unswap_winner(winner: str, presented_order: str) -> str:
    """Traduz o rotulo do humano do espaco da TELA para o espaco dos MODELOS.

    A pessoa responde "primeira" ou "segunda". Na ordem `ba`, a primeira e o
    modelo B. E o mesmo cuidado do protocolo pareado, e errar aqui e pior:
    contaminaria a verdade fundamental, e a correcao do juiz apontaria na
    direcao do erro.
    """
    if presented_order == ORDER_AB or winner == "empate":
        return winner
    return "b" if winner == "a" else "a"


def build_assignments(
    pairs: list[tuple[str, int, dict]],
    annotators: list[str],
    *,
    retest_fraction: float = 0.15,
    seed: int,
    message_of: dict[str, str] | None = None,
    criteria: list[str] | None = None,
    criteria_by_case: dict[str, list[str]] | None = None,
) -> list[Assignment]:
    """Monta a fila de anotacao, cega e com reteste embutido.

    `pairs` sao `(case_id, sample_index, {"a": texto, "b": texto})`.

    Cada anotador recebe TODOS os pares — e o que permite medir concordancia
    entre eles — mais `retest_fraction` deles repetidos. A ordem de
    apresentacao e sorteada por anotador: humano tambem tem vies de posicao, e
    sem randomizar o kappa herdaria esse vies e a correcao do juiz apontaria na
    direcao do erro (spec §7.2).
    """
    if not 0.0 <= retest_fraction < 1.0:
        raise ValueError(f"retest_fraction deve estar em [0, 1), veio {retest_fraction}")
    if not annotators:
        raise ValueError("No annotators. The gold set needs at least one.")

    saida: list[Assignment] = []

    for annotator in annotators:
        # Semente derivada do nome: cada anotador ve uma ordem propria, e a
        # fila continua reproduzivel.
        rng = random.Random(f"{seed}:{annotator}")

        fila = list(pairs)
        quantos_reteste = int(len(fila) * retest_fraction)
        reteste = rng.sample(fila, quantos_reteste) if quantos_reteste else []

        itens = [(p, False) for p in fila] + [(p, True) for p in reteste]
        rng.shuffle(itens)

        for posicao, ((case_id, index, respostas), eh_reteste) in enumerate(itens):
            # Os assentos saem da ORDEM ALFABETICA das chaves de modelo, que e a
            # mesma regra de `PairwiseProtocol._assentos`. Tem de ser a mesma:
            # `adjudicate` compara o rotulo humano com o veredito do juiz, e se
            # os dois traduzissem chave em assento de jeitos diferentes a
            # comparacao inverteria em silencio — o juiz pareceria errar
            # exatamente onde acertou.
            #
            # Antes era `respostas["a"]` cravado. Com `model_keys: [base, tuned]`
            # isto levantava `KeyError: 'a'`, e era o terceiro nivel de `a`/`b`
            # cravado no caminho da anotacao: a listagem escondia o run, a fila
            # vinha vazia, e aqui quebrava.
            chave_a, chave_b = sorted(respostas)
            if (ordem := rng.choice((ORDER_AB, ORDER_BA))) == ORDER_AB:
                primeiro, segundo = respostas[chave_a], respostas[chave_b]
            else:
                primeiro, segundo = respostas[chave_b], respostas[chave_a]

            saida.append(
                Assignment(
                    assignment_id=f"{annotator}:{posicao}",
                    case_id=case_id,
                    sample_index=index,
                    annotator=annotator,
                    message=(message_of or {}).get(case_id, ""),
                    first=primeiro,
                    second=segundo,
                    presented_order=ordem,
                    criteria=list(
                        (criteria_by_case or {}).get(case_id, criteria or [])
                    ),
                    is_retest=eh_reteste,
                )
            )

    return saida
