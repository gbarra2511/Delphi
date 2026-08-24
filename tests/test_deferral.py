"""A curva de deferral. As duas armadilhas empurram o resultado para cima."""

import pytest

from delphi.analysis.deferral import (
    auc,
    curve_points,
    deferral_curve,
    quality,
    quality_at_budget,
)
from delphi.routing.policy import (
    AlwaysLocal,
    AlwaysRemote,
    Decision,
    MissingLabel,
    OraclePolicy,
    RandomPolicy,
    RoutingUnit,
    apply,
)

SUF, INS, AMB = "suficiente", "insuficiente", "ambiguo"
LOCAL_K, REMOTE_K = "base", "remoto"


def _cenario(n=20, local_ok=0.5, remoto_ok=1.0, clusters=None):
    """Monta unidades e rotulos. `local_ok`/`remoto_ok` sao as fracoes que cada
    modelo resolve."""
    unidades, rotulos = [], {}
    for i in range(n):
        u = RoutingUnit(
            case_id=f"m{i}",
            sample_index=0,
            cluster_id=f"conv-{i // (clusters or 1)}" if clusters else f"conv-{i}",
        )
        unidades.append(u)
        rotulos[u.key] = {
            LOCAL_K: SUF if i < n * local_ok else INS,
            REMOTE_K: SUF if i < n * remoto_ok else INS,
        }
    return unidades, rotulos


def _q(decisoes, rotulos):
    return quality(decisoes, rotulos, local_key=LOCAL_K, remote_key=REMOTE_K)


# ── qualidade ────────────────────────────────────────────────────────────


def test_quality_counts_the_delivered_answer_not_the_local_one():
    """Discriminante. Com respostas remotas INSUFICIENTES, escalar tudo nao
    pode dar qualidade 1,0 — se der, o codigo assume que remoto sempre resolve.
    """
    unidades, rotulos = _cenario(10, local_ok=0.0, remoto_ok=0.0)
    q, _, _ = _q(apply(AlwaysRemote(), unidades), rotulos)
    assert q == 0.0


def test_escalating_to_a_good_remote_raises_quality():
    unidades, rotulos = _cenario(10, local_ok=0.0, remoto_ok=1.0)
    q_local, _, _ = _q(apply(AlwaysLocal(), unidades), rotulos)
    q_remoto, _, _ = _q(apply(AlwaysRemote(), unidades), rotulos)
    assert q_local == 0.0
    assert q_remoto == 1.0


def test_ambiguous_labels_leave_the_denominator():
    """E entram no relatorio como contagem propria (spec §6.1)."""
    u1 = RoutingUnit(case_id="m1", sample_index=0)
    u2 = RoutingUnit(case_id="m2", sample_index=0)
    rotulos = {u1.key: {LOCAL_K: SUF, REMOTE_K: SUF}, u2.key: {LOCAL_K: AMB, REMOTE_K: SUF}}
    q, decididas, ambiguas = _q(apply(AlwaysLocal(), [u1, u2]), rotulos)
    assert q == 1.0  # so a decidida entra
    assert decididas == 1
    assert ambiguas == 1


def test_a_missing_label_of_the_delivered_model_is_refused():
    """Assumir suficiente inflaria a curva exatamente onde ela escala."""
    u = RoutingUnit(case_id="m1", sample_index=0)
    rotulos = {u.key: {LOCAL_K: SUF}}  # falta o remoto
    with pytest.raises(MissingLabel, match="remoto"):
        _q(apply(AlwaysRemote(), [u]), rotulos)


def test_all_ambiguous_gives_no_quality():
    u = RoutingUnit(case_id="m1", sample_index=0)
    rotulos = {u.key: {LOCAL_K: AMB, REMOTE_K: AMB}}
    q, decididas, _ = _q(apply(AlwaysLocal(), [u]), rotulos)
    assert q is None and decididas == 0


# ── pontos da curva ──────────────────────────────────────────────────────


def test_always_local_sits_at_zero_escalation():
    unidades, rotulos = _cenario()
    p = curve_points(unidades, lambda _t: AlwaysLocal(), [None], rotulos,
                     local_key=LOCAL_K, remote_key=REMOTE_K)[0]
    assert p.escalation_rate == 0.0


def test_always_remote_sits_at_full_escalation():
    unidades, rotulos = _cenario()
    p = curve_points(unidades, lambda _t: AlwaysRemote(), [None], rotulos,
                     local_key=LOCAL_K, remote_key=REMOTE_K)[0]
    assert p.escalation_rate == 1.0


def test_sweeping_the_random_rate_sweeps_the_curve():
    unidades, rotulos = _cenario(200, local_ok=0.4, remoto_ok=1.0)
    pontos = curve_points(
        unidades, lambda t: RandomPolicy(t, seed=1), [0.0, 0.25, 0.5, 0.75, 1.0],
        rotulos, local_key=LOCAL_K, remote_key=REMOTE_K,
    )
    taxas = [p.escalation_rate for p in pontos]
    assert taxas == sorted(taxas)
    assert pontos[0].quality < pontos[-1].quality  # escalar ajuda quando o remoto e bom


def test_the_oracle_dominates_random_at_a_similar_rate():
    """Invariante: o oraculo escala so o que ajuda, entao para a MESMA
    qualidade ele escala menos. Se um baseline superar o oraculo, ha bug."""
    unidades, rotulos = _cenario(100, local_ok=0.5, remoto_ok=1.0)
    oraculo = curve_points(
        unidades, lambda _t: OraclePolicy(rotulos, local=LOCAL_K, remote=REMOTE_K),
        [None], rotulos, local_key=LOCAL_K, remote_key=REMOTE_K,
    )[0]
    aleatorio = curve_points(
        unidades, lambda t: RandomPolicy(t, seed=3), [oraculo.escalation_rate],
        rotulos, local_key=LOCAL_K, remote_key=REMOTE_K,
    )[0]
    assert oraculo.quality >= aleatorio.quality


