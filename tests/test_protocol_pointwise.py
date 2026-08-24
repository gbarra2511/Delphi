"""Julgamento pontual: uma resposta, um rotulo de suficiencia."""

import pytest

from delphi.judge_schema import PointwiseJudgment, PointwiseScore
from delphi.protocols.base import JudgeReply
from delphi.protocols.pointwise import (
    AMBIGUOUS,
    INSUFFICIENT,
    SUFFICIENT,
    PointwiseProtocol,
)
from delphi.rubric import Rubric
from delphi.run.schema import CaseRecord


def _rubrica() -> Rubric:
    return Rubric(
        id="suficiencia",
        version="1",
        instructions="Diga se a resposta resolve a mensagem.",
        criteria=["resolve o que foi pedido"],
    )


def _caso(**over) -> CaseRecord:
    base = dict(id="m1", title="t", message="Quero um apto", axis="conversational")
    base.update(over)
    return CaseRecord(**base)


def _julgamento(rotulo: str, nota: int = 1) -> PointwiseJudgment:
    return PointwiseJudgment(
        scores=[PointwiseScore(criterion="resolve o que foi pedido", score=nota)],
        label=rotulo,
        rationale="x",
    )


def _reply(proto, rotulo: str, modelo: str = "a", nota: int = 1) -> JudgeReply:
    pedido = proto.render(_caso(), {modelo: "resposta"})[0]
    return JudgeReply(request=pedido, judgment=_julgamento(rotulo, nota))


# ── render ───────────────────────────────────────────────────────────────


def test_render_produces_exactly_one_request():
    """Nao ha par. Duas requisicoes seriam a mesma pergunta duas vezes."""
    assert len(PointwiseProtocol(_rubrica()).render(_caso(), {"a": "r"})) == 1


def test_render_refuses_more_than_one_response():
    """O estagio separa as amostras antes de chegar aqui; receber duas
    significa que a aridade foi ignorada em algum lugar."""
    with pytest.raises(ValueError, match="uma resposta por vez"):
        PointwiseProtocol(_rubrica()).render(_caso(), {"a": "r1", "b": "r2"})


def test_render_does_not_hit_the_network(monkeypatch):
    """A fronteira do que sai da maquina e inspecionavel sem disparar nada."""
    import httpx

    def explode(*a, **k):
        raise AssertionError("render nao pode fazer requisicao")

    monkeypatch.setattr(httpx, "post", explode)
    monkeypatch.setattr(httpx.Client, "request", explode)
    PointwiseProtocol(_rubrica()).render(_caso(), {"a": "r"})


def test_the_prompt_carries_the_message_and_the_answer():
    pedido = PointwiseProtocol(_rubrica()).render(_caso(), {"a": "TEXTO_DA_RESPOSTA"})[0]
    assert "Quero um apto" in pedido.user
    assert "TEXTO_DA_RESPOSTA" in pedido.user


def test_the_prompt_carries_no_second_answer():
    """A rubrica proibe comparacao; o prompt nao pode oferecer com o que
    comparar."""
    pedido = PointwiseProtocol(_rubrica()).render(_caso(), {"a": "unica"})[0]
    assert pedido.user.count("Resposta") == 1


def test_the_history_enters_when_it_exists():
    """Julgar mensagem fora de contexto julga outra coisa."""
    caso = _caso(history=[{"role": "user", "content": "CONTEXTO_ANTERIOR"}])
    pedido = PointwiseProtocol(_rubrica()).render(caso, {"a": "r"})[0]
    assert "CONTEXTO_ANTERIOR" in pedido.user


def test_no_history_section_when_there_is_none():
    pedido = PointwiseProtocol(_rubrica()).render(_caso(), {"a": "r"})[0]
    assert "Historico" not in pedido.user


def test_the_request_records_which_model_was_judged():
    """Sem isso, um run com dois modelos produz o dobro de vereditos sem dono."""
    pedido = PointwiseProtocol(_rubrica()).render(_caso(), {"tuned": "r"})[0]
    assert pedido.meta["model"] == "tuned"


