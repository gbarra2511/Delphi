import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Link, type LinkProps } from "react-router-dom";
import { Orbe, type Fundo } from "./Efeitos";

/**
 * Ação sólida, de ombro quadrado.
 *
 * **A primária é PRETA.** O azul é acento de interface, não de ação — ele
 * vale para foco, item ativo de navegação, link, cursor de streaming e, no
 * máximo, um botão agêntico por tela. `variant="accent"` é esse um; usar dois
 * na mesma tela desfaz o motivo de ele existir.
 *
 * Azul ao lado de um número é bug: nesta aplicação cor carrega estado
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
    "bg-[var(--azure-600)] text-white hover:bg-[var(--azure-700)] active:bg-[var(--azure-800)] shadow-sm hover:shadow-md",
  secondary: "bg-sunken text-secondary hover:bg-pressed active:bg-pressed",
  outline:
    "border border-default bg-card text-primary hover:bg-raised active:bg-pressed",
  ghost: "text-secondary hover:bg-sunken active:bg-pressed",
  // `invalid` é o token de "não sustenta afirmação", e é o mesmo vermelho
  // que o `StatusBadge` e o `ErrorState` usam. A escala crua que estava aqui
  // escrevia o par claro/escuro à mão, então cada lugar podia divergir.
  danger: "text-invalid-fg hover:bg-invalid-bg active:bg-invalid-bg",
};

/**
 * Sobre que fundo o orbe do `loading` desenha.
 *
 * A ação preta inverte junto com o tema — é quase branca no escuro —, e o azul
 * é escuro nos dois. Deixar o orbe adivinhar pelo `<html>` desenharia pontos
 * pretos sobre a ação preta no tema claro.
 */
const fundoDaVariante: Record<keyof typeof variantClasses, Fundo> = {
  primary: "invertido",
  accent: "escuro",
  secondary: "pagina",
  outline: "pagina",
  ghost: "pagina",
  danger: "pagina",
};

/*
  As alturas são as do PONTEIRO FINO. No toque, `touch-target` (ver
  `base.css`) levanta o piso para 44px via `pointer: coarse` — sem isso o
  `sm`, que é o tamanho mais usado da aplicação, dava um alvo de 32px no
  celular e o toque caía ao lado do botão.
*/
const sizeClasses = {
  sm: "px-3 py-1.5 min-h-[32px] text-xs",
  md: "px-4 py-2 min-h-[40px] text-sm",
  lg: "px-5 py-2.5 min-h-[44px] text-sm",
};

function classesDaAcao(
  variant: keyof typeof variantClasses,
  size: keyof typeof sizeClasses,
  state = "",
  fullWidth = false,
  className = ""
) {
  const base =
    "inline-flex items-center justify-center gap-2 font-semibold rounded-lg transition-all duration-200 touch-manipulation touch-target whitespace-nowrap";
  return `${base} ${variantClasses[variant]} ${sizeClasses[size]} ${state} ${
    fullWidth ? "w-full" : ""
  } ${className}`.trim();
}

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
  const state = disabled || loading ? "opacity-40 cursor-not-allowed" : "";

  return (
    <button
      type="button"
      disabled={disabled || loading}
      className={classesDaAcao(variant, size, state, fullWidth, className)}
      {...props}
    >
      {loading ? (
        <Orbe estado="working" fundo={fundoDaVariante[variant]} />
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

/** Navegação com a mesma hierarquia visual de uma ação, sem `<a><button>`. */
export function ActionLink({
  variant = "primary",
  size = "md",
  icon,
  iconAfter,
  fullWidth = false,
  className = "",
  children,
  ...props
}: Omit<LinkProps, "className" | "children"> & {
  variant?: keyof typeof variantClasses;
  size?: keyof typeof sizeClasses;
  icon?: ReactNode;
  iconAfter?: ReactNode;
  fullWidth?: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <Link
      className={classesDaAcao(variant, size, "", fullWidth, className)}
      {...props}
    >
      {icon && <span className="flex-shrink-0">{icon}</span>}
      <span>{children}</span>
      {iconAfter && <span className="flex-shrink-0">{iconAfter}</span>}
    </Link>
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
    ghost: "text-secondary hover:bg-sunken hover:text-primary",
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
