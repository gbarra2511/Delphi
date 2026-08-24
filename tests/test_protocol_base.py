"""As formas do julgamento."""

from delphi.judge_schema import CriterionScore, Judgment
from delphi.protocols.base import (
    INCONSISTENT,
    TIE,
    JudgeReply,
    JudgeRequest,
    Verdict,
    mean_scores,
)


def test_request_round_trips():
    r = JudgeRequest(system="s", user="u", meta={"order": "ab", "juror": "j1"})
    assert JudgeRequest.from_dict(r.to_dict()) == r


def test_verdict_serializes_the_metainformation_the_v1_lacks():
    v = Verdict(
        winner=INCONSISTENT,
        scores={"a": {"clareza": 1.0}, "b": {"clareza": 2.0}},
        position_consistent=False,
        juror_agreement=0.4,
        abstentions=1,
        excluded_jurors=["j2"],
    )
    d = v.to_dict()
    assert d["winner"] == "inconsistente"
    assert d["position_consistent"] is False
    assert d["excluded_jurors"] == ["j2"]
    assert d["juror_agreement"] == 0.4


def test_inconsistent_is_not_a_tie():
    """Empate = respostas equivalentes. Inconsistente = o juiz falhou.

    Agregar as duas coisas esconderia o defeito que o swap existe para revelar.
    """
    assert INCONSISTENT != TIE


def test_a_reply_without_judgment_is_an_abstention():
    """Erro de provedor nao pode virar empate.

    Contar falha de rede como empate empurraria o resultado para o meio e
    esconderia quantos julgamentos realmente aconteceram.
    """
    r = JudgeReply(request=JudgeRequest(system="s", user="u"), error="sem conexao")
    assert r.abstained is True


def test_a_reply_with_judgment_is_not_an_abstention():
    j = Judgment(
        scores=[CriterionScore(criterion="c", a=1, b=1)], winner="empate", rationale="x"
    )
    assert JudgeReply(request=JudgeRequest(system="s", user="u"), judgment=j).abstained is False


def test_mean_scores_averages_per_criterion():
    saida = mean_scores({"a": [{"clareza": 2}, {"clareza": 0}], "b": [{"clareza": 1}]})
    assert saida["a"]["clareza"] == 1.0
    assert saida["b"]["clareza"] == 1.0


def test_mean_scores_skips_missing_criteria_instead_of_counting_zero():
    """Jurado que se absteve nao e jurado que deu nota minima."""
    saida = mean_scores({"a": [{"clareza": 2}, {"outro": 0}]})
    assert saida["a"]["clareza"] == 2.0
    assert saida["a"]["outro"] == 0.0


def test_mean_scores_of_nothing_is_empty_not_a_crash():
    assert mean_scores({"a": []}) == {"a": {}}
