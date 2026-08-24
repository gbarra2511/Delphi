"""Diagnosticos de vies, com os valores da referencia de pesquisa.

Os golden tests vem de `data/metricas-juri-referencia.md`, que traz a
aritmetica resolvida. Onde a literatura diverge, o teste afirma a divergencia
em vez de escolher um numero.
"""

import pytest

from delphi.analysis.bias import (
    DECISIVE,
    HALF,
    HARD,
    STRICT,
    OrderTable,
    inconsistency_rate,
    language_invariance,
    positional_bias,
    sign_test,
    verbosity_correlation,
)

#: A tabela do golden test da referencia: N=20, d=6, M=16, T=2.
GOLDEN = OrderTable(n_aa=6, n_bb=4, n_ab=5, n_ba=1, n_ee=2, n_mixed=2)


# ── construcao da tabela ─────────────────────────────────────────────────


def test_the_table_classifies_every_combination():
    pares = [
        ("a", "a"), ("b", "b"), ("a", "b"), ("b", "a"),
        ("empate", "empate"), ("a", "empate"), ("empate", "b"),
    ]
    t = OrderTable.from_pairs(pares)
    assert (t.n_aa, t.n_bb, t.n_ab, t.n_ba, t.n_ee, t.n_mixed) == (1, 1, 1, 1, 1, 2)
    assert t.total == 7


def test_derived_counts():
    assert GOLDEN.total == 20
    assert GOLDEN.contradictions == 6
    assert GOLDEN.decisive == 16


# ── inconsistencia: as quatro convencoes ─────────────────────────────────


def test_the_four_conventions_give_four_different_numbers():
    """Mesmos dados, quatro numeros. E por isso que a convencao e parametro
    explicito e nao constante enterrada — nao existe default defensavel, e o
    proprio MT-Bench nunca declara qual usa."""
    assert inconsistency_rate(GOLDEN, STRICT)["rate"] == 0.400
    assert inconsistency_rate(GOLDEN, DECISIVE)["rate"] == 0.375
    assert inconsistency_rate(GOLDEN, HARD)["rate"] == 0.300
    assert inconsistency_rate(GOLDEN, HALF)["rate"] == 0.350


def test_the_decisive_convention_always_reports_coverage():
    """Taxa baixa de flip com muitos empates e evidencia FRACA, nao juiz bom."""
    r = inconsistency_rate(GOLDEN, DECISIVE)
    assert r["coverage"] == 0.8


def test_a_judge_that_only_ties_is_not_estimable_under_the_decisive_rule():
    """Devolver 0.0 diria 'perfeitamente consistente', o oposto dos dados."""
    so_empate = OrderTable(n_ee=10)
    r = inconsistency_rate(so_empate, DECISIVE)
    assert r["rate"] is None
    assert r["coverage"] == 0.0


def test_a_judge_that_only_ties_is_perfectly_consistent_under_strict():
    """Sob a estrita, empate repetido E consistencia — as convencoes discordam
    ate no caso extremo."""
    assert inconsistency_rate(OrderTable(n_ee=10), STRICT)["rate"] == 0.0


def test_an_unknown_convention_is_refused():
    with pytest.raises(ValueError, match="convention"):
        inconsistency_rate(GOLDEN, "inventada")


def test_an_empty_table_is_none():
    assert inconsistency_rate(OrderTable()) is None


# ── vies direcional ──────────────────────────────────────────────────────


def test_positional_bias_golden_value():
    """Referencia: FSP = 20/32 = 0,6250 e Lift = 0,1250."""
    r = positional_bias(GOLDEN)
    assert r["first_shown_pick"] == 0.625
    assert r["lift"] == 0.125
    assert r["favours"] == "primeira"


def test_the_lift_identity_holds():
    """Lift = (n_ab − n_ba)/(2M). Identidade exata, bom invariante."""
    r = positional_bias(GOLDEN)
    assert abs(r["lift"] - (GOLDEN.n_ab - GOLDEN.n_ba) / (2 * GOLDEN.decisive)) < 1e-12


