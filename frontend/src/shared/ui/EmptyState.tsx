import type { ReactNode } from "react";

/**
 * Estado vazio padronizado: ícone, título, descrição e — quando existe — uma
 * ação. Lista vazia nunca é uma frase solta no meio da tela.
 */
export function EmptyState({
  title,
  description,
  icon,
  children,
  className = "",
}: {
  title: string;
  description?: ReactNode;
  icon?: ReactNode;
  children?: ReactNode;
  className?: string;
}) {
  return (
    <div className={`py-12 text-center ${className}`.trim()}>
      <div className="flex flex-col items-center gap-4">
        {icon && (
          <div className="flex-shrink-0 text-gray-300 dark:text-gray-600">
            {icon}
          </div>
        )}
        <div className="space-y-2">
          <h3 className="text-lg font-medium text-gray-900 dark:text-gray-100">
            {title}
          </h3>
          {description && (
            <p className="text-sm text-gray-500 dark:text-gray-400 max-w-md mx-auto">
              {description}
            </p>
          )}
        </div>
        {children}
      </div>
    </div>
  );
}

export default EmptyState;
