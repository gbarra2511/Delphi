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

export const api = {
  models: () => json<ModelInfo[]>("/api/models"),
  config: () => json<Config>("/api/config"),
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
