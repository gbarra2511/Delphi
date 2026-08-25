import type { ReactNode } from "react";
import { AUSENTE } from "../lib/format";

/**
 * Um número medido, com rótulo acima e explicação abaixo.
 *
 * O `hint` não é enfeite. Quase toda métrica desta plataforma é ininteligível
 * sem uma linha dizendo do que ela é feita — "sobre 24 pares decisivos" muda o
 * que `12%` significa. Deixar isso a cargo de tooltip esconde a informação
 * justamente de quem está lendo rápido.
 *
 * `value` chega FORMATADO, de `shared/lib/format`. O componente não formata:
 * se ele decidisse casas decimais, a regra "a precisão segue o n" viveria em
 * dois lugares e divergiria no primeiro dia.
 */
export function Metric({
  label,
  value,
  hint,
  status,
  className = "",
}: {
  label: ReactNode;
  value: ReactNode;
  hint?: ReactNode;
  /** Selo à direita do rótulo — use `StatusBadge`. */
  status?: ReactNode;
  className?: string;
}) {
  const ausente = value === AUSENTE || value === null || value === undefined;

  return (
    <div className={`min-w-0 space-y-1 ${className}`.trim()}>
      <div className="flex items-center gap-2">
        <p className="truncate text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">
          {label}
        </p>
        {status}
      </div>
      <p
        className={`text-2xl font-bold tabular-nums sm:text-3xl ${
          // Ausente em cinza claro: `—` no mesmo peso do número mediria a
          // atenção do leitor errado. Ele precisa ler como buraco, não como
          // resultado.
          ausente
            ? "text-gray-300 dark:text-gray-600"
            : "text-gray-900 dark:text-gray-100"
        }`}
      >
        {value}
      </p>
      {hint && (
        <p className="max-w-[46ch] text-xs leading-relaxed text-gray-500 dark:text-gray-400">
          {hint}
        </p>
      )}
    </div>
  );
}

/** Hash em mono, truncado, com o valor inteiro no `title`. */
export function Hash({
  value,
  className = "",
}: {
  value: ReactNode;
  className?: string;
}) {
  return (
    <span
      className={`font-mono text-xs text-gray-600 dark:text-gray-400 ${className}`.trim()}
    >
      {value}
    </span>
  );
}

/**
 * Par rótulo/valor de uma lista de proveniência.
 *
 * A distância entre o rótulo e o valor tem de ser MENOR que a distância entre
 * um par e o próximo, senão o olho não monta os pares — daí o `gap-1` dentro e
 * o `gap-y-4` da grade que os contém.
 */
export function KeyValue({
  label,
  children,
  className = "",
}: {
  label: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={`min-w-0 space-y-1 ${className}`.trim()}>
      <p className="text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">
        {label}
      </p>
      <div className="min-w-0 break-words text-sm text-gray-900 dark:text-gray-100">
        {children}
      </div>
    </div>
  );
}

export default Metric;
