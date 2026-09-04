import { useCallback, useEffect, useRef, useState } from "react";
import {
  streamRelay,
  type Destino,
  type Estagio,
  type Momento,
  type Timings,
} from "./api";
import {
  conversaParaRetomar,
  historicoDoDisco,
  medicoesGravadas,
  type RespostaGravada,
  type Retomada,
  type TurnoGravado,
} from "../../shared/lib/conversas";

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
  /**
   * Os digests que esta resposta mostrou, quando ela vem do DISCO.
   *
   * `undefined` enquanto o turno acontece ao vivo, e aí a bolha deriva do rastro
   * de ferramentas (`digestsDeResultados`) — é a única fonte que existe antes de
   * haver turno gravado. Depois de gravado, a lista do servidor é melhor: é a
   * mesma que a auditoria usa, vem ordenada e sem repetição nos dois backends, e
   * sobrevive a um `tool_calls` que o store venha a podar.
   */
  assets?: string[];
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

/* ── A TRILHA DE FERRAMENTA SEGUE O ESTÁGIO ────────────────────────────────
 *
 * Os dois handlers escreviam em `t.local.trace` para qualquer estágio. Enquanto
 * o remoto não tinha ferramentas, o defeito era invisível — nenhum evento de
 * ferramenta chegava com `stage: "remote"`. Agora o remoto passa pelo mesmo
 * laço agêntico do local, e uma busca feita pelo modelo grande apareceria
 * atribuída ao pequeno: a tela afirmaria que quem consultou o catálogo foi o
 * local, que é o oposto do que aconteceu.
 *
 * `judge` não tem trilha — ele não chama ferramenta —, e um estágio
 * desconhecido devolve o turno intacto em vez de inventar uma coluna.
 */

const aplicaNaResposta = (
  t: Turno,
  stage: string | undefined,
  muda: (r: Resposta) => Resposta,
): Turno => {
  if (stage === "remote") return { ...t, remote: muda(t.remote ?? vazia()) };
  if (stage === "local") return { ...t, local: muda(t.local) };
  return t;
};

const aplicaChamada = (
  t: Turno,
  stage: string | undefined,
  tool: string,
  args?: Record<string, unknown>,
): Turno =>
  aplicaNaResposta(t, stage, (r) => ({
    ...r,
    trace: [...r.trace, { tool, arguments: args }],
  }));

const aplicaResultado = (
  t: Turno,
  stage: string | undefined,
  tool: string,
  result: unknown,
): Turno =>
  aplicaNaResposta(t, stage, (r) => {
    const trace = r.trace.slice();
    for (let i = trace.length - 1; i >= 0; i--) {
      if (trace[i].tool === tool && trace[i].result === undefined) {
        trace[i] = { ...trace[i], result };
        return { ...r, trace };
      }
    }
    // Resultado sem chamada não é descartado: é o modelo tendo usado uma
    // ferramenta cujo pedido não chegou ao stream, e sumir com ele esconderia
    // o dado que o modelo de fato leu.
    return { ...r, trace: [...trace, { tool, result }] };
  });

/* ── A CONVERSA QUE VOLTA DO DISCO ─────────────────────────────────────────
 *
 * A spec de armazenamento pede que uma conversa sobreviva a um F5. Gravar era
 * metade: o roteador gravava `route` e `delivered_by` de cada turno, a tela de
 * Conversas mostrava tudo, e `/routing` recarregava VAZIA — com a conversa
 * intacta a uma consulta de distância e nenhum caminho de volta para dentro
 * dela.
 *
 * O que se remonta aqui não é uma transcrição: é o `Turno` inteiro, com a nota
 * do juiz. **É `route` que faz o limiar retroativo funcionar** — a fita, a linha
 * de resumo e o cartão de cada turno reclassificam por `nota < limiar` sobre o
 * que já está em disco, sem gastar nada. Um histórico retomado sem `rota`
 * desenharia células "pendente" e uma conta de zero turnos: o recurso mais
 * convincente da tela morrendo em silêncio, com a tela parecendo inteira.
 */

/**
 * A nota do juiz como ela foi GRAVADA — `Decisao.to_dict()` mais `predicted`.
 *
 * Valida campo por campo em vez de fazer `as Rota`: o que vem do fio é
 * `Record<string, unknown>`, e um cast faria `escalate: undefined` virar `false`
 * silenciosamente — a conversa retomada apareceria inteira em "local", que é uma
 * afirmação sobre o roteador, e falsa.
 *
 * `confidence` é `number | null`, e o `null` não é confiança zero: é o juiz sem
 * rótulo utilizável, que `escalariaNoLimiar` escala por precaução. Qualquer
 * outra coisa (ausente, string) volta como `null` pela mesma razão — não se sabe.
 */
