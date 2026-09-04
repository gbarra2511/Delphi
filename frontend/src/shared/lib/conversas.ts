import { json } from "./http";
import type { Timings } from "./domain";

/**
 * A CONVERSA GRAVADA, do lado de quem a lê de volta.
 *
 * ## Por que isto mora em `shared/`
 *
 * Três telas leem turno gravado: a lista de Conversas, a Arena e o Roteamento —
 * as duas últimas porque **passaram a retomar a conversa mais recente ao
 * montar**. `features/` não importa de `features/` (regra verificada em
 * `test_frontend_architecture.py`), então o contrato de fio subiu para cá. É a
 * mesma história de `shared/lib/runs.ts`, que subiu quando a terceira tela
 * passou a navegar pela lista de rodadas.
 *
 * O que NÃO subiu: renomear, arquivar, apagar e a paginação por cursor. São
 * gestos de uma tela só — a de Conversas —, e continuam em `features/`.
 *
 * ## O defeito que a retomada consertou
 *
 * A spec de armazenamento define o MVP como *"uma conversa de Arena ou Relay
 * sobrevive a um F5"*. Os turnos passaram a ser gravados, e a metade que faltava
 * era a que a pessoa sente: recarregar `/arena` ou `/routing` abria a tela
 * vazia, com a conversa inteira em disco e nenhum caminho de volta para dentro
 * dela. Sobreviver na tabela não é sobreviver.
 */

export type TipoDeConversa = "arena" | "relay";

/**
 * `title` é `string | null`, e o `null` é uma afirmação — ninguém nomeou — e não
 * um buraco a preencher. Se este tipo fosse `string`, a primeira tela a
 * consumi-lo inventaria um título provisório, gravaria-o sem querer no próximo
 * `PATCH`, e renomear passaria a parecer edição do que a pessoa escreveu.
 */
export type Conversa = {
  id: string;
  /** Decide qual tela originou a conversa. */
  kind: TipoDeConversa;
  created_at: string;
  updated_at: string;
  /** `null` = ninguém nomeou. Ver a nota acima. */
  title: string | null;
  /** Qual perfil de estudo estava carregado. O único fio até a bateria. */
  profile: string | null;
  archived_at: string | null;
  /** Vem da consulta, não de contador guardado. */
  turns: number;
};

/**
 * Uma chamada de ferramenta como ela foi GRAVADA: as quatro chaves, sempre.
 *
 * `result` é `unknown` e não `Record<string, unknown>` porque resultado de
 * ferramenta nem sempre é objeto — `discoverAvailableMedias` devolve TEXTO, e é
 * assim que o dataset real responde. Um tipo que promete objeto faz o
 * consumidor escrever `"error" in resultado`, que levanta `TypeError` sobre
 * string; isso já trocou a Arena inteira por uma tela de erro uma vez.
 *
 * `result: null` é o caso normal do turno que morreu entre a chamada e a
 * resposta — no Postgres a coluna existe e volta nula, e em disco
 * `_normalizar_chamada` preenche as quatro chaves justamente para que os dois
 * backends não divirjam aqui.
 */
export type ChamadaGravada = {
  /** 1-based, e é ela que dá a ORDEM em que o modelo chamou. */
  ordinal: number;
  /** Opcional enquanto conversas antigas ainda usam o protocolo legado. */
  call_id?: string | null;
  tool: string;
  arguments: Record<string, unknown> | null;
  result: unknown;
  outcome?: string | null;
  proposal_id?: string | null;
  lead_context_id?: string | null;
};

