"""O recorte por categoria: ONDE o modelo ganha e onde perde.

## Por que este modulo existe

O relatorio dizia "B vence 77,7% das vezes" e parava ai. Esse numero decide se
o treino valeu a pena, e nao diz **nada** sobre o que consertar: 77,7% pode ser
um modelo uniformemente melhor, ou um modelo que ficou excelente em agendar
visita e regrediu em prompt injection. As duas leituras levam a proximos passos
opostos, e a plataforma existe para avaliar e APRIMORAR — sem o recorte, ela so
avalia.

## Por que arquivo proprio

O vizinho obvio seria `bootstrap.py`, mas la mora a FERRAMENTA (reamostrar tres
niveis aninhados), que nao sabe nada sobre bateria. Aqui mora uma LEITURA dessa
ferramenta, especifica do desfecho pareado e do recorte declarado nos casos.
Misturar as duas faria a ferramenta generica crescer um conceito que ela nao
precisa ter, e e a mesma separacao que `correction.py` mantem.

## A categoria e DECLARADA, e o fallback e o `axis`

Mesma lei de `delphi/familias.py`: quem sabe agrupar e quem monta a bateria.
Nada aqui olha o `id` nem o texto do caso. Bateria sem `category` cai para
`axis` (`objective`/`conversational`), que sempre existe — o recorte fica grosso,
e o relatorio DIZ que ficou, em `source`. Inventar categoria a partir do id
funcionaria hoje e mudaria o relatorio sozinho no dia em que alguem renomeasse
um caso.

## O n e pequeno, e a decisao sobre isso e o coracao do modulo

Cada categoria da Morada tem 10 a 16 casos. Com 3 amostras sao 30 a 48 pares —
e uma taxa de vitoria sobre 30 pares tem barra de erro de mais ou menos 18
pontos. Mostrar "72%" ao lado de "68%" como se fossem coisas diferentes seria
mentir com numero preciso, que e o unico jeito de mentir que sobrevive a
revisao. Tres decisoes, e nenhuma delas e sofisticacao nova:

1. **O n vai junto, sempre.** `n_pairs`, `n_decided` e `clusters` estao em toda
   linha, inclusive nas que reportam taxa. Uma tela que mostra so a taxa nao
   deixa quem le descontar nada, e quem le nao tem como pedir o denominador
   depois.

2. **Abaixo de `MIN_DECIDED_PAIRS` a taxa nao sai** — sai o n e o motivo. O
   limiar nao e consagrado, e a justificativa e operacional: com 20 pares
   decididos o intervalo de 95% ja tem meia-largura de ~0,22 no pior caso, ou
   seja, a categoria nao consegue distinguir "empata" de "vence 70%". Um numero
   que nao pode mudar decisao nenhuma e pior que a ausencia dele, porque ocupa
   a linha e parece informacao. Devolver `None` com `suppressed_reason` diz as
   duas coisas: nao da, e por que nao da.

3. **O intervalo e o bootstrap hierarquico, o mesmo do desfecho primario.** Nao
   e Wilson: os pares de uma categoria nao sao independentes (3 amostras do
   mesmo caso, casos da mesma conversa), e a formula binomial daria intervalo
   estreito pelo motivo errado. Reusar `hierarchical_bootstrap` custa o mesmo
   que uma passada a mais sobre os dados — a soma das unidades por categoria e
   o total do run — e ja traz a recusa de largura zero com um cluster so.

**O que este modulo NAO devolve, de proposito: um teste de significancia por
categoria.** Nove intervalos de 95% lado a lado produzem, sob o nulo, ao menos
um que exclui 50% em cerca de uma rodada em tres (1 - 0,95^9 = 37%). Um
booleano `significativo` por linha viraria nove selos na tela e alguem
publicaria o melhor deles. O recorte ORDENA onde olhar; quem decide continua
sendo o desfecho primario unico da spec §8.6.
"""

from __future__ import annotations

from delphi.analysis.bootstrap import DEFAULT_ITERATIONS, Unit, hierarchical_bootstrap
from delphi.analysis.correction import observed_win_rate

__all__ = ["MIN_DECIDED_PAIRS", "NULL_RATE", "win_rate_by_category"]

#: A taxa sob a hipotese nula: dois modelos indistinguiveis empatam metade a
#: metade entre os pares decididos.
NULL_RATE = 0.5

#: Minimo de pares DECIDIDOS para a taxa aparecer. Ver a decisao 2 no topo.
#: Empates e inconsistencias ja sairam do denominador, entao o corte e sobre o
#: que de fato sustenta a estimativa, e nao sobre quantos pares foram julgados.
MIN_DECIDED_PAIRS = 20

#: Os desfechos que entram no denominador — os mesmos de `observed_win_rate`.
DECIDIDOS = ("a", "b")


def _categoria(caso) -> str:
    """A categoria declarada, ou o `axis` quando a bateria nao declara.

    O `or` cobre `None` e `""` de uma vez: um `category` vazio no arquivo e
    ausencia, e nao um balde sem nome.
    """
    return caso.category or caso.axis


