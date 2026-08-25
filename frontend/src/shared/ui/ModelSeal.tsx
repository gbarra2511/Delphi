/**
 * O selo de um modelo — a segunda lei do `DESIGN.md` como componente.
 *
 * Sem matiz para separar as séries, quem separa é a **forma**: o assento `a`
 * sai preenchido, os demais saem contornados. Era uma cópia local na tela de
 * avaliação, o que garantia que a próxima tela inventasse a terceira variação
 * — e num sistema onde a forma É a identidade, duas telas discordando sobre
 * qual forma é o modelo A não é inconsistência estética, é dado errado.
 *
 * Continua publicando `data-model`, então quem estiver dentro pode ler
 * `--m` / `--m-soft` / `--m-line` e sair da mesma fonte.
 */
export function ModelSeal({
  modelKey,
  size = 20,
  className = "",
}: {
  modelKey: string;
  size?: number;
  className?: string;
}) {
  const preenchido = modelKey === "a";
  return (
    <span
      data-model={modelKey}
      className={`grid flex-none place-items-center rounded font-bold ${
        preenchido
          ? "bg-gray-900 text-white dark:bg-gray-100 dark:text-gray-900"
          : "border-2 border-gray-900 text-gray-900 dark:border-gray-100 dark:text-gray-100"
      } ${className}`.trim()}
      style={{ width: size, height: size, fontSize: size * 0.5 }}
      aria-hidden="true"
    >
      {modelKey.toUpperCase()}
    </span>
  );
}

/**
 * A versão mínima: só o ponto. Para linhas densas onde a letra não caberia.
 *
 * `.dot-model` já resolve preenchido contra vazado a partir do `data-model`
 * (ver `base.css`), então o componente não repete a regra — ele só a aplica.
 */
export function ModelDot({
  modelKey,
  className = "",
}: {
  modelKey: string;
  className?: string;
}) {
  return (
    <span
      data-model={modelKey}
      className={`inline-flex flex-none ${className}`.trim()}
    >
      <span className="dot-model h-2 w-2 rounded-full" aria-hidden="true" />
    </span>
  );
}

/**
 * Cabeçalho de coluna com o filete de identidade.
 *
 * O padrão estava repetido inline na arena e na anotação. Extraído, não
 * inventado — e extrair importa aqui mais que em outro lugar: se a coluna B
 * for tracejada num componente e sólida em outro, a identidade por forma para
 * de funcionar, e ela é o único canal que separa os dois modelos.
 */
export function ModelRail({
  modelKey,
  label,
  meta,
  children,
  className = "",
}: {
  modelKey: string;
  label?: React.ReactNode;
  meta?: React.ReactNode;
  children?: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      data-model={modelKey}
      className={`rail-model min-w-0 border-l-2 border-[color:var(--m-line)] pl-4 md:pl-5 ${className}`.trim()}
    >
      {(label || meta) && (
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <ModelSeal modelKey={modelKey} size={16} />
          {label && (
            <span className="truncate text-sm font-medium text-primary">
              {label}
            </span>
          )}
          {meta && <span className="mono text-2xs text-tertiary">{meta}</span>}
        </div>
      )}
      {children}
    </div>
  );
}

export default ModelSeal;
