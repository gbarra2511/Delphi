import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { BackIcon } from "./Icons";

/**
 * Cabeçalho de página: um título por tela, e ele é o elemento dominante.
 *
 * `subtitle` aceita nó, não só texto, porque nesta aplicação o subtítulo
 * costuma carregar metadado estruturado — contagem, selo de estado, hash — e
 * transformar isso em string perderia a formatação que o `DESIGN.md` exige de
 * cada tipo de número.
 */
export function PageHeader({
  title,
  subtitle,
  description,
  meta,
  actions,
  backTo,
  backLabel = "Voltar",
  eyebrow,
}: {
  title: ReactNode;
  subtitle?: ReactNode;
  /**
   * Uma linha dizendo para que a tela SERVE.
   *
   * Não é enfeite e não é opcional por preguiça: você abriu a plataforma e não
   * soube o que Rodadas, Anotação e Sondagem faziam. Um título que imprime só
   * o substantivo entrega ao leitor o trabalho de adivinhar.
   */
  description?: ReactNode;
  /** Selos e chips de proveniência, abaixo do bloco de título. */
  meta?: ReactNode;
  actions?: ReactNode;
  backTo?: string;
  backLabel?: string;
  /** Etiqueta acima do título — a seção de onde a página vem. */
  eyebrow?: ReactNode;
}) {
  return (
    <header className="space-y-3">
      {backTo && (
        <Link
          to={backTo}
          className="inline-flex min-h-[32px] items-center gap-1.5 text-sm font-medium text-gray-500 transition-colors duration-200 hover:text-gray-900 dark:text-gray-400 dark:hover:text-gray-100"
        >
          <BackIcon size={15} className="flex-none" />
          {backLabel}
        </Link>
      )}

      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-3">
        <div className="min-w-0">
          {eyebrow && (
            <p className="mb-1 text-2xs font-semibold uppercase tracking-wider text-tertiary">
              {eyebrow}
            </p>
          )}
          <h1 className="text-2xl font-semibold tracking-tight text-primary sm:text-3xl">
            {title}
          </h1>
          {subtitle && (
            <div className="mt-1.5 text-sm text-secondary">{subtitle}</div>
          )}
          {description && (
            <p className="mt-2 max-w-[62ch] text-sm leading-relaxed text-secondary">
              {description}
            </p>
          )}
        </div>

        {actions && (
          <div className="flex flex-none flex-wrap items-center gap-3">
            {actions}
          </div>
        )}
      </div>

      {meta && <div className="flex flex-wrap items-center gap-2">{meta}</div>}
    </header>
  );
}

export default PageHeader;
