import { useEffect, useState } from "react";
import { JudgeProviders } from "./components/JudgeProviders";
import {
  evalApi,
  runEval,
  type BatteryInfo,
  type EvalResult,
  type EvalSummary,
  type JudgePreview,
} from "./api";
import {
  ActionButton,
  AlertCircleIcon,
  AlertTriangleIcon,
  BoltIcon,
  CheckCircleIcon,
  ChevronRightIcon,
  DataCard,
  EmptyState,
  GaugeIcon,
  PlayIcon,
  SpinnerIcon,
  ModelSeal,
  PageContainer,
  PageHeader,
  Secao,
} from "../../shared/ui";

/** Etiqueta de bloco. Mesmo degrau do resto da aplicação: 11px, terciário. */
const LABEL =
  "block text-2xs font-semibold uppercase tracking-wider text-tertiary";

function Nota({ value }: { value: number | null }) {
  if (value === null) return <span className="text-tertiary">—</span>;
  const pct = Math.round(value * 100);
  return (
    <span
      className={`font-mono tabular-nums font-semibold ${
        pct === 100
          ? "text-green-700 dark:text-green-400"
          : pct === 0
            ? "text-red-700 dark:text-red-400"
            : "text-primary"
      }`}
    >
      {pct}%
    </span>
  );
}

