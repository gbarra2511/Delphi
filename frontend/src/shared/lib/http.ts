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
    throw new Error(mensagemDoDetalhe(corpo.detail, resp, url, init));
  }

  // 204 não tem corpo, e `Response.json()` num corpo vazio REJEITA com
  // `SyntaxError`. Sem esta linha, `DELETE /api/conversations/{id}` — que
  // devolve 204 — apagava no servidor e reportava falha na tela; a pessoa
  // tentava de novo, recebia 404, e o 404 parecia confirmar que não apagou.
  if (resp.status === 204) return undefined as T;

  return resp.json() as Promise<T>;
}

/**
 * O `detail` do FastAPI, que nem sempre é string.
 *
 * `throw new Error(corpo.detail)` com detail de dicionário produzia
 * `[object Object]` na tela. As rotas de armazenamento devolvem dicionário
 * justamente nos caminhos que mais importam — o 400 de URL que o banco recusou,
 * os 409 de migração, o 503 de armazenamento indisponível —, e `reason` e `hint`
 * já chegam sanitizados e acionáveis. Perdê-los deixava a tela com o pior texto
 * possível num momento em que existia o melhor.
 */
function mensagemDoDetalhe(
  detail: unknown,
  resp: Response,
  url: string,
  init?: RequestInit
): string {
  if (typeof detail === "string" && detail) return detail;

  if (detail && typeof detail === "object") {
    const d = detail as { reason?: string; hint?: string };
    // `reason` diz o que aconteceu, `hint` diz o que fazer. Os dois, quando há
    // os dois: sozinho, `reason` deixa a pessoa sem próximo passo.
    const partes = [d.reason, d.hint].filter(Boolean);
    if (partes.length) return partes.join(" ");
  }

  return semDetalhe(resp, url, init);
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

const comCorpo = (
  metodo: "POST" | "PUT" | "PATCH",
  body: unknown
): RequestInit => ({
  method: metodo,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const asPost = (body: unknown): RequestInit => comCorpo("POST", body);
export const asPut = (body: unknown): RequestInit => comCorpo("PUT", body);
//: `PATCH` é edição PARCIAL, e é o método certo para renomear uma conversa —
//: o corpo manda `title` e mais nada. Existe pela mesma razão que os dois
//: acima: o método no NOME. Um `asJson` genérico foi o que fixou `PUT` num
//: envio de anotação e devolveu 405 embaixo de um par já julgado.
export const asPatch = (body: unknown): RequestInit => comCorpo("PATCH", body);
