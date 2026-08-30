import { useEffect, useState } from "react";
import { JudgeProviders } from "./components/JudgeProviders";
import { useT } from "../../shared/i18n";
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
  const t = useT();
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
          <span className="flex-none rounded-full bg-action px-2.5 py-0.5 text-xs font-medium text-action-fg">
            {result.judgment.winner === "empate"
              ? t.bench.empate
              : t.bench.vence(result.judgment.winner.toUpperCase())}
          </span>
        ) : (
          <span className="flex-none text-xs text-tertiary">
            {/*
              A INTERPOLAÇÃO ESTAVA DENTRO DAS ASPAS.

              `"{t.bench.juizIndisponivel}"` é uma string comum, não uma
              expressão: a tela renderizava literalmente o texto
              `{t.bench.juizIndisponivel}` quando o juiz falhava num caso. Nada
              erra — TypeScript vê uma string válida, o bundle a publica, e o
              defeito só aparece na linha de um caso que falhou, que é
              justamente a que ninguém está olhando quando tudo dá certo.
            */}
            {result.judge_error ? t.bench.juizIndisponivel : t.bench.naoJulgado}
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
                              — {t.bench.esperado} {JSON.stringify(c.expected)},{" "}
                              {t.bench.obtido} {JSON.stringify(c.got)}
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
          <div className="space-y-2 rounded-lg border border-default bg-card p-4">
            <div className="flex items-center gap-2">
              <p className={LABEL}>{t.bench.juiz}</p>
              {result.judged_from_cache && (
                <span className="rounded bg-sunken px-1.5 py-0.5 text-xs text-secondary">
                  {t.bench.doCache}
                </span>
              )}
            </div>
            {/*
              A TABELA TINHA DUAS COLUNAS DE NÚMERO E NENHUM CABEÇALHO.

              `s.a` e `s.b` saíam lado a lado sem nada dizendo qual era qual:
              a nota estava na tela e a identidade do modelo, não. Quem lia
              tinha de adivinhar pela ordem, e ordem não é rótulo.

              O cabeçalho usa `ModelSeal`, que é como o resto da aplicação diz
              A e B — selo cheio e selo contornado. Forma, não matiz: a lei do
              `DESIGN.md` §3 existe porque cor aplicada a identidade é
              justamente o viés que a plataforma mede.
            */}
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-subtle">
                    <th className="pb-1.5 pr-4 text-left text-2xs font-semibold uppercase tracking-wider text-tertiary">
                      {t.bench.criterio}
                    </th>
                    <th
                      className="w-10 pb-1.5 text-right"
                      aria-label={t.bench.modeloA}
                    >
                      <ModelSeal modelKey="a" size={16} className="ml-auto" />
                    </th>
                    <th
                      className="w-10 pb-1.5 text-right"
                      aria-label={t.bench.modeloB}
                    >
                      <ModelSeal modelKey="b" size={16} className="ml-auto" />
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {result.judgment.scores.map((s) => (
                    <tr key={s.criterion}>
                      <td className="py-1 pr-4 text-secondary">
                        {s.criterion}
                      </td>
                      <td className="w-10 py-1 text-right font-mono font-semibold tabular-nums">
                        {s.a}
                      </td>
                      <td className="w-10 py-1 text-right font-mono font-semibold tabular-nums">
                        {s.b}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {/* Largura de leitura: a justificativa do juiz é prosa, e prosa
                atravessando o cartão inteiro faz o olho perder a linha. */}
            <p className="max-w-[70ch] text-sm text-secondary">
              {result.judgment.rationale}
            </p>
          </div>
        )}

        {result.judge_error && (
          <p className="flex items-start gap-2 rounded-lg border border-degraded-border bg-degraded-bg px-3 py-2 text-xs text-degraded-fg">
            <AlertTriangleIcon size={14} className="mt-0.5 flex-none" />
            {result.judge_error}
          </p>
        )}
      </div>
    </details>
  );
}

