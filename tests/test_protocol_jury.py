"""Juri: N jurados, um veredito. O roteamento por jurado e o que sustenta tudo."""

import pytest

from delphi.judge_schema import CriterionScore, Judgment
from delphi.protocols.base import INCONSISTENT, TIE, JudgeReply
from delphi.protocols.jury import JuryProtocol
from delphi.protocols.pairwise import PairwiseProtocol
from delphi.rubric import Rubric

#: Pares de vereditos LITERAIS do juiz, na ordem (ab, ba). O segundo elemento
#: e o que o juiz responde na ordem invertida — "b" ali significa "venceu quem
#: foi apresentado em segundo", que e o modelo A.
VOTA_A = ("a", "b")
VOTA_B = ("b", "a")
VOTA_EMPATE = ("empate", "empate")
#: A mesma letra nas duas ordens: o jurado seguiu a posicao, nao o conteudo.
INCONSISTENTE = ("a", "a")


def _rubrica() -> Rubric:
    return Rubric(id="r", version="1", instructions="Julgue.", criteria=["clareza"])


def _caso():
    from delphi.run.schema import CaseRecord

    return CaseRecord(id="c1", title="t", message="Quero um apto", axis="conversational")


def _juri(*jurados: str) -> JuryProtocol:
    return JuryProtocol([PairwiseProtocol(_rubrica(), juror=j) for j in jurados])


def _julgamento(winner: str, a: int = 1, b: int = 1) -> Judgment:
    return Judgment(
        scores=[CriterionScore(criterion="clareza", a=a, b=b)],
        winner=winner,
        rationale="porque sim",
    )


def _replies(proto: JuryProtocol, votos: dict[str, tuple[str, str]]) -> list[JudgeReply]:
    """Uma resposta para cada requisicao, respeitando jurado e ordem."""
    saida = []
    for pedido in proto.render(_caso(), {"a": "resposta A", "b": "resposta B"}):
        par = votos[pedido.meta["juror"]]
        literal = par[0] if pedido.meta["order"] == "ab" else par[1]
        saida.append(JudgeReply(request=pedido, judgment=_julgamento(literal)))
    return saida


def test_unanimous_jury_returns_the_winner():
    p = _juri("j1", "j2", "j3")
    v = p.aggregate(_replies(p, {"j1": VOTA_A, "j2": VOTA_A, "j3": VOTA_A}))
    assert v.winner == "a"
    assert v.position_consistent is True
    assert v.excluded_jurors == []
    assert v.juror_agreement == 1.0


def test_majority_of_three_wins():
    p = _juri("j1", "j2", "j3")
    v = p.aggregate(_replies(p, {"j1": VOTA_A, "j2": VOTA_B, "j3": VOTA_A}))
    assert v.winner == "a"


def test_a_juror_that_flipped_on_swap_is_excluded_and_recorded():
    """Excluido do voto, nunca em silencio: o nome dele fica no veredito."""
    p = _juri("j1", "j2", "j3")
    v = p.aggregate(_replies(p, {"j1": VOTA_A, "j2": INCONSISTENTE, "j3": VOTA_A}))
    assert v.excluded_jurors == ["j2"]
    assert v.winner == "a"
    assert v.juror_agreement == 1.0  # a fracao e sobre os DOIS que sobraram


def test_fewer_than_two_consistent_jurors_is_inconsistent():
    """Com um jurado so nao ha maioria — e um voto nao e um painel."""
    p = _juri("j1", "j2", "j3")
    v = p.aggregate(_replies(p, {"j1": VOTA_A, "j2": INCONSISTENTE, "j3": INCONSISTENTE}))
    assert v.winner == INCONSISTENT
    assert v.position_consistent is False
    assert v.excluded_jurors == ["j2", "j3"]
    assert v.juror_agreement is None


def test_a_tie_in_the_vote_is_a_tie_not_inconsistent():
    """Painel dividido ao meio nao e juiz falhando: e ausencia de diferenca.

    Chamar isso de inconsistente jogaria fora um par em que os dois jurados
    foram coerentes com eles mesmos e simplesmente discordaram.
    """
    p = _juri("j1", "j2")
    v = p.aggregate(_replies(p, {"j1": VOTA_A, "j2": VOTA_B}))
    assert v.winner == TIE
    assert v.position_consistent is True
    assert v.juror_agreement == 0.5


def test_juror_agreement_is_the_fraction_that_voted_with_the_majority():
    p = _juri("j1", "j2", "j3")
    v = p.aggregate(_replies(p, {"j1": VOTA_A, "j2": VOTA_A, "j3": VOTA_B}))
    assert v.juror_agreement == pytest.approx(2 / 3)


