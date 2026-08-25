import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { arenaApi, type Scenario } from "./api";
import { Arena } from "./components/Arena";
import { useArena } from "./useArena";
import { platformApi } from "../../shared/lib/platform";
import { useResource } from "../../shared/lib/useResource";
import type { Config, ModelInfo } from "../../shared/lib/domain";
import {
  ActionButton,
  ArenaSkeleton,
  ErrorState,
  RAIL,
  SendIcon,
  SpinnerIcon,
  TrashIcon,
} from "../../shared/ui";
import { Banner } from "../../app/Banner";

type Target = "a" | "b" | "both";

const DEFAULTS: Record<string, number> = {
  temperature: 0.7,
  top_p: 0.8,
  top_k: 20,
  num_ctx: 8192,
};

/** Pílula de um grupo segmentado. Mesmo desenho da navegação do shell. */
function segmentClasses(active: boolean) {
  return [
    "inline-flex items-center gap-2 rounded-md px-3 py-1.5 min-h-[36px] text-sm font-medium",
    "transition-all duration-200 touch-manipulation disabled:opacity-30 disabled:cursor-not-allowed",
    active
      ? "bg-gray-900 text-white shadow-sm dark:bg-gray-100 dark:text-gray-900"
      : "text-gray-500 hover:bg-gray-200/60 hover:text-gray-900 dark:text-gray-400 dark:hover:bg-dark-hover dark:hover:text-gray-100",
  ].join(" ");
}

/**
 * A arena: dois modelos lado a lado, em streaming.
 *
 * É a única tela da aplicação que NÃO rola como página — é uma coluna de
 * altura fixa com um scroller interno e o compositor colado embaixo. Por isso
 * ela usa `RAIL` direto em vez de `PageContainer`.
 */
