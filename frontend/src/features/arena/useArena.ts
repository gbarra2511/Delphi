import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  arenaApi,
  streamChat,
  type ChatMessage,
  type StoredToolTrace,
  type StoredTurn,
  type Timings,
} from "./api";

export type TraceEntry = {
  kind: "call" | "result";
  tool: string;
  payload: Record<string, unknown>;
};

export type Answer = {
  text: string;
  trace: TraceEntry[];
  timings?: Timings;
  error?: string;
  streaming: boolean;
};

/** Uma pergunta e as respostas que ela produziu, uma por modelo.
 *  Modelar assim (e nao uma thread por modelo) e o que permite mostrar a
 *  pergunta uma vez so e manter as respostas alinhadas num scroll unico. */
export type Exchange = {
  id: string;
  question: string;
  answers: Record<string, Answer>;
};

const blank = (): Answer => ({ text: "", trace: [], streaming: true });

let counter = 0;
const nextId = () => `x${++counter}`;

const newSessionId = () => `s-${crypto.randomUUID()}`;

function recoveredTrace(trace: StoredToolTrace[] | undefined): TraceEntry[] {
  return (trace ?? []).flatMap((entry) => [
    { kind: "call" as const, tool: entry.tool, payload: entry.arguments ?? {} },
    { kind: "result" as const, tool: entry.tool, payload: entry.result ?? {} },
  ]);
}

function recoveredExchanges(turns: StoredTurn[]): Exchange[] {
  return turns.map((turn) => ({
    id: nextId(),
    question: turn.message,
    answers: Object.fromEntries(
      turn.targets.map((target) => {
        const response = turn.responses[target];
        return [
          target,
          {
            text: response?.text ?? "",
            trace: recoveredTrace(response?.tool_trace),
            timings: response?.timings,
            streaming: false,
          },
        ];
      })
    ),
  }));
}

export function useArena() {
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searchParams, setSearchParams] = useSearchParams();
  const requestedSession = searchParams.get("session");
  const sessionId = useRef(searchParams.get("session") ?? newSessionId());
  const mintedSessions = useRef(
    new Set(searchParams.get("session") ? [] : [sessionId.current])
  );

  useEffect(() => {
    const requested = requestedSession;
    if (!requested) {
      const next = new URLSearchParams(searchParams);
      next.set("session", sessionId.current);
      setSearchParams(next, { replace: true });
      return;
    }

    if (requested !== sessionId.current) {
      sessionId.current = requested;
    }
    if (mintedSessions.current.delete(requested)) return;

    let active = true;
    arenaApi
      .session(requested)
      .then(({ turns }) => {
        if (active) setExchanges(recoveredExchanges(turns));
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      active = false;
    };
  }, [requestedSession, setSearchParams]);

  const reset = useCallback(() => {
    setExchanges([]);
    setError(null);
    sessionId.current = newSessionId();
    mintedSessions.current.add(sessionId.current);
    const next = new URLSearchParams(searchParams);
    next.set("session", sessionId.current);
    setSearchParams(next, { replace: true });
  }, [searchParams, setSearchParams]);

  /** Aplica uma transformacao a resposta de um modelo no ultimo exchange. */
  const patch = useCallback((model: string, fn: (a: Answer) => Answer) => {
    setExchanges((prev) => {
      if (prev.length === 0) return prev;
      const copy = prev.slice();
      const last = copy[copy.length - 1];
      const current = last.answers[model];
      if (!current) return prev;
      copy[copy.length - 1] = {
        ...last,
        answers: { ...last.answers, [model]: fn(current) },
      };
      return copy;
    });
  }, []);

  const send = useCallback(
    async (
      message: string,
      targets: string[],
      presetHistory?: ChatMessage[]
    ) => {
      if (busy || !message.trim() || targets.length === 0) return;

      setBusy(true);
      setError(null);

      // Cenarios ainda podem semear uma conversa. Nos demais casos o servidor
      // compila o historico canonico a partir do snapshot da sessao.
      const history: ChatMessage[] = presetHistory ?? [];

      const seeded: Exchange[] = presetHistory
        ? presetHistory.reduce<Exchange[]>((acc, m) => {
            if (m.role === "user") {
              acc.push({ id: nextId(), question: m.content, answers: {} });
            } else if (acc.length > 0) {
              const last = acc[acc.length - 1];
              for (const key of targets) {
                last.answers[key] = {
                  text: m.content,
                  trace: [],
                  streaming: false,
                };
              }
            }
            return acc;
          }, [])
        : exchanges;

      setExchanges([
        ...seeded,
        {
          id: nextId(),
          question: message,
          answers: Object.fromEntries(targets.map((k) => [k, blank()])),
        },
      ]);

      // Uma seed, enviada aos dois: torna a comparacao reproduzivel.
      const seed = Math.floor(Math.random() * 2 ** 31);

      try {
        await streamChat(
          { message, targets, history, seed, session_id: sessionId.current },
          (ev) => {
            switch (ev.type) {
              case "token":
                patch(ev.model, (a) => ({ ...a, text: a.text + ev.text }));
                break;
              case "tool_call":
                patch(ev.model, (a) => ({
                  ...a,
                  trace: [
                    ...a.trace,
                    { kind: "call", tool: ev.tool, payload: ev.arguments },
                  ],
                }));
                break;
              case "tool_result":
                patch(ev.model, (a) => ({
                  ...a,
                  trace: [
                    ...a.trace,
                    { kind: "result", tool: ev.tool, payload: ev.result },
                  ],
                }));
                break;
              case "done":
                patch(ev.model, (a) => ({
                  ...a,
                  timings: ev.timings,
                  streaming: false,
                }));
                break;
              case "error":
                patch(ev.model, (a) => ({
                  ...a,
                  error: ev.message,
                  streaming: false,
                }));
                break;
            }
          }
        );
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      } finally {
        setExchanges((prev) =>
          prev.map((x) => ({
            ...x,
            answers: Object.fromEntries(
              Object.entries(x.answers).map(([k, a]) => [
                k,
                { ...a, streaming: false },
              ])
            ),
          }))
        );
        setBusy(false);
      }
    },
    [busy, exchanges, patch]
  );

  return { exchanges, busy, error, send, reset, setError };
}
