import { json } from "./http";

/**
 * O INVENTÁRIO de rodadas — não o relatório delas.
 *
 * Subiu para `shared/` quando a terceira tela passou a precisar: rodadas,
 * roteamento e o onboarding navegam todos pela mesma lista, e uma feature não
 * pode importar da irmã. O relatório continua em `features/runs/api.ts`, onde
 * é usado por uma feature só.
 *
 * A divisão não é arbitrária: `RunListing` responde "o que existe e em que
 * estágio", que é pergunta de navegação; `RunReport` responde "qual foi o
 * resultado", que é pergunta de uma tela.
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
  /** Sem comparação contra IDs de treino, a rodada é exploratória. */
  contamination_checked: boolean;
  models: { key: string; label: string; quantization: string | null }[];
  rubric_id: string | null;
  jurors: number;
  counts: RunCounts;
  has_report: boolean;
  /** Só resultados válidos entram no filtro Publicável; `null` cobre legado. */
  decision_verdict:
    | "decisive"
    | "inconclusive"
    | "uncalibrated"
    | "untrustworthy"
    | "control"
    | null;
  /**
   * A curva de deferral existe.
   *
   * Fora de `stage` de propósito: roteamento é um eixo INDEPENDENTE do
   * pipeline principal — uma rodada pode ter relatório e não ter curva, e
   * vice-versa.
   */
  has_deferral: boolean;
  stage: RunStage;
};

/**
 * Rodadas criadas por `scripts/demo_run.py` são material de interface, não
 * evidência do estudo. O prefixo faz parte do contrato público daquele script
 * e permite separá-las sem apagar dados nem inventar estado no navegador.
 */
export function runDeDemonstracao(run: Pick<RunListing, "run_id">): boolean {
  return run.run_id.includes("--demo-");
}

export const listarRuns = () => json<RunListing[]>("/api/runs");
