import type { ButtonHTMLAttributes, ReactNode } from "react";
import { SpinnerIcon } from "./Icons";

/**
 * Ação sólida, de ombro quadrado.
 *
 * **A primária é PRETA.** O violeta é acento de interface, não de ação — ele
 * vale para foco, item ativo de navegação, link, cursor de streaming e, no
 * máximo, um botão agêntico por tela. `variant="accent"` é esse um; usar dois
 * na mesma tela desfaz o motivo de ele existir.
 *
 * Violeta ao lado de um número é bug: nesta aplicação cor carrega estado
 * epistêmico, e acento não é estado epistêmico nenhum.
 */
interface ActionButtonProps extends Omit<
  ButtonHTMLAttributes<HTMLButtonElement>,
  "className"
> {
  variant?: "primary" | "accent" | "secondary" | "outline" | "ghost" | "danger";
  /** `lg` honra o mínimo de 44px de toque. */
  size?: "sm" | "md" | "lg";
  icon?: ReactNode;
  /** Glifo depois do rótulo — chevron, link externo. */
  iconAfter?: ReactNode;
  loading?: boolean;
  fullWidth?: boolean;
  className?: string;
  children: ReactNode;
}

const variantClasses = {
  primary:
    "bg-action text-action-fg hover:bg-action-hover active:bg-action-active shadow-sm hover:shadow-md",
  accent:
    "bg-accent text-white hover:bg-accent-strong active:bg-accent-strong shadow-sm hover:shadow-md",
  secondary:
    "bg-gray-100 text-gray-700 hover:bg-gray-200 active:bg-gray-300 dark:bg-dark-hover dark:text-gray-200 dark:hover:bg-dark-border",
  outline:
    "border border-default bg-card text-primary hover:bg-raised active:bg-pressed",
  ghost:
    "text-gray-600 hover:bg-gray-100 active:bg-gray-200 dark:text-gray-400 dark:hover:bg-dark-hover dark:hover:text-gray-100",
  danger:
    "text-red-600 hover:bg-red-50 active:bg-red-100 dark:text-red-400 dark:hover:bg-red-900/30",
};

const sizeClasses = {
  sm: "px-3 py-1.5 min-h-[32px] text-xs",
  md: "px-4 py-2 min-h-[40px] text-sm",
  lg: "px-5 py-2.5 min-h-[44px] text-sm",
};

export function ActionButton({
  variant = "primary",
  size = "md",
  icon,
  iconAfter,
  loading = false,
  fullWidth = false,
  className = "",
  children,
  disabled,
  ...props
}: ActionButtonProps) {
  /*
   * Sem anel de foco próprio: o `:focus-visible` global do `base.css` desenha
   * `--ring-focus` em tudo, e um segundo anel aqui viraria dois retângulos
   * concêntricos. Foco é o mesmo desenho em toda a aplicação.
   *
   * Press escurece e MANTÉM a geometria — sem `scale`, sem `translate`. Uma
   * ferramenta que reporta medição não deve saltar.
   */
  const base =
    "inline-flex items-center justify-center gap-2 font-semibold rounded-lg transition-all duration-200 touch-manipulation whitespace-nowrap";
  const state = disabled || loading ? "opacity-40 cursor-not-allowed" : "";

  return (
    <button
      type="button"
      disabled={disabled || loading}
      className={`${base} ${variantClasses[variant]} ${sizeClasses[size]} ${state} ${
        fullWidth ? "w-full" : ""
      } ${className}`.trim()}
      {...props}
    >
      {loading ? (
        <SpinnerIcon size={16} className="animate-spin" />
      ) : icon ? (
        <span className="flex-shrink-0">{icon}</span>
      ) : null}
      <span>{children}</span>
      {iconAfter && !loading && (
        <span className="flex-shrink-0">{iconAfter}</span>
      )}
    </button>
  );
}

/**
 * Ação sem rótulo visível. `aria-label` é obrigatório por isso — um botão que
 * só mostra um glifo não se anuncia sozinho.
 */
export function IconButton({
  icon,
  size = "md",
  variant = "ghost",
  className = "",
  ...props
}: Omit<ButtonHTMLAttributes<HTMLButtonElement>, "className"> & {
  icon: ReactNode;
  size?: "sm" | "md" | "lg";
  variant?: "ghost" | "solid" | "accent";
  "aria-label": string;
  className?: string;
}) {
  const box = { sm: "h-8 w-8", md: "h-9 w-9", lg: "h-11 w-11" }[size];
  const tom = {
    ghost:
      "text-gray-500 hover:bg-gray-100 hover:text-gray-900 dark:text-gray-400 dark:hover:bg-dark-hover dark:hover:text-gray-100",
    solid: "bg-action text-action-fg hover:bg-action-hover",
    accent: "text-accent hover:bg-accent-soft",
  }[variant];

  return (
    <button
      type="button"
      className={`grid flex-none place-items-center rounded-lg transition-colors duration-200 ${box} ${tom} ${className}`.trim()}
      {...props}
    >
      {icon}
    </button>
  );
}

export default ActionButton;
