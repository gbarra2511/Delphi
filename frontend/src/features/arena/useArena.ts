import { useCallback, useEffect, useRef, useState } from "react";
import {
  confirmLeadProposal,
  streamChat,
  type ChatMessage,
  type Timings,
  type ToolPolicy,
} from "./api";
import {
  conversaParaRetomar,
  medicoesGravadas,
  type Retomada,
  type TurnoGravado,
} from "../../shared/lib/conversas";

export type TraceEntry = {
  /** Identidade local estável, inclusive para eventos legados sem call_id. */
  id: string;
  callId?: string;
  tool: string;
  arguments: Record<string, unknown>;
  /** Resultado pode ser objeto ou texto; `hasResult` distingue ausência. */
  hasResult: boolean;
  result?: unknown;
  outcome?: string;
  proposalId?: string;
  leadContextId?: string;
  /** Modelo autorizado para confirmar esta proposta neste turno. */
  writer?: string | null;
  confirming?: boolean;
  confirmationError?: string;
};

export type Answer = {
  text: string;
  trace: TraceEntry[];
  timings?: Timings;
  error?: string;
  streaming: boolean;
  /**
   * Os digests que esta resposta mostrou, quando ela vem do DISCO.
   *
   * `undefined` ao vivo, e aí a bolha deriva do rastro de ferramentas — é a
   * única fonte antes de haver turno gravado. Gravado, a lista do servidor é
   * melhor: é a mesma que a auditoria usa, vem ordenada e sem repetição nos dois
   * backends, e sobrevive a um `tool_calls` podado.
   */
  assets?: string[];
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
let traceCounter = 0;
const nextTraceId = () => `tc${++traceCounter}`;

function campoTexto(value: unknown, campo: string): string | undefined {
  if (typeof value !== "object" || value === null || !(campo in value)) {
    return undefined;
  }
  const encontrado = (value as Record<string, unknown>)[campo];
  return typeof encontrado === "string" ? encontrado : undefined;
}

/**
 * Um turno gravado como o `Exchange` que a Arena desenha.
 *
 * A chave de cada resposta é o `role` gravado, que na Arena é a chave do modelo
 * (`a`, `b`) — a mesma que as colunas usam. Uma conversa que rodou com um modelo
 * só volta com uma coluna preenchida, e a outra diz "não participou deste turno",
 * que é exatamente o que aconteceu.
 *
 * O rastro volta em uma entrada pareada por chamada, como no stream ao vivo.
 * `hasResult` conserva o caso em que o turno morreu entre chamar e receber.
 */
function exchangeRetomado(gravado: TurnoGravado): Exchange {
  return {
    // `r` de retomado. O contador dos turnos ao vivo produz `x1`, `x2`… e
    // reinicia a cada recarga: sem prefixos distintos, o primeiro turno novo
    // depois de uma retomada colidiria com um que já está na tela, e a `key` do
    // React reusaria o nó errado.
    id: `r${gravado.ordinal}`,
    question: gravado.question,
    answers: Object.fromEntries(
      gravado.answers.map((resposta) => [
        resposta.role,
        {
          text: resposta.text,
          trace: resposta.tool_calls.map((c): TraceEntry => ({
            id: `stored-${gravado.ordinal}-${c.ordinal}`,
            callId: c.call_id ?? undefined,
            tool: c.tool,
            arguments: c.arguments ?? {},
            // No contrato persistido, null significa que o turno morreu entre
            // a chamada e o resultado.
            hasResult: c.result !== null,
            result: c.result === null ? undefined : c.result,
            outcome: c.outcome ?? campoTexto(c.result, "status") ?? undefined,
            proposalId:
              c.proposal_id ?? campoTexto(c.result, "proposal_id") ?? undefined,
            leadContextId:
              c.lead_context_id ??
              campoTexto(c.result, "lead_context_id") ??
              undefined,
            writer:
              (c.outcome ?? campoTexto(c.result, "status")) ===
              "pending_confirmation"
                ? resposta.role
                : undefined,
          })),
          timings: medicoesGravadas(resposta.timings),
          /*
           * O ERRO GRAVADO APARECE, e a decisão é sobre honestidade.
           *
           * Uma resposta que falhou está em disco com `error` cheio. Esconder o
           * turno faria a transcrição afirmar que a pergunta nunca foi feita — e
           * ela foi, e custou a geração. O que o erro não faz é virar contexto:
           * a montagem do histórico já pula resposta com `error`, então o modelo
           * não recebe texto de falha como se fosse fala dele.
           */
          error: resposta.error ?? undefined,
          streaming: false,
          assets: resposta.assets,
        },
      ])
    ),
  };
}

function leadContextRetomado(turnos: TurnoGravado[]): string | null {
  for (const turno of turnos.slice().reverse()) {
    for (const resposta of turno.answers.slice().reverse()) {
      for (const chamada of resposta.tool_calls.slice().reverse()) {
        const id =
          chamada.lead_context_id ??
          campoTexto(chamada.result, "lead_context_id");
        if (id) return id;
      }
    }
  }
  return null;
}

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
  /** Identidade opaca do lead, criada e controlada somente pelo servidor. */
  const leadContextId = useRef<string | null>(null);
  const effectivePolicyRef = useRef<{
    writeMode: ToolPolicy["write_mode"];
    writer: string | null;
    databaseAvailable: boolean | null;
  }>({ writeMode: "dry_run", writer: null, databaseAvailable: null });
  const [effectivePolicy, setEffectivePolicy] = useState<{
    writeMode: ToolPolicy["write_mode"];
    writer: string | null;
    databaseAvailable: boolean;
  } | null>(null);

  /**
   * A conversa gravada mais recente, buscada na montagem e OFERECIDA.
   *
   * Estado e não ref: é ela que decide se o convite aparece no estado vazio. Ver
   * `ConviteDeRetomada` para por que oferecer em vez de retomar sozinho.
   */
  const [retomada, setRetomada] = useState<Retomada>({ estado: "buscando" });

  useEffect(() => {
    // `cancelado` porque o efeito roda duas vezes em StrictMode, e a segunda
    // resposta não pode escrever num componente que já saiu.
    let cancelado = false;
    void conversaParaRetomar("arena").then((r) => {
      if (!cancelado) setRetomada(r);
    });
    return () => {
      cancelado = true;
    };
  }, []);

  /**
   * Adotar a conversa gravada: os turnos na tela e o id no ref — e o próximo
   * turno cai DENTRO dela, que é o ponto.
   *
   * Não há histórico a semear aqui, e isso é diferente do roteador: o `send`
   * desta tela monta o histórico a partir dos próprios `exchanges` a cada envio,
   * e os turnos retomados já trazem a resposta de cada coluna. No roteador o
   * histórico vem de um ref — lá só UMA das duas respostas foi entregue, e é ela
   * que entrou no contexto.
   */
  const retomar = useCallback(() => {
    if (retomada.estado !== "pronta") return;
    setExchanges(retomada.turnos.map(exchangeRetomado));
    conversaId.current = retomada.conversa.id;
    leadContextId.current = leadContextRetomado(retomada.turnos);
    setError(null);
    setAviso(null);
    // O convite cumpriu o papel; mantê-lo faria a tela oferecer retomar o que
    // acabou de ser retomado.
    setRetomada({ estado: "vazia" });
  }, [retomada]);

  const reset = useCallback(() => {
    setExchanges([]);
    setError(null);
    setAviso(null);
    // Limpar a transcrição começa uma conversa NOVA. Manter o id faria os
    // turnos seguintes caírem na conversa antiga, e a tela de Conversations
    // mostraria duas conversas coladas numa só.
    conversaId.current = null;
    leadContextId.current = null;
    effectivePolicyRef.current = {
      writeMode: "dry_run",
      writer: null,
      databaseAvailable: null,
    };
    setEffectivePolicy(null);
    /*
     * E O CONVITE NÃO VOLTA.
     *
     * Sem esta linha: a pessoa retoma, decide que queria começar limpa, clica no
     * lixo — e o estado vazio reaparece oferecendo exatamente a conversa que ela
     * acabou de dispensar. O clique no lixo é a resposta "não" ao convite.
     */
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
      presetHistory?: ChatMessage[],
      toolPolicy: ToolPolicy = { write_mode: "dry_run", writer: null }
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
      effectivePolicyRef.current = {
        writeMode: toolPolicy.write_mode,
        writer: toolPolicy.writer,
        databaseAvailable: effectivePolicyRef.current.databaseAvailable,
      };

      try {
        await streamChat(
          {
            message,
            targets,
            history,
            seed,
            conversation_id: conversaId.current,
            lead_context_id: leadContextId.current,
            tool_policy: toolPolicy,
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
                    {
                      id: nextTraceId(),
                      callId: ev.call_id ?? undefined,
                      tool: ev.tool,
                      arguments: ev.arguments,
                      hasResult: false,
                    },
                  ],
                }));
                break;
              case "tool_result":
                patch(ev.model, (a) => ({
                  ...a,
                  trace: (() => {
                    const copy = a.trace.slice();
                    // call_id é a identidade canônica. Para runtimes antigos,
                    // a primeira chamada ainda sem resultado da mesma tool é a
                    // fila FIFO — chamadas repetidas nunca se sobrescrevem.
                    const index = ev.call_id
                      ? copy.findIndex(
                          (entry) =>
                            entry.callId === ev.call_id && !entry.hasResult
                        )
                      : copy.findIndex(
                          (entry) => entry.tool === ev.tool && !entry.hasResult
                        );
                    const previous =
                      index >= 0
                        ? copy[index]
                        : {
                            id: nextTraceId(),
                            tool: ev.tool,
                            arguments: {},
                            hasResult: false,
                          };
                    const paired: TraceEntry = {
                      ...previous,
                      callId: ev.call_id ?? previous.callId,
                      hasResult: true,
                      result: ev.result,
                      outcome: ev.outcome ?? undefined,
                      proposalId: ev.proposal_id ?? undefined,
                      leadContextId: ev.lead_context_id ?? undefined,
                      writer: effectivePolicyRef.current.writer,
                    };
                    if (index >= 0) copy[index] = paired;
                    else copy.push(paired);
                    return copy;
                  })(),
                }));
                if (ev.lead_context_id) {
                  leadContextId.current = ev.lead_context_id;
                }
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
              case "lead_context":
                leadContextId.current = ev.id;
                break;
              case "tool_policy":
                effectivePolicyRef.current = {
                  writeMode: ev.write_mode,
                  writer: ev.writer,
                  databaseAvailable: ev.database_available,
                };
                setEffectivePolicy({
                  writeMode: ev.write_mode,
                  writer: ev.writer,
                  databaseAvailable: ev.database_available,
                });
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

  const confirmProposal = useCallback(
    async (model: string, traceId: string, proposalId: string) => {
      const update = (changes: Partial<TraceEntry>) =>
        patch(model, (answer) => ({
          ...answer,
          trace: answer.trace.map((entry) =>
            entry.id === traceId ? { ...entry, ...changes } : entry
          ),
        }));

      update({ confirming: true, confirmationError: undefined });
      try {
        const result = await confirmLeadProposal(proposalId);
        leadContextId.current = result.lead_context_id;
        update({
          confirming: false,
          hasResult: true,
          result,
          outcome: "written",
          leadContextId: result.lead_context_id,
        });
      } catch (cause) {
        update({
          confirming: false,
          confirmationError:
            cause instanceof Error ? cause.message : String(cause),
        });
      }
    },
    [patch]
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
    effectivePolicy,
    confirmProposal,
  };
}
