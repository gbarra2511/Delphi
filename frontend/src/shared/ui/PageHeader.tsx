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
  actions,
  backTo,
  backLabel = "Voltar",
  eyebrow,
}: {
  title: ReactNode;
  subtitle?: ReactNode;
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
            <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">
              {eyebrow}
            </p>
          )}
          <h1 className="text-2xl font-bold tracking-tight text-gray-900 sm:text-3xl dark:text-gray-100">
            {title}
          </h1>
          {subtitle && (
            <div className="mt-1.5 text-sm text-gray-500 dark:text-gray-400">
              {subtitle}
            </div>
          )}
        </div>

        {actions && (
          <div className="flex flex-none flex-wrap items-center gap-3">
            {actions}
          </div>
        )}
      </div>
    </header>
  );
}

export default PageHeader;
