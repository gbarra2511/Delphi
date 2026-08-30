import { useCallback, useRef, useState } from "react";
import {
  streamRelay,
  type Destino,
  type Estagio,
  type Momento,
  type Timings,
} from "./api";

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
  /** `true` no modo `antes`: o juiz apostou, não mediu. */
  predicted?: boolean;
};

/**
 * O estado de um dos três tempos do turno.
 *
 * `pulado` existe separado de `esperando` porque a diferença é o resultado: um
 * turno que ficou local nunca vai ao remoto, e desenhar o remoto como
 * "esperando" para sempre faria a tela parecer travada num turno que terminou.
 */
export type EstadoEstagio =
  "esperando" | "correndo" | "feito" | "pulado" | "falhou";

export type Estagios = Record<Estagio, EstadoEstagio>;

export type Chamada = {
  tool: string;
  arguments?: Record<string, unknown>;
  result?: unknown;
};

export type Resposta = {
  text: string;
  /** As ferramentas que o modelo chamou neste turno, em ordem. */
  trace: Chamada[];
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
  entregue: Destino | null;
  /**
   * O andamento dos três tempos, para a tela poder mostrar o PROCESSO.
   *
   * Sem isto a tela mostrava só resultados: os tokens do local apareciam e,
   * depois de segundos sem nada, o cartão do roteador surgia pronto. O
   * julgamento é a parte que a tela existe para explicar, e era exatamente a
   * que ficava invisível enquanto acontecia.
   */
  estagios: Estagios;
  /** Quanto cada tempo levou, em ms. Chega no fim de cada estágio. */
  ms: Partial<Record<Estagio, number>>;
  /** Qual momento decidiu este turno. Um turno antigo guarda o seu. */
  momento: Momento;
  aviso?: string;
};

let contador = 0;
const proximoId = () => `t${++contador}`;

const vazia = (): Resposta => ({ text: "", trace: [], streaming: true });