def test_the_lift_is_bounded_by_half_the_decisive_inconsistency():
    """Invariante algebrico: |Lift| <= I_decisiva / 2.

    Um juiz com 10% de inconsistencia nao pode exibir mais de 5 pp de lift.
    Se este teste falhar, ha bug de agregacao em algum dos dois numeros.
    """
    r = positional_bias(GOLDEN)
    i_dec = inconsistency_rate(GOLDEN, DECISIVE)["rate"]
    assert abs(r["lift"]) <= i_dec / 2 + 1e-12


def test_stable_pairs_carry_no_directional_information():
    """n_aa e n_bb dao um pick de cada posicao — contribuicao exatamente zero.

    Acrescentar pares estaveis nao pode mover o sinal do lift, so dilui-lo.
    """
    magro = OrderTable(n_aa=1, n_bb=1, n_ab=4, n_ba=0)
    gordo = OrderTable(n_aa=50, n_bb=50, n_ab=4, n_ba=0)
    assert positional_bias(magro)["lift"] > 0
    assert positional_bias(gordo)["lift"] > 0
    assert positional_bias(gordo)["lift"] < positional_bias(magro)["lift"]


def test_a_perfectly_balanced_judge_has_zero_lift():
    equilibrado = OrderTable(n_aa=5, n_bb=5, n_ab=3, n_ba=3)
    r = positional_bias(equilibrado)
    assert r["lift"] == 0.0
    assert r["favours"] == "nenhuma"


def test_second_position_bias_is_negative():
    r = positional_bias(OrderTable(n_aa=2, n_bb=2, n_ab=0, n_ba=6))
    assert r["lift"] < 0
    assert r["favours"] == "segunda"


def test_no_decisive_pairs_is_none():
    assert positional_bias(OrderTable(n_ee=5)) is None


# ── teste de sinal ───────────────────────────────────────────────────────


def test_sign_test_golden_value():
    """Referencia: 5 de 6 discordantes -> p exato = 7/32 = 0,2188.

    Note quanto isso e MAIOR que o binomial ingenuo ao nivel de julgamento
    (0,157) — o teste pareado correto e menos otimista.
    """
    assert abs(sign_test(5, 1) - 7 / 32) < 1e-12


def test_a_perfectly_split_result_is_not_significant():
    assert sign_test(5, 5) == 1.0


def test_an_extreme_split_is_significant():
    assert sign_test(12, 0) < 0.001


def test_the_p_value_grid_is_coarse_with_few_pairs():
    """Com d=6, o menor p bilateral alcancavel e 2/64 = 0,03125.

    Poucos pares discordantes = poder nenhum, por mais desequilibrado que o
    split pareca. Vale saber antes de reportar.
    """
    assert abs(sign_test(6, 0) - 2 / 64) < 1e-12


def test_no_discordant_pairs_is_none_not_one():
    """'Sem evidencia de vies' e 'sem dados' nao sao a mesma afirmacao."""
    assert sign_test(0, 0) is None


# ── verbosidade ──────────────────────────────────────────────────────────

#: Golden test da referencia §6: C=10, D=2, empatados em Y=3, n0=15, n2=3.
VERBOSIDADE = [
    (-30.0, "b"), (-10.0, "empate"), (-5.0, "b"),
    (5.0, "a"), (10.0, "empate"), (30.0, "a"),
]


def test_verbosity_golden_values():
    """Referencia: tau_b = 8/sqrt(180), D_yx = 8/15, D_xy = 8/12."""
    r = verbosity_correlation(VERBOSIDADE)
    assert abs(r["tau_b"] - 8 / (180**0.5)) < 1e-12
    assert abs(r["somers_d_yx"] - 8 / 15) < 1e-12
    assert abs(r["somers_d_xy"] - 8 / 12) < 1e-12
    assert r["concordant"] == 10
    assert r["discordant"] == 2
    assert r["tied_on_verdict"] == 3