export function EvalPage() {
  const t = useT();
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
        /*
          O `eyebrow` continua sendo "Explore", e o "Back" leva a Models.

          Não é contradição: são duas informações diferentes. `Explore` é a
          CATEGORIA de trabalho — o que se olha sem publicar, por oposição ao que
          vira número com intervalo —, e isso não mudou. O "Back" é o CAMINHO: a
          bancada saiu da barra lateral, e quem chega aqui chegou por Models,
          porque "este modelo serve para quê?" é pergunta sobre o modelo. Sem o
          caminho de volta, uma tela sem item de menu vira um beco.
        */
        eyebrow={t.nav.grupoExplorar}
        backTo="/models"
        backLabel={t.nav.models}
        title={t.bench.titulo}
        subtitle={
          battery
            ? t.bench.subtitulo(objetivos, conversacionais, battery.seed)
            : t.comum.carregando
        }
        description={
          <>
            {t.bench.descricaoPrefixo}{" "}
            <strong className="font-semibold text-primary">
              {t.bench.modoUnico}
            </strong>{" "}
            {t.bench.descricaoSufixo}
          </>
        }
        actions={
          <>
            {running && progress && (
              <span className="inline-flex items-center gap-2 text-sm tabular-nums text-secondary">
                <SpinnerIcon size={14} className="animate-spin" />
                {t.bench.progresso(progress.done, progress.total)}
              </span>
            )}
            <ActionButton
              icon={<PlayIcon size={16} />}
              loading={running}
              disabled={!battery?.cases.length}
              onClick={rodar}
            >
              {t.bench.rodarLote}
            </ActionButton>
          </>
        }
      />

      {error && (
        <p
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-invalid-border bg-invalid-bg px-4 py-3 text-sm text-invalid-fg"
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
      <Secao titulo={t.bench.juiz}>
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
                {t.bench.usarJuizNuvem}
              </span>
              <span className="mt-0.5 block text-xs text-secondary">
                {battery?.judge.available ? (
                  /* "via {provider_label}" saía como "via Claude via
                     Microsoft Foundry" — o rótulo do provedor já carrega o
                     "via". */
                  <>
                    {t.bench.enviaCasoPara}{" "}
                    <code className="font-mono">{battery.judge.model}</code>,{" "}
                    {t.bench.atraves}{" "}
                    <span className="font-medium text-secondary">
                      {battery.judge.provider_label}
                    </span>
                    {t.bench.eixoObjetivoNuncaSai}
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
                {preview ? t.bench.esconder : t.bench.verOQueSai}
              </button>
              {/*
                O `note` EXISTE e não era lido.

                Quando a bateria não tem caso conversacional, a rota devolve
                `{payload: null, note: "..."}`. O botão trocava para "Esconder" e
                não mostrava NADA — silêncio indistinguível de "o payload é
                vazio", que é exatamente o que o comentário acima diz que não
                pode acontecer.
              */}
              {preview && !preview.payload && preview.note && (
                <p className="mt-2 max-w-[70ch] text-xs leading-relaxed text-secondary">
                  {preview.note}
                </p>
              )}
              {/*
                O `note` EXISTE e não era lido.

                Quando a bateria não tem caso conversacional, a rota devolve
                `{payload: null, note: "..."}`. O botão trocava para "Esconder" e
                não mostrava NADA — silêncio indistinguível de "o payload é
                vazio", que é exatamente o que o comentário acima diz que não
                pode acontecer.
              */}
              {preview && !preview.payload && preview.note && (
                <p className="mt-2 max-w-[70ch] text-xs leading-relaxed text-secondary">
                  {preview.note}
                </p>
              )}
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
              <p className={LABEL}>{t.bench.eixoObjetivo}</p>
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
              {t.bench.mediaSobre(summary.objective.cases)}
            </p>
          </DataCard>

          <DataCard padding="lg">
            <div className="mb-3 flex items-center gap-2">
              <BoltIcon size={16} className="text-tertiary" />
              <p className={LABEL}>{t.bench.eixoConversacional}</p>
            </div>
            {summary.conversational.judged === 0 ? (
              /*
                DUAS CAUSAS, e a tela afirmava uma delas.

                `judged` conta quantos casos têm veredito. Zero acontece de dois
                modos: o juiz estava DESLIGADO, ou ele estava ligado e TODAS as
                chamadas falharam. A frase dizia "the judge was switched off" nos
                dois — uma explicação falsa para um estado de falha, e a pessoa
                iria procurar um interruptor em vez da credencial.

                `judge_errors` distingue: se houve erro, o juiz tentou.
              */
              <p className="text-sm text-secondary">
                {summary.conversational.judge_errors > 0
                  ? t.bench.juizFalhouEmTudo(
                      summary.conversational.judge_errors
                    )
                  : t.bench.nenhumCasoJulgado}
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
                      <span className="text-sm text-secondary">
                        {t.bench.vitorias}
                      </span>
                    </div>
                  ))}
                </div>
                <p className="mt-2 text-xs text-secondary">
                  {t.bench.empatesDe(
                    summary.conversational.ties,
                    summary.conversational.judged
                  )}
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
            title={t.bench.loteNaoRodado}
            description={t.bench.loteDescricao}
          />
        )
      )}
    </PageContainer>
  );
}
