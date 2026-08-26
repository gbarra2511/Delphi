"""A decisao do roteador ao vivo.

O que importa aqui nao e o `if`: e que ele use o MESMO sinal e o MESMO limiar
que `SlmConfidencePolicy` usa sobre um run congelado. Se as duas divergirem, a
curva medida deixa de descrever o que a pessoa viu na tela — e o proprio
argumento do modulo de roteamento (medir para poder decidir) cai.
"""

import pytest

from delphi.routing.live import (
    LIMIAR_PADRAO,
    NOTA_MAXIMA,
    confianca_de,
    decidir,
    redecidir,
    taxa_de_escalacao,
)
from delphi.routing.policy import LOCAL, REMOTE, RoutingUnit, SlmConfidencePolicy


def test_confidence_is_the_mean_score_over_the_scale_maximum():
    # Duas notas 2 de 2 -> confianca cheia.
    assert confianca_de({"a": 2, "b": 2}) == 1.0
    # Duas notas 1 de 2 -> meio.
    assert confianca_de({"a": 1, "b": 1}) == 0.5
    # Media de 1 e 2 = 1,5; sobre 2 = 0,75.
    assert confianca_de({"a": 1, "b": 2}) == 0.75


def test_no_scores_is_absence_not_zero():
    """`None` e `0.0` escalam os dois, e por razoes diferentes.

    Colapsar os dois faria a tela dizer "resposta ruim" quando o juiz nao
    respondeu — que e uma afirmacao sobre o modelo local baseada numa falha do
    juiz.
    """
    assert confianca_de(None) is None
    assert confianca_de({}) is None
    assert confianca_de({"a": 0}) == 0.0


def test_the_live_rule_matches_the_offline_policy():
    """O teste que justifica o modulo existir.

    Mesma confianca, mesmo limiar, mesmo destino — comparado contra a politica
    que roda sobre o run congelado, nao contra uma reimplementacao.
    """
    limiar = 0.6
    unidade = RoutingUnit(case_id="c1", sample_index=0)

    for nota, esperado in ((2, LOCAL), (1, REMOTE), (0, REMOTE)):
        confianca = confianca_de({"criterio": nota})
        offline = SlmConfidencePolicy(
            confidences={unidade.key: confianca}, threshold=limiar
        ).decide(unidade)
        ao_vivo = decidir(
            notas={"criterio": nota}, rotulo="", justificativa="", limiar=limiar
        )

        assert offline.destination == esperado
        assert ao_vivo.escalar is (esperado == REMOTE), (
            f"nota {nota}: offline foi para {offline.destination}, "
            f"ao vivo escalar={ao_vivo.escalar}"
        )


def test_the_threshold_boundary_keeps_local():
    """Igual ao limiar fica. `>=`, nao `>` — e o mesmo de `policy.py`."""
    d = decidir(notas={"c": 1}, rotulo="", justificativa="", limiar=0.5)
    assert d.confianca == 0.5
    assert d.escalar is False


def test_an_abstaining_judge_escalates_and_says_so():
    """Escalar por "nao sei" e escalar por nota baixa nao podem ler igual.

    A tela mostra o motivo, e alguem lendo "escalou" sem o motivo concluiria
    que o modelo local respondeu mal — quando o que falhou foi o juiz.
    """
    d = decidir(notas=None, rotulo="", justificativa="", limiar=0.5)
    assert d.escalar is True
    assert d.confianca is None
    assert d.motivo == "judge abstained"

    baixa = decidir(notas={"c": 0}, rotulo="insuficiente", justificativa="", limiar=0.5)
    assert baixa.escalar is True
    assert baixa.motivo == "below threshold"
    assert baixa.motivo != d.motivo


def test_the_rationale_survives_into_the_decision():
    """Numero sem razao nao se audita, e a razao vem do juiz."""
    d = decidir(
        notas={"c": 1},
        rotulo="ambiguo",
        justificativa="Nao menciona o limite do FGTS.",
        limiar=0.9,
    )
    assert d.justificativa == "Nao menciona o limite do FGTS."
    assert d.rotulo == "ambiguo"


def test_replaying_a_threshold_does_not_need_the_judge_again():
    """A pergunta "e se o limiar fosse outro?" e aritmetica sobre o registrado.

    E o que permite a tela reavaliar turnos passados sem gastar uma chamada de
    API por movimento de slider.
    """
    assert redecidir(0.42, 0.60) is True
    assert redecidir(0.42, 0.40) is False
    # Abstencao escala em qualquer limiar: nao ha o que comparar.
    assert redecidir(None, 0.0) is True
    assert redecidir(None, 1.0) is True


def test_zero_turns_has_no_rate():
    """Zero turno nao e taxa zero.

    "0% escalou" numa conversa que nao aconteceu afirma que nada escalou. O
    grafico da curva usa a mesma distincao no eixo.
    """
    assert taxa_de_escalacao(0, 0) is None
    assert taxa_de_escalacao(0, 3) == 0.0
    assert taxa_de_escalacao(3, 3) == 1.0
    assert taxa_de_escalacao(1, 4) == 0.25


def test_the_scale_maximum_is_named_not_a_loose_two():
    """`NOTA_MAXIMA` e o divisor, e ele bate com o schema pontual.

    `PointwiseScore.score` vai de 0 a 2. Um dia em que a rubrica passe a 0..4,
    este teste falha aqui em vez de a confianca passar a saturar em silencio.
    """
    from delphi.judge_schema import PointwiseScore

    campo = PointwiseScore.model_fields["score"]
    topo = next(m.le for m in campo.metadata if hasattr(m, "le"))
    assert float(topo) == NOTA_MAXIMA


def test_the_default_threshold_is_in_range():
    assert 0.0 < LIMIAR_PADRAO < 1.0
