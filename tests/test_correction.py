"""Correcao do erro do juiz, com valores calculados a mao."""

from delphi.analysis.correction import (
    confusion_matrix,
    correct_win_rate,
    observed_win_rate,
)


def _labels(pares: list[tuple[str, str]]) -> tuple[dict, dict]:
    """Recebe [(rotulo_juiz, rotulo_humano), ...] e devolve os dois dicts."""
    juiz = {(f"c{i}", 0): j for i, (j, _) in enumerate(pares)}
    humano = {(f"c{i}", 0): h for i, (_, h) in enumerate(pares)}
    return juiz, humano


# ── matriz de confusao ───────────────────────────────────────────────────


def test_a_perfect_judge_has_sensitivity_and_specificity_one():
    juiz, humano = _labels([("b", "b"), ("b", "b"), ("a", "a"), ("a", "a")])
    m = confusion_matrix(juiz, humano)
    assert m["sensitivity"] == 1.0
    assert m["specificity"] == 1.0
    assert m["informativeness"] == 1.0


def test_confusion_matrix_golden_value():
    """Calculo a mao, positivo = "b":

        juiz/humano: (b,b) (b,b) (b,a) (a,b) (a,a) (a,a)

        VP = 2  (juiz b, humano b)
        FP = 1  (juiz b, humano a)
        FN = 1  (juiz a, humano b)
        VN = 2  (juiz a, humano a)

        sensibilidade = VP/(VP+FN) = 2/3
        especificidade = VN/(VN+FP) = 2/3
        informatividade = 2/3 + 2/3 - 1 = 1/3
    """
    juiz, humano = _labels(
        [("b", "b"), ("b", "b"), ("b", "a"), ("a", "b"), ("a", "a"), ("a", "a")]
    )
    m = confusion_matrix(juiz, humano)
    assert abs(m["sensitivity"] - 2 / 3) < 1e-12
    assert abs(m["specificity"] - 2 / 3) < 1e-12
    assert abs(m["informativeness"] - 1 / 3) < 1e-12


def test_only_units_present_in_both_are_used():
    juiz = {("c1", 0): "b", ("c2", 0): "a", ("c9", 0): "b"}
    humano = {("c1", 0): "b", ("c2", 0): "a"}
    assert confusion_matrix(juiz, humano)["n"] == 2


def test_no_common_units_is_none():
    assert confusion_matrix({("c1", 0): "b"}, {("c2", 0): "a"}) is None


def test_a_gold_set_without_negatives_is_none():
    """Sem exemplo negativo nao ha especificidade a estimar.

    Devolver 1.0 por conveniencia produziria uma correcao inventada.
    """
    juiz, humano = _labels([("b", "b"), ("b", "b")])
    assert confusion_matrix(juiz, humano) is None


def test_weights_shift_the_estimate_toward_the_population():
    """O gold set e enriquecido em pares dificeis de proposito (spec §7.5).

    A acuracia crua dele SUBESTIMA a acuracia do juiz na bateria, entao
    reponderar e obrigatorio, nao refinamento.
    """
    # Estrato 0 (facil): juiz acerta. Estrato 1 (dificil): juiz erra.
    juiz = {("c1", 0): "b", ("c2", 0): "a", ("c3", 0): "a", ("c4", 0): "b"}
    humano = {("c1", 0): "b", ("c2", 0): "a", ("c3", 0): "b", ("c4", 0): "a"}
    estratos = {("c1", 0): 0, ("c2", 0): 0, ("c3", 0): 1, ("c4", 0): 1}

    sem_peso = confusion_matrix(juiz, humano)
    # Na populacao, 90% dos pares sao faceis.
    com_peso = confusion_matrix(
        juiz, humano, weights={"0": 0.9, "1": 0.1}, strata_of=estratos
    )
    assert com_peso["informativeness"] > sem_peso["informativeness"]
    assert com_peso["weighted"] is True


# ── Rogan-Gladen ─────────────────────────────────────────────────────────


def test_a_perfect_judge_leaves_the_rate_unchanged():
    """Tolerancia porque (0,62 + 1 - 1) / 1 nao volta exato em float."""
    m = {"sensitivity": 1.0, "specificity": 1.0, "informativeness": 1.0}
    assert abs(correct_win_rate(0.62, m) - 0.62) < 1e-12


def test_rogan_gladen_golden_value():
    """Calculo a mao:

        observada = 0,60   sensibilidade = 0,90   especificidade = 0,80
        informatividade = 0,90 + 0,80 - 1 = 0,70
        corrigida = (0,60 + 0,80 - 1) / 0,70 = 0,40/0,70 = 0,571428...
    """
    m = {"sensitivity": 0.9, "specificity": 0.8, "informativeness": 0.7}
    assert abs(correct_win_rate(0.60, m) - 4 / 7) < 1e-12


def test_the_correction_moves_away_from_the_biased_estimate():
    """Um juiz que superestima B deve ter a taxa de B puxada para baixo."""
    m = {"sensitivity": 0.95, "specificity": 0.60, "informativeness": 0.55}
    assert correct_win_rate(0.70, m) < 0.70


def test_an_uninformative_judge_returns_none():
    """Denominador cruzando zero faz a estimativa explodir ou inverter.

    Um juiz que nao distingue as classes nao pode ser corrigido; precisa ser
    trocado. Um numero ali seria pior que a ausencia dele.
    """
    m = {"sensitivity": 0.52, "specificity": 0.50, "informativeness": 0.02}
    assert correct_win_rate(0.70, m) is None


def test_no_matrix_means_no_correction():
    assert correct_win_rate(0.7, None) is None


def test_the_result_is_clamped_to_the_unit_interval():
    """Ruido amostral pode extrapolar; taxa de vitoria de 1,04 nao existe."""
    m = {"sensitivity": 0.7, "specificity": 0.7, "informativeness": 0.4}
    assert correct_win_rate(0.99, m) == 1.0
    assert correct_win_rate(0.01, m) == 0.0


# ── taxa observada ───────────────────────────────────────────────────────


def test_observed_rate_ignores_ties_and_inconsistencies():
    """A §8.5 decidiu isso ANTES de rodar: saem do denominador, e a contagem
    de exclusoes vai no relatorio de saude do juiz."""
    vereditos = {
        ("c1", 0): "b",
        ("c2", 0): "b",
        ("c3", 0): "a",
        ("c4", 0): "empate",
        ("c5", 0): "inconsistente",
    }
    assert observed_win_rate(vereditos) == 2 / 3


def test_no_decided_pairs_is_none():
    assert observed_win_rate({("c1", 0): "empate"}) is None
