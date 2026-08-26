"""Custo por mensagem. Tokens reais, procedencia obrigatoria."""

import pytest

from delphi.routing.cost import FREE, MTOK, PriceTable, message_cost, policy_cost
from delphi.routing.policy import Decision, RoutingUnit
from delphi.run.schema import Sample

TABELA = PriceTable(
    model="claude-sonnet-5",
    input_per_mtok=3.0,
    output_per_mtok=15.0,
    source="tabela do provedor",
    retrieved_at="2026-08-24",
)


def _amostra(modelo: str, entrada=1000, saida=500, latencia=1200.0) -> Sample:
    timings = None
    if entrada is not None or saida is not None:
        timings = {"prompt_tokens": entrada, "tokens_generated": saida, "total_ms": latencia}
    return Sample(
        case_id="m1", model_key=modelo, index=0, seed=1, text="r", timings=timings
    )


# ── tabela de preco ──────────────────────────────────────────────────────


def test_cost_from_real_token_counts():
    """Golden test: 1.000 de entrada e 500 de saida a 3 e 15 por MTok.

        (1000 * 3 + 500 * 15) / 1e6 = (3000 + 7500) / 1e6 = 0,0105
    """
    assert TABELA.cost(1000, 500) == pytest.approx(0.0105)


def test_a_million_tokens_costs_the_published_price():
    assert TABELA.cost(MTOK, 0) == pytest.approx(3.0)
    assert TABELA.cost(0, MTOK) == pytest.approx(15.0)


def test_the_price_table_demands_its_provenance():
    """Preco muda. Sem data e fonte o custo reportado nao e verificavel em seis
    meses — e o run inteiro deixa de ser interpretavel."""
    with pytest.raises(ValueError, match="source"):
        PriceTable(model="x", input_per_mtok=1.0, output_per_mtok=2.0)


def test_a_negative_price_is_refused():
    with pytest.raises(ValueError, match="negative price"):
        PriceTable(
            model="x", input_per_mtok=-1.0, output_per_mtok=1.0,
            source="s", retrieved_at="d",
        )


def test_the_free_table_is_explicitly_zero_not_absent():
    """Ausente e indistinguivel de 'nao medido'."""
    assert FREE.cost(1000, 500) == 0.0
    assert FREE.source


def test_the_table_serializes_with_provenance():
    d = TABELA.to_dict()
    assert d["source"] and d["retrieved_at"]


# ── custo de mensagem ────────────────────────────────────────────────────


def test_message_cost_uses_the_real_counts():
    c = message_cost(_amostra("remoto"), TABELA)
    assert c.money == pytest.approx(0.0105)
    assert c.input_tokens == 1000 and c.output_tokens == 500


def test_missing_timings_give_none_not_an_estimate():
    """Estimar por comprimento de string erraria por um fator que depende do
    idioma — e o numero errado apareceria no relatorio como se fosse medido."""
    amostra = Sample(case_id="m1", model_key="remoto", index=0, seed=1, text="r" * 5000)
    c = message_cost(amostra, TABELA)
    assert c.money is None


def test_partial_timings_also_give_none():
    amostra = Sample(
        case_id="m1", model_key="remoto", index=0, seed=1, text="r",
        timings={"prompt_tokens": 100, "total_ms": 50.0},  # falta tokens_generated
    )
    assert message_cost(amostra, TABELA).money is None


def test_a_local_sample_costs_zero_but_records_latency():
    """Economizou dinheiro e custou 3 s por mensagem — as duas coisas
    precisam aparecer, senao a economia e vendida sem contrapartida."""
    c = message_cost(_amostra("base", latencia=3000.0), FREE)
    assert c.money == 0.0
    assert c.latency_ms == 3000.0


def test_latency_survives_even_without_pricing():
    amostra = Sample(
        case_id="m1", model_key="base", index=0, seed=1, text="r",
        timings={"total_ms": 900.0},
    )
    c = message_cost(amostra, FREE)
    assert c.money is None
    assert c.latency_ms == 900.0


# ── custo de politica ────────────────────────────────────────────────────


def _cenario(n: int, escaladas: int):
    decisoes, amostras = {}, {}
    for i in range(n):
        u = RoutingUnit(case_id=f"m{i}", sample_index=0)
        escalou = i < escaladas
        decisoes[u.key] = Decision("remoto" if escalou else "local", 1.0, "teste")
        amostras[u.key] = {
            "base": _amostra("base", latencia=3000.0),
            "remoto": _amostra("remoto", latencia=800.0),
        }
    return decisoes, amostras


def test_policy_cost_sums_only_what_was_actually_called():
    """Politica que nao escalou nao pagou remoto."""
    decisoes, amostras = _cenario(10, escaladas=3)
    c = policy_cost(
        decisoes, amostras, local_key="base", remote_key="remoto", remote_table=TABELA
    )
    assert c.escalated == 3
    assert c.answer_money == pytest.approx(3 * 0.0105)


def test_always_local_costs_nothing():
    decisoes, amostras = _cenario(10, escaladas=0)
    c = policy_cost(
        decisoes, amostras, local_key="base", remote_key="remoto", remote_table=TABELA
    )
    assert c.answer_money == 0.0
    assert c.total_money == 0.0


def test_decision_cost_is_reported_separately_from_answer_cost():
    """Somar os dois esconderia um roteador remoto que anula a economia."""
    decisoes, amostras = _cenario(10, escaladas=1)
    c = policy_cost(
        decisoes, amostras, local_key="base", remote_key="remoto",
        remote_table=TABELA, decision_cost_per_message=0.002,
    )
    assert c.answer_money == pytest.approx(0.0105)
    assert c.decision_money == pytest.approx(0.02)
    assert c.total_money == pytest.approx(0.0305)
    # O caso que a separacao existe para revelar: a decisao custou MAIS que a
    # resposta, e a economia do roteamento virou prejuizo.
    assert c.decision_money > c.answer_money


def test_a_missing_sample_is_counted_as_unpriced_not_as_zero():
    """Contar como zero baixaria o custo medio exatamente onde falta dado."""
    decisoes, _ = _cenario(5, escaladas=5)
    c = policy_cost(
        decisoes, {}, local_key="base", remote_key="remoto", remote_table=TABELA
    )
    assert c.unpriced == 5
    assert c.answer_money == 0.0


def test_the_median_latency_is_the_median_not_the_mean():
    """Latencia tem cauda longa; a media conta a cauda como experiencia
    tipica."""
    u1, u2, u3 = (RoutingUnit(case_id=f"m{i}", sample_index=0) for i in range(3))
    decisoes = {u.key: Decision("local", 1.0, "t") for u in (u1, u2, u3)}
    amostras = {
        u1.key: {"base": _amostra("base", latencia=100.0)},
        u2.key: {"base": _amostra("base", latencia=200.0)},
        u3.key: {"base": _amostra("base", latencia=9000.0)},  # outlier
    }
    c = policy_cost(
        decisoes, amostras, local_key="base", remote_key="remoto", remote_table=TABELA
    )
    assert c.latency_ms_median == 200.0  # a media seria 3100


def test_no_decisions_gives_no_median():
    c = policy_cost({}, {}, local_key="base", remote_key="remoto", remote_table=TABELA)
    assert c.latency_ms_median is None
    assert c.total == 0
