import { useEffect } from "react";
import type { Confidence, ScreenWinner } from "../api";
import { useAnnotation } from "../useAnnotation";
import {
  ActionButton,
  AlertCircleIcon,
  CheckCircleIcon,
  DataCard,
  EmptyState,
  RAIL,
  Skeleton,
} from "../../../shared/ui";

/**
 * Tela de anotação cega.
 *
 * O desenho aqui é o INVERSO do resto do app. A arena existe para distinguir as
 * duas colunas — selo A/B preenchido contra vazado, filete cheio contra
 * tracejado. Nesta tela qualquer assimetria entre os dois painéis vazaria
 * identidade e contaminaria o rótulo, então os dois são visualmente idênticos
 * e rotulados só por posição.
 *
 * Consequências deliberadas:
 *
 * - **Nenhum selo, nenhuma cor, nenhum filete** diferencia os painéis.
 * - **"Empate" fica no CENTRO** dos três botões, alinhado espacialmente com o
 *   que ele significa. Empurrá-lo para a ponta o transformaria em opção de
 *   última instância, e a rubrica trata empate como resposta legítima e
 *   esperada.
 * - **Atalhos de teclado**, porque a pessoa vai fazer isto ~115 vezes seguidas
 *   e o mouse é o gargalo.
 *
 * A tela não sabe — e não pode saber — qual modelo é qual, o que o juiz
 * decidiu, nem se aquele par é reteste.
 */

const CONFIANCAS: { id: Confidence; label: string; tecla: string }[] = [
  { id: "baixa", label: "Baixa", tecla: "q" },
  { id: "media", label: "Média", tecla: "w" },
  { id: "alta", label: "Alta", tecla: "e" },
];

const NOTAS = [0, 1, 2];

/** Superfície elevada canônica do projeto. */
const SUPERFICIE =
  "bg-white dark:bg-dark-elevated rounded-lg shadow-sm dark:shadow-dark-sm border border-gray-200 dark:border-dark-border";

const LABEL =
  "block text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400";

function Segmento({
  ativo,
  onClick,
  children,
  tecla,
}: {
  ativo: boolean;
  onClick: () => void;
  children: React.ReactNode;
  tecla?: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={ativo}
      className={`relative flex-1 min-h-[44px] rounded-md px-3 py-2 text-sm font-semibold transition-colors duration-200 touch-manipulation ${
        ativo
          ? "bg-accent-600 text-white dark:bg-gray-100 dark:text-gray-900"
          : "text-gray-600 hover:bg-gray-100 dark:text-gray-400 dark:hover:bg-dark-hover"
      }`}
    >
      {children}
      {tecla && (
        <kbd
          className={`ml-2 hidden rounded px-1 font-mono text-[10px] sm:inline ${
            ativo
              ? "bg-white/20 text-white dark:bg-gray-900/15 dark:text-gray-900"
              : "bg-gray-100 text-gray-400 dark:bg-dark-hover dark:text-gray-500"
          }`}
        >
          {tecla}
        </kbd>
      )}
    </button>
  );
}

