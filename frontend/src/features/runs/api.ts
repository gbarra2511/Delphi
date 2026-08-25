import { json } from "../../shared/lib/http";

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

export type RunStage = "frozen" | "generated" | "judged" | "analyzed";

export type RunCounts = {
  cases: number;
  samples: number;
  verdicts: number;
  annotations: number;
  decisions: number;
};

export type RunListing = {
  run_id: string;
  created_at: string;
  finished_at: string | null;
  quick: boolean;
  git_sha: string;
  git_dirty: boolean;
  /** `null` = aceleração não medida, que NÃO é o mesmo que "rodou em CPU". */
  using_gpu: boolean | null;
  models: { key: string; label: string; quantization: string | null }[];
  rubric_id: string | null;
  jurors: number;
  counts: RunCounts;
  has_report: boolean;
  stage: RunStage;
};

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

export type RunReport = {
  run_id: string;
  manifest_git_sha: string;
  manifest_git_dirty: boolean;
  rubric_sha256: string | null;
  preregistration_sha256: string;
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

export const runsApi = {
  list: () => json<RunListing[]>("/api/runs"),
  get: (runId: string) =>
    json<RunDetail>(`/api/runs/${encodeURIComponent(runId)}`),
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
export function ressalvas(run: RunListing): Ressalva[] {
  const saida: Ressalva[] = [];

  if (run.quick) {
    saida.push({
      status: "invalido",
      rotulo: "modo rápido",
      porque:
        "Rodou em ordem única e sem júri. A análise se recusa a produzir tabela " +
        "de artigo a partir dele — um número saído daqui com cara de resultado " +
        "é pior que número nenhum.",
    });
  }

  if (run.using_gpu === false) {
    saida.push({
      status: "invalido",
      rotulo: "CPU",
      porque:
        "Em CPU o throughput cai ordens de grandeza. Os desfechos de latência " +
        "ficam suprimidos, porque qualquer número deles mentiria.",
    });
  } else if (run.using_gpu === null) {
    saida.push({
      status: "degradado",
      rotulo: "aceleração não medida",
      porque:
        "Não se sabe se houve GPU neste run. Latência sem isso não é comparável " +
        "com nada — que é uma razão diferente de ter rodado em CPU.",
    });
  }

  if (run.git_dirty) {
    saida.push({
      status: "degradado",
      rotulo: "árvore suja",
      porque:
        "Havia mudança não commitada quando o run foi gerado. O SHA do " +
        "manifesto não reconstrói o código que produziu estes números.",
    });
  }

  return saida;
}
