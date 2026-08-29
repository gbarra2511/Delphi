import { asPatch, json } from "../../shared/lib/http";

/**
 * Contrato de `store/conversations/api.py`.
 *
 * O que importa aqui é o que o tipo NÃO permite. `title` é `string | null`, e o
 * `null` é uma afirmação — ninguém nomeou — e não um buraco a preencher. Se este
 * tipo fosse `string`, a primeira tela a consumi-lo inventaria um título
 * provisório, gravaria-o sem querer no próximo `PATCH`, e renomear passaria a
 * parecer edição do que a pessoa escreveu.
 */

export type TipoDeConversa = "arena" | "relay";

export type Conversa = {
  id: string;
  /** Decide qual tela originou a conversa. */
  kind: TipoDeConversa;
  created_at: string;
  updated_at: string;
  /** `null` = ninguém nomeou. Ver a nota do módulo. */
  title: string | null;
  /** Qual perfil de estudo estava carregado. O único fio até a bateria. */
  profile: string | null;
  archived_at: string | null;
  /** Vem da consulta, não de contador guardado. */
  turns: number;
};

/**
 * Uma página, com o cursor da próxima.
 *
 * **`next_cursor` é OPACO.** Ele carrega instante e id, e foi exatamente por
 * presumir que era só o instante que a primeira versão do servidor perdia itens
 * que compartilhavam o segundo. A tela devolve o valor inteiro em `desde` e
 * nunca o constrói.
 */
export type PaginaDeConversas = {
  conversations: Conversa[];
  next_cursor: string | null;
};

export type RespostaGravada = {
  /** `local`/`remote` no Relay; a chave do modelo (`a`, `b`) na Arena. */
  role: string;
  /** O modelo RESOLVIDO, não o declarado. */
  model: string | null;
  text: string;
  timings: Record<string, number> | null;
  /** Geração interrompida no meio é dado: o turno grava com `error` cheio. */
  error: string | null;
  tool_calls: Record<string, unknown>[];
  /** Os digests das imagens que ESTA resposta mostrou. */
  assets: string[];
};

export type TurnoGravado = {
  /** 1-based, e por conversa. */
  ordinal: number;
  created_at: string;
  question: string;
  route: Record<string, unknown> | null;
  /** Qual resposta foi entregue — a que entra no histórico do turno seguinte. */
  delivered_by: string | null;
  seed: number | null;
  answers: RespostaGravada[];
};

type Filtro = {
  /** Omitido quando `null`: `?kind=` vazio reprova o padrão do servidor e vira
   *  422. "Todas" é a ausência do parâmetro, não um valor dele. */
  kind?: TipoDeConversa | null;
  incluirArquivadas?: boolean;
  limite?: number;
  /** O cursor OPACO da página anterior. */
  desde?: string | null;
};

/** A busca SEM a `?` — quem chama a escreve no literal. Ver `listar`. */
function consulta(f: Filtro): string {
  const q = new URLSearchParams();
  if (f.kind) q.set("kind", f.kind);
  if (f.incluirArquivadas) q.set("include_archived", "true");
  if (f.limite !== undefined) q.set("limit", String(f.limite));
  if (f.desde) q.set("since", f.desde);
  return q.toString();
}

/*
  O CAMINHO FICA INTEIRO EM CADA CHAMADA, e não montado por um helper.

  Havia um `rota(id)` aqui, e ele custava mais do que economizava: o teste de
  contrato de método (`tests/test_api_edges.py`) só conta como chamada de API o
  que tem `/api/…` LITERAL no corpo da chamada. Com o caminho vindo de um
  helper, as cinco rotas de mutação desta feature ficavam invisíveis para ele —
  e um método errado passaria despercebido, que é exatamente o defeito que
  aquele teste existe para pegar.

  É a mesma escolha que `features/credentials/api.ts` já faz.
*/
export const conversationsApi = {
  /*
    A `?` fica no literal, mesmo com a busca vazia: `/api/conversations?` é a
    mesma requisição, e o caminho continua legível — para quem lê e para o teste
    de contrato de método, que corta a chamada no `?`. Escondida dentro de uma
    interpolação condicional, ela faria o caminho virar `/api/conversations{p}`.
  */
  listar: (f: Filtro = {}) =>
    json<PaginaDeConversas>(`/api/conversations?${consulta(f)}`),

  obter: (id: string) =>
    json<Conversa>(`/api/conversations/${encodeURIComponent(id)}`),

  /**
   * `title` nulo LIMPA. Quem decide isso é o store, e a rota só repassa — por
   * isso a tela manda `null` em vez de omitir o campo: omitir é o padrão do
   * Pydantic, que é o mesmo `null`, e depender disso poria a regra na ausência.
   */
  renomear: (id: string, title: string | null) =>
    json<Conversa>(
      `/api/conversations/${encodeURIComponent(id)}`,
      asPatch({ title })
    ),

  // Sem corpo: as duas rotas não declaram um, e mandar `{}` sugeriria que
  // existe um campo a preencher.
  arquivar: (id: string) =>
    json<Conversa>(`/api/conversations/${encodeURIComponent(id)}/archive`, {
      method: "POST",
    }),

  desarquivar: (id: string) =>
    json<Conversa>(`/api/conversations/${encodeURIComponent(id)}/unarchive`, {
      method: "POST",
    }),

  /** Verbo SEPARADO de arquivar, e a tela confirma antes de chamar. */
  apagar: (id: string) =>
    json<void>(`/api/conversations/${encodeURIComponent(id)}`, {
      method: "DELETE",
    }),

  turnos: (id: string) =>
    json<{ turns: TurnoGravado[] }>(
      `/api/conversations/${encodeURIComponent(id)}/turns`
    ),
};