def test_the_geometric_mean_identity_holds():
    """tau_b = sqrt(D_yx · D_xy). Invariante de teste barato e forte."""
    r = verbosity_correlation(VERBOSIDADE)
    assert abs(r["tau_b"] - (r["somers_d_yx"] * r["somers_d_xy"]) ** 0.5) < 1e-12


def test_cliff_delta_excluding_ties_diverges_from_tau_b():
    """A divergencia E o diagnostico, nao artefato.

    tau_b = 0,596 contra delta = 1,000 nos mesmos dados significa que a
    verbosidade esta agindo na fronteira do EMPATE, nao na da vitoria.
    """
    r = verbosity_correlation(VERBOSIDADE)
    assert r["cliff_delta_excluding_ties"] == 1.0
    assert r["tau_b"] < 0.7


def test_no_association_gives_tau_zero():
    """Concordantes e discordantes se cancelando exatamente.

    Padrao a-b-b-a: os dois pares que cruzam do inicio para o meio sao
    discordantes, os dois que cruzam do meio para o fim sao concordantes.
    """
    observacoes = [(-10.0, "a"), (-5.0, "b"), (5.0, "b"), (10.0, "a")]
    r = verbosity_correlation(observacoes)
    assert r["concordant"] == r["discordant"]
    assert r["tau_b"] == 0.0


def test_perfect_association_is_capped_below_one_when_y_has_ties():
    """tau_b NAO alcanca 1,0 quando so o Y tem empates.

    Com C=4, D=0, n0=6 e n2=2, o maximo possivel e
    (n0 − n2)/sqrt(n0·(n0 − n2)) = 4/sqrt(24) = 0,8165 — e o veredito atinge
    esse teto aqui, ou seja a associacao E perfeita.

    Consequencia pratica que precisa estar no relatorio: **tau_b nao e
    comparavel entre juizes com taxas de empate diferentes.** Um juiz que
    empata mais tem teto mais baixo, e a diferenca entre dois tau_b pode ser
    so isso. Por isso `tie_rate` vem junto no retorno.
    """
    observacoes = [(-20.0, "b"), (-10.0, "b"), (10.0, "a"), (20.0, "a")]
    r = verbosity_correlation(observacoes)
    teto = 4 / (24**0.5)
    assert abs(r["tau_b"] - teto) < 1e-12
    assert r["discordant"] == 0
    # Sem empates no Y, a mesma associacao perfeita chega a 1,0.
    sem_empate_estrutural = [(-20.0, "b"), (20.0, "a")]
    assert verbosity_correlation(sem_empate_estrutural)["tau_b"] == 1.0


def test_the_tie_rate_is_reported_because_it_caps_tau_b():
    """O teto de tau_b depende da massa de empates — reportar junto."""
    assert verbosity_correlation(VERBOSIDADE)["tie_rate"] == 2 / 6


def test_too_few_observations_is_none():
    assert verbosity_correlation([(1.0, "a")]) is None


def test_all_ties_has_no_decided_delta():
    r = verbosity_correlation([(1.0, "empate"), (2.0, "empate")])
    assert r["cliff_delta_excluding_ties"] is None


# ── invariancia a idioma ─────────────────────────────────────────────────


def test_language_invariance_counts_flips():
    """A literatura mede 10,7 a 14,4% de inversao. PT-BR torna isso ameaca de
    primeira ordem, nao curiosidade (spec §6.5)."""
    original = ["a", "a", "b", "empate", "a"]
    traduzido = ["a", "b", "b", "a", "a"]
    r = language_invariance(original, traduzido)
    assert r["flip_rate"] == 2 / 5
    assert r["hard_inversion_rate"] == 1 / 5  # so o (a -> b) conta como dura


def test_a_fully_invariant_judge_has_zero_flips():
    r = language_invariance(["a", "b", "empate"], ["a", "b", "empate"])
    assert r["flip_rate"] == 0.0
    assert r["p_value"] is None  # sem discordantes, nada a testar


def test_mismatched_lengths_are_refused():
    with pytest.raises(ValueError, match="tamanhos diferentes"):
        language_invariance(["a"], ["a", "b"])


def test_empty_input_is_none():
    assert language_invariance([], []) is None
