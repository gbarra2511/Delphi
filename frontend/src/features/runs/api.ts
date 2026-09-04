import { json } from "../../shared/lib/http";
import { listarRuns, type RunListing } from "../../shared/lib/runs";
import type { Dicionario } from "../../shared/i18n";

/**
 * Contrato de `arena/runs_api.py`.
 *
 * Note o que NÃO existe aqui: texto de caso, texto gerado, anotação. De
 * `data/` chegam apenas CONTAGENS — a mesma divisão publicável /
 * não-publicável do layout do run, agora no contrato do cliente. O contrato
 * do cliente não pode ser mais permissivo que o do servidor: se um dia ele
 * declarar um campo que a API não serve, alguém vai escrever a tela que o usa
 * e o pedido vai voltar do backend.
 */

/*
 * O inventário mora em `shared/lib/runs` — três telas navegam por ele, e
 * feature não importa de irmã. Reexportado aqui para que quem já importava
 * daqui não precise mudar.
 */
export type { RunStage, RunCounts, RunListing } from "../../shared/lib/runs";

export type Interval = {
  estimate: number;
  ci_low: number;
  ci_high: number;
  confidence: number;
  iterations: number;
  clusters: number;
  /** Pares DECIDIDOS — empate e inconsistente saem da conta da taxa. */
  decided: number;
  /** Pares julgados, decididos ou não. `total - decided` é o que não contou. */
  total: number;
  corrected?: {
    estimate: number | null;
    ci_low: number | null;
    ci_high: number | null;
    usable_iterations: number;
    matrix: Record<string, unknown>;
  };
};

export type ConfusionMatrix = {
  positive: string;
  n: number;
  sensitivity: number | null;
  specificity: number | null;
  informativeness: number | null;
  counts: { tp: number; fn: number; fp: number; tn: number };
};

/**
 * A RESPOSTA, em uma frase — `analysis/decisao.py`.
 *
 * `reasons` são CÓDIGOS, nunca prosa. É a mesma lei do painel de prontidão: uma
 * sentença já montada no servidor não tem como ser traduzida, e o defeito entra
 * pela rede, que é por onde nenhum teste de string olhava. A frase é montada na
 * tela, no idioma ativo.
 *
 * `fraction` é `[numerador, denominador]` — o backend serializa a tupla como
 * lista. Ela existe para dar a ORDEM DE GRANDEZA sem o colchete: `77,7%
 * [65,1–89,0]` é informação para quem sabe lê-lo e ruído para quem não sabe.
 */
export type Decisao = {
  verdict:
    "decisive" | "inconclusive" | "uncalibrated" | "untrustworthy" | "control";
  fraction: [number, number] | null;
  /** A CHAVE do modelo (`b`), não o rótulo. O rótulo legível vem do manifesto. */
  winner: string | null;
  reasons: Array<
    | "quick-mode"
    | "position-bias"
    | "judge-at-chance"
    | "human-disagreement"
    | "no-human-calibration"
  >;
};

/**
 * Uma linha do recorte por categoria — `analysis/por_categoria.py`.
 *
 * `win_rate: null` com `suppressed_reason` preenchido NÃO é falha: é a recusa
 * deliberada de reportar taxa sobre poucos pares decididos. A tela não pode
 * inventar barra nem número para uma linha assim — ela mostra o n e diz que não
 * dá. O `n` acompanha TODA linha, inclusive as que trazem taxa.
 */
export type LinhaDeCategoria = {
  category: string;
  cases: number;
  n_pairs: number;
  n_decided: number;
  clusters: number;
  win_rate: number | null;
  /** Distância do empate, em proporção. Positivo = `positive_model` ganha. */
  delta_vs_null: number | null;
  ci_low: number | null;
  ci_high: number | null;
  /** Prosa em inglês, para o terminal. A tela monta a própria frase. */
  suppressed_reason: string | null;
};

export type PorCategoria = {
  positive_model: string;
  min_decided_pairs: number;
  /** `mixed` é AVISO: metade declara categoria, metade cai no eixo. */
  source: "declared" | "axis" | "mixed";
  unmatched_verdicts: number;
  note: string;
  categories: LinhaDeCategoria[];
};

export type RunReport = {
  run_id: string;
  manifest_git_sha: string;
  manifest_git_dirty: boolean;
  rubric_sha256: string | null;
  preregistration_sha256: string;
  /*
   * OPCIONAIS porque relatório ANTIGO não os tem.
   *
   * `report.json` é imutável: um run analisado antes de `decisao.py` existir
   * continua no disco sem estas chaves, e a tela abre nele. Declará-los
   * obrigatórios faria o `tsc` passar e a página quebrar em runtime no primeiro
   * run velho — o tipo mentiria sobre o que chega pela rede.
   */
  decision?: Decisao | null;
  by_category?: PorCategoria | null;
  primary_endpoint: {
    definition: string;
    positive_model: string;
    observed: number | null;
    bootstrap: Interval | null;
  };
  judge_health: {
    inconsistency: {
      rate: number | null;
      convention: string;
      coverage: number;
      n: number;
      contradictions?: number;
      decisive?: number;
    } | null;
    positional_bias: {
      first_shown_pick: number;
      lift: number;
      favours: string;
      discordant: number;
      decisive: number;
      p_value: number | null;
    } | null;
    verbosity: {
      tau_b: number | null;
      somers_d_yx: number | null;
      cliff_delta_excluding_ties: number | null;
      n: number;
      tie_rate: number;
    } | null;
    order_table: {
      n_aa: number;
      n_bb: number;
      n_ab: number;
      n_ba: number;
      n_ee: number;
      n_mixed: number;
    };
  };
  jury_independence?: {
    pairs: Record<string, number | null>;
    mean: number | null;
    jurors: string[];
    unanimity: number | null;
    units: number;
    discard_rate: Record<string, number>;
  };
  human_calibration: {
    annotators: number;
    alpha: number | null;
    /**
     * Teto da tarefa, POR ANOTADOR — não um número só.
     *
     * `agreement: null` significa que aquela pessoa não teve reteste na fila,
     * o que é diferente de ter tido reteste e discordado de si mesma. A
     * primeira versão deste tipo dizia `number | null` e a tela renderizava o
     * objeto: saía `NaN`.
     */
    ceiling: Record<
      string,
      { retests: number; agreement: number | null }
    > | null;
    judge_kappa: number | null;
    adjudicated?: number;
    overlap_with_judge?: number;
  };
  gold_set: { n: number; confusion_matrix: ConfusionMatrix | null };
  secondary_endpoints: {
    status: string;
    latency: unknown;
    latency_suppressed_reason: string | null;
  };
  null_result_acceptable: boolean;
};

