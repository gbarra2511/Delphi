import { json } from "../../shared/lib/http";

/**
 * Quando a decisão é tomada.
 *
 * `depois` mede a resposta local; `antes` prevê pela mensagem e gera uma vez
 * só. Ver `delphi/routing/live.py:MOMENTOS` — a diferença não é de gosto, é de
 * o número ser medição ou aposta.
 */
export type Momento = "antes" | "depois";

/** O que o roteador precisa, e o que falta. Lido ANTES de custar dinheiro. */
export type RelayStatus = {
  ready: boolean;
  reason: string | null;
  default_threshold: number;
  local: string | null;
  local_label: string | null;
  judge: { available: boolean; label: string; model: string | null };
  remote: {
    key: string;
    backend: string;
    model: string;
    price: {
      input_per_mtok: number;
      output_per_mtok: number;
      currency: string;
    };
  } | null;
  /**
   * Por que não há remoto — quando não há.
   *
   * Duas ausências diferentes: o perfil não declara `remote`, ou declara e a
   * credencial não está no ambiente. São dois consertos distintos, e uma
   * mensagem só mandaria a pessoa procurar no lugar errado.
   */
  remote_reason: string | null;
  moments: Momento[];
  profile: string;
};

export type Estagio = "local" | "judge" | "remote";

/** Os dois que podem ENTREGAR uma resposta. O juiz decide, não responde. */
export type Destino = "local" | "remote";

export type EventoRelay =
  | { type: "mode"; mode: Momento; threshold: number }
  | {
      type: "stage";
      stage: Estagio;
      state: "start" | "end";
      model?: string;
      ms?: number;
      timings?: Timings;
    }
  | { type: "token"; stage: Estagio; text: string }
  | {
      type: "tool_call";
      stage: Estagio;
      tool: string;
      arguments: Record<string, unknown>;
    }
  | { type: "tool_result"; stage: Estagio; tool: string; result: unknown }
  | {
      type: "route";
      escalate: boolean;
      confidence: number | null;
      threshold: number;
      label: string;
      rationale: string;
      reason: string;
      ms?: number;
      /** `true` no modo `antes`: previsão, não medição. */
      predicted?: boolean;
    }
  /**
   * Quem respondeu. `judge` não entra: ele decide, não entrega — e um tipo que
   * permite `delivered: judge` deixa a tela ter que tratar um caso que o
   * servidor nunca emite.
   */
  | { type: "delivered"; stage: Destino }
  | { type: "error"; stage: Estagio; message: string };

export type Timings = {
  ttft_ms: number;
  tokens_generated: number;
  tokens_per_second: number;
  total_ms: number;
};

export const relayApi = {
  status: () => json<RelayStatus>("/api/relay/status"),
};

/**
 * Um turno, como sequência de eventos.
 *
 * Não passa pelo `useResource`: não há um "resultado" a carregar, há três
 * estágios que chegam em ordem — e a ordem é o que a tela existe para mostrar.
 */
export async function streamRelay(
  body: {
    message: string;
    history: { role: string; content: string }[];
    threshold: number;
    moment: Momento;
  },
  onEvent: (e: EventoRelay) => void
): Promise<void> {
  const resp = await fetch("/api/relay", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!resp.ok || !resp.body) {
    const detail = await resp.json().catch(() => ({ detail: resp.statusText }));
    throw new Error(detail.detail ?? "Could not start the turn.");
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
      const linha = frame.split("\n").find((l) => l.startsWith("data: "));
      if (!linha) continue;
      try {
        onEvent(JSON.parse(linha.slice(6)) as EventoRelay);
      } catch {
        // Frame partido não derruba o turno: o próximo chega inteiro. Engolir
        // aqui é diferente de engolir um erro do servidor — o servidor manda
        // `type: "error"`, e esse a tela mostra.
      }
    }
  }
}
