"""Concordancia, com valores de referencia calculados a mao.

Codigo estatistico sem golden test e passivo: erra em silencio e o erro vira
resultado publicado. Cada coeficiente aqui tem ao menos um caso cuja
aritmetica esta escrita no proprio teste, para o leitor conferir sem confiar.
"""

from dataclasses import dataclass

from delphi.analysis.agreement import (
    adjudicate,
    cohen_kappa,
    disagreements,
    intra_annotator_reliability,
    krippendorff_alpha,
)


@dataclass
class FakeAnnotation:
    case_id: str
    sample_index: int
    annotator: str
    winner: str
    is_retest: bool = False


# ── Cohen's kappa ────────────────────────────────────────────────────────


def test_cohen_kappa_golden_value():
    """Calculo a mao, 4 itens, categorias {0,1}:

        A = [0,0,1,0]   B = [0,0,1,1]

        p_o = 3/4 = 0,75
        marginais A: 0 -> 3/4, 1 -> 1/4
        marginais B: 0 -> 2/4, 1 -> 2/4
        p_e = (3/4)(2/4) + (1/4)(2/4) = 6/16 + 2/16 = 0,5
        kappa = (0,75 - 0,5) / (1 - 0,5) = 0,5
    """
    assert cohen_kappa(["0", "0", "1", "0"], ["0", "0", "1", "1"]) == 0.5


def test_perfect_agreement_is_one():
    assert cohen_kappa(["a", "b", "a"], ["a", "b", "a"]) == 1.0


def test_total_disagreement_is_negative():
    """Pior que o acaso e um numero negativo, nao zero."""
    k = cohen_kappa(["a", "b", "a", "b"], ["b", "a", "b", "a"])
    assert k is not None and k < 0


def test_kappa_is_none_when_both_used_a_single_category():
    """Indefinido: nao ha o que corrigir por acaso.

    Devolver 0.0 mentiria "nenhuma concordancia" onde os dois concordaram em
    tudo — o resultado mais enganoso possivel.
    """
    assert cohen_kappa(["a", "a", "a"], ["a", "a", "a"]) is None


def test_kappa_of_nothing_is_none():
    assert cohen_kappa([], []) is None


def test_mismatched_lengths_are_refused():
    import pytest

    with pytest.raises(ValueError, match="tamanhos diferentes"):
        cohen_kappa(["a"], ["a", "b"])


# ── Krippendorff's alpha ─────────────────────────────────────────────────


def test_krippendorff_alpha_golden_value():
    """Calculo a mao, 4 unidades, 2 avaliadores, categorias {0,1}:

        u1: (0,0)   u2: (0,0)   u3: (1,1)   u4: (0,1)

    Cada unidade tem m=2, entao peso 1/(m-1) = 1 por par ordenado.

        o_00 = 4   (duas unidades (0,0), dois pares ordenados cada)
        o_11 = 2
        o_01 = 1   o_10 = 1

        n_0 = 4 + 1 = 5      n_1 = 1 + 2 = 3      n = 8

        D_o = (1/8) * (o_01 + o_10) = 2/8 = 0,25
        D_e = (1/(8*7)) * (n_0*n_1 + n_1*n_0) = 30/56 = 0,535714...

        alpha = 1 - 0,25/0,535714... = 1 - 7*2/30 = 1 - 14/30 = 0,533333...
    """
    ratings = {
        "u1": {"A": "0", "B": "0"},
        "u2": {"A": "0", "B": "0"},
        "u3": {"A": "1", "B": "1"},
        "u4": {"A": "0", "B": "1"},
    }
    alpha = krippendorff_alpha(ratings)
    assert abs(alpha - 8 / 15) < 1e-12  # 0,5333... = 8/15


def test_perfect_agreement_gives_alpha_one():
    ratings = {
        "u1": {"A": "0", "B": "0"},
        "u2": {"A": "1", "B": "1"},
        "u3": {"A": "0", "B": "0"},
    }
    assert krippendorff_alpha(ratings) == 1.0


def test_systematic_disagreement_gives_negative_alpha():
    ratings = {
        "u1": {"A": "0", "B": "1"},
        "u2": {"A": "1", "B": "0"},
        "u3": {"A": "0", "B": "1"},
        "u4": {"A": "1", "B": "0"},
    }
    alpha = krippendorff_alpha(ratings)
    assert alpha is not None and alpha < 0


def test_units_with_a_single_rating_are_dropped():
    """Uma unidade com um julgamento so nao informa concordancia.

    Conta-la como acordo perfeito inflaria o alpha — e num gold set com
    faltantes isso e a diferenca entre 0,6 e 0,9.
    """
    com_orfa = {
        "u1": {"A": "0", "B": "0"},
        "u2": {"A": "1", "B": "1"},
        "u3": {"A": "0", "B": "1"},
        "orfa": {"A": "0"},
    }
    sem_orfa = {k: v for k, v in com_orfa.items() if k != "orfa"}
    assert krippendorff_alpha(com_orfa) == krippendorff_alpha(sem_orfa)