export type RespostaGravada = {
  /** `local`/`remote` no Relay; a chave do modelo (`a`, `b`) na Arena. */
  role: string;
  /** O modelo RESOLVIDO, não o declarado. */
  model: string | null;
  text: string;
  /**
   * As medições, ou `null` quando não houve nenhuma.
   *
   * Dicionário aberto e não `Timings` porque é isso que o fio entrega: o remoto
   * não streama e grava `null`, e o turno que morreu antes do `DoneEvent` também.
   * Quem quer os seis campos passa por `medicoesGravadas`.
   */
  timings: Record<string, number> | null;
  /** Geração interrompida no meio é dado: o turno grava com `error` cheio. */
  error: string | null;
  tool_calls: ChamadaGravada[];
  /**
   * Os digests das imagens que ESTA resposta mostrou.
   *
   * É a lista que o servidor derivou das chamadas em `tools/midias.py` e gravou
   * — a mesma que a auditoria usa. Ao retomar, ela é preferida à derivação do
   * cliente: sobrevive a um `tool_calls` podado, e é ordenada e sem repetição
   * nos dois backends.
   */
  assets: string[];
};

export type TurnoGravado = {
  /** 1-based, e por conversa. */
  ordinal: number;
  created_at: string;
  question: string;
  /**
   * A nota do roteador, `Decisao.to_dict()` mais `predicted`.
   *
   * **É o campo que faz o limiar retroativo existir.** Mover o corte é
   * `nota < limiar` sobre o que já está em disco, sem gerar nada — então um
   * histórico retomado sem `route` mataria em silêncio o recurso mais
   * convincente da tela de Roteamento. `Record<string, unknown>` e não um tipo
   * fechado porque quem lê é quem sabe o que espera; ver `rotaGravada` em
   * `features/relay/useRelay.ts`.
   */
  route: Record<string, unknown> | null;
  /** Qual resposta foi entregue — a que entra no histórico do turno seguinte. */
  delivered_by: string | null;
  seed: number | null;
  answers: RespostaGravada[];
};

/**
 * As seis medições, ou nada.
 *
 * O fio entrega um dicionário aberto: o backend em disco guarda o que o gerador
 * mediu, e o remoto não mede nada. Uma tela que fizesse `timings as Timings`
 * desenharia `NaN tok/s` num turno remoto retomado — pior que campo ausente,
 * porque parece medição. Todas as seis, ou `undefined`.
 */
export function medicoesGravadas(
  bruto: Record<string, number> | null | undefined
): Timings | undefined {
  if (!bruto) return undefined;
  const campos = [
    "ttft_ms",
    "prompt_tokens",
    "tokens_generated",
    "generation_ms",
    "total_ms",
    "tokens_per_second",
  ] as const;
  for (const campo of campos) {
    if (typeof bruto[campo] !== "number" || !Number.isFinite(bruto[campo])) {
      return undefined;
    }
  }
  return {
    ttft_ms: bruto.ttft_ms,
    prompt_tokens: bruto.prompt_tokens,
    tokens_generated: bruto.tokens_generated,
    generation_ms: bruto.generation_ms,
    total_ms: bruto.total_ms,
    tokens_per_second: bruto.tokens_per_second,
  };
}

/**
 * Qual das respostas do turno ENTROU no histórico — a que o modelo leu.
 *
 * Espelha `_resposta_entregue` do store, e a lei é de lá: `delivered_by` manda;
 * sem ele (Arena, onde não há entrega) cai na primeira; e resposta com `error`
 * não serve de histórico porque não houve texto que o modelo pudesse ter lido.
 *
 * Duplicar a regra no cliente é o preço de o servidor não expor
 * `historico_entregue` por HTTP — o que o fio entrega é `/turns`. A alternativa
 * era a tela inventar a sua própria noção de "o que valeu", e aí o turno
 * seguinte de uma conversa retomada iria ao modelo com um contexto diferente do
 * que a mesma conversa produziria pelo servidor.
 */
export function respostaEntregue(
  turno: TurnoGravado
): RespostaGravada | undefined {
  const validas = turno.answers.filter((a) => a.error === null && a.text);
  if (validas.length === 0) return undefined;
  if (turno.delivered_by) {
    const entregue = validas.find((a) => a.role === turno.delivered_by);
    if (entregue) return entregue;
  }
  return validas[0];
}

