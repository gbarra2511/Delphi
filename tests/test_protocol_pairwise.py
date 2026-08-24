"""Pareado com swap. O perigo esta em desinverter a ordem invertida."""

import pytest

from delphi.judge_schema import CriterionScore, Judgment
from delphi.protocols.base import INCONSISTENT, TIE, JudgeReply
from delphi.protocols.pairwise import PairwiseProtocol
from delphi.rubric import Rubric


def _rubrica() -> Rubric:
    return Rubric(id="r", version="1", instructions="Julgue.", criteria=["clareza"])


def _caso():
    from delphi.run.schema import CaseRecord

    return CaseRecord(id="c1", title="t", message="Quero um apto", axis="conversational")


def _julgamento(winner: str, a: int = 1, b: int = 1) -> Judgment:
    return Judgment(
        scores=[CriterionScore(criterion="clareza", a=a, b=b)],
        winner=winner,
        rationale="porque sim",
    )


def _reply(proto, index: int, winner: str, **notas) -> JudgeReply:
    pedidos = proto.render(_caso(), {"a": "resposta A", "b": "resposta B"})
    return JudgeReply(request=pedidos[index], judgment=_julgamento(winner, **notas))


def test_swap_produces_two_requests():
    assert len(PairwiseProtocol(_rubrica()).render(_caso(), {"a": "A", "b": "B"})) == 2


def test_without_swap_produces_one():
    p = PairwiseProtocol(_rubrica(), swap=False)
    assert len(p.render(_caso(), {"a": "A", "b": "B"})) == 1


def test_the_two_requests_present_the_answers_in_opposite_orders():
    p = PairwiseProtocol(_rubrica())
    ab, ba = p.render(_caso(), {"a": "TEXTO_A", "b": "TEXTO_B"})
    assert ab.meta["order"] == "ab"
    assert ba.meta["order"] == "ba"
    # Na ordem "ba", TEXTO_B aparece antes de TEXTO_A no prompt.
    assert ba.user.index("TEXTO_B") < ba.user.index("TEXTO_A")


def test_render_does_not_hit_the_network(monkeypatch):
    """A fronteira do que sai da maquina e inspecionavel sem disparar nada."""
    import httpx

    def explode(*a, **k):
        raise AssertionError("render nao pode fazer requisicao")

    monkeypatch.setattr(httpx, "post", explode)
    monkeypatch.setattr(httpx.Client, "request", explode)
    PairwiseProtocol(_rubrica()).render(_caso(), {"a": "A", "b": "B"})


def test_consistent_win_for_a_survives_the_swap():
    """A vence na ordem ab; na ordem ba o juiz responde 'b' para dizer A.

    Na ordem invertida a resposta apresentada em segundo lugar e a de A, entao
    um veredito 'b' do juiz significa 'venceu quem foi apresentado em segundo',
    que e o modelo A. Se `aggregate` nao desinverter, isto vira inconsistencia.
    """
    p = PairwiseProtocol(_rubrica())
    v = p.aggregate([_reply(p, 0, "a"), _reply(p, 1, "b")])
    assert v.winner == "a"
    assert v.position_consistent is True


def test_the_same_literal_letter_in_both_orders_is_inconsistent():
    """'a' nas duas ordens significa 'venceu quem veio primeiro' — vies puro."""
    p = PairwiseProtocol(_rubrica())
    v = p.aggregate([_reply(p, 0, "a"), _reply(p, 1, "a")])
    assert v.winner == INCONSISTENT
    assert v.position_consistent is False


def test_tie_in_both_orders_is_a_tie():
    p = PairwiseProtocol(_rubrica())
    v = p.aggregate([_reply(p, 0, "empate"), _reply(p, 1, "empate")])
    assert v.winner == TIE
    assert v.position_consistent is True


def test_tie_in_one_order_and_a_winner_in_the_other_is_inconsistent():
    p = PairwiseProtocol(_rubrica())
    v = p.aggregate([_reply(p, 0, "a"), _reply(p, 1, "empate")])
    assert v.winner == INCONSISTENT


def test_scores_are_unswapped_too():
    """As notas por criterio sofrem a mesma inversao que o vencedor."""
    p = PairwiseProtocol(_rubrica())
    # ordem ab: A=2, B=0.  ordem ba: primeiro=B=0 -> campo 'a' recebe 0.
    v = p.aggregate([_reply(p, 0, "a", a=2, b=0), _reply(p, 1, "b", a=0, b=2)])
    assert v.scores["a"]["clareza"] == 2.0
    assert v.scores["b"]["clareza"] == 0.0


def test_without_swap_a_single_reply_is_consistent_by_definition():
    p = PairwiseProtocol(_rubrica(), swap=False)
    v = p.aggregate([_reply(p, 0, "a")])
    assert v.winner == "a"
    assert v.position_consistent is True


def test_the_rubric_reaches_the_prompt():
    """Rubrica que nao chega ao prompt e rubrica que nao julgou nada."""
    p = PairwiseProtocol(_rubrica())
    ab = p.render(_caso(), {"a": "A", "b": "B"})[0]
    assert ab.system == "Julgue."
    assert "clareza" in ab.user
    assert ab.meta["rubric_sha256"] == _rubrica().sha256


def test_model_keys_that_are_not_a_and_b_are_mapped_and_recorded():
    """O run usa chaves de modelo reais; o veredito vive no espaco a/b.

    Quem ocupou cada assento entra no `meta`, senao o veredito seria um par de
    letras sem dono e a taxa de vitoria ficaria sem sujeito.
    """
    p = PairwiseProtocol(_rubrica())
    ab, ba = p.render(_caso(), {"tuned": "TEXTO_T", "base": "TEXTO_B"})
    assert (ab.meta["model_a"], ab.meta["model_b"]) == ("base", "tuned")
    assert ba.meta["model_a"] == "base"  # o mapa nao muda com a ordem
    assert ab.user.index("TEXTO_B") < ab.user.index("TEXTO_T")
    assert ba.user.index("TEXTO_T") < ba.user.index("TEXTO_B")


def test_judging_something_other_than_a_pair_is_refused():
    p = PairwiseProtocol(_rubrica())
    with pytest.raises(ValueError, match="exatamente duas respostas"):
        p.render(_caso(), {"a": "A", "b": "B", "c": "C"})


def test_an_unrecognized_winner_is_an_abstention_not_a_vote():
    """Vencedor que nao existe no espaco a/b/empate nao e voto.

    Aceitar 'Resposta A' como se fosse um veredito silenciaria um juiz que
    parou de seguir o schema — e o relatorio contaria esse ruido como decisao.
    """
    p = PairwiseProtocol(_rubrica())
    v = p.aggregate([_reply(p, 0, "a"), _reply(p, 1, "nenhuma")])
    assert v.abstentions == 1
    assert v.winner == INCONSISTENT


def test_an_errored_reply_becomes_an_abstention():
    p = PairwiseProtocol(_rubrica())
    pedidos = p.render(_caso(), {"a": "A", "b": "B"})
    replies = [
        JudgeReply(request=pedidos[0], judgment=_julgamento("a")),
        JudgeReply(request=pedidos[1], judgment=None, error="limite atingido"),
    ]
    v = p.aggregate(replies)
    assert v.abstentions == 1
    assert v.winner == INCONSISTENT  # sem as duas ordens nao ha consistencia
