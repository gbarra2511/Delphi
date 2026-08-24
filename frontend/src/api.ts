/* Contratos da API. Espelham os dataclasses do backend. */

export type ModelInfo = {
  key: string;
  label: string;
  ollama_name: string;
};

export type Config = {
  temperature: number;
  top_p: number;
  top_k: number;
  num_ctx: number;
  system_prompt: string;
  /** `null` = aleatória a cada turno. Fixar é o que permite repetir um teste. */
  seed: number | null;
};

export type Timings = {
  ttft_ms: number;
  prompt_tokens: number;
  tokens_generated: number;
  generation_ms: number;
  total_ms: number;
  tokens_per_second: number;
};

export type Tool = {
  name: string;
  description: string;
  parameters: Record<string, unknown>;
  mock_result: Record<string, unknown>;
  enabled: boolean;
};

export type Scenario = {
  id: string;
  title: string;
  message: string;
  history: ChatMessage[];
};

export type ChatMessage = { role: "user" | "assistant"; content: string };

export type StreamEvent =
  | { type: "token"; model: string; text: string }
  | { type: "tool_call"; model: string; tool: string; arguments: Record<string, unknown> }
  | { type: "tool_result"; model: string; tool: string; result: Record<string, unknown> }
  | { type: "done"; model: string; timings: Timings }
  | { type: "error"; model: string; message: string };

async function json<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, init);
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({ detail: resp.statusText }));
    throw new Error(body.detail ?? "Falha na requisicao.");
  }
  return resp.json() as Promise<T>;
}

const asJson = (body: unknown): RequestInit => ({
  method: "PUT",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});


/* ── Anotacao humana ──────────────────────────────────────────────────────
 * Note o que NAO existe nestes tipos: chave de modelo, veredito do juiz,
 * marca de reteste. A tela fala em "primeira" e "segunda" porque e o que a
 * pessoa ve; a traducao para modelo acontece no servidor.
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

export const api = {
  models: () => json<ModelInfo[]>("/api/models"),
  config: () => json<Config>("/api/config"),
  battery: () => json<BatteryInfo>("/api/eval/battery"),
  previewJudge: () => json<JudgePreview>("/api/eval/preview-judge", { method: "POST" }),
  updateConfig: (patch: Partial<Config>) => json<Config>("/api/config", asJson(patch)),
  health: () => json<{ using_gpu: boolean | null; warning: string | null }>("/api/health"),
  tools: () => json<Tool[]>("/api/tools"),
  scenarios: () => json<Scenario[]>("/api/scenarios"),

  toggleTool: (name: string, enabled: boolean) =>
    json(`/api/tools/${encodeURIComponent(name)}/toggle`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled }),
    }),

  upsertTool: (
    name: string,
    body: { description: string; parameters: unknown; mock_result: unknown }
  ) => json(`/api/tools/${encodeURIComponent(name)}`, asJson(body)),

  deleteTool: (name: string) =>
    json(`/api/tools/${encodeURIComponent(name)}`, { method: "DELETE" }),

  annotationRuns: () => json<RunSummary[]>("/api/annotate/runs"),

  nextAssignment: (runId: string, annotator: string) =>
    json<NextAssignment>(
      `/api/annotate/${encodeURIComponent(runId)}/next?annotator=${encodeURIComponent(annotator)}`
    ),

  submitAnnotation: (runId: string, body: AnnotationPayload) =>
    json<{ ok: boolean }>(`/api/annotate/${encodeURIComponent(runId)}/submit`, asJson(body)),

  annotationProgress: (runId: string) =>
    json<AnnotationProgress>(`/api/annotate/${encodeURIComponent(runId)}/progress`),
};

/** Abre o stream de chat e entrega cada evento ao callback. */
export async function streamChat(
  body: {
    message: string;
    targets: string[];
    history: ChatMessage[];
    seed: number;
    session_id: string;
  },
  onEvent: (event: StreamEvent) => void
): Promise<void> {
  const resp = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!resp.ok || !resp.body) {
    const detail = await resp.json().catch(() => ({ detail: resp.statusText }));
    throw new Error(detail.detail ?? "Falha ao iniciar o stream.");
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      if (!frame.startsWith("data: ")) continue;
      try {
        onEvent(JSON.parse(frame.slice(6)) as StreamEvent);
      } catch {
        /* frame corrompido: ignora, nao derruba a sessao */
      }
    }
  }
}

// ── Avaliacao ────────────────────────────────────────────────────────────

export type EvalCheck = {
  name: string;
  passed: boolean;
  expected: unknown;
  got: unknown;
};

export type EvalAnswer = {
  model_key: string;
  text: string;
  tool_calls: { tool: string; arguments: Record<string, unknown> }[];
  error: string | null;
  tokens_per_second: number | null;
  score: number | null;
  checks: EvalCheck[];
};

export type EvalCase = {
  id: string;
  title: string;
  message: string;
  axis: "objective" | "conversational";
  history: ChatMessage[];
  expect: {
    tool: string | null;
    fields: Record<string, unknown>;
    refuse: boolean;
    criteria: string[];
  };
};

export type Judgment = {
  scores: { criterion: string; a: number; b: number }[];
  winner: string;
  rationale: string;
};

export type EvalResult = {
  case: EvalCase;
  answers: Record<string, EvalAnswer>;
  judgment: Judgment | null;
  judged_from_cache: boolean;
  judge_error: string | null;
};

export type EvalSummary = {
  objective: { cases: number; mean_score: Record<string, number | null> };
  conversational: {
    cases: number;
    judged: number;
    wins: Record<string, number>;
    ties: number;
  };
};

export type EvalEvent =
  | { type: "start"; total: number; seed: number; models: string[]; judge: boolean }
  | { type: "case"; index: number; total: number; result: EvalResult }
  | { type: "done"; summary: EvalSummary };

export type BatteryInfo = {
  cases: EvalCase[];
  seed: number;
  judge: {
    model: string | null;
    available: boolean;
    provider: string | null;
    provider_label: string;
    reason: string | null;
  };
};

export type JudgePreview = {
  payload: { system: string; user: string } | null;
  case_id?: string;
  model?: string;
  provider_label?: string;
  note?: string;
};

/** Roda a bateria e entrega cada evento de progresso ao callback. */
export async function runEval(
  body: { use_judge: boolean; seed?: number },
  onEvent: (event: EvalEvent) => void
): Promise<void> {
  const resp = await fetch("/api/eval/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!resp.ok || !resp.body) {
    const detail = await resp.json().catch(() => ({ detail: resp.statusText }));
    throw new Error(detail.detail ?? "Falha ao rodar a bateria.");
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      if (!frame.startsWith("data: ")) continue;
      try {
        onEvent(JSON.parse(frame.slice(6)) as EvalEvent);
      } catch {
        /* frame corrompido: ignora */
      }
    }
  }
}