/** Um dos dois painéis de resposta. Idêntico ao outro por construção. */
function Resposta({
  posicao,
  texto,
  criterios,
  notas,
  onNota,
}: {
  posicao: "first" | "second";
  texto: string;
  criterios: string[];
  notas: Record<string, { first: number; second: number }>;
  onNota: (criterio: string, valor: number) => void;
}) {
  const titulo = posicao === "first" ? "Primeira resposta" : "Segunda resposta";

  return (
    <div className={`flex min-w-0 flex-col ${SUPERFICIE}`}>
      <div className="flex-none border-b border-gray-200 px-4 py-3 dark:border-dark-border">
        <h3 className="m-0 text-sm font-semibold text-gray-900 dark:text-gray-100">
          {titulo}
        </h3>
      </div>

      <p className="m-0 flex-1 whitespace-pre-wrap px-4 py-4 text-[15px] leading-relaxed text-gray-800 [overflow-wrap:anywhere] dark:text-gray-200">
        {texto}
      </p>

      {criterios.length > 0 && (
        <div className="flex-none space-y-3 border-t border-gray-200 px-4 py-4 dark:border-dark-border">
          {criterios.map((criterio) => (
            <div
              key={criterio}
              className="flex flex-wrap items-center justify-between gap-2"
            >
              <span className="min-w-0 flex-1 text-xs text-gray-600 dark:text-gray-400">
                {criterio}
              </span>
              <div
                className="flex flex-none gap-1"
                role="group"
                aria-label={criterio}
              >
                {NOTAS.map((n) => {
                  const ativo = notas[criterio]?.[posicao] === n;
                  return (
                    <button
                      key={n}
                      type="button"
                      onClick={() => onNota(criterio, n)}
                      aria-pressed={ativo}
                      aria-label={`${criterio}: nota ${n}`}
                      className={`grid h-8 w-8 place-items-center rounded-md font-mono text-sm font-semibold tabular-nums transition-colors duration-200 ${
                        ativo
                          ? "bg-accent-600 text-white dark:bg-gray-100 dark:text-gray-900"
                          : "bg-gray-100 text-gray-500 hover:bg-gray-200 dark:bg-dark-hover dark:text-gray-400 dark:hover:bg-dark-border"
                      }`}
                    >
                      {n}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function Annotate({
  runId,
  annotator,
}: {
  runId: string;
  annotator: string;
}) {
  const a = useAnnotation(runId, annotator);

  // Atalhos. Sem eles, 115 anotações viram 115 viagens ao mouse.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const alvo = e.target as HTMLElement | null;
      if (alvo && (alvo.tagName === "TEXTAREA" || alvo.tagName === "INPUT"))
        return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;

      const vencedor: Record<string, ScreenWinner> = {
        "1": "first",
        "2": "empate",
        "3": "second",
      };
      if (vencedor[e.key]) {
        a.setWinner(vencedor[e.key]);
        return;
      }
      const conf = CONFIANCAS.find((c) => c.tecla === e.key.toLowerCase());
      if (conf) {
        a.setConfidence(conf.id);
        return;
      }
      if (e.key === "Enter" && a.pronto && !a.saving) {
        void a.enviar();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [a]);

  const pct = a.total > 0 ? Math.round((a.completed / a.total) * 100) : 0;

  if (a.loading) {
    return (
      <div
        className={`mx-auto w-full min-w-0 max-w-6xl space-y-4 py-6 ${RAIL}`}
      >
        <Skeleton className="h-2 w-full" />
        <Skeleton className="h-20 w-full" />
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Skeleton className="h-64 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      </div>
    );
  }

  if (a.done) {
    return (
      <div className={`mx-auto w-full min-w-0 max-w-2xl py-12 ${RAIL}`}>
        <EmptyState
          icon={<CheckCircleIcon size={24} />}
          title="Fila concluída"
          description={`${a.completed} pares anotados. O próximo passo é a sessão conjunta de adjudicação — os desacordos entre anotadores ficam para vocês resolverem juntos, e é só depois disso que o consenso vira verdade fundamental.`}
        />
      </div>
    );
  }

  if (!a.assignment) {
    return (
      <div className={`mx-auto w-full min-w-0 max-w-2xl py-12 ${RAIL}`}>
        <EmptyState
          icon={<AlertCircleIcon size={24} />}
          title="Nada para anotar"
          description={a.error ?? "Este run não tem pares completos gerados."}
        />
      </div>
    );
  }

  const { assignment } = a;

  return (
    <div className={`flex min-h-0 flex-1 flex-col ${RAIL}`}>
      {/* Progresso: filete fino, não card. É informação de canto de olho. */}
      <div className="flex-none border-b border-gray-200 pb-3 pt-4 dark:border-dark-border">
        <div className="mx-auto w-full min-w-0 max-w-6xl">
          <div className="mb-2 flex items-baseline justify-between gap-3">
            <span className={LABEL}>
              Anotando como{" "}
              <span className="normal-case text-gray-900 dark:text-gray-100">
                {annotator}
              </span>
            </span>
            <span className="font-mono text-xs tabular-nums text-gray-500 dark:text-gray-400">
              {a.completed} / {a.total}
            </span>
          </div>
          <div
            className="h-1 w-full overflow-hidden rounded-full bg-gray-200 dark:bg-dark-hover"
            role="progressbar"
            aria-valuenow={pct}
            aria-valuemin={0}
            aria-valuemax={100}
          >
            <div
              className="h-full rounded-full bg-accent-600 transition-all duration-200 dark:bg-gray-100"
              style={{ width: `${pct}%` }}
            />
          </div>
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto py-6">
        <div className="mx-auto w-full min-w-0 max-w-6xl space-y-6">
          {/* A mensagem do cliente, no mesmo vocabulário da arena: balão
              escuro alinhado à direita = foi o usuário que disse. */}
          <div className="flex justify-end">
            <p className="m-0 max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-gray-900 px-4 py-2.5 text-base leading-relaxed text-white [overflow-wrap:anywhere] sm:max-w-[70%] dark:bg-gray-100 dark:text-gray-900">
              {assignment.message}
            </p>
          </div>

          {/* Os dois painéis. `items-stretch` é requisito, não estética: alturas
              diferentes fariam a resposta mais longa parecer a mais completa
              antes de alguém ler uma palavra. */}
          <div className="grid grid-cols-1 items-stretch gap-4 lg:grid-cols-2">
            <Resposta
              posicao="first"
              texto={assignment.first}
              criterios={assignment.criteria}
              notas={a.scores}
              onNota={(c, v) => a.pontuar(c, "first", v)}
            />
            <Resposta
              posicao="second"
              texto={assignment.second}
              criterios={assignment.criteria}
              notas={a.scores}
              onNota={(c, v) => a.pontuar(c, "second", v)}
            />
          </div>

          <DataCard>
            <div className="space-y-5">
              <div>
                <span className={LABEL}>Qual respondeu melhor?</span>
                <div className="mt-2 flex gap-1 rounded-lg bg-gray-100 p-1 dark:bg-dark-500">
                  {/* "Empate" no CENTRO: alinhado com o que significa, e a
                      rubrica trata empate como resposta esperada, não como
                      recurso de última instância. */}
                  <Segmento
                    ativo={a.winner === "first"}
                    onClick={() => a.setWinner("first")}
                    tecla="1"
                  >
                    Primeira
                  </Segmento>
                  <Segmento
                    ativo={a.winner === "empate"}
                    onClick={() => a.setWinner("empate")}
                    tecla="2"
                  >
                    Empate
                  </Segmento>
                  <Segmento
                    ativo={a.winner === "second"}
                    onClick={() => a.setWinner("second")}
                    tecla="3"
                  >
                    Segunda
                  </Segmento>
                </div>
              </div>

              <div>
                <span className={LABEL}>Quanta confiança nessa escolha?</span>
                <div className="mt-2 flex gap-1 rounded-lg bg-gray-100 p-1 dark:bg-dark-500">
                  {CONFIANCAS.map((c) => (
                    <Segmento
                      key={c.id}
                      ativo={a.confidence === c.id}
                      onClick={() => a.setConfidence(c.id)}
                      tecla={c.tecla}
                    >
                      {c.label}
                    </Segmento>
                  ))}
                </div>
                <p className="mt-2 max-w-[66ch] text-xs text-gray-500 dark:text-gray-400">
                  Marcar <strong>baixa</strong> não é fraqueza: é o que permite
                  refazer a análise sem os casos duvidosos e mostrar que a
                  conclusão não depende deles.
                </p>
              </div>

              <div>
                <label htmlFor="anot-nota" className={LABEL}>
                  Observação{" "}
                  <span className="font-normal normal-case">(opcional)</span>
                </label>
                <textarea
                  id="anot-nota"
                  rows={2}
                  value={a.note}
                  onChange={(e) => a.setNote(e.target.value)}
                  placeholder="Só se algo na rubrica não deu conta deste par."
                  className="mt-2 w-full resize-none rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 transition-colors duration-200 placeholder:text-gray-400 focus:border-accent-500 focus:outline-none focus:ring-4 focus:ring-accent-500/15 dark:border-dark-border dark:bg-dark-elevated dark:text-gray-100 dark:placeholder:text-gray-500"
                />
              </div>

              {a.error && (
                <p className="m-0 flex items-start gap-2 text-sm text-red-600 dark:text-red-400">
                  <AlertCircleIcon size={16} className="mt-0.5 flex-none" />
                  <span>{a.error}</span>
                </p>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-gray-200 pt-4 dark:border-dark-border">
                <span className="text-xs text-gray-500 dark:text-gray-400">
                  <kbd className="rounded bg-gray-100 px-1 font-mono dark:bg-dark-hover">
                    1
                  </kbd>{" "}
                  <kbd className="rounded bg-gray-100 px-1 font-mono dark:bg-dark-hover">
                    2
                  </kbd>{" "}
                  <kbd className="rounded bg-gray-100 px-1 font-mono dark:bg-dark-hover">
                    3
                  </kbd>{" "}
                  escolhe ·{" "}
                  <kbd className="rounded bg-gray-100 px-1 font-mono dark:bg-dark-hover">
                    Q
                  </kbd>{" "}
                  <kbd className="rounded bg-gray-100 px-1 font-mono dark:bg-dark-hover">
                    W
                  </kbd>{" "}
                  <kbd className="rounded bg-gray-100 px-1 font-mono dark:bg-dark-hover">
                    E
                  </kbd>{" "}
                  confiança ·{" "}
                  <kbd className="rounded bg-gray-100 px-1 font-mono dark:bg-dark-hover">
                    Enter
                  </kbd>{" "}
                  envia
                </span>
                <ActionButton
                  onClick={() => void a.enviar()}
                  disabled={!a.pronto}
                  loading={a.saving}
                  icon={a.saving ? undefined : <CheckCircleIcon size={16} />}
                >
                  {a.saving ? "Gravando" : "Próximo par"}
                </ActionButton>
              </div>
            </div>
          </DataCard>
        </div>
      </div>
    </div>
  );
}

export default Annotate;
