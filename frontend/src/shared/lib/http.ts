/**
 * O transporte, e só ele. Cada feature declara os próprios tipos e rotas.
 *
 * O ponto desta função é traduzir o erro do FastAPI (`{"detail": "..."}`) para
 * um `Error` com mensagem útil. Sem isso a tela mostraria "Failed to fetch" —
 * uma frase que não diz se o servidor caiu, se a rota não existe ou se o run
 * pedido não está no disco.
 */
export async function json<T>(url: string, init?: RequestInit): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(url, init);
  } catch (causa) {
    throw new Error(
      `Could not reach the server (${url}). Is it up? ` +
        `Suba com \`uv run delphi\`.`,
      { cause: causa }
    );
  }

  if (!resp.ok) {
    const corpo = await resp.json().catch(() => ({}));
    throw new Error(corpo.detail ?? semDetalhe(resp, url, init));
  }

  return resp.json() as Promise<T>;
}

/**
 * A mensagem quando o servidor recusa e NÃO manda `detail`.
 *
 * Era `corpo.detail ?? "Request failed (HTTP 405)."`, com um `catch` que punha
 * `resp.statusText` no lugar do detail — então a tela mostrava "Method Not
 * Allowed" e mais nada. Foi exatamente o que apareceu na tela de anotação: a
 * pessoa preenchia o par, clicava, e recebia jargão de HTTP em vermelho.
 *
 * "Method Not Allowed" e "Not Found" numa rota que a aplicação chama sozinha
 * nunca são culpa de quem está usando: são erro de programação. A mensagem diz
 * isso, porque a alternativa é a pessoa reler o que digitou procurando o que
 * ela fez de errado.
 */
function semDetalhe(resp: Response, url: string, init?: RequestInit): string {
  const metodo = init?.method ?? "GET";
  if (resp.status === 405 || resp.status === 404) {
    return (
      `The app called ${metodo} ${url} and the server does not serve that ` +
      `(HTTP ${resp.status}). This is a bug in the app, not in what you typed.`
    );
  }
  if (resp.status >= 500) {
    return (
      `The server failed handling ${metodo} ${url} (HTTP ${resp.status}). ` +
      `The traceback is in the terminal running \`uv run delphi\`.`
    );
  }
  return `${metodo} ${url} was refused (HTTP ${resp.status}).`;
}

/*
  ── O CORPO JSON, COM O MÉTODO EXPLÍCITO ─────────────────────────────────

  Havia um `asJson(body)` só, e ele fixava `method: "PUT"`. Foi escrito para
  `PUT /api/config`, estava certo para `PUT /api/tools/{name}`, e a tela de
  anotação o reusou para `POST /api/annotate/{id}/submit` — que só aceita POST.

  O envio saía como PUT, o FastAPI devolvia 405, e a tela mostrava "Method Not
  Allowed". O fluxo inteiro de rotulagem humana estava quebrado: a pessoa
  julgava o par, clicava, e nada era gravado. E não havia como suspeitar do
  helper, porque o nome dele não menciona método nenhum.

  Agora o método está no NOME. Não há mais um padrão silencioso para herdar
  errado, e um `asPost` chamando rota de PUT é visível na linha da chamada.
*/

const comCorpo = (metodo: "POST" | "PUT", body: unknown): RequestInit => ({
  method: metodo,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const asPost = (body: unknown): RequestInit => comCorpo("POST", body);
export const asPut = (body: unknown): RequestInit => comCorpo("PUT", body);