export function useRelay() {
  const [turnos, setTurnos] = useState<Turno[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  /**
   * O que os dois modelos recebem: a conversa como ela aconteceu.
   *
   * Cada turno acrescenta a pergunta e a resposta **entregue** — local quando
   * ficou, remota quando escalou. É a mesma regra do `stages/remote.py`, e é o
   * que faz a troca de modelo no meio da conversa não perder o fio.
   */
  const historicoRef = useRef<{ role: string; content: string }[]>([]);

  /**
   * A conversa a que os turnos pertencem, ADOTADA do servidor.
   *
   * O roteador não persistia nada — nem com id inventado, como a Arena fazia.
   * Agora cada turno grava `route` e `delivered_by`, que são o que torna o
   * limiar retroativo possível: mover o corte vira `nota < limiar` sobre o que
   * já está em disco, sem gerar nada de novo.
   *
   * Ref pela mesma razão do `historicoRef` logo acima, e lá isso já foi um bug.
   */
  const conversaIdRef = useRef<string | null>(null);

  const reset = useCallback(() => {
    setTurnos([]);
    setError(null);
    historicoRef.current = [];
    // Limpar começa uma conversa NOVA — o id antigo colaria as duas numa só.
    conversaIdRef.current = null;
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
    async (mensagem: string, limiar: number, momento: Momento) => {
      const texto = mensagem.trim();
      if (!texto || busy) return;

      setBusy(true);
      setError(null);

      /*
       * O HISTÓRICO SAI DE UM REF, e isto era um bug.
       *
       * A versão anterior lia o histórico de dentro do updater do `setTurnos`:
       *
       *     let historico = [];
       *     setTurnos((prev) => { historico = historicoEntregue(prev); ... });
       *     streamRelay({ history: historico })   // <- ainda vazio
       *
       * O updater do React não roda na hora — roda na renderização. Então o
       * `streamRelay` saía com o valor de ANTES, que é `[]`. O sintoma foi o
       * modelo dizendo "não consigo lembrar das perguntas anteriores": ele
       * estava certo, ninguém tinha mandado.
       *
       * E o defeito tinha a pior forma possível: o turno 1 funcionava — o
       * histórico é vazio de verdade ali —, então só aparecia no segundo turno.
       *
       * O ref é a fonte, não um espelho do estado: ele guarda o que foi de
       * fato ENTREGUE, é escrito no evento `delivered`, e é lido de forma
       * síncrona aqui. Derivar do estado a cada envio convida o mesmo bug de
       * volta pela porta da frente.
       */
      const historico = historicoRef.current.slice();
      setTurnos((prev) => {
        return [
          ...prev,
          {
            id: proximoId(),
            question: texto,
            local: vazia(),
            rota: null,
            remote: null,
            entregue: null,
            momento,
            /*
             * A trilha nasce com a ORDEM do momento escolhido.
             *
             * No `depois` o local corre primeiro; no `antes` quem corre é o
             * juiz, e o local só depois — e possivelmente nunca, se escalar.
             * Começar os dois iguais faria a trilha mostrar o local rodando
             * num modo em que ele ainda não foi nem escolhido.
             */
            estagios:
              momento === "antes"
                ? { local: "esperando", judge: "correndo", remote: "esperando" }
                : {
                    local: "correndo",
                    judge: "esperando",
                    remote: "esperando",
                  },
            ms: {},
          },
        ];
      });

      try {
        await streamRelay(
          {
            message: texto,
            history: historico,
            threshold: limiar,
            moment: momento,
            conversation_id: conversaIdRef.current,
          },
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
            } else if (e.type === "tool_call") {
              patch((t) => ({
                ...t,
                local: {
                  ...t.local,
                  trace: [
                    ...t.local.trace,
                    { tool: e.tool, arguments: e.arguments },
                  ],
                },
              }));
            } else if (e.type === "tool_result") {
              // Casa com a chamada pendente do mesmo nome em vez de empilhar
              // outra linha: chamada e resultado são um objeto, e mostrá-los
              // separados obrigaria o leitor a emparelhar de olho.
              patch((t) => {
                const trace = t.local.trace.slice();
                for (let i = trace.length - 1; i >= 0; i--) {
                  if (
                    trace[i].tool === e.tool &&
                    trace[i].result === undefined
                  ) {
                    trace[i] = { ...trace[i], result: e.result };
                    return { ...t, local: { ...t.local, trace } };
                  }
                }
                return {
                  ...t,
                  local: {
                    ...t.local,
                    trace: [...trace, { tool: e.tool, result: e.result }],
                  },
                };
              });
            } else if (e.type === "stage") {
              const estagio = e.stage;
              const estado: EstadoEstagio =
                e.state === "start" ? "correndo" : "feito";

              patch((t) => {
                const estagios: Estagios = { ...t.estagios, [estagio]: estado };
                const ms =
                  e.ms !== undefined ? { ...t.ms, [estagio]: e.ms } : t.ms;

                if (estagio === "local" && e.state === "end") {
                  return {
                    ...t,
                    estagios,
                    ms,
                    local: {
                      ...t.local,
                      streaming: false,
                      timings: e.timings,
                      ms: e.ms,
                    },
                  };
                }
                if (estagio === "remote" && e.state === "start") {
                  return {
                    ...t,
                    estagios,
                    ms,
                    remote: { ...vazia(), model: e.model },
                  };
                }
                if (estagio === "remote" && e.state === "end") {
                  return {
                    ...t,
                    estagios,
                    ms,
                    remote: {
                      ...(t.remote ?? vazia()),
                      streaming: false,
                      ms: e.ms,
                    },
                  };
                }
                return { ...t, estagios, ms };
              });
            } else if (e.type === "route") {
              // A decisão é o que FECHA o julgamento e resolve o remoto: ficou
              // local, o remoto nunca corre, e a trilha diz `pulado` em vez de
              // ficar esperando para sempre num turno que terminou.
              patch((t) => ({
                ...t,
                estagios: {
                  ...t.estagios,
                  judge: "feito",
                  remote: e.escalate ? "esperando" : "pulado",
                  // No modo `antes`, escalar significa que o local NUNCA roda —
                  // e é exatamente aí que este modo economiza uma geração.
                  local:
                    t.momento === "antes" && e.escalate
                      ? "pulado"
                      : t.estagios.local,
                },
                ms: e.ms !== undefined ? { ...t.ms, judge: e.ms } : t.ms,
                rota: {
                  escalate: e.escalate,
                  confidence: e.confidence,
                  threshold: e.threshold,
                  label: e.label,
                  rationale: e.rationale,
                  reason: e.reason,
                  predicted: e.predicted,
                  ms: e.ms,
                },
              }));
            } else if (e.type === "delivered") {
              // O ref cresce AQUI, e só aqui: `delivered` é o único evento que
              // sabe qual das duas respostas foi a que valeu.
              setTurnos((prev) => {
                const ultimo = prev[prev.length - 1];
                if (ultimo) {
                  const entregue =
                    e.stage === "remote"
                      ? ultimo.remote?.text
                      : ultimo.local.text;
                  if (entregue) {
                    historicoRef.current = [
                      ...historicoRef.current,
                      { role: "user", content: ultimo.question },
                      { role: "assistant", content: entregue },
                    ];
                  }
                }
                return prev;
              });
              patch((t) => ({
                ...t,
                estagios: {
                  local:
                    t.estagios.local === "correndo"
                      ? "feito"
                      : t.estagios.local,
                  judge:
                    t.estagios.judge === "correndo"
                      ? "feito"
                      : t.estagios.judge,
                  remote:
                    t.estagios.remote === "correndo" ||
                    t.estagios.remote === "esperando"
                      ? e.stage === "remote"
                        ? "feito"
                        : "pulado"
                      : t.estagios.remote,
                },
                entregue: e.stage,
                local: { ...t.local, streaming: false },
                remote: t.remote ? { ...t.remote, streaming: false } : null,
              }));
            } else if (e.type === "conversation") {
              conversaIdRef.current = e.id;
            } else if (e.type === "storage") {
              // Reaproveita `aviso`, que já é o canal de "o turno entregou, mas
              // algo degradou" — é onde a falha do juiz e a do remoto aparecem.
              // Um campo próprio pediria um segundo lugar na tela para dizer a
              // mesma classe de coisa.
              patch((t) => ({ ...t, aviso: e.message }));
            } else if (e.type === "error") {
              // Erro do estágio remoto NÃO é erro do turno: o turno entrega o
              // local e diz que entregou sem passar no limiar. Só o erro do
              // local mata o turno, porque sem resposta não há o que julgar.
              if (e.stage === "remote" || e.stage === "judge") {
                patch((t) => ({
                  ...t,
                  aviso: e.message,
                  estagios: { ...t.estagios, [e.stage]: "falhou" },
                }));
              } else {
                patch((t) => ({
                  ...t,
                  local: { ...t.local, streaming: false, error: e.message },
                  entregue: null,
                  estagios: {
                    ...t.estagios,
                    local: "falhou",
                    judge: "pulado",
                    remote: "pulado",
                  },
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
