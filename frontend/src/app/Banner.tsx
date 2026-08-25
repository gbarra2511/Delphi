import type { ReactNode } from "react";
import { AlertCircleIcon, AlertTriangleIcon } from "../shared/ui";

/**
 * Faixa de aviso do shell.
 *
 * Os dois tons seguem a primeira lei do `DESIGN.md`: âmbar é instrumento
 * degradado (o Ollama caiu para CPU, um parâmetro saiu do padrão), vermelho é
 * falha que impede a leitura. Nenhum dos dois é decoração, e é por isso que
 * este componente não aceita um terceiro tom "info" — um azul aqui viraria o
 * lugar onde qualquer aviso acaba, e os dois tons que significam algo
 * perderiam o significado por diluição.
 */
export function Banner({
  kind,
  children,
}: {
  kind: "warning" | "error";
  children: ReactNode;
}) {
  const tone =
    kind === "error"
      ? "bg-red-50 text-red-700 border-red-200 dark:bg-red-900/20 dark:text-red-300 dark:border-red-900"
      : "bg-yellow-50 text-yellow-800 border-yellow-200 dark:bg-yellow-900/20 dark:text-yellow-300 dark:border-yellow-900";
  const Icon = kind === "error" ? AlertCircleIcon : AlertTriangleIcon;

  return (
    <p
      role={kind === "error" ? "alert" : undefined}
      className={`flex items-start gap-2 whitespace-pre-wrap rounded-lg border px-4 py-3 text-sm ${tone}`}
    >
      <Icon size={16} className="mt-0.5 flex-shrink-0" />
      <span className="min-w-0">{children}</span>
    </p>
  );
}

export default Banner;