def test_an_explicit_tie_can_win_the_vote():
    p = _juri("j1", "j2", "j3")
    v = p.aggregate(_replies(p, {"j1": VOTA_EMPATE, "j2": VOTA_EMPATE, "j3": VOTA_A}))
    assert v.winner == TIE
    assert v.juror_agreement == pytest.approx(2 / 3)


def test_render_concatenates_every_member_request():
    """Juri de 3 com swap produz 6 requisicoes."""
    p = _juri("j1", "j2", "j3")
    pedidos = p.render(_caso(), {"a": "A", "b": "B"})
    assert len(pedidos) == 6
    assert sorted({q.meta["juror"] for q in pedidos}) == ["j1", "j2", "j3"]
    assert sorted(q.meta["order"] for q in pedidos) == ["ab", "ab", "ab", "ba", "ba", "ba"]


def test_replies_are_routed_back_to_the_juror_that_asked():
    """meta['juror'] e o que permite agregar por jurado.

    Sem roteamento, um juri de 3 viraria uma pilha de 6 vereditos sem dono, e
    a exclusao por inconsistencia (§6.3) nao teria como saber quem excluir.
    Aqui os tres jurados sao coerentes e discordam entre si: se as respostas
    fossem empilhadas num jurado unico, ele apareceria como inconsistente e o
    painel inteiro cairia em `inconsistente`.
    """
    p = _juri("j1", "j2", "j3")
    v = p.aggregate(_replies(p, {"j1": VOTA_A, "j2": VOTA_B, "j3": VOTA_A}))
    assert v.excluded_jurors == []
    assert v.position_consistent is True
    assert v.winner == "a"
    assert v.juror_agreement == pytest.approx(2 / 3)


def test_a_reply_from_an_unknown_juror_is_refused():
    """Descartar em silencio uma resposta orfa mudaria o quorum sem aviso."""
    p = _juri("j1", "j2")
    replies = _replies(p, {"j1": VOTA_A, "j2": VOTA_A})
    forasteiro = _juri("j9").render(_caso(), {"a": "A", "b": "B"})[0]
    replies.append(JudgeReply(request=forasteiro, judgment=_julgamento("a")))
    with pytest.raises(ValueError, match="j9"):
        p.aggregate(replies)


def test_two_jurors_with_the_same_key_are_refused():
    """Chave repetida quebra o roteamento: as respostas de um cairiam no outro."""
    with pytest.raises(ValueError, match="Duplicate juror key"):
        _juri("j1", "j1")


def test_a_jury_without_members_is_refused():
    with pytest.raises(ValueError, match="at least one juror"):
        JuryProtocol([])


def test_abstentions_are_summed_across_jurors():
    """Quantos julgamentos aconteceram de fato e um numero do veredito."""
    p = _juri("j1", "j2")
    replies = [
        r for r in _replies(p, {"j1": VOTA_A, "j2": VOTA_A}) if r.request.meta["order"] == "ab"
    ]
    for pedido in p.render(_caso(), {"a": "resposta A", "b": "resposta B"}):
        if pedido.meta["order"] == "ba":
            replies.append(JudgeReply(request=pedido, error="limite atingido"))
    v = p.aggregate(replies)
    assert v.abstentions == 2
    assert v.winner == INCONSISTENT  # nenhum jurado completou as duas ordens


def test_scores_average_only_the_jurors_that_voted():
    """Jurado excluido do voto nao pontua: seria voto por outra porta."""
    p = _juri("j1", "j2", "j3")
    votos = {"j1": VOTA_A, "j2": VOTA_A, "j3": INCONSISTENTE}
    replies = []
    for pedido in p.render(_caso(), {"a": "resposta A", "b": "resposta B"}):
        par = votos[pedido.meta["juror"]]
        literal = par[0] if pedido.meta["order"] == "ab" else par[1]
        # O jurado inconsistente da notas extremas; elas nao podem entrar na media.
        notas = {"a": 0, "b": 0} if pedido.meta["juror"] == "j3" else {"a": 2, "b": 1}
        replies.append(
            JudgeReply(request=pedido, judgment=_julgamento(literal, **notas))
        )
    v = p.aggregate(replies)
    assert v.scores["a"]["clareza"] == pytest.approx(1.5)  # (2+1)/2 em cada ordem
    assert v.scores["b"]["clareza"] == pytest.approx(1.5)
