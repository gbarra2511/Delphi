"""Concordancia: entre anotadores, do anotador consigo mesmo, e juiz x humano.

Tres numeros saem daqui e cada um responde uma pergunta diferente:

- **alpha de Krippendorff** entre os anotadores — a rubrica e operacionalizavel?
- **confiabilidade intra-anotador**, do reteste — a tarefa tem TETO? E o numero
  que decide a leitura de todo o resto: um kappa juiz-humano de 0,6 significa
  juiz ruim ou tarefa ambigua? Sem o teto, as duas hipoteses sao
  indistinguiveis e o revisor assume a desfavoravel.
- **kappa de Cohen** contra o consenso adjudicado — quanto o juiz erra.

**Nada de dependencia nova.** `scipy` seriam 100 MB para tres formulas cujo
denominador cabe em dez linhas — e cujo comportamento em caso degenerado a
gente precisa controlar de perto.

Regra que atravessa o modulo: **degenerado devolve `None`, nunca `0.0`.** Kappa
e indefinido quando nao ha variacao esperada; devolver zero mentiria "nenhuma
concordancia" onde o correto e "nao calculavel".
"""

from __future__ import annotations

from collections import Counter
from itertools import combinations, permutations

#: Uma unidade precisa de ao menos dois julgamentos para informar concordancia.
MIN_RATINGS_PER_UNIT = 2


def cohen_kappa(a: list[str], b: list[str]) -> float | None:
    """Concordancia entre DOIS avaliadores sobre os mesmos itens.

        kappa = (p_o - p_e) / (1 - p_e)

    Devolve `None` quando `p_e == 1` — o que acontece quando os dois usaram uma
    categoria so. Ali nao ha o que corrigir por acaso, e qualquer numero seria
    invencao.
    """
    if len(a) != len(b):
        raise ValueError(f"Listas de tamanhos diferentes: {len(a)} e {len(b)}")
    n = len(a)
    if n == 0:
        return None

    p_o = sum(1 for x, y in zip(a, b) if x == y) / n

    contagem_a, contagem_b = Counter(a), Counter(b)
    categorias = set(contagem_a) | set(contagem_b)
    p_e = sum((contagem_a[c] / n) * (contagem_b[c] / n) for c in categorias)

    if abs(1.0 - p_e) < 1e-12:
        return None
    return (p_o - p_e) / (1.0 - p_e)


def krippendorff_alpha(ratings: dict[str, dict[str, str]]) -> float | None:
    """Alpha nominal, N avaliadores, faltantes permitidos.

    `ratings` e `{unidade: {avaliador: categoria}}`. Unidades com menos de dois
    julgamentos sao DESCARTADAS — nao contribuem informacao sobre concordancia,
    e inclui-las como acordo perfeito inflaria o alpha.

        alpha = 1 - D_o / D_e

    com a matriz de coincidencia contando, por unidade, todos os pares
    ORDENADOS de julgamentos, cada um pesado por `1/(m_u - 1)`. O peso e o que
    faz unidades com muitos avaliadores nao dominarem a conta.

    Devolve `None` quando `D_e == 0` — todo mundo usou a mesma categoria, entao
    nao ha desacordo possivel e nao ha o que medir.
    """
    coincidencias: Counter = Counter()

    for julgamentos in ratings.values():
        valores = [v for v in julgamentos.values() if v is not None]
        m = len(valores)
        if m < MIN_RATINGS_PER_UNIT:
            continue
        peso = 1.0 / (m - 1)
        for c, k in permutations(valores, 2):
            coincidencias[(c, k)] += peso

    if not coincidencias:
        return None

    categorias = sorted({c for par in coincidencias for c in par})
    marginais = {
        c: sum(coincidencias[(c, k)] for k in categorias) for c in categorias
    }
    n = sum(marginais.values())
    if n < 2:
        return None

    desacordo_observado = sum(v for (c, k), v in coincidencias.items() if c != k)
    desacordo_esperado = sum(
        marginais[c] * marginais[k] for c in categorias for k in categorias if c != k
    )

    if desacordo_esperado == 0:
        return None

    # alpha = 1 - (D_o / D_e), com D_o = obs/n e D_e = esp/(n(n-1)).
    # A razao simplifica para (n-1) * obs / esp.
    return 1.0 - (n - 1) * desacordo_observado / desacordo_esperado


