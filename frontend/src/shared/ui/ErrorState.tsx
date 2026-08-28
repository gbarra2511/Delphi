import { ActionButton } from "./ActionButton";
import { AlertCircleIcon, UndoIcon } from "./Icons";
import { useT } from "../i18n";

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
type Props = {
  /** Quando ausente, o padrão traduzido. */
  title?: string;
  error: Error;
  retry: () => void;
};

export function ErrorState({ title, error, retry }: Props) {
  /*
    O HOOK aqui, e nao um valor padrao literal.

    `title = "Could not load"` no parametro fica em ingles em toda tela, e este
    componente aparece em nove delas. O `shared/ui` nao conhece o dominio — mas
    idioma nao e dominio, e o titulo padrao de um estado de erro e chrome como
    qualquer rotulo da barra lateral.

    Quem passa `title` continua ganhando: a tela que sabe o que falhou diz melhor
    do que o padrao.
  */
  const t = useT();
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
            <h3 className="text-base font-semibold text-invalid-fg">
              {title ?? t.comum.naoCarregou}
            </h3>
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
            {/*
              A CHAVE, e nao o literal. Estava "Tentar de novo" cravado aqui —
              com `useT()` ja chamado duas linhas acima e a chave existindo nos
              dois idiomas. Este componente aparece em NOVE telas, entao todo
              estado de erro da aplicacao mostrava um botao em portugues no modo
              ingles. O tipo de defeito que nao quebra nada: a tela funciona, o
              botao funciona, e a lingua esta errada para quem trocou.
            */}
            {t.comum.tentarDeNovo}
          </ActionButton>
        </div>
      </div>
    </div>
  );
}

export default ErrorState;
