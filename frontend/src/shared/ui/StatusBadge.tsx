import type { ReactNode } from "react";

/**
 * O selo de estado epistêmico — a primeira lei do `DESIGN.md` virada em código.
 *
 * As telas nomeiam o SIGNIFICADO (`"degradado"`), nunca a cor. É o que impede
 * que âmbar vire "amarelinho de destaque" em algum canto e perca o sentido que
 * precisa ter no relatório: se um dia o âmbar mudar de matiz, ele muda aqui, e
 * nenhuma tela precisa ser reaberta para conferir se aquele amarelo era
 * "instrumento degradado" ou decoração.
 *
 * Note a ausência de um estado "sucesso". Verde é caro nesta aplicação: ele
 * significa "o intervalo de confiança exclui o nulo", e só. Um verde de
 * "salvo com sucesso" gastaria o significado que ele precisa ter na única
 * tela que importa.
 */
export type Status =
  /** O desfecho é decisivo: o IC exclui o nulo. O único verde da aplicação. */
  | "decisivo"
  /** Inconclusivo — o padrão honesto. O IC atravessa o nulo. */
  | "inconclusivo"
  /** O instrumento está degradado, mas o run vale: viés, inconsistência, α baixo. */
  | "degradado"
  /** O run não sustenta afirmação: modo rápido, CPU, manifesto incompleto. */
  | "invalido"
  /** Dado, sem juízo de valor. Acromático. */
  | "dado";

const tons: Record<Status, string> = {
  decisivo:
    "bg-green-100 text-green-800 border-green-300 dark:bg-green-900/30 dark:text-green-300 dark:border-green-800",
  inconclusivo:
    "bg-gray-100 text-gray-600 border-gray-300 dark:bg-dark-hover dark:text-gray-400 dark:border-dark-border",
  degradado:
    "bg-yellow-100 text-yellow-900 border-yellow-300 dark:bg-yellow-900/30 dark:text-yellow-200 dark:border-yellow-800",
  invalido:
    "bg-red-100 text-red-800 border-red-300 dark:bg-red-900/30 dark:text-red-300 dark:border-red-800",
  dado: "bg-gray-100 text-gray-700 border-gray-200 dark:bg-dark-hover dark:text-gray-300 dark:border-dark-border",
};

const pontos: Record<Status, string> = {
  decisivo: "bg-green-600 dark:bg-green-400",
  inconclusivo: "bg-gray-400 dark:bg-gray-500",
  degradado: "bg-yellow-500 dark:bg-yellow-400",
  invalido: "bg-red-600 dark:bg-red-400",
  dado: "bg-gray-400 dark:bg-gray-500",
};

/**
 * `children` é o rótulo, e ele é obrigatório de propósito: **nunca só cor**.
 * A marca cromática acelera a leitura de quem já sabe o que procura; ela não
 * pode ser o único canal, sob pena de a tela não dizer nada a quem não
 * distingue os matizes.
 */
export function StatusBadge({
  status,
  children,
  title,
  className = "",
}: {
  status: Status;
  children: ReactNode;
  title?: string;
  className?: string;
}) {
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-semibold ${tons[status]} ${className}`.trim()}
    >
      <span
        className={`h-1.5 w-1.5 flex-none rounded-full ${pontos[status]}`}
        aria-hidden="true"
      />
      {children}
    </span>
  );
}

export default StatusBadge;
