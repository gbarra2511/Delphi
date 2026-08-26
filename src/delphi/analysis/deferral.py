"""A curva de deferral: qualidade contra fracao escalada.

Existe porque comparar duas politicas por um ponto so e comparar limiares
arbitrarios. Uma politica que escala 60% obviamente entrega mais qualidade que
uma que escala 10% — isso nao a torna melhor. **So faz sentido comparar na mesma
taxa de escalacao**, e a curva e o que permite fazer isso para toda taxa de uma
vez.

Duas definicoes que a leitura ingenua erra, e as duas empurram o resultado na
direcao otimista:

**Qualidade e a fracao de mensagens cuja resposta ENTREGUE foi julgada
suficiente** — a entregue, nao a local. Isso obriga o rotulo da resposta remota
a existir. Assumir que o remoto sempre resolve inflaria toda curva que escala, e
o efeito cresce com a taxa de escalacao, que e exatamente onde a comparacao
acontece.

**O intervalo e da CURVA, nao de cada ponto isolado.** Pontos da mesma curva vem
dos mesmos dados e sao correlacionados. Reamostrar a curva inteira por iteracao
— e nao cada ponto separadamente — e o que produz banda honesta.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from delphi.analysis.bootstrap import DEFAULT_CONFIDENCE, DEFAULT_ITERATIONS, _percentile
from delphi.routing.cost import FREE, PriceTable, policy_cost
from delphi.routing.policy import MissingLabel, RoutingUnit, apply, escalation_rate

SUFFICIENT = "suficiente"
INSUFFICIENT = "insuficiente"
AMBIGUOUS = "ambiguo"

#: Menos que isto e o bootstrap nao tem o que reamostrar: toda reamostragem
#: devolve o mesmo cluster e a banda sai com largura zero — um numero que parece
#: certeza absoluta e e so ausencia de dados.
MIN_CLUSTERS = 2


@dataclass(frozen=True)
class DeferralPoint:
    """Um ponto da curva."""

    threshold: float | None
    escalation_rate: float
    quality: float
    money: float
    n: int
    #: Mensagens que entraram no denominador da qualidade.
    n_decided: int
    #: Excluidas por rotulo `ambiguo` — reportadas, nunca silenciosas.
    n_ambiguous: int

    def to_dict(self) -> dict:
        return {
            "threshold": self.threshold,
            "escalation_rate": self.escalation_rate,
            "quality": self.quality,
            "money": self.money,
            "n": self.n,
            "n_decided": self.n_decided,
            "n_ambiguous": self.n_ambiguous,
        }


def delivered_model(decision, *, local_key: str, remote_key: str) -> str:
    """Qual modelo efetivamente respondeu."""
    return remote_key if decision.escalated else local_key


def quality(
    decisions: dict, labels: dict, *, local_key: str, remote_key: str
) -> tuple[float | None, int, int]:
    """Fracao de mensagens cuja resposta ENTREGUE foi suficiente.

    Devolve `(qualidade, n_decididas, n_ambiguas)`.

    `ambiguo` sai do denominador — e a contagem volta junto, porque uma taxa de
    ambiguidade alta significa que a rubrica nao esta operacionalizavel, e isso e
    achado sobre o desenho, nao ruido a esconder.
    """
    suficientes = 0
    decididas = 0
    ambiguas = 0

    for chave, decisao in decisions.items():
        modelo = delivered_model(decisao, local_key=local_key, remote_key=remote_key)
        rotulos = labels.get(chave) or {}
        if modelo not in rotulos:
            raise MissingLabel(
                f"No label for '{modelo}' at {chave}. Quality counts the "
                "answer that was DELIVERED; without its label, assuming "
                "sufficiency would inflate the curve exactly where it escalates."
            )
        rotulo = rotulos[modelo]
        if rotulo == AMBIGUOUS:
            ambiguas += 1
            continue
        decididas += 1
        if rotulo == SUFFICIENT:
            suficientes += 1

    if decididas == 0:
        return None, 0, ambiguas
    return suficientes / decididas, decididas, ambiguas


def curve_points(
    units: list[RoutingUnit],
    factory,
    thresholds: list[float],
    labels: dict,
    *,
    local_key: str,
    remote_key: str,
    samples_by_unit: dict | None = None,
    remote_table: PriceTable | None = None,
) -> list[DeferralPoint]:
    """Um ponto por limiar. `factory(t)` devolve a politica daquele limiar.

    Politica sem limiar (sempre-local, oraculo) passa `thresholds=[None]` e um
    `factory` que ignora o argumento.
    """
    pontos: list[DeferralPoint] = []
    for t in thresholds:
        politica = factory(t)
        decisoes = apply(politica, units)
        q, decididas, ambiguas = quality(
            decisoes, labels, local_key=local_key, remote_key=remote_key
        )
        if q is None:
            continue

        dinheiro = 0.0
        if samples_by_unit is not None and remote_table is not None:
            dinheiro = policy_cost(
                decisoes,
                samples_by_unit,
                local_key=local_key,
                remote_key=remote_key,
                remote_table=remote_table,
                local_table=FREE,
            ).total_money

        pontos.append(
            DeferralPoint(
                threshold=t,
                escalation_rate=escalation_rate(decisoes) or 0.0,
                quality=q,
                money=dinheiro,
                n=len(units),
                n_decided=decididas,
                n_ambiguous=ambiguas,
            )
        )
    return pontos


def deferral_curve(
    units: list[RoutingUnit],
    factory,
    thresholds: list[float],
    labels: dict,
    *,
    local_key: str,
    remote_key: str,
    seed: int,
    iterations: int = DEFAULT_ITERATIONS,
    confidence: float = DEFAULT_CONFIDENCE,
    samples_by_unit: dict | None = None,
    remote_table: PriceTable | None = None,
) -> dict | None:
    """A curva com banda de confianca.

    Reamostra por **cluster de conversa** e recomputa a curva INTEIRA a cada
    iteracao. Reamostrar ponto a ponto trataria pontos correlacionados como
    independentes e daria banda estreita demais.

    Devolve `None` com menos de dois clusters.
    """
    if not units:
        return None
    por_cluster: dict[str, list[RoutingUnit]] = {}
    for u in units:
        por_cluster.setdefault(u.cluster, []).append(u)
    if len(por_cluster) < MIN_CLUSTERS:
        return None

    pontuais = curve_points(
        units, factory, thresholds, labels,
        local_key=local_key, remote_key=remote_key,
        samples_by_unit=samples_by_unit, remote_table=remote_table,
    )
    if not pontuais:
        return None

    rng = random.Random(seed)
    clusters = list(por_cluster)
    # Uma lista de qualidades por limiar, acumulada ao longo das iteracoes.
    amostras_q: dict[float | None, list[float]] = {p.threshold: [] for p in pontuais}
    amostras_taxa: dict[float | None, list[float]] = {p.threshold: [] for p in pontuais}

    for _ in range(iterations):
        reamostradas: list[RoutingUnit] = []
        for _ in clusters:
            reamostradas.extend(por_cluster[rng.choice(clusters)])

        # A curva INTEIRA, na mesma reamostragem — e o que preserva a
        # correlacao entre pontos.
        for ponto in curve_points(
            reamostradas, factory, thresholds, labels,
            local_key=local_key, remote_key=remote_key,
        ):
            if ponto.threshold in amostras_q:
                amostras_q[ponto.threshold].append(ponto.quality)
                amostras_taxa[ponto.threshold].append(ponto.escalation_rate)

    baixo, alto = (1 - confidence) / 2, 1 - (1 - confidence) / 2
    pontos_com_banda = []
    for p in pontuais:
        q = amostras_q.get(p.threshold) or []
        taxas = amostras_taxa.get(p.threshold) or []
        pontos_com_banda.append(
            {
                **p.to_dict(),
                "quality_ci_low": _percentile(q, baixo) if q else None,
                "quality_ci_high": _percentile(q, alto) if q else None,
                "escalation_ci_low": _percentile(taxas, baixo) if taxas else None,
                "escalation_ci_high": _percentile(taxas, alto) if taxas else None,
            }
        )

    return {
        "points": pontos_com_banda,
        "confidence": confidence,
        "iterations": iterations,
        "clusters": len(clusters),
        "n": len(units),
        "auc": auc(pontuais),
    }


def quality_at_budget(curve: dict, budget: float) -> dict | None:
    """Qualidade no orcamento de escalacao pedido — o desfecho primario.

    Interpola linearmente entre os dois pontos vizinhos. **Fora da faixa
    coberta, devolve `None`**: extrapolar seria inventar, e o numero inventado
    apareceria no relatorio como se fosse medido.
    """
    pontos = sorted((curve or {}).get("points") or [], key=lambda p: p["escalation_rate"])
    if not pontos:
        return None

    taxas = [p["escalation_rate"] for p in pontos]
    if budget < taxas[0] or budget > taxas[-1]:
        return None

    for anterior, seguinte in zip(pontos, pontos[1:]):
        x0, x1 = anterior["escalation_rate"], seguinte["escalation_rate"]
        if x0 <= budget <= x1:
            peso = 0.0 if x1 == x0 else (budget - x0) / (x1 - x0)
            # `interpolated` diz se o numero foi MEDIDO ou inferido. Cair
            # exatamente sobre um ponto e medida, mesmo que o segmento tenha
            # largura — e a distincao importa no relatorio, onde valor
            # interpolado merece ressalva e valor medido nao.
            interpolado = 0.0 < peso < 1.0
            return {
                "budget": budget,
                "quality": _lerp(anterior["quality"], seguinte["quality"], peso),
                "quality_ci_low": _lerp_opt(
                    anterior["quality_ci_low"], seguinte["quality_ci_low"], peso
                ),
                "quality_ci_high": _lerp_opt(
                    anterior["quality_ci_high"], seguinte["quality_ci_high"], peso
                ),
                "money": _lerp(anterior["money"], seguinte["money"], peso),
                "interpolated": interpolado,
            }

    # Cai aqui so quando `budget` coincide com o unico ponto existente.
    unico = pontos[0]
    return {
        "budget": budget,
        "quality": unico["quality"],
        "quality_ci_low": unico["quality_ci_low"],
        "quality_ci_high": unico["quality_ci_high"],
        "money": unico["money"],
        "interpolated": False,
    }


def auc(points: list[DeferralPoint]) -> float | None:
    """Area sob a curva, por trapezio.

    Secundaria e exploratoria de proposito (spec §4.2): ela mistura regioes
    operacionalmente irrelevantes — ninguem vai operar a 90% de escalacao, onde
    a economia inteira desapareceu. Serve para ordenar politicas, nao para
    afirmar quanto uma vale.
    """
    if len(points) < 2:
        return None
    ordenados = sorted(points, key=lambda p: p.escalation_rate)
    area = 0.0
    for a, b in zip(ordenados, ordenados[1:]):
        largura = b.escalation_rate - a.escalation_rate
        area += largura * (a.quality + b.quality) / 2
    span = ordenados[-1].escalation_rate - ordenados[0].escalation_rate
    if span == 0:
        return None
    return area / span


def _lerp(a: float, b: float, peso: float) -> float:
    return a + (b - a) * peso


def _lerp_opt(a, b, peso: float):
    if a is None or b is None:
        return None
    return _lerp(a, b, peso)
