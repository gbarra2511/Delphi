"""Anotacao humana: cega quanto ao modelo E quanto a posicao."""

import pytest

from delphi.annotation import (
    Annotation,
    build_assignments,
    unswap_winner,
)
from delphi.run.schema import CaseRecord
from delphi.run.store import RunStore

PARES = [
    ("c1", 0, {"a": "RESPOSTA_DO_A", "b": "RESPOSTA_DO_B"}),
    ("c2", 0, {"a": "OUTRA_A", "b": "OUTRA_B"}),
    ("c3", 0, {"a": "TERCEIRA_A", "b": "TERCEIRA_B"}),
    ("c4", 0, {"a": "QUARTA_A", "b": "QUARTA_B"}),
]


def test_the_screen_never_receives_the_model_key():
    """Saber qual modelo e qual contaminaria o rotulo por preferencia previa."""
    a = build_assignments(PARES, ["ana"], seed=1)[0]
    tela = a.to_screen()
    assert "a" not in tela and "b" not in tela
    assert "model" not in str(tela).lower()


def test_the_screen_never_reveals_a_retest():
    """Reteste marcado viraria memoria deliberada, nao confiabilidade."""
    for a in build_assignments(PARES, ["ana"], retest_fraction=0.5, seed=1):
        assert "retest" not in a.to_screen()


def test_presentation_order_is_randomized_and_recorded():
    """Humano tem vies de posicao. Sem randomizar, o kappa herda esse vies e a
    correcao do juiz aponta na direcao do erro (spec §7.2)."""
    atribuicoes = build_assignments(PARES * 5, ["ana"], seed=3)
    ordens = {a.presented_order for a in atribuicoes}
    assert ordens == {"ab", "ba"}


def test_in_order_ba_the_b_answer_comes_first():
    atribuicoes = build_assignments(PARES * 5, ["ana"], seed=3)
    invertida = next(a for a in atribuicoes if a.presented_order == "ba")
    assert invertida.first.endswith("_B")
    assert invertida.second.endswith("_A")


def test_different_annotators_get_different_orders():
    """Ordem sorteada POR ANOTADOR, senao os dois herdam o mesmo vies."""
    ana = build_assignments(PARES * 4, ["ana"], seed=9)
    bob = build_assignments(PARES * 4, ["bob"], seed=9)
    assert [a.presented_order for a in ana] != [b.presented_order for b in bob]


def test_every_annotator_sees_every_pair():
    """E o que permite medir concordancia entre eles."""
    atribuicoes = build_assignments(PARES, ["ana", "bob"], retest_fraction=0.0, seed=1)
    for quem in ("ana", "bob"):
        vistos = {a.case_id for a in atribuicoes if a.annotator == quem}
        assert vistos == {"c1", "c2", "c3", "c4"}


def test_retest_repeats_pairs_for_the_same_annotator():
    atribuicoes = build_assignments(PARES, ["ana"], retest_fraction=0.5, seed=1)
    assert len(atribuicoes) == 6  # 4 + 2 de reteste


def test_the_same_seed_reproduces_the_queue():
    a = build_assignments(PARES, ["ana"], seed=11)
    b = build_assignments(PARES, ["ana"], seed=11)
    assert [(x.case_id, x.presented_order) for x in a] == [
        (y.case_id, y.presented_order) for y in b
    ]


def test_no_annotators_is_refused():
    with pytest.raises(ValueError, match="Sem anotadores"):
        build_assignments(PARES, [], seed=1)


def test_an_impossible_retest_fraction_is_refused():
    with pytest.raises(ValueError, match="retest_fraction"):
        build_assignments(PARES, ["ana"], retest_fraction=1.5, seed=1)


# ── desinversao ──────────────────────────────────────────────────────────


def test_unswap_is_identity_in_order_ab():
    assert unswap_winner("a", "ab") == "a"


def test_unswap_flips_in_order_ba():
    """Errar aqui contaminaria a VERDADE FUNDAMENTAL, e a correcao do juiz
    apontaria na direcao do erro — pior que errar no protocolo."""
    assert unswap_winner("a", "ba") == "b"
    assert unswap_winner("b", "ba") == "a"


def test_unswap_leaves_a_tie_alone():
    assert unswap_winner("empate", "ba") == "empate"


# ── registro ─────────────────────────────────────────────────────────────


def test_annotation_round_trips_through_the_run(tmp_path):
    store = RunStore.create(tmp_path / "runs", "r1")
    store.freeze_cases([CaseRecord(id="c1", title="t", message="m", axis="conversational")])
    a = Annotation(
        case_id="c1", sample_index=0, annotator="ana", winner="b",
        scores={"clareza": {"a": 1, "b": 2}}, confidence="alta",
        presented_order="ba", is_retest=True,
    )
    store.append_annotation(a)
    assert store.read_annotations() == [a]


def test_an_invalid_winner_is_refused():
    with pytest.raises(ValueError, match="winner"):
        Annotation(case_id="c1", sample_index=0, annotator="ana", winner="talvez")


def test_confidence_outside_the_three_levels_is_refused():
    with pytest.raises(ValueError, match="confidence"):
        Annotation(case_id="c1", sample_index=0, annotator="ana", winner="a", confidence="mais ou menos")
