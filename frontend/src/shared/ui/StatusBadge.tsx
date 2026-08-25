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

/*
 * Os tons saem dos apelidos semânticos, nunca das escalas cruas. O nome do
 * token diz o SIGNIFICADO — `decisive`, `degraded` —, então o tema escuro
 * inverte sozinho e repintar é editar `ds/semantic.css` e mais nada.
 */
const tons: Record<Status, string> = {
  decisivo: "bg-decisive-bg text-decisive-fg border-decisive-border",
  inconclusivo:
    "bg-inconclusive-bg text-inconclusive-fg border-inconclusive-border",
  degradado: "bg-degraded-bg text-degraded-fg border-degraded-border",
  invalido: "bg-invalid-bg text-invalid-fg border-invalid-border",
  dado: "bg-datum-bg text-datum-fg border-datum-border",
};

const pontos: Record<Status, string> = {
  decisivo: "bg-decisive-dot",
  inconclusivo: "bg-inconclusive-dot",
  degradado: "bg-degraded-dot",
  invalido: "bg-invalid-dot",
  dado: "bg-datum-dot",
};

const tamanhos = {
  sm: "px-2 py-0.5 text-2xs",
  md: "px-2.5 py-0.5 text-xs",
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
  size = "md",
  className = "",
}: {
  status: Status;
  children: ReactNode;
  title?: string;
  size?: "sm" | "md";
  className?: string;
}) {
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border font-semibold ${tons[status]} ${tamanhos[size]} ${className}`.trim()}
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
