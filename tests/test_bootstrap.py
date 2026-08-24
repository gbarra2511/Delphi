"""Bootstrap hierarquico. Os tres niveis, e o que acontece se ignorar um."""

import random

from delphi.analysis.bootstrap import Unit, hierarchical_bootstrap, paired_difference


def _units(padrao: list[tuple[str, str, str]], geracoes: int = 1) -> list[Unit]:
    """`padrao` sao (cluster, caso, desfecho); replicado por geracao."""
    return [
        Unit(cluster=c, case=caso, index=i, outcome=o)
        for c, caso, o in padrao
        for i in range(geracoes)
    ]


def test_a_known_rate_is_recovered_as_the_point_estimate():
    unidades = _units([(f"k{i}", f"c{i}", "b" if i < 6 else "a") for i in range(10)])
    r = hierarchical_bootstrap(unidades, iterations=500, seed=1)
    assert r["estimate"] == 0.6
    assert r["ci_low"] < 0.6 < r["ci_high"]


def test_the_same_seed_reproduces_the_interval():
    unidades = _units([(f"k{i}", f"c{i}", "b" if i % 2 else "a") for i in range(12)])
    a = hierarchical_bootstrap(unidades, iterations=300, seed=7)
    b = hierarchical_bootstrap(unidades, iterations=300, seed=7)
    assert (a["ci_low"], a["ci_high"]) == (b["ci_low"], b["ci_high"])


def test_ties_and_inconsistencies_leave_the_denominator():
    unidades = _units(
        [("k1", "c1", "b"), ("k2", "c2", "a"), ("k3", "c3", "empate"),
         ("k4", "c4", "inconsistente")]
    )
    r = hierarchical_bootstrap(unidades, iterations=200, seed=1)
    assert r["estimate"] == 0.5
    assert r["decided"] == 2
    assert r["total"] == 4


def test_clustered_data_gives_a_wider_interval_than_ignoring_clusters():
    """Se nao der, o ajuste de cluster nao esta acontecendo.

    Construcao: 5 conversas, 4 casos cada, e dentro de cada conversa TODOS os
    casos tem o mesmo desfecho — correlacao intra-cluster maxima. Tratados como
    20 observacoes independentes, o IC sai artificialmente estreito e produz
    uma diferenca "significativa" que nao e.
    """
    agrupado = _units(
        [(f"k{k}", f"c{k}-{j}", "b" if k < 3 else "a") for k in range(5) for j in range(4)]
    )
    # Mesmos desfechos, mas cada caso em seu proprio cluster: sem correlacao.
    espalhado = [
        Unit(cluster=f"{u.cluster}-{u.case}", case=u.case, index=u.index, outcome=u.outcome)
        for u in agrupado
    ]

    com = hierarchical_bootstrap(agrupado, iterations=2000, seed=3)
    sem = hierarchical_bootstrap(espalhado, iterations=2000, seed=3)
    largura_com = com["ci_high"] - com["ci_low"]
    largura_sem = sem["ci_high"] - sem["ci_low"]
    assert largura_com > largura_sem


def test_generation_variance_widens_the_interval():
    """O R8 da v1 vira barra de erro em vez de problema a esconder.

    Mesmo caso, geracoes que discordam entre si: o terceiro nivel captura isso.
    """
    estavel = [
        Unit(cluster=f"k{i}", case=f"c{i}", index=g, outcome="b")
        for i in range(8) for g in range(3)
    ]
    instavel = [
        Unit(cluster=f"k{i}", case=f"c{i}", index=g, outcome="b" if g == 0 else "a")
        for i in range(8) for g in range(3)
    ]
    e = hierarchical_bootstrap(estavel, iterations=1000, seed=5)
    i = hierarchical_bootstrap(instavel, iterations=1000, seed=5)
    assert (i["ci_high"] - i["ci_low"]) > (e["ci_high"] - e["ci_low"])


def test_a_single_cluster_returns_none_instead_of_a_fake_interval():
    """Largura zero pareceria certeza absoluta e seria so ausencia de dados."""
    unidades = _units([("k1", "c1", "b"), ("k1", "c2", "a")])
    assert hierarchical_bootstrap(unidades, iterations=100, seed=1) is None


def test_no_decided_pairs_returns_none():
    unidades = _units([("k1", "c1", "empate"), ("k2", "c2", "empate")])
    assert hierarchical_bootstrap(unidades, iterations=100, seed=1) is None


def test_the_correction_enters_inside_the_loop_and_widens_the_interval():
    """A incerteza do instrumento entra junto com a do experimento.

    O gold set tem juiz imperfeito, entao a taxa corrigida herda a incerteza da
    matriz de confusao — e o intervalo corrigido precisa ser MAIS largo que o
    cru, nunca mais estreito.
    """
    unidades = _units([(f"k{i}", f"c{i}", "b" if i < 7 else "a") for i in range(12)])
    gold = (
        [("b", "b")] * 8 + [("a", "a")] * 8 + [("b", "a")] * 2 + [("a", "b")] * 2
    )
    r = hierarchical_bootstrap(unidades, iterations=1500, seed=11, gold=gold)

    assert r["corrected"]["estimate"] is not None
    largura_crua = r["ci_high"] - r["ci_low"]
    largura_corrigida = r["corrected"]["ci_high"] - r["corrected"]["ci_low"]
    assert largura_corrigida > largura_crua


def test_without_gold_there_is_no_corrected_block():
    unidades = _units([(f"k{i}", f"c{i}", "b") for i in range(4)])
    assert "corrected" not in hierarchical_bootstrap(unidades, iterations=100, seed=1)


# ── diferenca pareada ────────────────────────────────────────────────────


def test_paired_difference_recovers_a_known_shift():
    pares = [(f"k{i}", f"c{i}", 1.0, 1.5) for i in range(10)]
    r = paired_difference(pares, iterations=500, seed=1)
    assert abs(r["estimate"] - 0.5) < 1e-12
    assert r["ci_low"] <= 0.5 <= r["ci_high"]


def test_paired_analysis_is_tighter_for_correlated_models():
    """A e B sao fine-tunes da MESMA base: correlacao maxima, ganho maximo.

    Aqui os dois modelos variam muito entre casos mas a DIFERENCA e quase
    constante. Pareado, o IC e estreito; nao pareado, a variancia dos niveis
    absolutos dominaria.
    """
    rng = random.Random(0)
    pares = []
    for i in range(20):
        base = rng.uniform(0.0, 2.0)  # variacao grande entre casos
        pares.append((f"k{i}", f"c{i}", base, base + 0.3))  # diferenca estavel

    r = paired_difference(pares, iterations=1000, seed=2)
    assert abs(r["estimate"] - 0.3) < 1e-9
    assert (r["ci_high"] - r["ci_low"]) < 0.05  # estreito porque pareado


def test_paired_difference_needs_at_least_two_clusters():
    assert paired_difference([("k1", "c1", 1.0, 2.0)], iterations=10, seed=1) is None


def test_paired_difference_of_nothing_is_none():
    assert paired_difference([], iterations=10, seed=1) is None
