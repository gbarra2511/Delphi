"""Estagio de analise: o unico que nao custa nada.

Le o run e produz `report.json`. Nao toca GPU, nao toca API, nao toca rede — e
por isso que o resultado do artigo continua recomputavel meses depois, e por
isso que a reanalise precisa de pre-registro para nao virar teste-ate-achar.

**As tabelas do artigo sao renderizacoes deste arquivo.** Nao existe passo
manual entre o experimento e a tabela; se existisse, seria onde o numero
mudaria sem ninguem notar.

Tres recusas estao codificadas aqui, e as tres sao testadas em vez de confiadas
a disciplina:

- **Run `quick` nao gera tabela de artigo.** Hoje `quick` e uma marcacao de
  validade, nao uma reducao automatica de bateria, swap ou juri; um numero
  saido dali com cara de resultado e pior que numero nenhum.
- **Run em CPU nao reporta latencia.** Em CPU o throughput cai ordens de
  grandeza e o numero mentiria (R3 da v1).
- **Sem pre-registro nao ha relatorio.** O desfecho primario tem que estar
  fixado antes de alguem ver o resultado (spec §8.6).
"""

from __future__ import annotations

from delphi.analysis.agreement import (
    adjudicate,
    cohen_kappa,
    inter_juror_agreement,
    intra_annotator_reliability,
    krippendorff_alpha,
)
from delphi.analysis.bias import (
    STRICT,
    OrderTable,
    inconsistency_rate,
    positional_bias,
    verbosity_correlation,
)
from delphi.analysis.bootstrap import Unit, hierarchical_bootstrap
from delphi.analysis.correction import confusion_matrix, observed_win_rate
from delphi.analysis.decisao import decidir
from delphi.analysis.por_categoria import win_rate_by_category
from delphi.analysis.preregistration import Preregistration
from delphi.protocols.base import PAIR_PROTOCOLS
from delphi.run.store import REPORT_FILE, RunStore

DEFAULT_ITERATIONS = 10_000


class QuickRunRefused(RuntimeError):
    """Tentativa de gerar tabela de artigo a partir de um run do modo rapido."""


class UnsupportedTieHandling(RuntimeError):
    """O plano pediu uma convenção que a estatística ainda não implementa."""


def _units(store: RunStore) -> list[Unit]:
    """Vereditos ancorados no cluster de conversa que os gerou."""
    cluster_de = {c.id: (c.cluster_id or c.id) for c in store.read_cases()}
    return [
        Unit(
            cluster=cluster_de.get(v.case_id, v.case_id),
            case=v.case_id,
            index=v.sample_index,
            outcome=(v.verdict or {}).get("winner", "inconsistente"),
        )
        for v in store.read_verdicts()
    ]


def _order_table(store: RunStore) -> OrderTable:
    """Reconstroi a tabela 3x3 a partir das respostas cruas de cada ordem.

    Vem das `replies`, nao do veredito agregado: o agregado ja colapsou as duas
    ordens, e e justamente a diferenca entre elas que a tabela mede.
    """
    pares: list[tuple[str, str]] = []
    for registro in store.read_verdicts():
        por_ordem: dict[str, str] = {}
        for reply in (registro.verdict or {}).get("replies", []):
            julgamento = reply.get("judgment")
            if not julgamento:
                continue
            ordem = (reply.get("request", {}).get("meta") or {}).get("order")
            if ordem in ("ab", "ba"):
                por_ordem[ordem] = _to_content(julgamento.get("winner", ""), ordem)
        if "ab" in por_ordem and "ba" in por_ordem:
            pares.append((por_ordem["ab"], por_ordem["ba"]))
    return OrderTable.from_pairs(pares)


def _to_content(winner: str, order: str) -> str:
    """Traduz o veredito do espaco do PROMPT para o dos MODELOS.

    Mesma desinversao do protocolo pareado. Repetida aqui de proposito: a
    analise le `replies` cruas, que estao no espaco do prompt, e herdar o
    veredito ja traduzido perderia a informacao de ordem que a tabela precisa.
    """
    w = (winner or "").strip().lower()
    if w not in ("a", "b"):
        return "empate" if w in ("empate", "tie", "draw") else w
    if order == "ab":
        return w
    return "b" if w == "a" else "a"


def _verbosity(store: RunStore) -> dict | None:
    """Diferenca de comprimento contra veredito, por par julgado."""
    textos: dict[tuple[str, int, str], str] = {
        (s.case_id, s.index, s.model_key): s.text for s in store.read_samples()
    }
    observacoes: list[tuple[float, str]] = []
    for v in store.read_verdicts():
        a = textos.get((v.case_id, v.sample_index, "a"))
        b = textos.get((v.case_id, v.sample_index, "b"))
        if a is None or b is None:
            continue
        observacoes.append((float(len(a) - len(b)), (v.verdict or {}).get("winner", "")))
    return verbosity_correlation(observacoes)