def intra_annotator_reliability(annotations: list) -> dict:
    """O TETO da tarefa, medido pelo reteste cego (spec §7.3).

    Compara o rotulo original com o do reteste, por anotador. Devolve a fracao
    de coincidencia e a contagem — nao um kappa, porque com ~15 pares por
    pessoa o kappa teria intervalo largo demais para significar coisa alguma.

    Nenhum juiz pode ser cobrado acima deste numero.
    """
    por_anotador: dict[str, dict[tuple[str, int], list]] = {}
    for a in annotations:
        chave = (a.case_id, a.sample_index)
        por_anotador.setdefault(a.annotator, {}).setdefault(chave, []).append(a)

    saida: dict[str, dict] = {}
    for anotador, itens in por_anotador.items():
        pares = [v for v in itens.values() if len(v) >= 2]
        if not pares:
            saida[anotador] = {"retests": 0, "agreement": None}
            continue
        iguais = sum(1 for v in pares if v[0].winner == v[1].winner)
        saida[anotador] = {
            "retests": len(pares),
            "agreement": iguais / len(pares),
        }
    return saida


def adjudicate(annotations: list) -> dict[tuple[str, int], str]:
    """Consenso entre anotadores. **Rodar DEPOIS de computar o alpha.**

    A ordem da spec §7.4 nao e intercambiavel: alpha mede independencia, e
    adjudicar antes destroi a medida. O rotulo adjudicado e que vira verdade
    fundamental da matriz de confusao.

    Onde ha desacordo genuino, a unidade fica FORA em vez de receber um
    desempate automatico — desempate por regra colocaria ruido de anotacao
    dentro da correcao do juiz, que e exatamente o que a §7.4 quer evitar. Os
    itens excluidos sao para a sessao conjunta de adjudicacao humana.
    """
    por_unidade: dict[tuple[str, int], list[tuple[str, str]]] = {}
    for a in annotations:
        if a.is_retest:
            continue  # reteste mede o anotador, nao a unidade
        por_unidade.setdefault((a.case_id, a.sample_index), []).append(
            (a.annotator, a.winner)
        )

    consenso: dict[tuple[str, int], str] = {}
    for chave, registros in por_unidade.items():
        por_anotador = {anotador: voto for anotador, voto in registros}
        votos = set(por_anotador.values())
        if len(por_anotador) >= 2 and len(votos) == 1:
            consenso[chave] = next(iter(votos))
    return consenso


def disagreements(annotations: list) -> list[tuple[str, int]]:
    """As unidades que precisam da sessao conjunta de adjudicacao."""
    por_unidade: dict[tuple[str, int], set] = {}
    for a in annotations:
        if a.is_retest:
            continue
        por_unidade.setdefault((a.case_id, a.sample_index), set()).add(a.winner)
    return sorted(k for k, v in por_unidade.items() if len(v) > 1)


