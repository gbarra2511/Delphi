"""As politicas de baseline. Nenhuma gera texto: todas selecionam."""

import pytest

from delphi.routing.policy import (
    LOCAL,
    REMOTE,
    AlwaysLocal,
    AlwaysRemote,
    MissingLabel,
    OraclePolicy,
    RandomPolicy,
    RoutingUnit,
    SlmConfidencePolicy,
    apply,
    escalation_rate,
)

SUF = "suficiente"
INS = "insuficiente"
AMB = "ambiguo"


def _units(n: int = 10) -> list[RoutingUnit]:
    return [RoutingUnit(case_id=f"m{i}", sample_index=0, message=f"msg {i}") for i in range(n)]


# ── triviais ─────────────────────────────────────────────────────────────


def test_always_local_never_escalates():
    d = apply(AlwaysLocal(), _units())
    assert escalation_rate(d) == 0.0


def test_always_remote_always_escalates():
    assert escalation_rate(apply(AlwaysRemote(), _units())) == 1.0


def test_every_decision_carries_a_reason():
    """A razao e o que permite auditar uma decisao especifica na apresentacao."""
    for politica in (AlwaysLocal(), AlwaysRemote(), RandomPolicy(0.5, seed=1)):
        for decisao in apply(politica, _units(3)).values():
            assert decisao.reason


def test_escalation_rate_of_nothing_is_none_not_zero():
    """Zero diria 'nunca escalou', afirmacao sobre politica que nao rodou."""
    assert escalation_rate({}) is None


# ── aleatorio ────────────────────────────────────────────────────────────


def test_random_hits_the_requested_rate_within_tolerance():
    taxa = escalation_rate(apply(RandomPolicy(0.3, seed=7), _units(1000)))
    assert 0.25 < taxa < 0.35


def test_random_is_reproducible_with_the_same_seed():
    """O baseline aleatorio entra no artigo; precisa ser refazivel."""
    a = apply(RandomPolicy(0.4, seed=42), _units(50))
    b = apply(RandomPolicy(0.4, seed=42), _units(50))
    assert {k: v.destination for k, v in a.items()} == {k: v.destination for k, v in b.items()}


def test_a_different_seed_gives_a_different_draw():
    a = apply(RandomPolicy(0.4, seed=1), _units(50))
    b = apply(RandomPolicy(0.4, seed=2), _units(50))
    assert {k: v.destination for k, v in a.items()} != {k: v.destination for k, v in b.items()}


def test_the_draw_does_not_depend_on_input_order():
    """Deterministica POR MENSAGEM, nao por posicao na fila.

    Com gerador sequencial, reordenar a entrada mudaria quem escala — e a curva
    deixaria de ser refazivel a partir de um run relido do disco, cuja ordem nao
    e garantida.
    """
    unidades = _units(30)
    direta = apply(RandomPolicy(0.5, seed=3), unidades)
    invertida = apply(RandomPolicy(0.5, seed=3), list(reversed(unidades)))
    assert {k: v.destination for k, v in direta.items()} == {
        k: v.destination for k, v in invertida.items()
    }


def test_rate_zero_never_escalates_and_rate_one_always_does():
    assert escalation_rate(apply(RandomPolicy(0.0, seed=1), _units(50))) == 0.0
    assert escalation_rate(apply(RandomPolicy(1.0, seed=1), _units(50))) == 1.0


def test_an_impossible_rate_is_refused():
    with pytest.raises(ValueError, match="rate"):
        RandomPolicy(1.5, seed=1)


# ── oraculo ──────────────────────────────────────────────────────────────


def _oraculo(rotulos: dict) -> OraclePolicy:
    return OraclePolicy(labels=rotulos, local="base", remote="remoto")


def test_the_oracle_escalates_only_when_remote_would_fix_it():
    u = RoutingUnit(case_id="m1", sample_index=0)
    p = _oraculo({u.key: {"base": INS, "remoto": SUF}})
    assert p.decide(u).destination == REMOTE


def test_the_oracle_does_not_escalate_when_remote_also_fails():
    """Gastar dinheiro sem ganhar qualidade. Um oraculo que faz isso subestima
    o proprio teto e faria qualquer roteador parecer melhor do que e."""
    u = RoutingUnit(case_id="m1", sample_index=0)
    p = _oraculo({u.key: {"base": INS, "remoto": INS}})
    d = p.decide(u)
    assert d.destination == LOCAL
    assert "so did remote" in d.reason


