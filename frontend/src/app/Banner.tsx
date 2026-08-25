import type { ReactNode } from "react";
import {
  AlertCircleIcon,
  AlertTriangleIcon,
  CheckCircleIcon,
  SparklesIcon,
} from "../shared/ui";

/**
 * Faixa de aviso, largura inteira.
 *
 * Os tons seguem a lei de cor: **âmbar é instrumento degradado**, **vermelho é
 * um run que não sustenta afirmação**. `info` é acromático de propósito — um
 * azul aqui viraria o lugar onde qualquer aviso acaba, e os dois tons que
 * significam algo perderiam o significado por diluição.
 *
 * `accent` é violeta e existe para um só caso: anunciar um passo agêntico
 * (a paleta de comando). Não é para dado.
 */
export function Banner({
  kind = "info",
  children,
  action,
  className = "",
}: {
  kind?: "info" | "accent" | "warning" | "error";
  children: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  const tom = {
    info: "bg-sunken text-secondary border-default",
    accent: "bg-accent-soft text-accent-on border-accent",
    warning: "bg-degraded-bg text-degraded-fg border-degraded-border",
    error: "bg-invalid-bg text-invalid-fg border-invalid-border",
  }[kind];

  const Icon = {
    info: CheckCircleIcon,
    accent: SparklesIcon,
    warning: AlertTriangleIcon,
    error: AlertCircleIcon,
  }[kind];

  return (
    <div
      role={kind === "error" ? "alert" : undefined}
      className={`flex items-start gap-2.5 whitespace-pre-wrap rounded-lg border px-4 py-3 text-sm ${tom} ${className}`.trim()}
    >
      <Icon size={15} className="mt-0.5 flex-shrink-0" />
      <span className="min-w-0 flex-1">{children}</span>
      {action && <span className="flex-none">{action}</span>}
    </div>
  );
}

export default Banner;