export type RunManifestRaw = {
  run_id: string;
  created_at: string;
  quick: boolean;
  models: {
    key: string;
    label: string;
    ollama_name: string;
    gguf_path: string;
    sha256: string;
    architecture: string | null;
    quantization: string | null;
    chat_template_sha256: string | null;
  }[];
  generation: Record<string, number | null>;
  battery_sha256: string;
  profile_sha256: string;
  contamination: Record<string, unknown>;
  git_sha: string;
  git_dirty: boolean;
  platform: Record<string, string>;
  acceleration: { using_gpu: boolean | null; warning: string | null };
  study_design?: "comparison" | "identity_control";
  ollama_version: string | null;
  rubric_id: string | null;
  rubric_sha256: string | null;
  protocol: Record<string, unknown>;
  jurors: Record<string, unknown>[];
};

export type RunDetail = {
  summary: RunListing;
  manifest: RunManifestRaw;
  /** `null` = a análise não rodou — diferente de "rodou e não achou efeito". */
  report: RunReport | null;
};

export type AnalysisEvent =
  | {
      type: "step";
      name: "analyze";
      argv: string[];
      cost: "none";
    }
  | { type: "line"; step: "analyze"; text: string }
  | {
      type: "done";
      ok: boolean;
      failed_step: "analyze" | null;
      run_id: string;
    };

async function analisarRun(
  runId: string,
  exploratory: boolean,
  onEvent: (event: AnalysisEvent) => void
): Promise<Extract<AnalysisEvent, { type: "done" }>> {
  const response = await fetch("/api/study/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ run_id: runId, exploratory }),
  });
  if (!response.ok || !response.body) {
    const detail = await response.json().catch(() => ({}));
    throw new Error(detail.detail ?? `HTTP ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let doneEvent: Extract<AnalysisEvent, { type: "done" }> | null = null;

  for (;;) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    const frames = buffer.split("\n\n");
    buffer = done ? "" : (frames.pop() ?? "");
    for (const frame of frames) {
      const data = frame
        .split("\n")
        .find((line) => line.startsWith("data: "));
      if (!data) continue;
      const event = JSON.parse(data.slice(6)) as AnalysisEvent;
      onEvent(event);
      if (event.type === "done") doneEvent = event;
    }
    if (done) break;
  }

  if (!doneEvent) throw new Error("Analysis stream ended without a result.");
  return doneEvent;
}

export const runsApi = {
  list: listarRuns,
  get: (runId: string) =>
    json<RunDetail>(`/api/runs/${encodeURIComponent(runId)}`),
  analyze: analisarRun,
};

/* ── Leitura de validade ───────────────────────────────────────────────────
 * Regras de domínio, não de tela. Ficam aqui para que a lista e o detalhe
 * nunca possam discordar sobre se um run sustenta afirmação.
 */

export type Ressalva = {
  status: "invalido" | "degradado";
  rotulo: string;
  porque: string;
};

/**
 * O que impede este run de sustentar uma afirmação, em ordem de gravidade.
 *
 * Espelha as três recusas codificadas em `stages/analyze.py`. Se a análise se
 * recusa a produzir tabela de artigo a partir de um run assim, a tela precisa
 * dizer isso ANTES de a pessoa passar meia hora lendo os números.
 */
export function ressalvas(run: RunListing, t: Dicionario): Ressalva[] {
  const saida: Ressalva[] = [];

  if (run.quick) {
    saida.push({
      status: "invalido",
      rotulo: t.runs.ressalvaRapida,
      porque: t.runs.ressalvaRapidaDica,
    });
  }

  if (run.using_gpu === false) {
    saida.push({
      status: "invalido",
      rotulo: "CPU",
      porque: t.runs.ressalvaCpuDica,
    });
  } else if (run.using_gpu === null) {
    saida.push({
      status: "degradado",
      rotulo: t.runs.ressalvaAceleracao,
      porque: t.runs.ressalvaAceleracaoDica,
    });
  }

  if (run.git_dirty) {
    saida.push({
      status: "degradado",
      rotulo: t.runs.ressalvaArvoreSuja,
      porque: t.runs.ressalvaArvoreSujaDica,
    });
  }

  return saida;
}
