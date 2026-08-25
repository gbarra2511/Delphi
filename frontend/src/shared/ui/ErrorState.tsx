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
  title = "Não consegui carregar",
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
      className="rounded-lg border border-red-200 bg-red-50 p-4 sm:p-6 dark:border-red-900 dark:bg-red-900/20"
    >
      <div className="flex items-start gap-3">
        <span className="grid h-9 w-9 flex-none place-items-center rounded-lg bg-red-600">
          <AlertCircleIcon
            size={18}
            className="text-white"
            strokeWidth={2.25}
          />
        </span>
        <div className="min-w-0 space-y-3">
          <div className="space-y-1">
            <h3 className="text-base font-semibold text-red-900 dark:text-red-200">
              {title}
            </h3>
            <p className="max-w-[66ch] text-sm text-red-700 [overflow-wrap:anywhere] dark:text-red-300">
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
