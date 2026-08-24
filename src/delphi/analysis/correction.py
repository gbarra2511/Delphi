"""Correcao do erro do juiz.

Reportar a taxa de vitoria crua como qualidade do modelo e erro metodologico
com correcao conhecida. O juiz e um **instrumento com erro mensuravel**: mede-se
a acuracia dele no gold set, monta-se a matriz de confusao, e corrige-se a
estimativa observada (familia Rogan-Gladen).

Reporta-se **cru e corrigido, lado a lado**. A distancia entre os dois e o
tamanho do erro que o juiz estava introduzindo — e e informacao, nao ruido.

## O que esta implementado, e o que nao esta

A correcao aqui e **binaria**: "B venceu" contra "B nao venceu", entre os pares
DECIDIDOS. O desfecho primario da spec §8.6 e exatamente essa quantidade, entao
a reducao nao perde nada do que se quer afirmar.

Inverter a matriz 3x3 completa (a / b / empate) daria as tres taxas de uma vez,
mas o gold set de ~100 pares nao sustenta nove parametros — os erros-padrao das
celulas de empate ficariam maiores que as proprias celulas. Com mais anotacao,
e a evolucao natural deste modulo.
"""

from __future__ import annotations

#: Abaixo disto o denominador da correcao esta perto demais de zero para a
#: estimativa significar alguma coisa. Nao e um limiar estatistico consagrado:
#: e o ponto em que a correcao amplifica o ruido do gold set mais do que
#: remove o vies do juiz.
MIN_INFORMATIVENESS = 0.05


def confusion_matrix(
    judge_labels: dict,
    human_labels: dict,
    *,
    positive: str = "b",
    weights: dict | None = None,
    strata_of: dict | None = None,
) -> dict | None:
    """Sensibilidade e especificidade do juiz contra o consenso humano.

    `judge_labels` e `human_labels` sao `{(case_id, sample_index): rotulo}`.
    So as unidades presentes NOS DOIS entram.

    `weights` mapeia estrato -> peso na POPULACAO, e `strata_of` diz o estrato
    de cada unidade. Reponderar e obrigatorio, nao refinamento: o gold set e
    estratificado por dissimilaridade e enriquecido em pares dificeis de
    proposito (spec §7.5), entao a acuracia crua dele SUBESTIMA a acuracia do
    juiz na bateria.

    Devolve `None` quando nao ha unidade comum, ou quando falta uma das duas
    classes — sem exemplo negativo nao ha especificidade a estimar.
    """
    comuns = sorted(set(judge_labels) & set(human_labels))
    if not comuns:
        return None

    def peso(unidade) -> float:
        if not weights or not strata_of:
            return 1.0
        return float(weights.get(str(strata_of.get(unidade)), 1.0))

    vp = fn = fp = vn = 0.0
    for u in comuns:
        w = peso(u)
        humano_positivo = human_labels[u] == positive
        juiz_positivo = judge_labels[u] == positive
        if humano_positivo and juiz_positivo:
            vp += w
        elif humano_positivo:
            fn += w
        elif juiz_positivo:
            fp += w
        else:
            vn += w

    positivos, negativos = vp + fn, fp + vn
    if positivos == 0 or negativos == 0:
        # Sem uma das classes, sensibilidade ou especificidade fica indefinida.
        # Devolver 1.0 por conveniencia produziria uma correcao inventada.
        return None

    sensibilidade = vp / positivos
    especificidade = vn / negativos
    return {
        "positive": positive,
        "n": len(comuns),
        "sensitivity": sensibilidade,
        "specificity": especificidade,
        "informativeness": sensibilidade + especificidade - 1.0,
        "counts": {"tp": vp, "fn": fn, "fp": fp, "tn": vn},
        "weighted": bool(weights and strata_of),
    }


def correct_win_rate(observed: float, matrix: dict | None) -> float | None:
    """Aplica Rogan-Gladen a uma taxa observada.

        corrigida = (observada + especificidade - 1) / (sensibilidade + especificidade - 1)

    Devolve `None` em dois casos, e os dois merecem devolver nada em vez de um
    numero:

    - **Sem matriz** — nao ha calibracao, entao nao ha correcao.
    - **Juiz pouco informativo** (`sensibilidade + especificidade - 1` perto de
      zero) — o denominador cruza zero, a estimativa explode ou inverte de
      sinal, e um numero ali seria pior que a ausencia dele. Um juiz que nao
      distingue as classes nao pode ser corrigido; precisa ser trocado.

    O resultado e grampeado em [0, 1]: a correcao pode extrapolar por ruido
    amostral, e uma taxa de vitoria de 1,04 nao existe.
    """
    if matrix is None:
        return None

    informatividade = matrix["informativeness"]
    if abs(informatividade) < MIN_INFORMATIVENESS:
        return None

    corrigida = (observed + matrix["specificity"] - 1.0) / informatividade
    return min(1.0, max(0.0, corrigida))


def observed_win_rate(verdict_labels: dict, *, positive: str = "b") -> float | None:
    """Fracao de vitorias de `positive` entre os pares DECIDIDOS.

    Empates e inconsistencias saem do denominador — a §8.5 decidiu isso antes
    de rodar, e a contagem de exclusoes vai no relatorio de saude do juiz, nao
    aqui.
    """
    decididos = [v for v in verdict_labels.values() if v in ("a", "b")]
    if not decididos:
        return None
    return sum(1 for v in decididos if v == positive) / len(decididos)