def inter_juror_agreement(verdicts: list[dict]) -> dict:
    """Kappa PAR A PAR entre jurados, ao longo da bateria.

    Responde a pergunta que `juror_agreement` nao responde. Aquele numero e a
    fracao que votou com a maioria em UM par, e tres jurados que sempre
    concordam produzem `1.0` nele — exatamente o mesmo valor de tres jurados
    independentes que concordaram naquele par. Por par, as duas situacoes sao
    indistinguiveis.

    A distincao so aparece na BATERIA, e ela decide como ler o resto do
    relatorio: quando jurados erram de forma correlacionada, a acuracia do painel
    fica bem abaixo do que votacao independente daria — somar jurado deixa de
    somar sinal. Um painel de tres com kappa mutuo de 0,95 e, para efeito de
    informacao, perto de um jurado com a conta tripla.

    A diversidade de FAMILIA e o ingrediente ativo de um painel, e ate aqui ela
    era presumida pela escolha dos assentos. Com esta matriz ela passa a ser
    verificada.

    ## `unanimity` existe porque kappa cala justamente no pior caso

    Kappa e indefinido quando nao ha variacao esperada, e jurados que SEMPRE
    votam igual caem exatamente ali: todos os pares saem `None`. Lido sozinho,
    isso parece "sem dado" — quando na verdade e o sinal mais forte de
    correlacao que existe, o painel inteiro se comportando como um jurado so.
    Devolver so kappa transformaria o pior caso no mais silencioso.

    `unanimity` e a fracao dos pares julgados em que todos os jurados que
    votaram votaram igual. Ela nao substitui kappa — nao corrige acaso —, mas ela
    FALA onde kappa cala.

    Devolve `{"pairs": {"a|b": kappa}, "mean": float | None, "jurors": [...],
    "unanimity": float | None, "units": int}`. Kappa degenerado permanece `None`
    e NAO entra na media — a regra do modulo.
    """
    votos: dict[str, dict[tuple, str]] = {}
    excluido: Counter[str] = Counter()
    julgados = 0

    for registro in verdicts:
        veredito = registro.get("verdict") or {}
        por_jurado = veredito.get("juror_votes") or {}
        # Excluidos sao contados MESMO quando ninguem votou: um par em que o
        # painel inteiro se perdeu e justamente o que nao pode sumir da conta.
        for chave in veredito.get("excluded_jurors") or []:
            excluido[chave] += 1
        if veredito.get("excluded_jurors") or por_jurado:
            julgados += 1
        if not por_jurado:
            continue
        # A unidade e o PAR julgado, igual ao resto da analise: parear por
        # indice diferente misturaria variancia de geracao com diferenca entre
        # modelos.
        unidade = (registro.get("case_id"), registro.get("sample_index"))
        for chave, voto in por_jurado.items():
            votos.setdefault(chave, {})[unidade] = voto

    jurados = sorted(votos)
    unidades = sorted({u for por_unidade in votos.values() for u in por_unidade})

    descartes = _taxa_de_descarte(excluido, julgados, set(jurados) | set(excluido))

    if len(jurados) < 2:
        # Um jurado nao tem com quem concordar. `None` e nao `0.0`, pela regra
        # do modulo: zero afirmaria discordancia que nao foi medida.
        return {
            "pairs": {},
            "mean": None,
            "jurors": jurados,
            "unanimity": None,
            "units": len(unidades),
            "discard_rate": descartes,
        }

    pares: dict[str, float | None] = {}
    for primeiro, segundo in combinations(jurados, 2):
        # SO as unidades que os dois julgaram. Um jurado excluido num par nao
        # votou ali, e completar o buraco com qualquer coisa inventaria
        # concordancia ou discordancia.
        comuns = sorted(set(votos[primeiro]) & set(votos[segundo]))
        pares[f"{primeiro}|{segundo}"] = (
            cohen_kappa(
                [votos[primeiro][u] for u in comuns],
                [votos[segundo][u] for u in comuns],
            )
            if len(comuns) >= MIN_RATINGS_PER_UNIT
            else None
        )

    # Unanime = todos os que votaram naquela unidade votaram igual. So conta
    # unidade com dois ou mais votos: com um voto so nao ha unanimidade a
    # observar, e inclui-la inflaria o numero com nao-evidencia.
    com_painel = [
        u
        for u in unidades
        if sum(1 for j in jurados if u in votos[j]) >= MIN_RATINGS_PER_UNIT
    ]
    unanimes = sum(
        1
        for u in com_painel
        if len({votos[j][u] for j in jurados if u in votos[j]}) == 1
    )

    calculaveis = [k for k in pares.values() if k is not None]
    return {
        "pairs": pares,
        "mean": sum(calculaveis) / len(calculaveis) if calculaveis else None,
        "jurors": jurados,
        "unanimity": (unanimes / len(com_painel)) if com_painel else None,
        "units": len(com_painel),
        "discard_rate": descartes,
    }


def _taxa_de_descarte(
    excluido: Counter, julgados: int, todos: set[str]
) -> dict[str, float]:
    """Com que frequencia CADA jurado foi descartado por inconsistencia.

    `abstentions` no veredito e uma soma: um jurado que falha em 30% da bateria
    desaparece dentro dela, e o relatorio mostra um painel de tres que na pratica
    julgou com dois em boa parte dos pares.

    Voto malformado ja nao virava nota — `_voto` devolve `None` para abstencao e
    para vencedor fora do vocabulario, e o jurado sai do quorum. O que faltava
    era isso ficar VISIVEL por assento, porque a decisao que ele informa e trocar
    o modelo daquele assento, e ninguem troca o que nao ve.
    """
    if julgados <= 0:
        return {}
    return {chave: excluido.get(chave, 0) / julgados for chave in sorted(todos)}