def test_the_oracle_does_not_escalate_when_local_already_sufficed():
    u = RoutingUnit(case_id="m1", sample_index=0)
    p = _oraculo({u.key: {"base": SUF, "remoto": SUF}})
    assert p.decide(u).destination == LOCAL


def test_an_ambiguous_local_label_is_not_sufficient():
    """`ambiguo` nao e `suficiente`: se o remoto resolve, vale escalar."""
    u = RoutingUnit(case_id="m1", sample_index=0)
    p = _oraculo({u.key: {"base": AMB, "remoto": SUF}})
    assert p.decide(u).destination == REMOTE


def test_the_oracle_is_per_model():
    """As falhas sao de cada um. Um oraculo unico daria aos dois modelos uma
    regua que nao serve a nenhum."""
    u = RoutingUnit(case_id="m1", sample_index=0)
    rotulos = {u.key: {"base": INS, "tuned": SUF, "remoto": SUF}}
    assert OraclePolicy(rotulos, local="base", remote="remoto").decide(u).destination == REMOTE
    assert OraclePolicy(rotulos, local="tuned", remote="remoto").decide(u).destination == LOCAL


def test_a_missing_unit_label_is_refused_not_guessed():
    """Tratar ausencia como 'nao escala' inflaria a qualidade da politica
    exatamente onde falta dado."""
    p = _oraculo({})
    with pytest.raises(MissingLabel, match="No label for"):
        p.decide(RoutingUnit(case_id="m1", sample_index=0))


def test_a_missing_model_label_is_refused():
    u = RoutingUnit(case_id="m1", sample_index=0)
    p = _oraculo({u.key: {"base": INS}})  # falta o remoto
    with pytest.raises(MissingLabel, match="remoto"):
        p.decide(u)


def test_the_oracle_dominates_random_at_the_same_rate():
    """Invariante barato: com os mesmos rotulos, o oraculo escala so o que
    ajuda, entao nunca escala mais que o necessario."""
    rotulos, unidades = {}, []
    for i in range(20):
        u = RoutingUnit(case_id=f"m{i}", sample_index=0)
        unidades.append(u)
        # metade o local resolve; da outra metade, so parte o remoto salva
        rotulos[u.key] = (
            {"base": SUF, "remoto": SUF}
            if i % 2 == 0
            else {"base": INS, "remoto": SUF if i % 4 == 1 else INS}
        )
    taxa = escalation_rate(apply(_oraculo(rotulos), unidades))
    assert taxa == 0.25  # so as 5 em que o remoto salva


# ── confianca do SLM ─────────────────────────────────────────────────────


def test_slm_confidence_escalates_below_the_threshold():
    u = RoutingUnit(case_id="m1", sample_index=0)
    p = SlmConfidencePolicy({u.key: 0.2}, threshold=0.5)
    assert p.decide(u).destination == REMOTE


def test_slm_confidence_keeps_local_at_or_above_the_threshold():
    u = RoutingUnit(case_id="m1", sample_index=0)
    assert SlmConfidencePolicy({u.key: 0.5}, threshold=0.5).decide(u).destination == LOCAL


def test_the_threshold_sweeps_the_escalation_rate():
    """E o que permite varrer a curva: limiar alto escala mais."""
    unidades = _units(100)
    confiancas = {u.key: i / 100 for i, u in enumerate(unidades)}
    baixo = escalation_rate(apply(SlmConfidencePolicy(confiancas, 0.2), unidades))
    alto = escalation_rate(apply(SlmConfidencePolicy(confiancas, 0.8), unidades))
    assert baixo < alto


def test_a_missing_confidence_is_refused():
    """Tratar ausencia como confianca alta esconderia justamente as mensagens
    em que o modelo nao soube se opinar."""
    p = SlmConfidencePolicy({}, threshold=0.5)
    with pytest.raises(MissingLabel, match="No confidence recorded"):
        p.decide(RoutingUnit(case_id="m1", sample_index=0))


def test_an_impossible_threshold_is_refused():
    with pytest.raises(ValueError, match="threshold"):
        SlmConfidencePolicy({}, threshold=2.0)


# ── unidade ──────────────────────────────────────────────────────────────


def test_the_unit_key_is_identity_not_text():
    """Usar o texto como chave quebraria em conversa com mensagem repetida —
    'ok', 'sim', 'obrigado' aparecem centenas de vezes num corpus real."""
    a = RoutingUnit(case_id="m1", sample_index=0, message="ok")
    b = RoutingUnit(case_id="m2", sample_index=0, message="ok")
    assert a.key != b.key