def test_alpha_handles_three_raters_with_a_gap():
    """Faltante nao quebra: a unidade entra com o peso do que tem."""
    ratings = {
        "u1": {"A": "0", "B": "0", "C": "0"},
        "u2": {"A": "1", "B": "1"},  # C nao julgou
        "u3": {"A": "0", "B": "0", "C": "1"},
    }
    alpha = krippendorff_alpha(ratings)
    assert alpha is not None and 0.0 < alpha < 1.0


def test_alpha_is_none_when_everyone_used_one_category():
    """Sem desacordo possivel nao ha o que medir."""
    assert krippendorff_alpha({"u1": {"A": "x", "B": "x"}}) is None


def test_alpha_of_nothing_is_none():
    assert krippendorff_alpha({}) is None
    assert krippendorff_alpha({"u1": {"A": "0"}}) is None


# ── teto intra-anotador ──────────────────────────────────────────────────


def test_intra_annotator_agreement_from_retests():
    """O reteste responde: a tarefa tem teto? (spec §7.3)"""
    anots = [
        FakeAnnotation("c1", 0, "ana", "a"),
        FakeAnnotation("c1", 0, "ana", "a", is_retest=True),  # concordou
        FakeAnnotation("c2", 0, "ana", "a"),
        FakeAnnotation("c2", 0, "ana", "b", is_retest=True),  # mudou de ideia
    ]
    resultado = intra_annotator_reliability(anots)
    assert resultado["ana"]["retests"] == 2
    assert resultado["ana"]["agreement"] == 0.5


def test_without_retests_the_ceiling_is_none_not_zero():
    """Nao medido nao e zero. Sem o teto, um kappa de 0,6 fica ambiguo entre
    juiz ruim e tarefa ambigua, e o revisor assume a hipotese desfavoravel."""
    anots = [FakeAnnotation("c1", 0, "ana", "a")]
    assert intra_annotator_reliability(anots)["ana"]["agreement"] is None


def test_each_annotator_gets_their_own_ceiling():
    anots = [
        FakeAnnotation("c1", 0, "ana", "a"),
        FakeAnnotation("c1", 0, "ana", "a", is_retest=True),
        FakeAnnotation("c1", 0, "bob", "a"),
        FakeAnnotation("c1", 0, "bob", "b", is_retest=True),
    ]
    r = intra_annotator_reliability(anots)
    assert r["ana"]["agreement"] == 1.0
    assert r["bob"]["agreement"] == 0.0


# ── adjudicacao ──────────────────────────────────────────────────────────


def test_unanimous_units_become_the_ground_truth():
    anots = [
        FakeAnnotation("c1", 0, "ana", "b"),
        FakeAnnotation("c1", 0, "bob", "b"),
    ]
    assert adjudicate(anots) == {("c1", 0): "b"}


def test_one_annotation_is_not_called_human_consensus():
    anots = [FakeAnnotation("c1", 0, "ana", "b")]
    assert adjudicate(anots) == {}


def test_disagreements_are_left_out_not_tie_broken():
    """Desempate por regra colocaria ruido de anotacao dentro da correcao do
    juiz — que e exatamente o que a §7.4 quer evitar. Vai para a sessao
    conjunta de gente."""
    anots = [
        FakeAnnotation("c1", 0, "ana", "a"),
        FakeAnnotation("c1", 0, "bob", "b"),
    ]
    assert adjudicate(anots) == {}
    assert disagreements(anots) == [("c1", 0)]


def test_retests_do_not_pollute_the_consensus():
    """Reteste mede o anotador, nao a unidade."""
    anots = [
        FakeAnnotation("c1", 0, "ana", "a"),
        FakeAnnotation("c1", 0, "bob", "a"),
        FakeAnnotation("c1", 0, "ana", "b", is_retest=True),
    ]
    assert adjudicate(anots) == {("c1", 0): "a"}
    assert disagreements(anots) == []


def test_a_single_pairable_unit_gives_exactly_zero():
    """Caso contra-intuitivo que a referencia sinaliza: com UMA unidade
    pareavel, alpha e exatamente 0 para qualquer metrica e qualquer grau de
    discordancia — porque o desacordo observado iguala o esperado por
    construcao. Ninguem espera isso, e e por isso que merece teste.
    """
    assert krippendorff_alpha({"u1": {"A": "0", "B": "1"}}) == 0.0
    assert krippendorff_alpha({"u1": {"A": "0", "B": "1", "C": "2"}}) == 0.0
