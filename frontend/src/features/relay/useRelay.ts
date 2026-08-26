import { useCallback, useState } from "react";
import { streamRelay, type Estagio, type Timings } from "./api";

/**
 * Um turno do roteador, com os três tempos separados.
 *
 * Modelado assim — e não como uma lista de mensagens — porque a tela existe
 * para mostrar o PROCESSO: a resposta local, o julgamento, e a resposta remota
 * quando houve. Uma thread de mensagens esconderia exatamente o que se veio
 * ver.
 */
export type Rota = {
  escalate: boolean;
  /** `null` = o juiz não produziu rótulo. Não é o mesmo que confiança zero. */
  confidence: number | null;
  threshold: number;
  label: string;
  rationale: string;
  reason: string;
  ms?: number;
};

export type Resposta = {
  text: string;
  streaming: boolean;
  timings?: Timings;
  ms?: number;
  error?: string;
  model?: string;
};

export type Turno = {
  id: string;
  question: string;
  local: Resposta;
  rota: Rota | null;
  remote: Resposta | null;
  /** Qual resposta foi de fato entregue. `null` enquanto o turno não fecha. */
  entregue: Estagio | null;
  aviso?: string;
};

let contador = 0;
const proximoId = () => `t${++contador}`;

const vazia = (): Resposta => ({ text: "", streaming: true });

/**
 * O histórico que os dois modelos recebem.
 *
 * Carrega a resposta **entregue** de cada turno — local quando ficou, remota
 * quando escalou. É a mesma regra do `stages/remote.py`: o histórico é o real,
 * nunca o que um dos dois gerou e não foi usado.
 *
 * Sem isso, uma conversa que escala no turno 2 daria ao local no turno 3 um
 * contexto em que ele próprio respondeu algo que o usuário nunca viu.
 */
export function historicoEntregue(
  turnos: Turno[]
): { role: string; content: string }[] {
  const saida: { role: string; content: string }[] = [];
  for (const t of turnos) {
    const resposta = t.entregue === "remote" ? t.remote?.text : t.local.text;
    if (!resposta) continue;
    saida.push({ role: "user", content: t.question });
    saida.push({ role: "assistant", content: resposta });
  }
  return saida;
}

export function useRelay() {
  const [turnos, setTurnos] = useState<Turno[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const reset = useCallback(() => {
    setTurnos([]);
    setError(null);
  }, []);

  /** Aplica uma transformação ao último turno. */
  const patch = useCallback((fn: (t: Turno) => Turno) => {
    setTurnos((prev) => {
      if (prev.length === 0) return prev;
      const copia = prev.slice();
      copia[copia.length - 1] = fn(copia[copia.length - 1]);
      return copia;
    });
  }, []);

  const send = useCallback(
    async (mensagem: string, limiar: number) => {
      const texto = mensagem.trim();
      if (!texto || busy) return;

      setBusy(true);
      setError(null);

      // O histórico é lido do estado ATUAL, antes de acrescentar o turno novo.
      let historico: { role: string; content: string }[] = [];
      setTurnos((prev) => {
        historico = historicoEntregue(prev);
        return [
          ...prev,
          {
            id: proximoId(),
            question: texto,
            local: vazia(),
            rota: null,
            remote: null,
            entregue: null,
          },
        ];
      });

      try {
        await streamRelay(
          { message: texto, history: historico, threshold: limiar },
          (e) => {
            if (e.type === "token") {
              if (e.stage === "local") {
                patch((t) => ({
                  ...t,
                  local: { ...t.local, text: t.local.text + e.text },
                }));
              } else if (e.stage === "remote") {
                patch((t) => ({
                  ...t,
                  remote: {
                    ...(t.remote ?? vazia()),
                    text: (t.remote?.text ?? "") + e.text,
                  },
                }));
              }
            } else if (e.type === "stage") {
              if (e.stage === "local" && e.state === "end") {
                patch((t) => ({
                  ...t,
                  local: {
                    ...t.local,
                    streaming: false,
                    timings: e.timings,
                    ms: e.ms,
                  },
                }));
              } else if (e.stage === "remote" && e.state === "start") {
                patch((t) => ({
                  ...t,
                  remote: { ...vazia(), model: e.model },
                }));
              } else if (e.stage === "remote" && e.state === "end") {
                patch((t) => ({
                  ...t,
                  remote: {
                    ...(t.remote ?? vazia()),
                    streaming: false,
                    ms: e.ms,
                  },
                }));
              }
            } else if (e.type === "route") {
              patch((t) => ({
                ...t,
                rota: {
                  escalate: e.escalate,
                  confidence: e.confidence,
                  threshold: e.threshold,
                  label: e.label,
                  rationale: e.rationale,
                  reason: e.reason,
                  ms: e.ms,
                },
              }));
            } else if (e.type === "delivered") {
              patch((t) => ({
                ...t,
                entregue: e.stage,
                local: { ...t.local, streaming: false },
                remote: t.remote ? { ...t.remote, streaming: false } : null,
              }));
            } else if (e.type === "error") {
              // Erro do estágio remoto NÃO é erro do turno: o turno entrega o
              // local e diz que entregou sem passar no limiar. Só o erro do
              // local mata o turno, porque sem resposta não há o que julgar.
              if (e.stage === "remote" || e.stage === "judge") {
                patch((t) => ({ ...t, aviso: e.message }));
              } else {
                patch((t) => ({
                  ...t,
                  local: { ...t.local, streaming: false, error: e.message },
                  entregue: null,
                }));
              }
            }
          }
        );
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
        patch((t) => ({
          ...t,
          local: { ...t.local, streaming: false },
          remote: t.remote ? { ...t.remote, streaming: false } : null,
        }));
      } finally {
        setBusy(false);
      }
    },
    [busy, patch]
  );

  return { turnos, busy, error, send, reset, setError };
}
