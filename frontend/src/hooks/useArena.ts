import { useCallback, useRef, useState } from "react";
import { streamChat, type ChatMessage, type Timings } from "../api";

export type TraceEntry = {
  kind: "call" | "result";
  tool: string;
  payload: Record<string, unknown>;
};

export type Turn = {
  id: string;
  role: "user" | "assistant";
  text: string;
  trace: TraceEntry[];
  timings?: Timings;
  error?: string;
  streaming: boolean;
};

export type Threads = Record<string, Turn[]>;

let counter = 0;
const nextId = () => `t${++counter}`;

/** Estado da conversa por modelo + envio com fan-out. */
export function useArena() {
  const [threads, setThreads] = useState<Threads>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sessionId = useRef(`s${Date.now()}`);

  const reset = useCallback(() => {
    setThreads({});
    setError(null);
    sessionId.current = `s${Date.now()}`;
  }, []);

  /** Aplica uma transformacao ao ultimo turno do modelo. */
  const patchLast = useCallback((model: string, fn: (turn: Turn) => Turn) => {
    setThreads((prev) => {
      const thread = prev[model];
      if (!thread?.length) return prev;
      const copy = thread.slice();
      copy[copy.length - 1] = fn(copy[copy.length - 1]);
      return { ...prev, [model]: copy };
    });
  }, []);

  const send = useCallback(
    async (message: string, targets: string[], presetHistory?: ChatMessage[]) => {
      if (busy || !message.trim() || targets.length === 0) return;

      setBusy(true);
      setError(null);

      // Historico enviado ao backend: identico para todos os alvos.
      const history =
        presetHistory ??
        (threads[targets[0]] ?? [])
          .filter((t) => !t.error)
          .map((t) => ({ role: t.role, content: t.text }) as ChatMessage);

      setThreads((prev) => {
        const next = { ...prev };
        for (const key of targets) {
          const base = presetHistory
            ? presetHistory.map((m) => ({
                id: nextId(),
                role: m.role,
                text: m.content,
                trace: [],
                streaming: false,
              }))
            : (prev[key] ?? []);
          next[key] = [
            ...base,
            { id: nextId(), role: "user", text: message, trace: [], streaming: false },
            { id: nextId(), role: "assistant", text: "", trace: [], streaming: true },
          ];
        }
        return next;
      });

      // Uma seed, enviada aos dois: torna a comparacao reproduzivel.
      const seed = Math.floor(Math.random() * 2 ** 31);

      try {
        await streamChat(
          { message, targets, history, seed, session_id: sessionId.current },
          (ev) => {
            switch (ev.type) {
              case "token":
                patchLast(ev.model, (t) => ({ ...t, text: t.text + ev.text }));
                break;
              case "tool_call":
                patchLast(ev.model, (t) => ({
                  ...t,
                  trace: [...t.trace, { kind: "call", tool: ev.tool, payload: ev.arguments }],
                }));
                break;
              case "tool_result":
                patchLast(ev.model, (t) => ({
                  ...t,
                  trace: [...t.trace, { kind: "result", tool: ev.tool, payload: ev.result }],
                }));
                break;
              case "done":
                patchLast(ev.model, (t) => ({ ...t, timings: ev.timings, streaming: false }));
                break;
              case "error":
                patchLast(ev.model, (t) => ({ ...t, error: ev.message, streaming: false }));
                break;
            }
          }
        );
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      } finally {
        setThreads((prev) => {
          const next: Threads = {};
          for (const [key, turns] of Object.entries(prev)) {
            next[key] = turns.map((t) => (t.streaming ? { ...t, streaming: false } : t));
          }
          return next;
        });
        setBusy(false);
      }
    },
    [busy, threads, patchLast]
  );

  return { threads, busy, error, send, reset, setError };
}
