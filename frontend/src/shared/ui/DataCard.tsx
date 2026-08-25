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
  /*
   * A superfície é separada por SOMBRA, não por fio.
   *
   * Era `border-gray-200` + `shadow-sm`: os dois juntos, e a borda ganhava —
   * numa pilha de cartões o resultado era uma grade de retângulos delineados.
   * O `ring` de 4% faz o papel do fio sem competir com a sombra, e o raio
   * maior é o que dá o ar das referências.
   */
  const base =
    "bg-card rounded-2xl shadow-sm ring-1 ring-black/[0.04] dark:ring-white/[0.06]";
  const hover = hoverable
    ? "hover:shadow-md transition-shadow duration-200"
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
