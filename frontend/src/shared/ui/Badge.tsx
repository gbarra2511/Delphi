import type { ReactNode } from "react";

/**
 * Pílula descritiva neutra — contagens, rótulos de modelo, chips de
 * proveniência.
 *
 * **Para estado epistêmico use `StatusBadge`, nunca este.** `Badge` é
 * decorativo: um `variant="success"` aqui gastaria o verde que o `StatusBadge`
 * precisa ter para "decisivo", e verde nesta aplicação significa uma coisa só
 * — o intervalo exclui o nulo.
 */
type BadgeVariant = "neutral" | "accent" | "success" | "warning" | "error";
type BadgeSize = "sm" | "md";

const variantClasses: Record<BadgeVariant, string> = {
  neutral:
    "bg-gray-100 text-gray-800 border-gray-200 dark:bg-dark-hover dark:text-gray-300 dark:border-dark-border",
  // Violeta, e decorativo. Não pode encostar num número.
  accent: "bg-accent-soft text-accent-on border-accent",
  success:
    "bg-green-100 text-green-800 border-green-200 dark:bg-green-900/30 dark:text-green-300 dark:border-green-800",
  warning:
    "bg-yellow-100 text-yellow-800 border-yellow-200 dark:bg-yellow-900/30 dark:text-yellow-300 dark:border-yellow-800",
  error:
    "bg-red-100 text-red-800 border-red-200 dark:bg-red-900/30 dark:text-red-300 dark:border-red-800",
};

const dotClasses: Record<BadgeVariant, string> = {
  neutral: "bg-gray-500",
  accent: "bg-accent",
  success: "bg-green-500",
  warning: "bg-yellow-500",
  error: "bg-red-500",
};

const sizeClasses: Record<BadgeSize, string> = {
  sm: "px-2 py-0.5 text-2xs",
  md: "px-2.5 py-1 text-xs",
};

export function Badge({
  children,
  variant = "neutral",
  size = "md",
  withDot = false,
  title,
  className = "",
}: {
  children: ReactNode;
  variant?: BadgeVariant;
  size?: BadgeSize;
  withDot?: boolean;
  title?: string;
  className?: string;
}) {
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border font-semibold tracking-wide ${variantClasses[variant]} ${sizeClasses[size]} ${className}`.trim()}
    >
      {withDot && (
        <span
          className={`h-1.5 w-1.5 flex-none rounded-full ${dotClasses[variant]}`}
          aria-hidden="true"
        />
      )}
      {children}
    </span>
  );
}

export default Badge;
