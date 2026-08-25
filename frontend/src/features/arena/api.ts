import { json } from "../../shared/lib/http";
import type {
  ChatMessage,
  Config,
  ModelInfo,
  Timings,
} from "../../shared/lib/domain";

export type { ChatMessage, Config, ModelInfo, Timings };

export type Scenario = {
  id: string;
  title: string;
  message: string;
  history: ChatMessage[];
};

export type StreamEvent =
  | { type: "token"; model: string; text: string }
  | {
      type: "tool_call";
      model: string;
      tool: string;
      arguments: Record<string, unknown>;
    }
  | {
      type: "tool_result";
      model: string;
      tool: string;
      result: Record<string, unknown>;
    }
  | { type: "done"; model: string; timings: Timings }
  | { type: "error"; model: string; message: string };

/**
 * Só os cenários. Modelos, config e health são recursos de PLATAFORMA e vivem
 * em `shared/lib/platform` — a arena os exibe, mas não os possui.
 */
export const arenaApi = {
  scenarios: () => json<Scenario[]>("/api/scenarios"),
};

/**
 * Abre o stream de chat e entrega cada evento ao callback.
 *
 * Não passa pelo `useResource`: não há um "resultado", há uma sequência. Quem
 * acumula é `useArena`.
 */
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