def test_the_request_carries_the_juror():
    p = PointwiseProtocol(_rubrica(), juror="j2")
    assert p.render(_caso(), {"a": "r"})[0].meta["juror"] == "j2"


def test_the_arity_is_one():
    """O estagio usa a aridade para agrupar amostras (Tarefa 3)."""
    assert PointwiseProtocol(_rubrica()).arity == 1


# ── aggregate ────────────────────────────────────────────────────────────


def test_aggregate_carries_the_label_in_winner():
    p = PointwiseProtocol(_rubrica())
    assert p.aggregate([_reply(p, SUFFICIENT)]).winner == SUFFICIENT


def test_every_label_survives_aggregation():
    p = PointwiseProtocol(_rubrica())
    for rotulo in (SUFFICIENT, INSUFFICIENT, AMBIGUOUS):
        assert p.aggregate([_reply(p, rotulo)]).winner == rotulo


def test_position_consistency_is_true_by_definition():
    """Nao ha posicao a inverter. Registrado para ninguem 'consertar' depois."""
    p = PointwiseProtocol(_rubrica())
    assert p.aggregate([_reply(p, INSUFFICIENT)]).position_consistent is True


def test_the_scores_land_under_the_judged_model():
    p = PointwiseProtocol(_rubrica())
    v = p.aggregate([_reply(p, SUFFICIENT, modelo="tuned", nota=2)])
    assert v.scores["tuned"]["resolve o que foi pedido"] == 2.0


def test_an_errored_reply_is_an_abstention_not_an_ambiguous():
    """Falha de provedor nao e indecisao do juiz.

    Dobrar erro em `ambiguo` faria a taxa de ambiguidade — que decide se a
    rubrica e operacionalizavel — medir instabilidade de rede.
    """
    p = PointwiseProtocol(_rubrica())
    pedido = p.render(_caso(), {"a": "r"})[0]
    v = p.aggregate([JudgeReply(request=pedido, judgment=None, error="limite")])
    assert v.abstentions == 1
    assert v.winner != AMBIGUOUS
    assert v.winner == ""


def test_an_unknown_label_becomes_an_abstention():
    """Juiz que devolve fora do vocabulario parou de seguir o schema."""
    p = PointwiseProtocol(_rubrica())
    v = p.aggregate([_reply(p, "mais ou menos")])
    assert v.abstentions == 1
    assert v.winner == ""


def test_an_english_synonym_is_accepted():
    """Quem responde 'sufficient' seguiu o espirito do schema; jogar fora
    perderia julgamento legitimo."""
    p = PointwiseProtocol(_rubrica())
    assert p.aggregate([_reply(p, "Sufficient")]).winner == SUFFICIENT


def test_a_majority_of_jurors_decides():
    p = PointwiseProtocol(_rubrica())
    replies = [_reply(p, SUFFICIENT), _reply(p, SUFFICIENT), _reply(p, INSUFFICIENT)]
    v = p.aggregate(replies)
    assert v.winner == SUFFICIENT
    assert v.juror_agreement == pytest.approx(2 / 3)


def test_a_tied_vote_becomes_ambiguous():
    """Dois jurados discordando sobre suficiencia E ambiguidade — nao vitoria
    do primeiro que aparecer."""
    p = PointwiseProtocol(_rubrica())
    v = p.aggregate([_reply(p, SUFFICIENT), _reply(p, INSUFFICIENT)])
    assert v.winner == AMBIGUOUS


def test_a_single_juror_has_no_agreement_number():
    """Concordancia de um jurado com ele mesmo nao e informacao."""
    p = PointwiseProtocol(_rubrica())
    assert p.aggregate([_reply(p, SUFFICIENT)]).juror_agreement is None


def test_the_verdict_keeps_the_raw_replies():
    """Sem elas a analise nao consegue reconstruir nada."""
    p = PointwiseProtocol(_rubrica())
    v = p.aggregate([_reply(p, SUFFICIENT), _reply(p, INSUFFICIENT)])
    assert len(v.replies) == 2
