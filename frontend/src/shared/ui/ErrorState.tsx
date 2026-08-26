import { ActionButton } from "./ActionButton";
import { AlertCircleIcon, UndoIcon } from "./Icons";

/**
 * O terceiro estado, que quase nunca alguém escreve.
 *
 * Vermelho aqui é legítimo pela primeira lei do `DESIGN.md`: falha de leitura
 * é uma afirmação sobre a confiabilidade do que está na tela, não sobre a
 * identidade de um dado.
 *
 * `retry` não é opcional por acaso — o `Resource<T>` sempre carrega um, e uma
 * tela de erro sem saída obriga a pessoa a recarregar a página inteira,
 * perdendo o resto do estado.
 */
export function ErrorState({
  title = "Could not load",
  error,
  retry,
}: {
  title?: string;
  error: Error;
  retry: () => void;
}) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-invalid-border bg-invalid-bg p-4 sm:p-6"
    >
      <div className="flex items-start gap-3">
        <span className="grid h-9 w-9 flex-none place-items-center rounded-lg bg-invalid-dot">
          <AlertCircleIcon
            size={18}
            className="text-white"
            strokeWidth={2.25}
          />
        </span>
        <div className="min-w-0 space-y-3">
          <div className="space-y-1">
            <h3 className="text-base font-semibold text-invalid-fg">{title}</h3>
            <p className="max-w-[66ch] text-sm text-invalid-fg [overflow-wrap:anywhere] opacity-90">
              {error.message}
            </p>
          </div>
          <ActionButton
            variant="secondary"
            size="sm"
            icon={<UndoIcon size={14} />}
            onClick={retry}
          >
            Tentar de novo
          </ActionButton>
        </div>
      </div>
    </div>
  );
}

export default ErrorState;
