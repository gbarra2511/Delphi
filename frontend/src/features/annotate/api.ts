import { json, asJson } from "../../shared/lib/http";

/**
 * Contrato de `arena/annotation_api.py`.
 *
 * Note o que NÃO existe nestes tipos: chave de modelo, veredito do juiz, marca
 * de reteste. A tela fala em "primeira" e "segunda" porque é o que a pessoa
 * vê; a tradução para modelo acontece no servidor.
 *
 * Isso não é conveniência de nomenclatura — é o cegamento. Se `Assignment`
 * declarasse `model_key`, alguém acabaria exibindo, e o rótulo humano passaria
 * a medir preferência prévia em vez de qualidade.
 */

export type Assignment = {
  assignment_id: string;
  message: string;
  first: string;
  second: string;
  criteria: string[];
};

export type NextAssignment =
  | { done: true; completed: number; total: number }
  | { done: false; completed: number; total: number; assignment: Assignment };

export type ScreenWinner = "first" | "second" | "empate";
export type Confidence = "baixa" | "media" | "alta";

export type AnnotationPayload = {
  assignment_id: string;
  winner: ScreenWinner;
  scores: Record<string, { first: number; second: number }>;
  confidence: Confidence;
  note?: string | null;
};

export type RunSummary = {
  run_id: string;
  created_at: string;
  pairs: number;
  quick: boolean;
};

export type AnnotationProgress = {
  annotators: { annotator: string; completed: number; total: number }[];
};

export const annotateApi = {
  runs: () => json<RunSummary[]>("/api/annotate/runs"),

  next: (runId: string, annotator: string) =>
    json<NextAssignment>(
      `/api/annotate/${encodeURIComponent(runId)}/next?annotator=${encodeURIComponent(annotator)}`
    ),

  submit: (runId: string, body: AnnotationPayload) =>
    json<{ ok: boolean }>(
      `/api/annotate/${encodeURIComponent(runId)}/submit`,
      asJson(body)
    ),

  progress: (runId: string) =>
    json<AnnotationProgress>(
      `/api/annotate/${encodeURIComponent(runId)}/progress`
    ),
};
