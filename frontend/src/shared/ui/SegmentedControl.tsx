import type { ReactNode } from "react";

/**
 * Grupo segmentado: um valor entre poucos, todos visíveis.
 *
 * Não foi inventado aqui — existia como o helper `segmentClasses` inline no
 * `ArenaPage.tsx`, e a tela de Modelos tinha uma terceira variação do mesmo
 * desenho. Promovido a componente para que a próxima tela não derive uma
 * quarta.
 *
 * O segmento ativo é **preto sólido**, não azul: num fundo branco é o maior
 * contraste disponível, e o azul está reservado para chrome de navegação e
 * foco. Seleção dentro do conteúdo é dado, e dado é acromático.
 */
export function SegmentedControl({
  options,
  value,
  onChange,
  ariaLabel,
  className = "",
}: {
  options: {
    value: string;
    label: ReactNode;
    hint?: string;
    disabled?: boolean;
  }[];
  value: string;
  onChange?: (value: string) => void;
  ariaLabel?: string;
  className?: string;
}) {
  return (
    <div
      role="group"
      aria-label={ariaLabel}
      className={`inline-flex gap-0.5 rounded-lg bg-sunken p-1 ${className}`.trim()}
    >
      {options.map((o) => {
        const ativo = o.value === value;
        return (
          <button
            key={o.value}
            type="button"
            aria-pressed={ativo}
            disabled={o.disabled}
            title={o.hint}
            onClick={() => onChange?.(o.value)}
            className={[
              "inline-flex min-h-[32px] touch-manipulation touch-target items-center gap-2 whitespace-nowrap rounded-md px-3 py-1.5 text-xs font-medium",
              "transition-colors duration-200 disabled:cursor-not-allowed disabled:opacity-40",
              ativo
                ? "bg-action text-action-fg shadow-sm"
                : "text-secondary hover:bg-pressed/60 hover:text-primary",
            ].join(" ")}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

export default SegmentedControl;
