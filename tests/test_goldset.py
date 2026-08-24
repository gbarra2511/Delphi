"""Amostragem do gold set. O recurso escasso e hora de anotador humano."""

import pytest

from delphi.contamination import MissingProvenance
from delphi.goldset import dissimilarity, partition_clusters, stratify
from delphi.run.schema import CaseRecord


def _case(id_: str, cluster: str, axis: str = "conversational") -> CaseRecord:
    return CaseRecord(id=id_, title="t", message="m", axis=axis, cluster_id=cluster)


# ── particao por conversa ────────────────────────────────────────────────


def test_gold_and_battery_never_share_a_conversation():
    """Se compartilhassem, a calibracao e o experimento que ela corrige
    dividiriam dados, e a correcao deixaria de ser independente (spec §9.2)."""
    casos = [_case(f"c{i}", f"conv-{i // 3}") for i in range(30)]
    gold, bateria = partition_clusters(casos, gold_fraction=0.3, seed=42)

    clusters_gold = {c.cluster_id for c in gold}
    clusters_bat = {c.cluster_id for c in bateria}
    assert clusters_gold & clusters_bat == set()
    assert gold and bateria


def test_partition_keeps_every_case():
    casos = [_case(f"c{i}", f"conv-{i // 3}") for i in range(30)]
    gold, bateria = partition_clusters(casos, gold_fraction=0.3, seed=1)
    assert len(gold) + len(bateria) == 30


def test_partition_is_reproducible_with_the_same_seed():
    casos = [_case(f"c{i}", f"conv-{i}") for i in range(20)]
    a, _ = partition_clusters(casos, gold_fraction=0.5, seed=7)
    b, _ = partition_clusters(casos, gold_fraction=0.5, seed=7)
    assert [c.id for c in a] == [c.id for c in b]


def test_a_case_without_cluster_id_is_refused():
    casos = [_case("c1", "conv-1"), CaseRecord(id="c2", title="t", message="m", axis="conversational")]
    with pytest.raises(MissingProvenance, match="c2"):
        partition_clusters(casos, gold_fraction=0.5, seed=1)


def test_an_impossible_fraction_is_refused():
    with pytest.raises(ValueError, match="gold_fraction"):
        partition_clusters([_case("c1", "conv-1")], gold_fraction=1.5, seed=1)


# ── dissimilaridade ──────────────────────────────────────────────────────


def test_identical_answers_have_zero_dissimilarity():
    assert dissimilarity("mesma resposta exata", "mesma resposta exata") == 0.0


def test_disjoint_answers_approach_one():
    assert dissimilarity("aaaaaaaaaa", "zzzzzzzzzz") == 1.0


# ── estratificacao ───────────────────────────────────────────────────────


def _corpus(n: int = 30):
    """Casos com dissimilaridade crescente, cobrindo as tres faixas."""
    casos, respostas = [], {}
    for i in range(n):
        casos.append(_case(f"c{i}", f"conv-{i}"))
        if i % 3 == 0:
            respostas[f"c{i}"] = ("resposta identica aqui", "resposta identica aqui")
        elif i % 3 == 1:
            respostas[f"c{i}"] = ("resposta identica aqui", "resposta identica aqui mais um pouco")
        else:
            respostas[f"c{i}"] = ("aaaaaaaaaaaaaaaaaaaa", "zzzzzzzzzzzzzzzzzzzz")
    return casos, respostas


def test_the_sample_has_the_requested_size():
    casos, respostas = _corpus(30)
    amostra, _ = stratify(casos, respostas, n=12, seed=1)
    assert len(amostra) == 12


def test_the_same_seed_gives_the_same_sample():
    casos, respostas = _corpus(30)
    a, _ = stratify(casos, respostas, n=9, seed=5)
    b, _ = stratify(casos, respostas, n=9, seed=5)
    assert [c.id for c in a] == [c.id for c in b]


def test_only_conversational_cases_enter_the_gold_set():
    """O eixo objetivo ja tem gabarito gratuito; gastar anotador ali
    desperdicaria metade do orcamento (spec §7.6)."""
    casos = [_case("c1", "k1"), _case("c2", "k2", axis="objective")]
    respostas = {"c1": ("a", "b")}
    amostra, info = stratify(casos, respostas, n=5, seed=1)
    assert [c.id for c in amostra] == ["c1"]
    assert info["available"] == 1


def test_weights_reflect_the_population_not_the_sample():
    """A amostra e enriquecida em pares dificeis de proposito.

    Usar a proporcao dela para reponderar subestimaria a acuracia do juiz.
    """
    casos, respostas = _corpus(30)
    _, info = stratify(casos, respostas, n=6, seed=1)
    assert abs(sum(info["weights"].values()) - 1.0) < 1e-9
    populacao = sum(s["population"] for s in info["strata"])
    assert populacao == 30


def test_every_populated_stratum_is_represented():
    casos, respostas = _corpus(30)
    _, info = stratify(casos, respostas, n=9, seed=3)
    povoados = [s for s in info["strata"] if s["population"] > 0]
    assert all(s["sampled"] > 0 for s in povoados)


def test_asking_for_more_than_exists_returns_everything_and_says_so():
    casos, respostas = _corpus(6)
    amostra, info = stratify(casos, respostas, n=100, seed=1)
    assert len(amostra) == 6
    assert info["truncated"] is True
    assert info["requested"] == 100


def test_a_case_without_responses_is_refused():
    casos = [_case("c1", "k1")]
    with pytest.raises(ValueError, match="c1"):
        stratify(casos, {}, n=1, seed=1)
