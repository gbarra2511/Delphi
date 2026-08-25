import type { ReactNode } from "react";

const paddingClasses = {
  none: "",
  sm: "p-4",
  md: "p-4 sm:p-5",
  lg: "p-4 sm:p-6",
};

/**
 * Superfície elevada canônica do design system. Toda caixa da aplicação passa
 * por aqui — é o que impede que cada tela invente o próprio raio e sombra.
 */
export function DataCard({
  children,
  className = "",
  padding = "md",
  hoverable = false,
}: {
  children: ReactNode;
  className?: string;
  padding?: keyof typeof paddingClasses;
  hoverable?: boolean;
}) {
  const base =
    "bg-white dark:bg-dark-elevated rounded-lg shadow-sm dark:shadow-dark-sm border border-gray-200 dark:border-dark-border";
  const hover = hoverable
    ? "hover:shadow-md dark:hover:shadow-dark-md hover:border-gray-300 dark:hover:border-dark-hover transition-all duration-200"
    : "";

  return (
    <div
      className={`${base} ${paddingClasses[padding]} ${hover} ${className}`.trim()}
    >
      {children}
    </div>
  );
}

export function DataCardHeader({
  title,
  subtitle,
  action,
}: {
  title: string;
  subtitle?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="flex items-start justify-between gap-4 mb-4">
      <div className="min-w-0">
        <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
          {title}
        </h3>
        {subtitle && (
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">
            {subtitle}
          </p>
        )}
      </div>
      {action && <div className="flex-shrink-0">{action}</div>}
    </div>
  );
}

export default DataCard;
