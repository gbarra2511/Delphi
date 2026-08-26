"""Contaminacao treino x avaliacao.

E a checagem mais perigosa de omitir porque nao gera erro: gera confirmacao.
Um caso de teste presente no treino do modelo B empurra o resultado
exatamente na direcao que se espera encontrar (spec §9.2).
"""

from __future__ import annotations

import pytest

from delphi.contamination import (
    ContaminationReport,
    MissingProvenance,
    exclude_by_similarity,
    exclude_by_training_ids,
    jaccard,
    shingles,
)
from delphi.run.schema import CaseRecord


def _case(id_: str, cluster: str) -> CaseRecord:
    return CaseRecord(id=id_, title="t", message="m", axis="objective",
                      cluster_id=cluster)


def test_cases_from_training_conversations_are_removed():
    casos = [_case("c1", "conv-1"), _case("c2", "conv-2"), _case("c3", "conv-3")]
    mantidos, removidos = exclude_by_training_ids(casos, {"conv-2"})
    assert [c.id for c in mantidos] == ["c1", "c3"]
    assert removidos == ["c2"]


def test_nothing_is_removed_when_no_case_is_contaminated():
    casos = [_case("c1", "conv-1")]
    mantidos, removidos = exclude_by_training_ids(casos, {"conv-99"})
    assert len(mantidos) == 1
    assert removidos == []


def test_a_case_without_cluster_id_is_refused_not_silently_kept():
    """Sem cluster nao da para saber se o caso veio do treino.

    Manter em silencio seria assumir 'nao contaminado' justamente onde a
    informacao falta — o erro empurra na direcao errada.
    """
    casos = [_case("c1", "conv-1"), CaseRecord(id="c2", title="t", message="m",
                                               axis="objective", cluster_id=None)]
    with pytest.raises(MissingProvenance, match="c2"):
        exclude_by_training_ids(casos, {"conv-9"})


def test_an_empty_training_set_is_refused():
    """Conjunto de treino vazio quase sempre significa lista nao carregada.

    Aceitar em silencio produziria um run que se declara limpo sem ter
    checado nada — R2 da spec.
    """
    with pytest.raises(MissingProvenance, match="Empty list of training conversations"):
        exclude_by_training_ids([_case("c1", "conv-1")], set())


def test_report_serializes_for_the_manifest():
    relatorio = ContaminationReport(
        excluded_by_id=["c2"], excluded_by_similarity=[], threshold=0.8,
        kept=2, checked_against=10,
    )
    d = relatorio.to_dict()
    assert d["excluded_by_id"] == ["c2"]
    assert d["kept"] == 2
    assert d["threshold"] == 0.8


def test_shingles_of_a_short_text():
    assert shingles("abcdef", n=5) == {"abcde", "bcdef"}


def test_shingles_of_text_shorter_than_n_is_the_whole_text():
    assert shingles("abc", n=5) == {"abc"}


def test_shingles_normalize_case_and_whitespace():
    """Variante que so muda espaco ou caixa continua sendo a mesma conversa."""
    assert shingles("Quero  um   APTO", n=5) == shingles("quero um apto", n=5)


def test_jaccard_of_identical_sets_is_one():
    assert jaccard({"a", "b"}, {"a", "b"}) == 1.0


def test_jaccard_of_disjoint_sets_is_zero():
    assert jaccard({"a"}, {"b"}) == 0.0


def test_jaccard_of_two_empty_sets_is_zero_not_a_crash():
    assert jaccard(set(), set()) == 0.0


def test_a_case_derived_from_the_augmented_corpus_is_removed():
    """Id nao basta: augmentation gera variantes com id novo (spec §9.2)."""
    caso = CaseRecord(
        id="c1", title="t", cluster_id="conv-nova", axis="objective",
        message="Quero um apartamento de dois quartos em Belo Horizonte",
    )
    corpus = [("aug-77", "Quero um apartamento de dois quartos em Belo Horizonte!")]

    mantidos, removidos = exclude_by_similarity([caso], corpus, threshold=0.8)
    assert mantidos == []
    assert removidos[0]["case_id"] == "c1"
    assert removidos[0]["corpus_id"] == "aug-77"
    assert removidos[0]["score"] >= 0.8


def test_an_unrelated_case_survives():
    caso = CaseRecord(id="c1", title="t", cluster_id="conv-nova", axis="objective",
                      message="Qual o horario de funcionamento da loja?")
    corpus = [("aug-77", "Quero um apartamento de dois quartos em Belo Horizonte")]

    mantidos, removidos = exclude_by_similarity([caso], corpus, threshold=0.8)
    assert [c.id for c in mantidos] == ["c1"]
    assert removidos == []


def test_the_threshold_actually_moves_the_line():
    caso = CaseRecord(id="c1", title="t", cluster_id="conv-nova", axis="objective",
                      message="Quero um apartamento de dois quartos")
    corpus = [("aug-1", "Quero um apartamento de tres quartos")]

    _mantidos, frouxo = exclude_by_similarity([caso], corpus, threshold=0.3)
    _mantidos2, rigido = exclude_by_similarity([caso], corpus, threshold=0.99)
    assert len(frouxo) == 1
    assert rigido == []


def test_an_empty_corpus_is_refused():
    caso = CaseRecord(id="c1", title="t", cluster_id="conv-1", axis="objective",
                      message="m")
    with pytest.raises(MissingProvenance, match="Empty training corpus"):
        exclude_by_similarity([caso], [], threshold=0.8)