export function ArenaPage() {
  const base = useResource(
    () => Promise.all([platformApi.models(), platformApi.config()]),
    []
  );

  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [warning, setWarning] = useState<string | null>(null);
  const [target, setTarget] = useState<Target>("both");
  const [input, setInput] = useState("");

  const { exchanges, busy, error, send, reset, setError } = useArena();

  useEffect(() => {
    arenaApi
      .scenarios()
      .then(setScenarios)
      .catch(() => undefined);
    platformApi
      .health()
      .then((h) => setWarning(h.warning))
      .catch(() => undefined);
  }, []);

  const models: ModelInfo[] = base.status === "ready" ? base.data[0] : [];
  const config: Config | null = base.status === "ready" ? base.data[1] : null;

  useEffect(() => {
    if (models.length > 0) setTarget(models.length > 1 ? "both" : "a");
  }, [models.length]);

  const targetKeys = useMemo(
    () => (target === "both" ? models.map((m) => m.key) : [target]),
    [target, models]
  );

  const activeModels = useMemo(
    () => models.filter((m) => targetKeys.includes(m.key)),
    [models, targetKeys]
  );

  const drifted = config
    ? Object.keys(DEFAULTS).filter(
        (k) => config[k as keyof Config] !== DEFAULTS[k]
      )
    : [];

  if (base.status === "error") {
    return (
      <div className={`mx-auto w-full max-w-2xl py-16 ${RAIL}`}>
        <ErrorState error={base.error} retry={base.retry} />
      </div>
    );
  }

  return (
    <section className="flex min-h-0 flex-1 flex-col">
      <div
        className={`flex flex-none flex-wrap items-center gap-3 pb-3 pt-2 ${RAIL}`}
      >
        <div
          role="group"
          aria-label="Modelos alvo"
          className="inline-flex gap-0.5 rounded-lg bg-gray-100 p-1 dark:bg-dark-elevated"
        >
          {(["a", "b", "both"] as Target[]).map((t) => (
            <button
              key={t}
              aria-pressed={target === t}
              disabled={t !== "both" && !models.some((m) => m.key === t)}
              className={segmentClasses(target === t)}
              onClick={() => setTarget(t)}
            >
              {/* A 375px, "Modelo A | Modelo B | Ambos" ocupa a linha inteira.
                  A palavra "Modelo" é redundante: o grupo já se anuncia. */}
              {t === "both" ? (
                "Ambos"
              ) : (
                <>
                  <span className="hidden sm:inline">Modelo </span>
                  {t.toUpperCase()}
                </>
              )}
            </button>
          ))}
        </div>

        {config && (
          <Link
            to="/settings"
            title="Parâmetros ativos, idênticos para os dois modelos. Clique para editar."
            className="order-3 inline-flex flex-wrap items-center gap-3 rounded-md border border-transparent px-3 py-1.5 font-mono text-xs text-gray-500 transition-colors duration-200 hover:border-gray-200 hover:bg-gray-100 sm:order-2 dark:text-gray-400 dark:hover:border-dark-border dark:hover:bg-dark-elevated"
          >
            {(["temperature", "top_p", "top_k", "num_ctx"] as const).map(
              (k) => (
                <span key={k}>
                  {k === "num_ctx" ? "ctx" : k === "temperature" ? "temp" : k}{" "}
                  <b className="font-medium text-gray-700 dark:text-gray-200">
                    {config[k]}
                  </b>
                </span>
              )
            )}
            {drifted.length > 0 && (
              <span className="rounded bg-yellow-100 px-2 py-0.5 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-300">
                alterado: {drifted.join(", ")}
              </span>
            )}
          </Link>
        )}

        {/* No mobile, `Limpar` sobe para a linha do seletor e o leitor de
            parâmetros desce: duas linhas de controle em vez de três. */}
        <div className="order-2 ml-auto sm:order-3">
          <ActionButton
            variant="ghost"
            size="sm"
            icon={<TrashIcon size={14} />}
            onClick={reset}
            disabled={exchanges.length === 0 || busy}
          >
            Limpar
          </ActionButton>
        </div>
      </div>

      {(warning || error) && (
        <div className={`flex-none space-y-2 pb-3 ${RAIL}`}>
          {warning && <Banner kind="warning">{warning}</Banner>}
          {error && <Banner kind="error">{error}</Banner>}
        </div>
      )}

      {/* R8: no modo Ambos a concorrência na GPU altera a ordem de redução em
          ponto flutuante, e as colunas podem divergir com a MESMA seed. */}
      {target === "both" && models.length > 1 && (
        <p
          className={`flex-none pb-3 text-xs text-gray-500 dark:text-gray-400 ${RAIL}`}
        >
          <span className="font-medium text-gray-700 dark:text-gray-300">
            Modo Ambos:
          </span>{" "}
          diferença entre colunas pode vir da disputa pela GPU, não do treino.
          Para afirmar que um modelo é melhor, use uma coluna por vez com seed
          fixa.
        </p>
      )}

      {scenarios.length > 0 && (
        <div
          aria-label="Cenarios prontos"
          className={`fade-edges-x scrollbar-hide flex flex-none gap-2 overflow-x-auto pb-3 ${RAIL}`}
        >
          {scenarios.map((s) => (
            <button
              key={s.id}
              type="button"
              title={s.message}
              disabled={busy}
              onClick={() => {
                setError(null);
                send(s.message, targetKeys, s.history);
              }}
              className="min-h-[36px] flex-none touch-manipulation whitespace-nowrap rounded-md bg-gray-900 px-3 py-1.5 text-sm font-medium text-white transition-all duration-200 hover:bg-gray-700 active:scale-[0.98] disabled:opacity-40 disabled:hover:bg-gray-900 dark:bg-gray-100 dark:text-gray-900 dark:hover:bg-gray-300 dark:disabled:hover:bg-gray-100"
            >
              {s.title}
            </button>
          ))}
        </div>
      )}

      {base.status === "loading" ? (
        <div className="min-h-0 flex-1 overflow-y-auto pt-6">
          <ArenaSkeleton columns={2} />
        </div>
      ) : (
        <Arena models={activeModels} exchanges={exchanges} busy={busy} />
      )}

      {/* Compositor: caixa única de largura contida, com o envio DENTRO dela —
          a ação e o campo são o mesmo objeto. */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const value = input;
          setInput("");
          send(value, targetKeys);
        }}
        className={`flex-none border-t border-gray-200 bg-white/90 pb-4 pt-3 backdrop-blur-md sm:pb-6 ${RAIL} dark:border-dark-border dark:bg-dark-500/90`}
      >
        <div className="mx-auto w-full min-w-0 max-w-3xl">
          {/* Sem anel de foco no textarea: o `:focus-visible` global já desenha
              um, e a caixa desenhava outro por fora — dois retângulos
              concêntricos são ruído, não affordance. Quem comunica foco é a
              própria caixa, clareando de leve. */}
          <div className="flex items-end gap-2 rounded-3xl bg-gray-900 px-4 py-2.5 shadow-sm transition-colors duration-200 focus-within:bg-gray-800 dark:bg-gray-100 dark:focus-within:bg-white">
            <label htmlFor="arena-input" className="sr-only">
              Mensagem
            </label>
            <textarea
              id="arena-input"
              name="message"
              rows={1}
              placeholder={
                models.length > 1
                  ? "Pergunte aos dois modelos…"
                  : "Pergunte ao modelo…"
              }
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  e.currentTarget.form?.requestSubmit();
                }
              }}
              className="max-h-40 min-w-0 flex-1 resize-none border-0 bg-transparent px-1 py-1.5 text-base leading-relaxed text-white outline-none placeholder:text-gray-400 focus-visible:ring-0 focus-visible:ring-offset-0 dark:text-gray-900 dark:placeholder:text-gray-500"
            />
            <button
              type="submit"
              disabled={busy || !input.trim()}
              aria-label={busy ? "Gerando resposta" : "Enviar pergunta"}
              className="grid h-9 w-9 flex-none place-items-center rounded-full bg-white text-gray-900 transition-all duration-200 hover:bg-gray-200 active:scale-95 disabled:bg-white/20 disabled:text-white/40 focus-visible:ring-0 focus-visible:ring-offset-0 dark:bg-gray-900 dark:text-white dark:hover:bg-gray-700 dark:disabled:bg-gray-900/20 dark:disabled:text-gray-900/40"
            >
              {busy ? (
                <SpinnerIcon size={16} className="animate-spin" />
              ) : (
                <SendIcon size={16} />
              )}
            </button>
          </div>

          <p className="mt-2 flex flex-wrap items-center justify-center gap-x-2 gap-y-1 text-xs text-gray-400 dark:text-gray-500">
            <span className="inline-flex items-center gap-1.5">
              <kbd>Enter</kbd> envia
            </span>
            <span aria-hidden="true">·</span>
            <span className="inline-flex items-center gap-1.5">
              <kbd>Shift</kbd>
              <kbd>Enter</kbd> nova linha
            </span>
            {models.length > 1 && (
              <>
                <span aria-hidden="true">·</span>
                <span>mesmos parâmetros nas duas colunas</span>
              </>
            )}
          </p>
        </div>
      </form>
    </section>
  );
}

export default ArenaPage;
