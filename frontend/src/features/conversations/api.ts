import { asPatch, json } from "../../shared/lib/http";
import type {
  Conversa,
  TipoDeConversa,
  TurnoGravado,
} from "../../shared/lib/conversas";

/**
 * Contrato de `store/conversations/api.py` — a parte que é DESTA tela.
 *
 * ## O que subiu para `shared/`, e por quê
 *
 * `Conversa`, `TurnoGravado` e `RespostaGravada` estavam declarados aqui, e
 * passaram a ter três leitores: esta tela, a Arena e o Roteamento — as duas
 * últimas porque agora retomam a conversa mais recente ao montar. `features/`
 * não importa de `features/`, então o contrato de fio mora em
 * `shared/lib/conversas.ts` e é reexportado aqui para quem já o importava deste
 * caminho. Declará-lo duas vezes daria duas verdades sobre a mesma resposta
 * HTTP, e a cópia esquecida seria a que continua prometendo
 * `tool_calls: Record<string, unknown>[]` no dia em que o servidor mudar.
 *
 * O que NÃO subiu: renomear, arquivar, apagar e a paginação por cursor. São
 * gestos de uma tela só.
 */

export type {
  Conversa,
  RespostaGravada,
  TipoDeConversa,
  TurnoGravado,
} from "../../shared/lib/conversas";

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