/**
 * A conversa como o modelo a vê: pergunta e a resposta ENTREGUE de cada turno.
 *
 * A pergunta entra SEMPRE, mesmo quando nenhuma resposta serve — é o que
 * `historico_entregue` faz, e apagá-la faria o modelo receber uma conversa em
 * que a pessoa nunca perguntou aquilo. O turno que falhou continua no
 * histórico como pergunta; o que não entra é o texto de erro, que não é fala de
 * modelo nenhum.
 *
 * ## Por que NÃO se chama `historicoEntregue`
 *
 * Esse nome existiu em `useRelay`, derivando o histórico do ESTADO dentro do
 * updater do `setTurnos` — o clássico "o updater não roda na hora", que mandava
 * `history: []` no segundo turno. Foi apagado, e um teste guarda o nome naquele
 * arquivo. Reusá-lo aqui reabriria a porta pela qual o bug entrou: esta função
 * lê o que veio do DISCO, e o nome diz isso.
 */
export function historicoDoDisco(
  turnos: TurnoGravado[]
): { role: string; content: string }[] {
  const historico: { role: string; content: string }[] = [];
  for (const turno of turnos) {
    historico.push({ role: "user", content: turno.question });
    const entregue = respostaEntregue(turno);
    if (entregue) {
      historico.push({ role: "assistant", content: entregue.text });
    }
  }
  return historico;
}

/**
 * O estado da retomada, e os quatro casos são leituras diferentes da tela.
 *
 * `vazia` e `indisponivel` NÃO são a mesma coisa, e é por isso que são dois
 * valores: "nunca houve conversa deste tipo" é a máquina nova, e "o store não
 * respondeu" é o Postgres fora do ar com a conversa intacta lá dentro. A
 * primeira não tem conserto porque não há defeito; a segunda manda a pessoa
 * para a tela de Armazenamento.
 */
export type Retomada =
  | { estado: "buscando" }
  | { estado: "vazia" }
  | { estado: "indisponivel"; motivo: string }
  | { estado: "pronta"; conversa: Conversa; turnos: TurnoGravado[] };

/**
 * A conversa mais recente daquele tipo, com os turnos dela — para OFERECER.
 *
 * ## Duas requisições, e as duas antes de mostrar o convite
 *
 * A lista dá identidade e tamanho; os turnos são o que se retoma. Buscar os
 * turnos só no clique deixaria o convite ser uma promessa que ainda pode falhar
 * — e um botão "retomar" que abre um erro é pior que nenhum botão. Custa duas
 * chamadas de leitura na montagem da tela, contra `limit=1`.
 *
 * ## Falhar aqui não é erro DESTA tela
 *
 * O store fora do ar não impede conversar: a Arena e o Roteamento funcionam sem
 * gravar, e é o frame `storage` do primeiro turno que diz isso na hora em que
 * acontece. Então a falha vira `indisponivel` com o motivo — o convite não
 * aparece, e a linha diz por que — em vez de um banner vermelho na montagem de
 * uma tela que está inteira.
 */
export async function conversaParaRetomar(
  kind: TipoDeConversa
): Promise<Retomada> {
  try {
    // `limit=1`: a retomada é sobre UMA conversa, a mais recentemente mexida.
    // O `listar` do store ordena por `updated_at`, então uma conversa antiga
    // que voltou a ser usada é a que volta — e não a criada por último.
    const pagina = await json<{ conversations: Conversa[] }>(
      `/api/conversations?kind=${kind}&limit=1`
    );
    const conversa = pagina.conversations[0];
    if (!conversa) return { estado: "vazia" };

    const { turns } = await json<{ turns: TurnoGravado[] }>(
      `/api/conversations/${encodeURIComponent(conversa.id)}/turns`
    );
    // Conversa sem turno existe: `gravar_turno` pode falhar depois de `criar`,
    // e a lista mostra `turns: 0`. Retomar uma dessas colaria os turnos novos
    // numa conversa que nunca teve nenhum, e o convite anunciaria histórico que
    // não há.
    if (turns.length === 0) return { estado: "vazia" };

    return { estado: "pronta", conversa, turnos: turns };
  } catch (erro) {
    return {
      estado: "indisponivel",
      motivo: erro instanceof Error ? erro.message : String(erro),
    };
  }
}