def _vereditos_de_par(store) -> dict[tuple[str, int], str | None]:
    """O vencedor de cada par, por unidade — **so dos protocolos de preferencia**.

    O filtro nao e detalhe. `verdicts.jsonl` e um arquivo so, e `delphi label`
    grava ali os vereditos PONTUAIS de suficiencia, com a mesma chave
    `(case_id, sample_index)` e `winner` em `{suficiente, insuficiente,
    ambiguo}`.

    Num run que rodou `judge` E `label` — o pipeline de roteamento que a
    plataforma suporta — este dicionario ficava com o ULTIMO veredito lido,
    tipicamente o pontual. O kappa do juiz passava a comparar `suficiente`
    contra `a` e colapsava, e a matriz de confusao do gold set junto.

    O pior do defeito era a direcao: o relatorio dizia que o JUIZ e pessimo,
    quando o que houve foi mistura de vocabulario. Ninguem desconfia de um numero
    ruim que confirma a suspeita que ja se tinha.
    """
    return {
        (v.case_id, v.sample_index): (v.verdict or {}).get("winner")
        for v in store.read_verdicts()
        if v.protocol in PAIR_PROTOCOLS
    }


def _human_agreement(store: RunStore) -> dict:
    """alpha entre anotadores, teto do reteste, e kappa do juiz contra consenso.

    A ordem importa e esta codificada: alpha sobre rotulos INDEPENDENTES,
    depois a adjudicacao. Inverter destruiria a medida de independencia
    (spec §7.4).
    """
    anotacoes = store.read_annotations()
    if not anotacoes:
        return {"annotators": 0, "alpha": None, "ceiling": None, "judge_kappa": None}

    # 1. alpha, ANTES de qualquer adjudicacao.
    ratings: dict[str, dict[str, str]] = {}
    for a in anotacoes:
        if a.is_retest:
            continue
        ratings.setdefault(f"{a.case_id}:{a.sample_index}", {})[a.annotator] = a.winner
    alpha = krippendorff_alpha(ratings)

    # 2. teto, do reteste.
    teto = intra_annotator_reliability(anotacoes)

    # 3. consenso adjudicado, e so entao o kappa do juiz contra ele.
    consenso = adjudicate(anotacoes)
    vereditos = _vereditos_de_par(store)
    comuns = sorted(set(consenso) & set(vereditos))
    kappa = (
        cohen_kappa([vereditos[u] for u in comuns], [consenso[u] for u in comuns])
        if comuns
        else None
    )

    return {
        "annotators": len({a.annotator for a in anotacoes}),
        "alpha": alpha,
        "ceiling": teto,
        "judge_kappa": kappa,
        "adjudicated": len(consenso),
        "overlap_with_judge": len(comuns),
    }


