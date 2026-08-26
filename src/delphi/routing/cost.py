"""Custo por mensagem, em tokens e em dinheiro.

Sem isto nao ha como comparar politica boa com politica cara — e a economia e
metade do argumento do roteamento.

Tres requisitos que a implementacao ingenua erra, e os tres estao aqui:

1. **Tokens reais, nunca estimados.** Saem de `Sample.timings`. Sem timings,
   `None`. Estimar por comprimento de string erraria por um fator que depende do
   idioma, e portugues nao e ingles.
2. **A tabela de preco carrega procedencia.** Preco muda; sem data e fonte o run
   fica ininterpretavel em seis meses.
3. **O custo da DECISAO e separado do custo da RESPOSTA.** Um classificador leve
   custa nada; um LLM roteador remoto custaria uma chamada por mensagem e
   anularia a economia. Somar os dois esconderia exatamente isso.
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: Milhao de tokens — a unidade em que os provedores publicam preco.
MTOK = 1_000_000


@dataclass(frozen=True)
class PriceTable:
    """Preco de um modelo, com de onde e de quando saiu.

    A procedencia nao e burocracia: preco de API muda algumas vezes por ano, e um
    custo reportado sem a tabela que o produziu nao e verificavel nem refazivel.
    """

    model: str
    input_per_mtok: float
    output_per_mtok: float
    currency: str = "USD"
    source: str = ""
    retrieved_at: str = ""

    def __post_init__(self) -> None:
        if self.input_per_mtok < 0 or self.output_per_mtok < 0:
            raise ValueError("A negative price does not exist.")
        if not self.source or not self.retrieved_at:
            raise ValueError(
                "PriceTable requires `source` and `retrieved_at`. Prices change; "
                "without them the reported cost is not verifiable in six months."
            )

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        return (
            input_tokens * self.input_per_mtok + output_tokens * self.output_per_mtok
        ) / MTOK

    def to_dict(self) -> dict:
        return {
            "model": self.model,
            "input_per_mtok": self.input_per_mtok,
            "output_per_mtok": self.output_per_mtok,
            "currency": self.currency,
            "source": self.source,
            "retrieved_at": self.retrieved_at,
        }


#: Tabela do modelo local. Existe para o custo local ser ZERO explicitamente, em
#: vez de ausente — ausente e indistinguivel de "nao medido".
FREE = PriceTable(
    model="local",
    input_per_mtok=0.0,
    output_per_mtok=0.0,
    source="local execution, no API cost",
    retrieved_at="n/a",
)


@dataclass(frozen=True)
class MessageCost:
    """O custo de uma mensagem, com o que sobrou de informacao."""

    money: float | None
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: float | None

    def to_dict(self) -> dict:
        return {
            "money": self.money,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "latency_ms": self.latency_ms,
        }


def message_cost(sample, table: PriceTable) -> MessageCost:
    """Custo de uma amostra. `money is None` quando nao ha timings.

    **Latencia e registrada mesmo com custo zero.** O local nao cobra dinheiro,
    mas cobra segundos — e e o que permite dizer "economizou dinheiro e custou
    3 s por mensagem" em vez de vender a economia sem a contrapartida.
    """
    timings = getattr(sample, "timings", None) or {}
    entrada = timings.get("prompt_tokens")
    saida = timings.get("tokens_generated")
    latencia = timings.get("total_ms")

    if entrada is None or saida is None:
        # Nada de estimar por len(texto): erraria por um fator dependente do
        # idioma, e o numero errado apareceria no relatorio como se fosse medido.
        return MessageCost(None, entrada, saida, latencia)

    return MessageCost(
        money=table.cost(int(entrada), int(saida)),
        input_tokens=int(entrada),
        output_tokens=int(saida),
        latency_ms=latencia,
    )


@dataclass(frozen=True)
class PolicyCost:
    """O custo de uma politica sobre um conjunto de mensagens."""

    answer_money: float
    #: Separado de proposito. Um LLM roteador remoto custaria uma chamada por
    #: mensagem e anularia a economia; somado ao custo da resposta, isso ficaria
    #: invisivel.
    decision_money: float
    escalated: int
    total: int
    #: Mensagens em que o custo nao pode ser calculado por falta de timings.
    unpriced: int
    latency_ms_median: float | None

    @property
    def total_money(self) -> float:
        return self.answer_money + self.decision_money

    def to_dict(self) -> dict:
        return {
            "answer_money": self.answer_money,
            "decision_money": self.decision_money,
            "total_money": self.total_money,
            "escalated": self.escalated,
            "total": self.total,
            "unpriced": self.unpriced,
            "latency_ms_median": self.latency_ms_median,
        }


def policy_cost(
    decisions: dict,
    samples_by_unit: dict,
    *,
    local_key: str,
    remote_key: str,
    remote_table: PriceTable,
    local_table: PriceTable = FREE,
    decision_cost_per_message: float = 0.0,
) -> PolicyCost:
    """Soma o custo do que a politica REALMENTE chamou.

    `samples_by_unit` mapeia `(case_id, index) -> {model_key: Sample}`.

    Politica que nao escalou nao pagou remoto — e e por isso que a soma percorre
    as decisoes em vez de somar tudo que existe no run.
    """
    resposta = 0.0
    escaladas = 0
    sem_preco = 0
    latencias: list[float] = []

    for chave, decisao in decisions.items():
        amostras = samples_by_unit.get(chave) or {}
        if decisao.escalated:
            escaladas += 1
            amostra, tabela = amostras.get(remote_key), remote_table
        else:
            amostra, tabela = amostras.get(local_key), local_table

        if amostra is None:
            sem_preco += 1
            continue

        custo = message_cost(amostra, tabela)
        if custo.money is None:
            sem_preco += 1
        else:
            resposta += custo.money
        if custo.latency_ms is not None:
            latencias.append(float(custo.latency_ms))

    return PolicyCost(
        answer_money=resposta,
        decision_money=decision_cost_per_message * len(decisions),
        escalated=escaladas,
        total=len(decisions),
        unpriced=sem_preco,
        latency_ms_median=_median(latencias),
    )


def _median(valores: list[float]) -> float | None:
    """Mediana, nao media: latencia tem cauda longa e a media conta a cauda como
    se fosse experiencia tipica."""
    if not valores:
        return None
    ordenados = sorted(valores)
    meio = len(ordenados) // 2
    if len(ordenados) % 2:
        return ordenados[meio]
    return (ordenados[meio - 1] + ordenados[meio]) / 2
