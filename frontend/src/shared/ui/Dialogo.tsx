import { useEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { XIcon } from "./Icons";
import { useT } from "../i18n";

/**
 * Um diálogo modal, com as quatro coisas que fazem um modal se comportar.
 *
 * ## Por que isto é um componente e não um `<div>` por cima da tela
 *
 * A gaveta do `AppShell` foi escrita como `<div>` sobreposto, e faltava tudo:
 * `Escape` não fechava, a página atrás continuava rolando, `Tab` saía do painel
 * e passeava pelo conteúdo invisível atrás do overlay, e ao fechar o foco caía
 * em lugar nenhum em vez de voltar ao botão que abriu.
 *
 * **Nenhuma das quatro aparece numa captura de tela.** Todas aparecem para quem
 * navega por teclado, e essa pessoa fica presa: o foco está dentro de um painel
 * que ela não vê mais, e não há atalho para sair. O `AppShell` acabou pagando
 * essas quatro correções à mão; escrever a segunda cópia à mão seria garantir
 * que uma das duas fica atrás da outra.
 *
 * O ciclo de `Tab` é feito à mão pelo mesmo motivo de lá: `inert` ainda não é
 * confiável no Safari que este projeto suporta, e uma dependência de foco-trap
 * pesa mais que o problema.
 *
 * ## `aberto` controla, e o componente não desmonta o pai
 *
 * Fechado, ele renderiza `null` — o estado do conteúdo é descartado junto. Isso
 * é intencional para o seletor de modelo: reabrir com a busca anterior ainda na
 * tela mostraria resultados de uma pergunta que a pessoa já esqueceu.
 */
export function Dialogo({
  aberto,
  aoFechar,
  titulo,
  descricao,
  children,
  rodape,
  largura = "md",
}: {
  aberto: boolean;
  aoFechar: () => void;
  titulo: string;
  /** Uma linha dizendo o que a escolha decide. Vira `aria-describedby`. */
  descricao?: string;
  children: ReactNode;
  rodape?: ReactNode;
  largura?: "md" | "lg";
}) {
  const t = useT();
  const painel = useRef<HTMLDivElement | null>(null);
  // Quem tinha o foco quando o diálogo abriu. Guardado num ref e não lido do
  // `document` no fechamento: até lá o elemento pode já ter sido desmontado, e
  // `document.activeElement` seria o `<body>`.
  const anterior = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!aberto) return;

    anterior.current = document.activeElement as HTMLElement | null;
    const rolagem = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const focaveis = () =>
      Array.from(
        painel.current?.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
        ) ?? []
      );

    focaveis()[0]?.focus();

    function aoTeclar(e: KeyboardEvent) {
      if (e.key === "Escape") {
        e.stopPropagation();
        aoFechar();
        return;
      }
      if (e.key !== "Tab") return;
      const lista = focaveis();
      if (lista.length === 0) return;
      const primeiro = lista[0];
      const ultimo = lista[lista.length - 1];
      if (e.shiftKey && document.activeElement === primeiro) {
        e.preventDefault();
        ultimo.focus();
      } else if (!e.shiftKey && document.activeElement === ultimo) {
        e.preventDefault();
        primeiro.focus();
      }
    }

    document.addEventListener("keydown", aoTeclar);
    return () => {
      document.removeEventListener("keydown", aoTeclar);
      document.body.style.overflow = rolagem;
      anterior.current?.focus();
    };
  }, [aberto, aoFechar]);

  if (!aberto) return null;

  /*
   * A camada sai da arvore visual do chamador. Um ancestral com `transform`
   * ou `opacity` (como os cards de uma lista animada) cria seu proprio contexto
   * de empilhamento; nesse contexto, nem `z-50` consegue cobrir os irmaos do
   * card. Montar no `body` mantem o modal na pilha da viewport.
   */
  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-end justify-center p-0 sm:items-center sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-label={titulo}
    >
      {/*
        O overlay aceita clique do ponteiro, mas fica fora da navegação e da
        árvore acessível: o botão X é a única ação de fechar anunciada. Expor os
        dois produziria dois controles idênticos sem diferença perceptível.
      */}
      <button
        type="button"
        aria-hidden="true"
        tabIndex={-1}
        onClick={aoFechar}
        className="absolute inset-0 bg-action/40 backdrop-blur-sm"
      />

      <div
        ref={painel}
        className={`relative flex max-h-[92vh] w-full flex-col overflow-hidden rounded-t-2xl bg-card shadow-xl sm:rounded-2xl ${
          largura === "lg" ? "sm:max-w-3xl" : "sm:max-w-xl"
        }`}
      >
        <header className="flex flex-none items-start justify-between gap-4 border-b border-default px-5 py-4">
          <div className="min-w-0">
            <h2 className="text-base font-semibold tracking-tight text-primary">
              {titulo}
            </h2>
            {descricao && (
              <p className="mt-1 max-w-[62ch] text-sm leading-relaxed text-secondary">
                {descricao}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={aoFechar}
            aria-label={`${t.comum.fechar}: ${titulo}`}
            className="-mr-1 -mt-1 grid h-8 w-8 flex-none place-items-center rounded-lg text-tertiary transition-colors duration-200 hover:bg-raised hover:text-primary"
          >
            <XIcon size={16} />
          </button>
        </header>

        {/* `min-h-0` no filho que rola: sem ele o flex não deixa o conteúdo
            encolher, e a lista longa empurra o rodapé para fora da tela. */}
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
          {children}
        </div>

        {rodape && (
          <footer className="flex flex-none flex-wrap items-center justify-end gap-2 border-t border-default px-5 py-3">
            {rodape}
          </footer>
        )}
      </div>
    </div>,
    document.body
  );
}

export default Dialogo;
