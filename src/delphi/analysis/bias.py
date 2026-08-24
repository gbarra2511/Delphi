"""Diagnosticos de vies do juiz.

O juiz e objeto de medicao, nao so instrumento. E o que separa "usamos
LLM-as-a-Judge" de "avaliamos nosso LLM-as-a-Judge".

Referencia com as formulas, os casos de borda e os valores de teste:
`data/metricas-juri-referencia.md`. Duas coisas de la governam este modulo:

**A convencao de empate misto e parametro explicito, nao constante enterrada.**
Empate numa ordem e vencedor na outra tem QUATRO tratamentos vivos na
literatura, que dao 0,400 / 0,375 / 0,300 / 0,350 nos mesmos dados. O MT-Bench
usa a dura — mas por inferencia da aritmetica da tabela dele, nao por
declaracao. Nao existe default defensavel.

**Verbosidade nao tem coeficiente estabelecido.** Nenhum trabalho da area
calcula correlacao de rank ciente de empates entre veredito de tres niveis e
diferenca continua de comprimento. Usamos tau-b de Kendall e D de Somers
porque sao o que e estatisticamente correto para esse par de escalas — e isso
e escolha metodologica a declarar, nao precedente a herdar.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import comb, sqrt

#: As quatro convencoes de inconsistencia. Ver §2 da referencia.
STRICT = "estrita"          # empate-vs-vencedor conta como inconsistente
DECISIVE = "decisiva"       # so pares decisivos nas duas ordens; reporta cobertura
HARD = "dura"               # so contradicao direta; empate misto e consistente
HALF = "meio-credito"       # empate misto vale meio

CONVENTIONS = (STRICT, DECISIVE, HARD, HALF)

TIE = "empate"


@dataclass(frozen=True)
class OrderTable:
    """A tabela 3x3 de vereditos por ordem, ja traduzidos para CONTEUDO.

    "Ja traduzidos" nao e detalhe: comparar rotulos de POSICAO em vez de
    conteudo inverte o sinal de tudo aqui — `(pos1, pos1)` seria lido como
    estavel quando e o caso maximamente inconsistente.
    """

    n_aa: int = 0
    n_bb: int = 0
    n_ab: int = 0
    n_ba: int = 0
    n_ee: int = 0
    n_mixed: int = 0  # empate em exatamente uma das ordens

    @property
    def total(self) -> int:
        return self.n_aa + self.n_bb + self.n_ab + self.n_ba + self.n_ee + self.n_mixed

    @property
    def contradictions(self) -> int:
        """`d` — o juiz deu vencedores opostos nas duas ordens."""
        return self.n_ab + self.n_ba

    @property
    def decisive(self) -> int:
        """`M` — decisivos nas DUAS ordens."""
        return self.n_aa + self.n_bb + self.n_ab + self.n_ba

    @classmethod
    def from_pairs(cls, pairs: list[tuple[str, str]]) -> OrderTable:
        """`pairs` sao `(veredito_ordem_ab, veredito_ordem_ba)`, em conteudo."""
        contagem = {"aa": 0, "bb": 0, "ab": 0, "ba": 0, "ee": 0, "mixed": 0}
        for primeiro, segundo in pairs:
            if primeiro == TIE and segundo == TIE:
                contagem["ee"] += 1
            elif primeiro == TIE or segundo == TIE:
                contagem["mixed"] += 1
            elif primeiro == "a" and segundo == "a":
                contagem["aa"] += 1
            elif primeiro == "b" and segundo == "b":
                contagem["bb"] += 1
            elif primeiro == "a" and segundo == "b":
                contagem["ab"] += 1
            elif primeiro == "b" and segundo == "a":
                contagem["ba"] += 1
        return cls(
            n_aa=contagem["aa"], n_bb=contagem["bb"], n_ab=contagem["ab"],
            n_ba=contagem["ba"], n_ee=contagem["ee"], n_mixed=contagem["mixed"],
        )


def inconsistency_rate(table: OrderTable, convention: str = STRICT) -> dict | None:
    """Fracao de pares em que o veredito muda ao inverter a ordem.

    A convencao e explicita porque a literatura diverge e a escolha move o
    numero em pontos percentuais — proporcionalmente a taxa de empate do juiz.

    Na convencao `decisiva`, a **cobertura acompanha sempre**: uma taxa baixa
    de flip com muitos empates e evidencia fraca, nao juiz bom.
    """
    if convention not in CONVENTIONS:
        raise ValueError(f"convention deve ser uma de {CONVENTIONS}, veio {convention!r}")
    if table.total == 0:
        return None

    n, d, m = table.total, table.contradictions, table.decisive

    if convention == STRICT:
        taxa = 1.0 - (table.n_aa + table.n_bb + table.n_ee) / n
    elif convention == HARD:
        taxa = d / n
    elif convention == HALF:
        taxa = (d + 0.5 * table.n_mixed) / n
    else:  # DECISIVE
        if m == 0:
            # Juiz que so empata. Nao estimavel — devolver 0.0 diria
            # "perfeitamente consistente", que e o oposto do que os dados dizem.
            return {"rate": None, "convention": convention, "coverage": 0.0, "n": n}
        taxa = d / m

    return {
        "rate": taxa,
        "convention": convention,
        "coverage": m / n,
        "n": n,
        "contradictions": d,
        "decisive": m,
    }


def positional_bias(table: OrderTable) -> dict | None:
    """Preferencia sistematica pela primeira posicao.

        FSP  = (n_aa + n_bb + 2·n_ab) / (2M)
        Lift = FSP − 1/2 = (n_ab − n_ba) / (2M)

    Os pares estaveis em conteudo contribuem **exatamente zero** informacao
    direcional — cada um dá um pick de posicao 1 e um de posicao 2. Toda a
    informacao esta em `d`, e e por isso que o lift fica algebricamente
    limitado a metade da inconsistencia decisiva.

    Significancia por **teste de sinal exato**, que e o teste pareado correto:
    sob H0, `n_ab ~ Binomial(d, 1/2)`. O binomial ingenuo ao nivel de
    julgamento e anticonservador quando a inconsistencia passa de 50%.
    """
    m, d = table.decisive, table.contradictions
    if m == 0:
        return None

    fsp = (table.n_aa + table.n_bb + 2 * table.n_ab) / (2 * m)
    lift = fsp - 0.5

    return {
        "first_shown_pick": fsp,
        "lift": lift,
        "favours": "primeira" if lift > 0 else ("segunda" if lift < 0 else "nenhuma"),
        "discordant": d,
        "decisive": m,
        "p_value": sign_test(table.n_ab, table.n_ba),
    }


def sign_test(successes: int, failures: int) -> float | None:
    """p bilateral exato do teste de sinal, `H0: p = 1/2`.

    Sem pares discordantes nao ha o que testar — devolve `None` em vez de 1.0,
    porque "sem evidencia de vies" e "sem dados" nao sao a mesma afirmacao.
    """
    d = successes + failures
    if d == 0:
        return None
    menor = min(successes, failures)
    cauda = sum(comb(d, k) for k in range(menor + 1)) / (2**d)
    return min(1.0, 2.0 * cauda)


# ── verbosidade ──────────────────────────────────────────────────────────

#: Codificacao ordinal do veredito para a correlacao. Empate fica no MEIO, que
#: e o que torna tau-b e Somers' D interpretaveis: a hipotese de verbosidade e
#: monotona ("mais longa tende a ganhar"), nao categorica.
_VERDICT_RANK = {"b": -1, TIE: 0, "a": 1}


def _concordance(pairs: list[tuple[float, int]]) -> tuple[int, int, int]:
    """Conta pares concordantes, discordantes e empatados em Y."""
    c = d = ty = 0
    for i in range(len(pairs)):
        for j in range(i + 1, len(pairs)):
            dx = pairs[j][0] - pairs[i][0]
            dy = pairs[j][1] - pairs[i][1]
            if dx == 0:
                continue  # empate em X nao entra em nenhuma das tres
            if dy == 0:
                ty += 1
            elif dx * dy > 0:
                c += 1
            else:
                d += 1
    return c, d, ty


def verbosity_correlation(
    observations: list[tuple[float, str]], *, positive: str = "a"
) -> dict | None:
    """Associacao entre diferenca de comprimento e veredito.

    `observations` sao `(delta_comprimento, veredito)`, onde delta e o
    comprimento de `positive` menos o do outro modelo.

    Devolve tau-b, os dois D de Somers e o Cliff's delta descartando empates.

    **A divergencia entre tau-b e o delta sem empates e o diagnostico, nao
    ruido:** quando os dois discordam muito, a verbosidade esta agindo na
    fronteira do EMPATE, nao na fronteira da vitoria.

    Nao usamos point-biserial: e Pearson com variavel 0/1, indefinido com tres
    niveis, e forcaria descartar o estrato de empate — que a taxas tipicas de
    17 a 32% e o mais informativo que existe.
    """
    validos = [
        (delta, _VERDICT_RANK[v]) for delta, v in observations if v in _VERDICT_RANK
    ]
    if len(validos) < 2:
        return None

    c, d, ty = _concordance(validos)
    n = len(validos)
    n0 = n * (n - 1) // 2

    # Empates em X (delta de comprimento identico). Com texto real e raro, mas
    # dois modelos que devolvem a mesma resposta produzem delta zero.
    contagem_x: dict[float, int] = {}
    for delta, _ in validos:
        contagem_x[delta] = contagem_x.get(delta, 0) + 1
    n1 = sum(t * (t - 1) // 2 for t in contagem_x.values())

    contagem_y: dict[int, int] = {}
    for _, y in validos:
        contagem_y[y] = contagem_y.get(y, 0) + 1
    n2 = sum(t * (t - 1) // 2 for t in contagem_y.values())

    denom_b = sqrt((n0 - n1) * (n0 - n2))
    tau_b = (c - d) / denom_b if denom_b > 0 else None

    d_yx = (c - d) / (n0 - n1) if n0 - n1 > 0 else None
    d_xy = (c - d) / (n0 - n2) if n0 - n2 > 0 else None

    # Cliff's delta descartando empates de veredito: a leitura em linguagem
    # natural e P(mais longa vence) − P(mais longa perde), entre nao-empates.
    decididos = [(x, y) for x, y in validos if y != 0]
    cd, dd, _ = _concordance(decididos)
    cliff = (cd - dd) / (cd + dd) if (cd + dd) > 0 else None

    return {
        "tau_b": tau_b,
        "somers_d_yx": d_yx,
        "somers_d_xy": d_xy,
        "cliff_delta_excluding_ties": cliff,
        "n": n,
        "tie_rate": contagem_y.get(0, 0) / n,
        "concordant": c,
        "discordant": d,
        "tied_on_verdict": ty,
    }


def language_invariance(original: list[str], translated: list[str]) -> dict | None:
    """Quantos vereditos viram quando a mesma comparacao muda de idioma.

    A literatura mede 10,7 a 14,4% de inversao, e todos os juizes testados tem
    acuracia maxima em ingles. O corpus deste estudo e integralmente PT-BR,
    entao isto e ameaca de primeira ordem, nao curiosidade (spec §6.5).
    """
    if len(original) != len(translated):
        raise ValueError(
            f"Listas de tamanhos diferentes: {len(original)} e {len(translated)}"
        )
    if not original:
        return None

    viraram = sum(1 for a, b in zip(original, translated) if a != b)
    inversoes = sum(
        1
        for a, b in zip(original, translated)
        if {a, b} == {"a", "b"}  # inversao dura, nao ida-ou-volta de empate
    )
    return {
        "n": len(original),
        "flip_rate": viraram / len(original),
        "hard_inversion_rate": inversoes / len(original),
        "p_value": sign_test(
            sum(1 for a, b in zip(original, translated) if a == "a" and b == "b"),
            sum(1 for a, b in zip(original, translated) if a == "b" and b == "a"),
        ),
    }
