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
      `Não consegui falar com o servidor (${url}). Ele está no ar? ` +
        `Suba com \`uv run delphi\`.`,
      { cause: causa }
    );
  }

  if (!resp.ok) {
    const corpo = await resp.json().catch(() => ({ detail: resp.statusText }));
    throw new Error(
      corpo.detail ?? `Falha na requisição (HTTP ${resp.status}).`
    );
  }

  return resp.json() as Promise<T>;
}

export const asJson = (body: unknown): RequestInit => ({
  method: "PUT",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});