function LinhaCaso({
  result,
  models,
}: {
  result: EvalResult;
  models: string[];
}) {
  const objetivo = result.case.axis === "objective";

  return (
    <details className="group border-b border-default last:border-b-0">
      <summary className="trace-summary flex cursor-pointer select-none items-center gap-3 px-4 py-3 transition-colors duration-200 hover:bg-raised">
        <ChevronRightIcon
          size={14}
          className="flex-none text-tertiary transition-transform duration-200 group-open:rotate-90"
        />
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-primary">
            {result.case.title}
          </p>
          <p className="mt-0.5 font-mono text-xs text-tertiary">
            {result.case.id}
          </p>
        </div>

        {objetivo ? (
          <div className="flex flex-none items-center gap-4">
            {models.map((k) => (
              <span key={k} className="inline-flex items-center gap-1.5">
                <ModelSeal modelKey={k} size={16} />
                <Nota value={result.answers[k]?.score ?? null} />
              </span>
            ))}
          </div>
        ) : result.judgment ? (
          <span className="flex-none rounded-full bg-action px-2.5 py-0.5 text-xs font-medium text-white">
            {result.judgment.winner === "empate"
              ? "empate"
              : `vence ${result.judgment.winner.toUpperCase()}`}
          </span>
        ) : (
          <span className="flex-none text-xs text-tertiary">
            {result.judge_error ? "juiz indisponivel" : "nao julgado"}
          </span>
        )}
      </summary>

      <div className="space-y-4 bg-sunken px-4 pb-4 pt-1">
        <p className="text-sm italic text-secondary">“{result.case.message}”</p>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {models.map((k) => {
            const a = result.answers[k];
            if (!a) return null;
            return (
              <div key={k} data-model={k} className="min-w-0 space-y-2">
                <div className="flex items-center gap-2">
                  <ModelSeal modelKey={k} size={18} />
                  {a.tokens_per_second !== null && (
                    <span className="font-mono text-xs tabular-nums text-tertiary">
                      {a.tokens_per_second} tok/s
                    </span>
                  )}
                </div>

                <p className="whitespace-pre-wrap text-sm text-primary [overflow-wrap:anywhere]">
                  {a.error ? (
                    <span className="text-red-600 dark:text-red-400">
                      {a.error}
                    </span>
                  ) : (
                    a.text
                  )}
                </p>

                {a.tool_calls.length > 0 && (
                  <ul className="space-y-1">
                    {a.tool_calls.map((c, i) => (
                      <li key={i} className="font-mono text-xs text-secondary">
                        → {c.tool}({JSON.stringify(c.arguments)})
                      </li>
                    ))}
                  </ul>
                )}

                {a.checks.length > 0 && (
                  <ul className="space-y-1 pt-1">
                    {a.checks.map((c) => (
                      <li
                        key={c.name}
                        className="flex items-start gap-1.5 text-xs"
                      >
                        {c.passed ? (
                          <CheckCircleIcon
                            size={13}
                            className="mt-0.5 flex-none text-green-600 dark:text-green-400"
                          />
                        ) : (
                          <AlertCircleIcon
                            size={13}
                            className="mt-0.5 flex-none text-red-600 dark:text-red-400"
                          />
                        )}
                        <span className="font-mono text-secondary">
                          {c.name}
                          {!c.passed && (
                            <span className="text-tertiary">
                              {" "}
                              — esperado {JSON.stringify(c.expected)}, veio{" "}
                              {JSON.stringify(c.got)}
                            </span>
                          )}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            );
          })}
        </div>

        {result.judgment && (
          <div className="rounded-lg border border-default bg-card p-4">
            <div className="flex items-center gap-2">
              <p className={LABEL}>Juiz</p>
              {result.judged_from_cache && (
                <span className="rounded bg-sunken px-1.5 py-0.5 text-xs text-secondary">
                  do cache
                </span>
              )}
            </div>
            <table className="mt-2 w-full text-sm">
              <tbody>
                {result.judgment.scores.map((s) => (
                  <tr key={s.criterion}>
                    <td className="py-1 pr-4 text-secondary">{s.criterion}</td>
                    <td className="w-10 py-1 text-right font-mono tabular-nums font-semibold">
                      {s.a}
                    </td>
                    <td className="w-10 py-1 text-right font-mono tabular-nums font-semibold">
                      {s.b}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-2 text-sm text-secondary">
              {result.judgment.rationale}
            </p>
          </div>
        )}

        {result.judge_error && (
          <p className="flex items-start gap-2 rounded-lg border border-yellow-200 bg-yellow-50 px-3 py-2 text-xs text-yellow-800 dark:border-yellow-900 dark:bg-yellow-900/20 dark:text-yellow-300">
            <AlertTriangleIcon size={14} className="mt-0.5 flex-none" />
            {result.judge_error}
          </p>
        )}
      </div>
    </details>
  );
}

export function EvalPage() {
  const [battery, setBattery] = useState<BatteryInfo | null>(null);
  const [useJudge, setUseJudge] = useState(false);
  const [preview, setPreview] = useState<JudgePreview | null>(null);
  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState<{
    done: number;
    total: number;
  } | null>(null);
  const [results, setResults] = useState<EvalResult[]>([]);
  const [summary, setSummary] = useState<EvalSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    evalApi
      .battery()
      .then(setBattery)
      .catch((e) => setError((e as Error).message));
  }, []);

  const models = battery?.cases.length ? ["a", "b"] : [];

  async function rodar() {
    setRunning(true);
    setError(null);
    setResults([]);
    setSummary(null);
    try {
      await runEval({ use_judge: useJudge }, (event) => {
        if (event.type === "start")
          setProgress({ done: 0, total: event.total });
        else if (event.type === "case") {
          setResults((r) => [...r, event.result]);
          setProgress({ done: event.index + 1, total: event.total });
        } else if (event.type === "done") setSummary(event.summary);
      });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setRunning(false);
    }
  }

  const objetivos =
    battery?.cases.filter((c) => c.axis === "objective").length ?? 0;
  const conversacionais = (battery?.cases.length ?? 0) - objetivos;

  return (
    <PageContainer maxWidth="prose">
      {/*
        A AÇÃO SUBIU PARA O CABEÇALHO.

        "Rodar bateria" estava no pé de um cartão de 500px, embaixo do
        consentimento do juiz e da lista de provedores — a única coisa que a
        tela existe para fazer era a última a aparecer. E o cartão repetia no
        subtítulo a seed que o cabeçalho já dizia.
      */}
      <PageHeader
        eyebrow="Explorar"
        title="Bateria"
        subtitle={
          battery
            ? `${objetivos} objetivos · ${conversacionais} conversacionais · seed fixa ${battery.seed}`
            : "Carregando…"
        }
        description={
          <>
            Cada caso roda em{" "}
            <strong className="font-semibold text-primary">
              modo single, um modelo por vez
            </strong>{" "}
            — o procedimento que o R8 exige de qualquer afirmação avaliativa. No
            modo Ambos a disputa pela GPU faz as colunas divergirem por ruído
            numérico.
          </>
        }
        actions={
          <>
            {running && progress && (
              <span className="inline-flex items-center gap-2 text-sm tabular-nums text-secondary">
                <SpinnerIcon size={14} className="animate-spin" />
                {progress.done} de {progress.total}
              </span>
            )}
            <ActionButton
              icon={<PlayIcon size={16} />}
              loading={running}
              disabled={!battery?.cases.length}
              onClick={rodar}
            >
              Rodar bateria
            </ActionButton>
          </>
        }
      />

      {error && (
        <p
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900 dark:bg-red-900/20 dark:text-red-300"
        >
          <AlertCircleIcon size={16} className="mt-0.5 flex-none" />
          {error}
        </p>
      )}

      {/*
        TRÊS NÍVEIS DE CAIXA VIRARAM UM.

        Era um `DataCard` contendo uma caixa recuada com borda, que continha um
        bloco separado por filete com a lista de provedores, que continha o
        `pre` do payload. Quatro molduras concêntricas para dizer uma coisa:
        se o juiz está ligado e quem é ele.

        A seção agrupa por título e filete; o consentimento fica na única caixa
        que sobrou, porque ele é o que precisa de peso — é o único ponto da
        plataforma em que algo deixa a máquina. Por isso nasce desligado, diz
        qual modelo recebe, e deixa inspecionar o payload ANTES de enviar.
      */}
      <Secao titulo="Juiz">
        <div className="rounded-lg border border-default bg-sunken p-4">
          <label className="flex min-h-[44px] cursor-pointer select-none items-start gap-3">
            <input
              type="checkbox"
              checked={useJudge}
              disabled={!battery?.judge.available}
              onChange={(e) => setUseJudge(e.target.checked)}
              className="mt-0.5 h-4 w-4 flex-none cursor-pointer accent-ink-600 disabled:cursor-not-allowed"
            />
            <span className="min-w-0">
              <span className="block text-sm font-medium text-primary">
                Usar juiz na nuvem para o eixo conversacional
              </span>
              <span className="mt-0.5 block text-xs text-secondary">
                {battery?.judge.available ? (
                  /* "via {provider_label}" saía como "via Claude via
                     Microsoft Foundry" — o rótulo do provedor já carrega o
                     "via". */
                  <>
                    Envia caso e respostas para{" "}
                    <code className="font-mono">{battery.judge.model}</code>,
                    pelo{" "}
                    <span className="font-medium text-secondary">
                      {battery.judge.provider_label}
                    </span>
                    . O eixo objetivo nunca sai da máquina.
                  </>
                ) : (
                  /* `whitespace-pre-line`: a razão vem do servidor com a
                       lista de variáveis em linhas, e colapsar isso num
                       parágrafo é o que fazia a mensagem parecer inútil. */
                  <span className="whitespace-pre-line">
                    {battery?.judge.reason}
                  </span>
                )}
              </span>
            </span>
          </label>

          {battery?.judge.available && (
            <div className="mt-3 pl-7">
              <button
                type="button"
                /*
                    O erro daqui NAO pode ser engolido. Este botao e o
                    consentimento de saida de dados: alguem clica para conferir
                    o que sai da maquina, e um `.catch(() => undefined)` fazia
                    o clique nao produzir nada — indistinguivel de "o payload
                    esta vazio", que e a conclusao errada no unico lugar onde
                    ela importa.
                  */
                onClick={() =>
                  preview
                    ? setPreview(null)
                    : evalApi
                        .previewJudge()
                        .then(setPreview)
                        .catch((e) => setError((e as Error).message))
                }
                className="text-xs font-medium text-secondary underline underline-offset-2 hover:text-primary"
              >
                {preview ? "Esconder" : "Ver exatamente o que sai da maquina"}
              </button>
              {preview?.payload && (
                <pre className="mt-2 max-h-64 overflow-auto rounded-md bg-card p-3 font-mono text-xs leading-relaxed text-secondary">
                  {preview.payload.system}
                  {"\n\n---\n\n"}
                  {preview.payload.user}
                </pre>
              )}
            </div>
          )}
        </div>

        {battery && <JudgeProviders judge={battery.judge} />}
      </Secao>

      {summary && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <DataCard padding="lg">
            <div className="mb-3 flex items-center gap-2">
              <GaugeIcon size={16} className="text-tertiary" />
              <p className={LABEL}>Eixo objetivo</p>
            </div>
            <div className="space-y-2">
              {models.map((k) => (
                <div key={k} className="flex items-center gap-3">
                  <ModelSeal modelKey={k} />
                  <span className="text-2xl font-bold tabular-nums text-primary">
                    {summary.objective.mean_score[k] !== null &&
                    summary.objective.mean_score[k] !== undefined
                      ? `${Math.round((summary.objective.mean_score[k] as number) * 100)}%`
                      : "—"}
                  </span>
                </div>
              ))}
            </div>
            <p className="mt-2 text-xs text-secondary">
              media em {summary.objective.cases} casos com gabarito
            </p>
          </DataCard>

          <DataCard padding="lg">
            <div className="mb-3 flex items-center gap-2">
              <BoltIcon size={16} className="text-tertiary" />
              <p className={LABEL}>Eixo conversacional</p>
            </div>
            {summary.conversational.judged === 0 ? (
              <p className="text-sm text-secondary">
                Nenhum caso julgado — o juiz estava desligado.
              </p>
            ) : (
              <>
                <div className="space-y-2">
                  {models.map((k) => (
                    <div key={k} className="flex items-center gap-3">
                      <ModelSeal modelKey={k} />
                      <span className="text-2xl font-bold tabular-nums text-primary">
                        {summary.conversational.wins[k] ?? 0}
                      </span>
                      <span className="text-sm text-secondary">vitorias</span>
                    </div>
                  ))}
                </div>
                <p className="mt-2 text-xs text-secondary">
                  {summary.conversational.ties} empate(s) em{" "}
                  {summary.conversational.judged} julgados
                </p>
              </>
            )}
          </DataCard>
        </div>
      )}

      {results.length > 0 ? (
        <DataCard padding="none">
          {results.map((r) => (
            <LinhaCaso key={r.case.id} result={r} models={models} />
          ))}
        </DataCard>
      ) : (
        !running && (
          <EmptyState
            icon={<GaugeIcon size={24} strokeWidth={1.75} />}
            title="Bateria não executada"
            description="Rode para comparar os dois modelos caso a caso, com gabarito no eixo objetivo."
          />
        )
      )}
    </PageContainer>
  );
}
