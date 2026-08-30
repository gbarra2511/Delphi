import { useCallback, useRef, useState } from "react";
import { streamChat, type ChatMessage, type Timings } from "./api";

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

export function useArena() {
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /** O turno não foi gravado. Avisa, e não derruba: a resposta está na tela. */
  const [aviso, setAviso] = useState<string | null>(null);

  /**
   * A conversa a que os turnos pertencem, ADOTADA do servidor.
   *
   * Era um `useRef(`s${Date.now()}`)` inventado aqui e mandado como
   * `session_id`. Ele nomeava um arquivo em `sessions/` que nenhuma rota lia —
   * 41 conversas que o produto nunca conseguiu mostrar. O id que vale é o que
   * `criar()` gera no store, porque é ele que `/api/conversations/<id>`
   * endereça: renomear, arquivar, virar caso de bateria.
   *
   * `null` até o primeiro turno fechar. Ref e não estado porque ele é lido de
   * forma síncrona no envio seguinte — a mesma razão do `historicoRef` do
   * roteador, e lá isso já foi um bug: o updater do React não roda na hora, e o
   * segundo turno sairia com o valor de antes, que é `null`.
   */
  const conversaId = useRef<string | null>(null);

  const reset = useCallback(() => {
    setExchanges([]);
    setError(null);
    setAviso(null);
    // Limpar a transcrição começa uma conversa NOVA. Manter o id faria os
    // turnos seguintes caírem na conversa antiga, e a tela de Conversations
    // mostraria duas conversas coladas numa só.
    conversaId.current = null;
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

      // Historico canonico: um so, enviado identico a todos os alvos.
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

      // Uma seed, enviada aos dois: torna a comparacao reproduzivel.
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

  return { exchanges, busy, error, aviso, send, reset, setError };
}
