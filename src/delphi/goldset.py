"""Amostragem do gold set — os pares que humanos vao anotar.

Sorteio aleatorio puro nao serve, por tres razoes independentes (spec §7.5):

1. **Cluster.** Varios casos saem da mesma conversa. Sortear irmaos infla a
   informacao aparente sem acrescentar informacao real.
2. **Pares quase identicos.** Consomem orcamento de anotacao sem informar — mas
   simplesmente exclui-los enviesa a matriz de confusao, porque o juiz precisa
   ser medido tambem na regiao facil, que e onde ele acerta. A saida e
   estratificar por dissimilaridade e REGISTRAR os pesos, para reponderar na
   analise.
3. **Eixo.** So o conversacional entra. O eixo objetivo ja tem gabarito local e
   gratuito; gastar anotador ali desperdicaria metade de um orcamento que ja e
   o piso do que sustenta uma afirmacao (spec §7.6).

O orcamento de anotacao humana e o recurso escasso do projeto inteiro — custo
de API nao e. Cada decisao aqui existe para nao desperdicar hora de gente.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from delphi.contamination import MissingProvenance, jaccard, shingles
from delphi.run.schema import CaseRecord

#: Faixas de dissimilaridade. Tres bastam para cobrir facil / medio / dificil
#: sem fatiar a amostra em estratos pequenos demais para reponderar.
DEFAULT_BINS = 3

CONVERSATIONAL = "conversational"


@dataclass(frozen=True)
class Stratum:
    """Um estrato de dissimilaridade, com o peso que a analise consome."""

    index: int
    low: float
    high: float
    population: int
    sampled: int

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "low": round(self.low, 4),
            "high": round(self.high, 4),
            "population": self.population,
            "sampled": self.sampled,
        }


def dissimilarity(a: str, b: str) -> float:
    """Quao diferentes sao duas respostas. 0 = identicas, 1 = disjuntas."""
    return 1.0 - jaccard(shingles(a), shingles(b))


def partition_clusters(
    cases: list[CaseRecord], *, gold_fraction: float, seed: int
) -> tuple[list[CaseRecord], list[CaseRecord]]:
    """Separa conversas para o gold set e para a bateria. Devolve `(gold, bateria)`.

    A particao e por CONVERSA, nunca por caso. Se gold set e bateria
    compartilhassem conversas de origem, a calibracao do juiz e o experimento
    que ela corrige dividiriam dados, e a correcao deixaria de ser independente
    (spec §9.2).
    """
    if not 0.0 < gold_fraction < 1.0:
        raise ValueError(f"gold_fraction deve estar entre 0 e 1, veio {gold_fraction}")

    sem_cluster = [c.id for c in cases if not c.cluster_id]
    if sem_cluster:
        raise MissingProvenance(
            "Cases with no cluster_id; cannot partition without leaking a "
            "conversation between gold set and battery: " + ", ".join(sem_cluster)
        )

    clusters = sorted({c.cluster_id for c in cases})
    rng = random.Random(seed)
    rng.shuffle(clusters)

    corte = max(1, round(len(clusters) * gold_fraction))
    do_gold = set(clusters[:corte])

    gold = [c for c in cases if c.cluster_id in do_gold]
    bateria = [c for c in cases if c.cluster_id not in do_gold]
    return gold, bateria


def stratify(
    cases: list[CaseRecord],
    responses: dict[str, tuple[str, str]],
    *,
    n: int,
    seed: int,
    bins: int = DEFAULT_BINS,
) -> tuple[list[CaseRecord], dict]:
    """Amostra `n` casos estratificados por dissimilaridade das respostas.

    `responses` mapeia `case_id -> (texto_a, texto_b)`.

    Devolve `(amostra, info)`, onde `info` traz os estratos com populacao e
    quantidade sorteada — os pesos que a §8.3 usa para reponderar.
    """
    if bins < 1:
        raise ValueError(f"bins deve ser >= 1, veio {bins}")

    conversacionais = [c for c in cases if c.axis == CONVERSATIONAL]
    faltando = [c.id for c in conversacionais if c.id not in responses]
    if faltando:
        raise ValueError(
            "No answers to stratify these cases: " + ", ".join(faltando)
        )

    # Cada caso cai num estrato pela dissimilaridade entre as duas respostas.
    largura = 1.0 / bins
    por_estrato: dict[int, list[CaseRecord]] = {i: [] for i in range(bins)}
    for case in conversacionais:
        a, b = responses[case.id]
        d = dissimilarity(a, b)
        indice = min(int(d / largura), bins - 1)  # d == 1.0 cai no ultimo
        por_estrato[indice].append(case)

    rng = random.Random(seed)
    alvo = min(n, len(conversacionais))
    # Reparticao proporcional a populacao, com o resto distribuido do maior
    # estrato para o menor — sem isso, arredondar para baixo em todos deixaria
    # a amostra menor que o pedido.
    cotas = _quotas(
        {i: len(v) for i, v in por_estrato.items()}, alvo
    )

    amostra: list[CaseRecord] = []
    estratos: list[Stratum] = []
    for indice in range(bins):
        populacao = por_estrato[indice]
        cota = cotas.get(indice, 0)
        escolhidos = rng.sample(populacao, cota) if cota else []
        amostra.extend(escolhidos)
        estratos.append(
            Stratum(
                index=indice,
                low=indice * largura,
                high=(indice + 1) * largura,
                population=len(populacao),
                sampled=len(escolhidos),
            )
        )

    amostra.sort(key=lambda c: c.id)
    info = {
        "requested": n,
        "sampled": len(amostra),
        "available": len(conversacionais),
        "truncated": alvo < n,
        "bins": bins,
        "seed": seed,
        "strata": [s.to_dict() for s in estratos],
        "weights": _weights(estratos),
    }
    return amostra, info


def _quotas(populacoes: dict[int, int], alvo: int) -> dict[int, int]:
    """Reparte `alvo` entre estratos, proporcional a populacao."""
    total = sum(populacoes.values())
    if total == 0:
        return {}

    cotas = {i: min(pop, int(alvo * pop / total)) for i, pop in populacoes.items()}
    # Distribui o resto para quem ainda tem populacao sobrando, do maior estrato
    # para o menor.
    resto = alvo - sum(cotas.values())
    candidatos = sorted(populacoes, key=lambda i: populacoes[i], reverse=True)
    while resto > 0:
        avancou = False
        for i in candidatos:
            if resto == 0:
                break
            if cotas[i] < populacoes[i]:
                cotas[i] += 1
                resto -= 1
                avancou = True
        if not avancou:  # todos os estratos esgotados
            break
    return cotas


def _weights(estratos: list[Stratum]) -> dict[str, float]:
    """Peso de cada estrato na POPULACAO, nao na amostra.

    A amostra e enriquecida em pares dificeis de proposito; usar a proporcao
    dela para reponderar subestimaria a acuracia do juiz (spec §8.3).
    """
    total = sum(s.population for s in estratos)
    if total == 0:
        return {}
    return {str(s.index): s.population / total for s in estratos}
