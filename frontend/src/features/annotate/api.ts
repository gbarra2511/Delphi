import { json, asPost } from "../../shared/lib/http";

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
  scores: Record<string, Partial<Record<"first" | "second", number>>>;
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

export type StudyProfile = {
  name: string;
  ok: boolean;
  cases: number;
};

export type QuestionImportResult = {
  ok: true;
  run_id: string;
  questions: number;
  pairs: number;
  quick: true;
};

export type QuestionPreview = {
  questions: number;
  generations: number;
  preview: { id: string; title: string; message: string }[];
};

export const annotateApi = {
  runs: () => json<RunSummary[]>("/api/annotate/runs"),

  profiles: () => json<StudyProfile[]>("/api/profiles"),

  importQuestions: (body: {
    profile: string;
    filename: string;
    content: string;
  }) => json<QuestionImportResult>("/api/study/import-questions", asPost(body)),

  previewQuestions: (body: {
    profile: string;
    filename: string;
    content: string;
  }) => json<QuestionPreview>("/api/study/preview-questions", asPost(body)),

  next: (runId: string, annotator: string) =>
    json<NextAssignment>(
      `/api/annotate/${encodeURIComponent(runId)}/next?annotator=${encodeURIComponent(annotator)}`
    ),

  submit: (runId: string, body: AnnotationPayload) =>
    json<{ ok: boolean }>(
      `/api/annotate/${encodeURIComponent(runId)}/submit`,
      // POST, e não PUT: `POST /api/annotate/{id}/submit`. O helper antigo
      // fixava PUT e este era o único call site que discordava da rota —
      // resultado: 405 e o fluxo de rotulagem inteiro sem gravar nada.
      asPost(body)
    ),

  progress: (runId: string) =>
    json<AnnotationProgress>(
      `/api/annotate/${encodeURIComponent(runId)}/progress`
    ),
};
