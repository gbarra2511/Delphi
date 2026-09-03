import { useCallback, useEffect, useRef, useState } from "react";
import { streamChat, type ChatMessage, type Timings } from "./api";
import {
  conversaParaRetomar,
  medicoesGravadas,
  type Retomada,
  type TurnoGravado,
} from "../../shared/lib/conversas";

export type TraceEntry = {
  kind: "call" | "result";
  tool: string;
  /** Resultado de ferramenta pode ser objeto ou texto. */
  payload: unknown;
};

export type Answer = {
  text: string;
  trace: TraceEntry[];
  timings?: Timings;
  error?: string;
  streaming: boolean;
  assets?: string[];
};

/** Uma pergunta e as respostas que ela produziu, uma por modelo. */
export type Exchange = {
  id: string;
  question: string;
  answers: Record<string, Answer>;
};

const blank = (): Answer => ({ text: "", trace: [], streaming: true });

let counter = 0;
const nextId = () => `x${++counter}`;

/** Um turno gravado como o `Exchange` que a Arena desenha. */
function exchangeRetomado(gravado: TurnoGravado): Exchange {
  return {
    id: `r${gravado.ordinal}`,
    question: gravado.question,
    answers: Object.fromEntries(
      gravado.answers.map((resposta) => [
        resposta.role,
        {
          text: resposta.text,
          trace: resposta.tool_calls.flatMap((c): TraceEntry[] => [
            { kind: "call", tool: c.tool, payload: c.arguments ?? {} },
            ...(c.result === null
              ? []
              : [
                  {
                    kind: "result" as const,
                    tool: c.tool,
                    payload: c.result,
                  },
                ]),
          ]),
          timings: medicoesGravadas(resposta.timings),
          error: resposta.error ?? undefined,
          streaming: false,
          assets: resposta.assets,
        },
      ])
    ),
  };
}

export function useArena() {
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /** O turno não foi gravado. Avisa, e não derruba: a resposta está na tela. */
  const [aviso, setAviso] = useState<string | null>(null);
  /** A conversa a que os turnos pertencem, adotada do servidor. */
  const conversaId = useRef<string | null>(null);
  /** A conversa gravada mais recente, oferecida para retomada. */
  const [retomada, setRetomada] = useState<Retomada>({ estado: "buscando" });

  useEffect(() => {
    let cancelado = false;
    void conversaParaRetomar("arena").then((r) => {
      if (!cancelado) setRetomada(r);
    });
    return () => {
      cancelado = true;
    };
  }, []);

  const retomar = useCallback(() => {
    if (retomada.estado !== "pronta") return;
    setExchanges(retomada.turnos.map(exchangeRetomado));
    conversaId.current = retomada.conversa.id;
    setError(null);
    setAviso(null);
    setRetomada({ estado: "vazia" });
  }, [retomada]);

  const reset = useCallback(() => {
    setExchanges([]);
    setError(null);
    setAviso(null);
    conversaId.current = null;
    setRetomada({ estado: "vazia" });
  }, []);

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
      setAviso(null);

      const history: ChatMessage[] =
        presetHistory ??
        exchanges.flatMap((x) => {
          const first = x.answers[targets[0]];
          const turn: ChatMessage[] = [{ role: "user", content: x.question }];
          if (first && !first.error)
            turn.push({ role: "assistant", content: first.text });
          return turn;
        });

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

      const seed = Math.floor(Math.random() * 2 ** 31);

      try {
        await streamChat(
          {
            message,
            targets,
            history,
            seed,
            conversation_id: conversaId.current,
          },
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
              case "conversation":
                conversaId.current = ev.id;
                break;
              case "storage":
                setAviso(ev.message);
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

  return {
    exchanges,
    busy,
    error,
    aviso,
    send,
    reset,
    setError,
    retomada,
    retomar,
  };
}
