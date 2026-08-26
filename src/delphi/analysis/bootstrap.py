"""Bootstrap hierarquico: o intervalo de confianca honesto.

Os dados tem **tres niveis de variacao aninhados**, e trata-los como
observacoes independentes produz intervalo estreito e conclusao falsa:

1. **Cluster de conversa** — varios casos saem da mesma conversa Morada e nao
   sao independentes. Erros-padrao ajustados por cluster podem ser **3x
   maiores** que o calculo ingenuo.
2. **Casos dentro do cluster.**
3. **As `n` geracoes dentro do caso** — e aqui que o R8 da v1 deixa de ser
   problema a esconder e vira barra de erro. A v1 tentava ELIMINAR a variancia
   por determinismo; a v2 a MEDE.

Em vez de formula analitica para cada nivel, uma ferramenta so: reamostrar de
fora para dentro. Compoe com tudo que vem depois, inclusive com a correcao do
erro do juiz — que entra DENTRO do laco, reamostrando tambem o gold set a cada
iteracao. O intervalo final ja carrega a incerteza do instrumento junto com a
do experimento, sem algebra de propagacao.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from delphi.analysis.correction import confusion_matrix, correct_win_rate

DEFAULT_ITERATIONS = 10_000
DEFAULT_CONFIDENCE = 0.95

#: Abaixo disto o bootstrap nao tem o que reamostrar: com um cluster so, toda
#: reamostragem devolve o mesmo cluster e o intervalo sai com largura zero —
#: um numero que parece certeza absoluta e e so ausencia de dados.
MIN_CLUSTERS = 2


@dataclass(frozen=True)
class Unit:
    """Um veredito ancorado na hierarquia que o gerou."""

    cluster: str
    case: str
    index: int
    outcome: str


def _percentile(valores: list[float], q: float) -> float:
    """Percentil por interpolacao linear. `q` em [0, 1]."""
    if not valores:
        raise ValueError("No values for the percentile")
    ordenados = sorted(valores)
    if len(ordenados) == 1:
        return ordenados[0]
    pos = q * (len(ordenados) - 1)
    baixo = int(pos)
    alto = min(baixo + 1, len(ordenados) - 1)
    fracao = pos - baixo
    return ordenados[baixo] * (1 - fracao) + ordenados[alto] * fracao


def _win_rate(unidades: list[Unit], positive: str) -> float | None:
    decididos = [u for u in unidades if u.outcome in ("a", "b")]
    if not decididos:
        return None
    return sum(1 for u in decididos if u.outcome == positive) / len(decididos)


def _resample(unidades: list[Unit], rng: random.Random) -> list[Unit]:
    """Reamostra os tres niveis, de fora para dentro.

    A ordem importa: reamostrar caso sem reamostrar cluster antes trataria
    casos irmaos como independentes, que e exatamente o erro que este modulo
    existe para nao cometer.
    """
    por_cluster: dict[str, dict[str, list[Unit]]] = {}
    for u in unidades:
        por_cluster.setdefault(u.cluster, {}).setdefault(u.case, []).append(u)

    clusters = list(por_cluster)
    saida: list[Unit] = []

    for _ in clusters:  # mesmo numero de clusters, com reposicao
        cluster = rng.choice(clusters)
        casos = por_cluster[cluster]
        chaves = list(casos)
        for _ in chaves:  # mesmo numero de casos, com reposicao
            caso = rng.choice(chaves)
            geracoes = casos[caso]
            for _ in geracoes:  # mesmo numero de geracoes, com reposicao
                saida.append(rng.choice(geracoes))
    return saida


def hierarchical_bootstrap(
    units: list[Unit],
    *,
    positive: str = "b",
    iterations: int = DEFAULT_ITERATIONS,
    seed: int,
    confidence: float = DEFAULT_CONFIDENCE,
    gold: list[tuple] | None = None,
) -> dict | None:
    """Taxa de vitoria de `positive` com intervalo de confianca.

    `gold` e uma lista de `(rotulo_juiz, rotulo_humano)`. Quando presente, a
    correcao do erro do juiz entra DENTRO do laco: a cada iteracao o gold set
    tambem e reamostrado, a matriz e recomputada e a correcao aplicada. O
    intervalo resultante carrega as duas incertezas de uma vez.

    Devolve `None` quando ha menos de dois clusters — com um so, toda
    reamostragem devolve o mesmo, o intervalo sai com largura zero, e um numero
    que parece certeza absoluta seria pior que a ausencia dele.
    """
    if not units:
        return None
    if len({u.cluster for u in units}) < MIN_CLUSTERS:
        return None

    rng = random.Random(seed)
    ponto = _win_rate(units, positive)
    if ponto is None:
        return None

    amostras: list[float] = []
    amostras_corrigidas: list[float] = []

    for _ in range(iterations):
        reamostradas = _resample(units, rng)
        taxa = _win_rate(reamostradas, positive)
        if taxa is None:
            continue
        amostras.append(taxa)

        if gold:
            gold_reamostrado = [rng.choice(gold) for _ in gold]
            juiz = {i: j for i, (j, _) in enumerate(gold_reamostrado)}
            humano = {i: h for i, (_, h) in enumerate(gold_reamostrado)}
            matriz = confusion_matrix(juiz, humano, positive=positive)
            corrigida = correct_win_rate(taxa, matriz)
            if corrigida is not None:
                amostras_corrigidas.append(corrigida)

    if not amostras:
        return None

    baixo, alto = (1 - confidence) / 2, 1 - (1 - confidence) / 2
    resultado = {
        "estimate": ponto,
        "ci_low": _percentile(amostras, baixo),
        "ci_high": _percentile(amostras, alto),
        "confidence": confidence,
        "iterations": len(amostras),
        "clusters": len({u.cluster for u in units}),
        "decided": sum(1 for u in units if u.outcome in ("a", "b")),
        "total": len(units),
    }

    if gold:
        matriz_pontual = confusion_matrix(
            {i: j for i, (j, _) in enumerate(gold)},
            {i: h for i, (_, h) in enumerate(gold)},
            positive=positive,
        )
        resultado["corrected"] = {
            "estimate": correct_win_rate(ponto, matriz_pontual),
            "ci_low": _percentile(amostras_corrigidas, baixo) if amostras_corrigidas else None,
            "ci_high": _percentile(amostras_corrigidas, alto) if amostras_corrigidas else None,
            "usable_iterations": len(amostras_corrigidas),
            "matrix": matriz_pontual,
        }

    return resultado


def paired_difference(
    pairs: list[tuple[str, str, float, float]],
    *,
    iterations: int = DEFAULT_ITERATIONS,
    seed: int,
    confidence: float = DEFAULT_CONFIDENCE,
) -> dict | None:
    """Diferenca media B menos A, pareada por caso, com IC.

    `pairs` sao `(cluster, case, nota_a, nota_b)`.

    Pareado, nao independente: A e B sao fine-tunes da MESMA base, portanto
    maximamente correlacionados, e e o regime em que a analise pareada mais
    reduz variancia. Comparar medias por modelo jogaria fora essa correlacao —
    e o ganho e de graca.
    """
    if not pairs:
        return None
    if len({c for c, _, _, _ in pairs}) < MIN_CLUSTERS:
        return None

    rng = random.Random(seed)
    diferencas = [b - a for _, _, a, b in pairs]
    ponto = sum(diferencas) / len(diferencas)

    por_cluster: dict[str, list[float]] = {}
    for cluster, _caso, a, b in pairs:
        por_cluster.setdefault(cluster, []).append(b - a)

    clusters = list(por_cluster)
    amostras: list[float] = []
    for _ in range(iterations):
        colhidas: list[float] = []
        for _ in clusters:
            escolhido = por_cluster[rng.choice(clusters)]
            colhidas.extend(rng.choice(escolhido) for _ in escolhido)
        if colhidas:
            amostras.append(sum(colhidas) / len(colhidas))

    if not amostras:
        return None

    baixo, alto = (1 - confidence) / 2, 1 - (1 - confidence) / 2
    return {
        "estimate": ponto,
        "ci_low": _percentile(amostras, baixo),
        "ci_high": _percentile(amostras, alto),
        "confidence": confidence,
        "n_pairs": len(pairs),
        "clusters": len(clusters),
    }