function rotaGravada(bruta: Record<string, unknown> | null): Rota | null {
  if (!bruta || typeof bruta.escalate !== "boolean") return null;
  const confianca = bruta.confidence;
  const limiar = bruta.threshold;
  return {
    escalate: bruta.escalate,
    confidence: typeof confianca === "number" ? confianca : null,
    // `threshold` não é opcional em `Rota` — ele é o corte que VIGORAVA, e o
    // cartão o mostra ao lado do controle atual. Turno sem ele gravado é
    // registro incompleto, e `0` e o menos ruim dos valores possíveis: nenhum
    // limiar plausível é inventado, e a reclassificação — que compara a nota com
    // o controle de AGORA, não com este campo — continua correta.
    threshold: typeof limiar === "number" ? limiar : 0,
    label: typeof bruta.label === "string" ? bruta.label : "",
    rationale: typeof bruta.rationale === "string" ? bruta.rationale : "",
    reason: typeof bruta.reason === "string" ? bruta.reason : "",
    predicted: bruta.predicted === true,
  };
}

function respostaRetomada(gravada: RespostaGravada): Resposta {
  const medicoes = medicoesGravadas(gravada.timings);
  return {
    text: gravada.text,
    // Chamada e resultado são UM objeto, do mesmo jeito que o `tool_result` ao
    // vivo casa com a chamada pendente em vez de empilhar outra linha.
    trace: gravada.tool_calls.map((c) => ({
      tool: c.tool,
      arguments: c.arguments ?? undefined,
      // `null` no fio é "não houve resultado" — o turno morreu entre a chamada e
      // a resposta. `undefined` é o que a bolha lê como pendente, e é o mesmo
      // estado.
      result: c.result === null ? undefined : c.result,
    })),
    streaming: false,
    timings: medicoes,
    ms: medicoes?.total_ms,
    /*
     * O ERRO GRAVADO APARECE, e essa é uma decisão sobre honestidade.
     *
     * Uma resposta que falhou está em disco com `error` cheio. Esconder o turno
     * faria a transcrição afirmar que a pergunta nunca foi feita — e ela foi,
     * custou a geração, e no Roteamento ela tem `route` gravado, que entra na
     * conta do limiar retroativo. O que o erro NÃO faz é virar contexto: o texto
     * de uma falha não é fala de modelo nenhum, e `historicoDoDisco` o exclui.
     */
    error: gravada.error ?? undefined,
    model: gravada.model ?? undefined,
    assets: gravada.assets,
  };
}

/**
 * Um turno gravado como o `Turno` que esta tela desenha.
 *
 * ## O momento sai de `predicted`, e não de um padrão
 *
 * `predicted: true` só existe no modo `antes` (ver `relay.py`), então ele é a
 * evidência de qual momento decidiu aquele turno — e é o que a `PipelineRail` e
 * a ordem do cartão leem. Fixar "depois" para todo turno retomado poria o cartão
 * do roteador depois de uma resposta local que nunca correu.
 *
 * ## Os estágios são deduzidos do que EXISTE
 *
 * Nada de estágio é gravado, e não deveria ser: estágio é o andamento de um
 * turno que está acontecendo. O que sobra em disco é o resultado — quais
 * respostas existem, quais falharam, se houve nota —, e é dele que a trilha se
 * remonta. `pulado` e não `esperando` no que não correu: um turno terminado com
 * um passo em "esperando" faria a tela parecer travada.
 */