def analyze(
    store: RunStore,
    preregistration: Preregistration,
    *,
    seed: int,
    iterations: int = DEFAULT_ITERATIONS,
    inconsistency_convention: str = STRICT,
    positive: str = "b",
) -> dict:
    """Produz o relatorio. Nao escreve — quem escreve e `write_report`."""
    manifesto = store.read_manifest()
    if preregistration.tie_handling != "excluir":
        raise UnsupportedTieHandling(
            "Only tie_handling='excluir' is implemented. Refusing to ignore "
            f"the preregistered value {preregistration.tie_handling!r}."
        )
    if manifesto.quick:
        raise QuickRunRefused(
            f"Run '{manifesto.run_id}' was marked as quick mode and does not "
            "support a paper table. Run a publishable battery."
        )

    unidades = _units(store)
    tabela = _order_table(store)

    # Gold set: pares em que juiz e consenso humano coexistem.
    anotacoes = store.read_annotations()
    consenso = adjudicate(anotacoes) if anotacoes else {}
    vereditos = _vereditos_de_par(store)
    gold = [
        (vereditos[u], consenso[u]) for u in sorted(set(consenso) & set(vereditos))
    ]

    primario = hierarchical_bootstrap(
        unidades,
        positive=positive,
        iterations=iterations,
        seed=seed,
        gold=gold or None,
    )

    # `None` e "nao medido", `False` e "rodou em CPU". Sao razoes diferentes
    # para suprimir latencia, e confundi-las esconde qual das duas aconteceu.
    aceleracao = (manifesto.acceleration or {}).get("using_gpu")
    usando_gpu = aceleracao is True

    # Icado para fora do dicionario: `decision` precisa do kappa, e chamar
    # `_human_agreement` duas vezes releria as anotacoes e a adjudicacao inteiras
    # so para pegar um numero que ja estava calculado.
    calibracao = _human_agreement(store)

    return {
        "run_id": manifesto.run_id,
        "manifest_git_sha": manifesto.git_sha,
        "manifest_git_dirty": manifesto.git_dirty,
        "rubric_sha256": manifesto.rubric_sha256,
        "preregistration_sha256": preregistration.sha256,
        # A RESPOSTA, em uma frase — e o unico bloco que quem foi decidir precisa
        # ler. O resto do relatorio continua inteiro e vira auditoria, que e para
        # quem foi conferir.
        #
        # Nao recalcula nada: le o intervalo que o bootstrap ja produziu e a
        # saude do juiz que os diagnosticos ja produziram. Uma segunda conta
        # divergiria da primeira algum dia, e a divergencia apareceria como a
        # tela afirmando o contrario do relatorio.
        "decision": decidir(
            bootstrap=primario,
            positive_model=positive,
            other_model=next(
                (m.key for m in manifesto.models if m.key != positive), None
            ),
            quick=manifesto.quick,
            positional_bias=positional_bias(tabela),
            judge_kappa=calibracao.get("judge_kappa"),
            human_alpha=calibracao.get("alpha"),
            study_design=manifesto.study_design,
        ).to_dict(),
        "primary_endpoint": {
            "definition": preregistration.primary_endpoint,
            "positive_model": positive,
            "observed": observed_win_rate(vereditos, positive=positive),
            "bootstrap": primario,
        },
        # ONDE o modelo ganha e onde perde. Nao e um segundo desfecho: e o
        # MESMO desfecho fatiado pelo recorte que a bateria declarou. Fica logo
        # abaixo do primario de proposito — ler "77,7%" sem saber que a queda
        # esta toda em prompt injection e o modo mais facil de terminar o
        # estudo sem saber o que consertar. As linhas trazem o n e a recusa de
        # reportar taxa sobre poucos pares; ver `analysis/por_categoria.py`.
        "by_category": win_rate_by_category(
            store.read_verdicts(),
            store.read_cases(),
            positive=positive,
            seed=seed,
            iterations=iterations,
        ),
        "judge_health": {
            "inconsistency": inconsistency_rate(tabela, inconsistency_convention),
            "positional_bias": positional_bias(tabela),
            "verbosity": _verbosity(store),
            "order_table": {
                "n_aa": tabela.n_aa, "n_bb": tabela.n_bb, "n_ab": tabela.n_ab,
                "n_ba": tabela.n_ba, "n_ee": tabela.n_ee, "n_mixed": tabela.n_mixed,
            },
        },
        # A concordancia entre JURADOS, que e outra pergunta que a
        # `human_calibration`. La se mede o quanto o juiz erra contra o humano;
        # aqui, se os jurados sao INDEPENDENTES entre si. Um painel correlacionado
        # produz kappa humano bom e informacao muito menor do que o tamanho dele
        # sugere — e nada no relatorio dizia isso.
        "jury_independence": inter_juror_agreement(
            [v.to_dict() for v in store.read_verdicts()]
        ),
        "human_calibration": calibracao,
        "gold_set": {
            "n": len(gold),
            "confusion_matrix": (
                confusion_matrix(
                    {i: j for i, (j, _) in enumerate(gold)},
                    {i: h for i, (_, h) in enumerate(gold)},
                    positive=positive,
                )
                if gold
                else None
            ),
        },
        "secondary_endpoints": {
            "status": "exploratorio",
            "note": (
                "There is exactly one primary endpoint (spec §8.6). A single "
                "endpoint needs no correction for multiple comparisons, and that is "
                "more honest than correcting after the fact. Everything here is "
                "exploratory."
            ),
            "latency": (
                None
                if not usando_gpu
                else {"note": "medir a partir de samples[].timings"}
            ),
            "latency_suppressed_reason": _latency_reason(aceleracao),
        },
        "null_result_acceptable": preregistration.null_result_acceptable,
    }


def _latency_reason(aceleracao) -> str | None:
    """Por que a latencia foi suprimida — ou `None` se nao foi."""
    if aceleracao is True:
        return None
    if aceleracao is False:
        return (
            "Run executado em CPU. O throughput cai ordens de grandeza e qualquer "
            "numero de latencia mentiria (R3)."
        )
    return (
        "Acceleration was not determined for this run. Latency without knowing "
        "whether a GPU was used is comparable to nothing."
    )


def write_report(store: RunStore, report: dict) -> None:
    """Grava na RAIZ do run, nao em `data/`: o relatorio e publicavel."""
    import json

    (store.root / REPORT_FILE).write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