def test_the_oracle_reaches_the_remote_ceiling():
    """Com remoto perfeito, o oraculo alcanca qualidade 1,0 escalando so o que
    o local errou — nao escalando tudo."""
    unidades, rotulos = _cenario(20, local_ok=0.5, remoto_ok=1.0)
    p = curve_points(
        unidades, lambda _t: OraclePolicy(rotulos, local=LOCAL_K, remote=REMOTE_K),
        [None], rotulos, local_key=LOCAL_K, remote_key=REMOTE_K,
    )[0]
    assert p.quality == 1.0
    assert p.escalation_rate == pytest.approx(0.5)


# ── banda de confianca ───────────────────────────────────────────────────


def _curva(unidades, rotulos, limiares, seed=1, iters=300):
    return deferral_curve(
        unidades, lambda t: RandomPolicy(t, seed=9), limiares, rotulos,
        local_key=LOCAL_K, remote_key=REMOTE_K, seed=seed, iterations=iters,
    )


def test_the_curve_carries_a_band_per_point():
    unidades, rotulos = _cenario(60, local_ok=0.4)
    c = _curva(unidades, rotulos, [0.2, 0.5, 0.8])
    for p in c["points"]:
        assert p["quality_ci_low"] <= p["quality"] <= p["quality_ci_high"]


def test_the_same_seed_reproduces_the_band():
    unidades, rotulos = _cenario(40, local_ok=0.4)
    a = _curva(unidades, rotulos, [0.3, 0.6], seed=7)
    b = _curva(unidades, rotulos, [0.3, 0.6], seed=7)
    assert a["points"] == b["points"]


def test_clustered_units_give_a_wider_band():
    """Mensagens da mesma conversa nao sao independentes. Trata-las como se
    fossem produz banda estreita demais — e uma diferenca 'significativa' que
    nao e."""
    agrupadas, rotulos_a = _cenario(60, local_ok=0.4, clusters=6)
    espalhadas, rotulos_e = _cenario(60, local_ok=0.4)
    largura_a = _largura(_curva(agrupadas, rotulos_a, [0.5], seed=5))
    largura_e = _largura(_curva(espalhadas, rotulos_e, [0.5], seed=5))
    assert largura_a > largura_e


def _largura(curva) -> float:
    p = curva["points"][0]
    return p["quality_ci_high"] - p["quality_ci_low"]


def test_a_single_cluster_returns_none():
    """Toda reamostragem devolveria o mesmo cluster; banda de largura zero
    pareceria certeza absoluta."""
    unidades = [
        RoutingUnit(case_id=f"m{i}", sample_index=0, cluster_id="unica") for i in range(10)
    ]
    rotulos = {u.key: {LOCAL_K: SUF, REMOTE_K: SUF} for u in unidades}
    assert _curva(unidades, rotulos, [0.5]) is None


def test_no_units_returns_none():
    assert _curva([], {}, [0.5]) is None


# ── desfecho primario ────────────────────────────────────────────────────


def test_quality_at_budget_interpolates_between_points():
    unidades, rotulos = _cenario(100, local_ok=0.0, remoto_ok=1.0)
    c = _curva(unidades, rotulos, [0.0, 1.0], iters=50)
    meio = quality_at_budget(c, 0.5)
    assert meio is not None
    assert 0.3 < meio["quality"] < 0.7
    assert meio["interpolated"] is True


def test_a_budget_beyond_the_curve_returns_none():
    """Extrapolar seria inventar, e o numero inventado apareceria no relatorio
    como se fosse medido."""
    unidades, rotulos = _cenario(40, local_ok=0.5)
    c = _curva(unidades, rotulos, [0.2, 0.4], iters=50)
    assert quality_at_budget(c, 0.95) is None
    assert quality_at_budget(c, 0.0) is None


def test_a_budget_exactly_on_a_point_is_not_interpolated():
    unidades, rotulos = _cenario(40, local_ok=0.5, remoto_ok=1.0)
    c = _curva(unidades, rotulos, [0.0, 1.0], iters=50)
    exato = quality_at_budget(c, 0.0)
    assert exato is not None and exato["interpolated"] is False


def test_quality_at_budget_of_an_empty_curve_is_none():
    assert quality_at_budget({}, 0.3) is None


# ── AUC ──────────────────────────────────────────────────────────────────


def test_auc_of_a_flat_curve_is_the_flat_value():
    from delphi.analysis.deferral import DeferralPoint

    pontos = [
        DeferralPoint(t, t, 0.7, 0.0, 10, 10, 0)
        for t in (0.0, 0.5, 1.0)
    ]
    assert auc(pontos) == pytest.approx(0.7)


def test_auc_of_a_linear_rise_is_the_midpoint():
    from delphi.analysis.deferral import DeferralPoint

    pontos = [
        DeferralPoint(0.0, 0.0, 0.0, 0.0, 10, 10, 0),
        DeferralPoint(1.0, 1.0, 1.0, 0.0, 10, 10, 0),
    ]
    assert auc(pontos) == pytest.approx(0.5)


def test_auc_needs_at_least_two_points():
    from delphi.analysis.deferral import DeferralPoint

    assert auc([DeferralPoint(0.0, 0.0, 0.5, 0.0, 1, 1, 0)]) is None


def test_auc_of_points_at_the_same_rate_is_none():
    """Sem extensao no eixo x nao ha area a normalizar."""
    from delphi.analysis.deferral import DeferralPoint

    pontos = [DeferralPoint(None, 0.3, 0.5, 0.0, 1, 1, 0) for _ in range(3)]
    assert auc(pontos) is None