function turnoRetomado(gravado: TurnoGravado): Turno {
  const local = gravado.answers.find((a) => a.role === "local");
  const remoto = gravado.answers.find((a) => a.role === "remote");
  const rota = rotaGravada(gravado.route);
  const entregue: Destino | null =
    gravado.delivered_by === "local" || gravado.delivered_by === "remote"
      ? gravado.delivered_by
      : null;

  const respostaLocal = local ? respostaRetomada(local) : null;
  const respostaRemota = remoto ? respostaRetomada(remoto) : null;

  const ms: Partial<Record<Estagio, number>> = {};
  if (respostaLocal?.ms !== undefined) ms.local = respostaLocal.ms;
  if (respostaRemota?.ms !== undefined) ms.remote = respostaRemota.ms;

  return {
    // `r` de retomado, e o prefixo importa: o contador dos turnos ao vivo
    // produz `t1`, `t2`… e reinicia a cada recarga da página. Sem prefixos
    // distintos, o primeiro turno novo depois de uma retomada de três colidiria
    // com um turno já na tela, e a `key` do React reusaria o nó errado.
    id: `r${gravado.ordinal}`,
    question: gravado.question,
    local: respostaLocal ?? { text: "", trace: [], streaming: false },
    rota,
    remote: respostaRemota,
    entregue,
    estagios: {
      local: !local ? "pulado" : local.error ? "falhou" : "feito",
      // Sem `route` não houve decisão gravada, e desenhar o juiz como "feito"
      // afirmaria um julgamento que não existe.
      judge: rota ? "feito" : "pulado",
      remote: !remoto ? "pulado" : remoto.error ? "falhou" : "feito",
    },
    ms,
    momento: rota?.predicted ? "antes" : local ? "depois" : "antes",
  };
}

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

  /**
   * A conversa gravada mais recente, buscada na montagem e OFERECIDA.
   *
   * Estado e não ref: é ela que decide se o convite aparece no estado vazio, e a
   * tela precisa renderizar de novo quando a busca volta. Ver
   * `ConviteDeRetomada` para por que oferecer em vez de retomar sozinho.
   */
  const [retomada, setRetomada] = useState<Retomada>({ estado: "buscando" });

  useEffect(() => {
    // `cancelado` e não `AbortController`: são duas leituras curtas, e o que
    // importa é não chamar `setRetomada` depois que a tela saiu — em StrictMode
    // o efeito roda duas vezes, e sem a guarda a segunda resposta escreveria
    // sobre um componente desmontado.
    let cancelado = false;
    void conversaParaRetomar("relay").then((r) => {
      if (!cancelado) setRetomada(r);
    });
    return () => {
      cancelado = true;
    };
  }, []);

  /**
   * Adotar a conversa gravada: os turnos na tela, o histórico no ref, o id no
   * ref — e o próximo turno cai DENTRO dela, que é o ponto.
   *
   * O histórico sai de `historicoDoDisco`, que espelha o `historico_entregue`
   * do store: pergunta mais a resposta que foi ENTREGUE. Derivar aqui outra
   * noção de "o que valeu" faria o turno seguinte de uma conversa retomada ir ao
   * modelo com um contexto diferente do que a mesma conversa produz pelo
   * servidor — e num roteador isso muda a decisão, não só o texto.
   */
  const retomar = useCallback(() => {
    if (retomada.estado !== "pronta") return;
    setTurnos(retomada.turnos.map(turnoRetomado));
    historicoRef.current = historicoDoDisco(retomada.turnos);
    conversaIdRef.current = retomada.conversa.id;
    setError(null);
    // O convite cumpriu o papel. Mantê-lo faria a tela oferecer retomar o que já
    // está retomado.
    setRetomada({ estado: "vazia" });
  }, [retomada]);

  const reset = useCallback(() => {
    setTurnos([]);
    setError(null);
    historicoRef.current = [];
    // Limpar começa uma conversa NOVA — o id antigo colaria as duas numa só.
    conversaIdRef.current = null;
    /*
     * E O CONVITE NÃO VOLTA, que é o defeito que esta linha existe para impedir.
     *
     * Sem ela: a pessoa retoma três turnos, decide que queria começar limpo,
     * clica no lixo — e a tela volta ao estado vazio oferecendo de novo
     * exatamente a conversa que ela acabou de dispensar. O clique no lixo é a
     * resposta "não" ao convite, e um convite que reaparece depois do "não" é
     * como se ensina alguém a ignorar o canto da tela onde ele mora.
     */
    setRetomada({ estado: "vazia" });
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
              /*
               * A TRILHA SEGUE O ESTÁGIO DO EVENTO.
               *
               * Isto escrevia em `t.local.trace` para qualquer estágio. Enquanto
               * o remoto não tinha ferramentas o defeito era invisível; agora
               * ele passa pelo mesmo laço agêntico do local, e uma busca feita
               * pelo modelo grande apareceria atribuída ao pequeno — a tela
               * afirmaria que quem consultou o catálogo foi o local.
               */
              patch((t) => aplicaChamada(t, e.stage, e.tool, e.arguments));
            } else if (e.type === "tool_result") {
              // Casa com a chamada pendente do mesmo nome em vez de empilhar
              // outra linha: chamada e resultado são um objeto, e mostrá-los
              // separados obrigaria o leitor a emparelhar de olho.
              patch((t) => aplicaResultado(t, e.stage, e.tool, e.result));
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

  return { turnos, busy, error, send, reset, setError, retomada, retomar };
}