def win_rate_by_category(
    verdicts: list,
    cases: list,
    *,
    positive: str = "b",
    seed: int,
    iterations: int = DEFAULT_ITERATIONS,
    min_pairs: int = MIN_DECIDED_PAIRS,
) -> dict:
    """Taxa de vitoria de `positive` por categoria, com o n e o intervalo.

    `verdicts` sao `VerdictRecord` e `cases` sao `CaseRecord` — os mesmos que o
    run guardou. Veredito cujo caso nao esta na lista NAO e chutado para uma
    categoria: sem o caso nao existe declaracao a respeitar. Ele e contado em
    `unmatched_verdicts`, porque sumir em silencio com veredito e como o
    relatorio deixa de bater com o run.

    As linhas saem ordenadas por nome, e nao por taxa. Ordenar pelo resultado
    poe a categoria mais extrema no topo toda vez, e a mais extrema de nove
    categorias pequenas costuma ser a mais ruidosa — a ordenacao viraria um
    seletor de ruido.
    """
    categoria_de = {c.id: _categoria(c) for c in cases}
    cluster_de = {c.id: (c.cluster_id or c.id) for c in cases}
    casos_por_categoria: dict[str, set[str]] = {}
    for c in cases:
        casos_por_categoria.setdefault(_categoria(c), set()).add(c.id)

    declaradas = sum(1 for c in cases if c.category)

    baldes: dict[str, list[Unit]] = {}
    orfaos = 0
    for v in verdicts:
        categoria = categoria_de.get(v.case_id)
        if categoria is None:
            orfaos += 1
            continue
        baldes.setdefault(categoria, []).append(
            Unit(
                cluster=cluster_de[v.case_id],
                case=v.case_id,
                index=v.sample_index,
                outcome=(v.verdict or {}).get("winner", "inconsistente"),
            )
        )

    linhas = [
        _linha(
            nome,
            baldes.get(nome, []),
            n_casos=len(casos_por_categoria[nome]),
            positive=positive,
            seed=seed,
            iterations=iterations,
            min_pairs=min_pairs,
        )
        for nome in sorted(casos_por_categoria)
    ]

    return {
        "positive_model": positive,
        "min_decided_pairs": min_pairs,
        "source": _fonte(declaradas, len(cases)),
        "unmatched_verdicts": orfaos,
        "note": (
            "Exploratory cut. Nine 95% intervals side by side are not nine "
            "tests: under the null, at least one of them excludes 50% in about "
            "one run out of three. Read this to decide where to look next, not "
            "to decide whether B is better — that is what the single primary "
            "endpoint is for."
        ),
        "categories": linhas,
    }


def _fonte(declaradas: int, total: int) -> str:
    """De onde veio o recorte. `mixed` e um aviso, nao um estado normal.

    Metade da bateria declarando `category` e a outra metade caindo no `axis`
    produz uma tabela com `financing` e `objective` lado a lado — dois recortes
    sobrepostos que somam mais que o total e nao sao comparaveis entre si.
    """
    if total == 0 or declaradas == 0:
        return "axis"
    if declaradas == total:
        return "declared"
    return "mixed"


def _linha(
    nome: str,
    unidades: list[Unit],
    *,
    n_casos: int,
    positive: str,
    seed: int,
    iterations: int,
    min_pairs: int,
) -> dict:
    """Uma categoria. Devolve o n mesmo quando recusa devolver a taxa."""
    rotulos = {(u.case, u.index): u.outcome for u in unidades}
    n_decididos = sum(1 for r in rotulos.values() if r in DECIDIDOS)

    base = {
        "category": nome,
        "cases": n_casos,
        "n_pairs": len(unidades),
        "n_decided": n_decididos,
        "clusters": len({u.cluster for u in unidades}),
        "win_rate": None,
        "delta_vs_null": None,
        "ci_low": None,
        "ci_high": None,
        "suppressed_reason": None,
    }

    if n_decididos < min_pairs:
        base["suppressed_reason"] = (
            f"Only {n_decididos} decided pairs (minimum {min_pairs}). Below "
            "that the 95% interval is wider than ±0.2 whatever the rate, so the "
            "number could not tell 'even' from 'clearly better'."
        )
        return base

    taxa = observed_win_rate(rotulos, positive=positive)
    base["win_rate"] = taxa
    base["delta_vs_null"] = None if taxa is None else taxa - NULL_RATE

    intervalo = hierarchical_bootstrap(
        unidades, positive=positive, iterations=iterations, seed=seed
    )
    if intervalo is None:
        # Um cluster so. A taxa continua valendo como descricao do que
        # aconteceu; o intervalo, nao — reamostrar um cluster unico devolve
        # sempre o mesmo e sairia com largura zero, que parece certeza.
        base["suppressed_reason"] = (
            "Point estimate only: every pair in this category comes from a "
            "single conversation, and an interval built from one cluster would "
            "have zero width and look like certainty."
        )
        return base

    base["ci_low"] = intervalo["ci_low"]
    base["ci_high"] = intervalo["ci_high"]
    return base
