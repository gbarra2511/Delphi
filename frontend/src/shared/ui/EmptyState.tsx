import type { ReactNode } from "react";

/**
 * Estado vazio: ícone, título, descrição e — quando existe — uma ação. Lista
 * vazia nunca é uma frase solta no meio da tela.
 *
 * **O componente desenha o ladrilho do ícone.** Antes ele recebia o ladrilho
 * pronto, e as mesmas seis classes estavam copiadas em oito telas — o tipo de
 * duplicação que faz uma delas ficar com outro raio na primeira vez que
 * alguém ajusta. Passe o glifo; o desenho é daqui.
 */
export function EmptyState({
  title,
  description,
  icon,
  children,
  className = "",
  headingLevel = 3,
}: {
  title: string;
  description?: ReactNode;
  icon?: ReactNode;
  children?: ReactNode;
  className?: string;
  headingLevel?: 2 | 3;
}) {
  const Heading = headingLevel === 2 ? "h2" : "h3";
  return (
    <div className={`py-12 text-center ${className}`.trim()}>
      <div className="flex flex-col items-center gap-4">
        {icon && <div className="flex-shrink-0 text-muted">{icon}</div>}
        <div className="space-y-2">
          <Heading className="text-lg font-medium text-primary">
            {title}
          </Heading>
          {description && (
            <p className="text-sm text-secondary max-w-md mx-auto">
              {description}
            </p>
          )}
        </div>
        {children}
      </div>
    </div>
  );
}

export default EmptyState;
