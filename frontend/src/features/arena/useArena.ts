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
  /**
   * `unknown`, e o tipo anterior era uma MENTIRA que já custou a tela.
   *
   * Era `Record<string, unknown>`, e resultado de ferramenta nem sempre é
   * objeto: `discoverAvailableMedias` devolve TEXTO, porque é assim que o
   * dataset real responde. O tipo prometia objeto, o componente `Trace`
   * escreveu `"error" in payload`, e `in` sobre string levanta `TypeError` — o
   * `ErrorBoundary` trocava a Arena inteira por uma tela de erro. `Trace` já
   * tinha sido consertado para tratar `unknown`; o tipo é que continuava
   * afirmando o contrário, e um turno retomado do disco teria precisado de um
   * `as` para entrar aqui — um `as` que reintroduz a promessa.
   */
  payload: unknown;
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

/**
 * Um turno gravado como o `Exchange` que a Arena desenha.
 *
 * A chave de cada resposta é o `role` gravado, que na Arena é a chave do modelo
 * (`a`, `b`) — a mesma que as colunas usam. Uma conversa que rodou com um modelo
 * só volta com uma coluna preenchida, e a outra diz "não participou deste turno",
 * que é exatamente o que aconteceu.
 *
 * O rastro volta em DUAS entradas por chamada — a chamada e o resultado —, e não
 * numa só: é a forma que o stream ao vivo produz, e a tela desenha uma linha por
 * entrada. Colapsar as duas aqui faria um turno retomado mostrar metade das
 * linhas de um turno recém-gerado, com a mesma conversa em disco.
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
          trace: resposta.tool_calls.flatMap((c): TraceEntry[] => [
            { kind: "call", tool: c.tool, payload: c.arguments ?? {} },
            // Chamada sem resultado é o turno que morreu no meio. Inventar uma
            // linha de resultado vazia diria que a ferramenta respondeu.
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
