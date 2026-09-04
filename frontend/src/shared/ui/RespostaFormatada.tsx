import Markdown, { type Components } from "react-markdown";

const COMPONENTES: Components = {
  h1: ({ children }) => (
    <h3 className="mt-4 text-base font-semibold text-primary first:mt-0">
      {children}
    </h3>
  ),
  h2: ({ children }) => (
    <h3 className="mt-4 text-base font-semibold text-primary first:mt-0">
      {children}
    </h3>
  ),
  h3: ({ children }) => (
    <h3 className="mt-4 text-sm font-semibold text-primary first:mt-0">
      {children}
    </h3>
  ),
  p: ({ children }) => <p className="my-0 mt-3 first:mt-0">{children}</p>,
  ul: ({ children }) => (
    <ul className="my-3 list-disc space-y-1 pl-5">{children}</ul>
  ),
  ol: ({ children }) => (
    <ol className="my-3 list-decimal space-y-1 pl-5">{children}</ol>
  ),
  li: ({ children }) => <li className="pl-0.5">{children}</li>,
  blockquote: ({ children }) => (
    <blockquote className="my-3 border-l-2 border-default pl-3 text-secondary">
      {children}
    </blockquote>
  ),
  a: ({ href, children }) => (
    <a
      href={href}
      target={href?.startsWith("http") ? "_blank" : undefined}
      rel={href?.startsWith("http") ? "noreferrer" : undefined}
      className="font-medium underline decoration-[color:var(--border-strong)] underline-offset-2 hover:text-primary"
    >
      {children}
    </a>
  ),
  code: ({ children }) => (
    <code className="rounded bg-sunken px-1 py-0.5 font-mono text-[0.9em]">
      {children}
    </code>
  ),
  /*
   * MARKDOWN DE IMAGEM NÃO VIRA `<img>`. Duas razões, e a segunda pesa mais.
   *
   * 1. Sempre quebra. O modelo escreve `![foto](url)` com uma URL que ele
   *    inventa — ele não tem como saber a nossa. As fotos reais são servidas
   *    por digest em `/api/assets/{sha}/bytes`, e os cartões de mídia já as
   *    mostram. O sintoma era três caixas vazias com um "?" no meio da fala.
   *
   * 2. É vetor de exfiltração. Um `src` externo escrito pelo modelo faz o
   *    navegador buscar aquela URL: vaza que a conversa aconteceu e o que o
   *    modelo puser no caminho. O cabeçalho deste arquivo já promete "sem HTML
   *    bruto"; imagem em markdown passava por baixo dessa promessa.
   *
   * O texto alternativo SOBREVIVE. Ele é fala do modelo — "Varanda", "Sala" —
   * e apagá-lo tiraria da conversa uma palavra que o modelo disse. O que não
   * sobrevive é a requisição.
   */
  img: ({ alt }) =>
    alt ? <span className="text-secondary italic">{alt}</span> : null,
};

/** Markdown do modelo, sem HTML bruto: preserva a fala e elimina sintaxe crua. */
export function RespostaFormatada({
  texto,
  streaming = false,
  className = "",
}: {
  texto: string;
  streaming?: boolean;
  className?: string;
}) {
  return (
    <div
      className={`min-w-0 text-base leading-relaxed text-primary [overflow-wrap:anywhere] ${className}`}
    >
      <Markdown components={COMPONENTES}>{texto}</Markdown>
      {streaming && <span className="cursor-stream" aria-hidden="true" />}
    </div>
  );
}

export default RespostaFormatada;
