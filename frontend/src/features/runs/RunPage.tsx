import { useParams } from "react-router-dom";
import { runsApi, ressalvas, type RunDetail, type RunReport } from "./api";
import { IntervalBar } from "./components/IntervalBar";
import { OrderTable } from "./components/OrderTable";
import { StageRail } from "./components/StageRail";
import { Comando } from "./RunsPage";
import { useResource } from "../../shared/lib/useResource";
import {
  AUSENTE,
  coeficiente,
  contagem,
  dataHora,
  duracao,
  hashCurto,
  percentual,
  shaCurto,
  valorP,
} from "../../shared/lib/format";
import {
  Secao,
  EmptyState,
  ErrorState,
  GaugeIcon,
  Hash,
  KeyValue,
  Metric,
  PageContainer,
  PageHeader,
  Skeleton,
  StatusBadge,
} from "../../shared/ui";
import { useT } from "../../shared/i18n";

/* ── limiares de leitura ───────────────────────────────────────────────────
 * São convenções da literatura, não descobertas nossas, e ficam nomeadas para
 * que a tela não espalhe números mágicos. Cruzá-los pinta a métrica de âmbar:
 * o instrumento está degradado, o run continua válido.
 */
const LIMIAR_INCONSISTENCIA = 0.2;
const LIMIAR_ALPHA = 0.667; // Krippendorff: abaixo disto a rubrica não opera
const LIMIAR_KAPPA = 0.6;
const LIMIAR_VERBOSIDADE = 0.3; // |tau_b| a partir do qual o tamanho explica o voto
const LIMIAR_P = 0.05;

/**
 * Um recorte do relatório.
 *
 * Deixou de ser `DataCard`: a tela tinha oito cartões empilhados, todos com a
 * mesma borda e a mesma sombra, e quando tudo é cartão nada está elevado.
 * "Saúde do juiz" não é um objeto que se clica ou se remove — é um recorte do
 * mesmo relatório, e agrupá-lo com título e filete já separa.
 *
 * O ladrilho do ícone também saiu. Ele repetia em preto sólido o que o título
 * já dizia em palavras, quatro vezes na mesma tela.
 */
function EnvelopeDeSecao({
  titulo,
  subtitulo,
  children,
}: {
  titulo: string;
  subtitulo?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <Secao titulo={titulo} descricao={subtitulo}>
      {children}
    </Secao>
  );
}

/**
 * O teto da tarefa como UM número, para o KPI.
 *
 * A média é ponderada pelo número de retestes, e anotador sem reteste é
 * **excluído** em vez de contar como zero — não ter sido reteste não é
 * discordar de si mesmo. Contá-lo como zero derrubaria o teto e faria parecer
 * que a tarefa não tem limite superior mensurável, que é o oposto do que o dado
 * diz.
 */
function tetoAgregado(
  ceiling: RunReport["human_calibration"]["ceiling"]
): number | null {
  if (!ceiling) return null;
  const validos = Object.values(ceiling).filter(
    (r) => r.agreement !== null && r.retests > 0
  );
  if (validos.length === 0) return null;
  const peso = validos.reduce((s, r) => s + r.retests, 0);
  return (
    validos.reduce((s, r) => s + (r.agreement as number) * r.retests, 0) / peso
  );
}

function SaudeDoJuiz({ report }: { report: RunReport }) {
  const t = useT();
  const { inconsistency, positional_bias, verbosity, order_table } =
    report.judge_health;

  const inconsistenciaAlta =
    inconsistency?.rate !== null &&
    inconsistency?.rate !== undefined &&
    inconsistency.rate > LIMIAR_INCONSISTENCIA;

  const viesSignificativo =
    positional_bias?.p_value !== null &&
    positional_bias?.p_value !== undefined &&
    positional_bias.p_value < LIMIAR_P;

  const verbosidadeForte =
    verbosity?.tau_b !== null &&
    verbosity?.tau_b !== undefined &&
    Math.abs(verbosity.tau_b) > LIMIAR_VERBOSIDADE;

  return (
    <EnvelopeDeSecao
      titulo={t.run.saudeDoJuiz}
      subtitulo={t.run.saudeDoJuizDescricao}
    >
      <div className="grid grid-cols-1 gap-6 sm:grid-cols-3">
        <Metric
          label={t.run.inconsistencia}
          value={percentual(inconsistency?.rate, inconsistency?.n)}
          status={
            inconsistenciaAlta ? (
              <StatusBadge
                status="degradado"
                title={t.run.inconsistenciaAltaDica(
                  percentual(LIMIAR_INCONSISTENCIA)
                )}
              >
                {t.run.inconsistenciaAlta}
              </StatusBadge>
            ) : undefined
          }
          hint={
            inconsistency
              ? t.run.inconsistenciaDica(
                  inconsistency.convention,
                  contagem(inconsistency.n)
                )
              : t.run.semParesNasDuasOrdens
          }
        />

        <Metric
          label={t.run.viesDePosicao}
          value={coeficiente(positional_bias?.lift)}
          status={
            viesSignificativo ? (
              <StatusBadge
                status="degradado"
                title={t.run.viesSignificativoDica}
              >
                {t.run.significativo}
              </StatusBadge>
            ) : undefined
          }
          hint={
            positional_bias
              ? t.run.viesDica(
                  positional_bias.favours,
                  valorP(positional_bias.p_value),
                  contagem(positional_bias.decisive)
                )
              : t.run.naoEstimavelVies
          }
        />

        <Metric
          label={t.run.verbosidade}
          value={coeficiente(verbosity?.tau_b)}
          status={
            verbosidadeForte ? (
              <StatusBadge
                status="degradado"
                title={t.run.verbosidadeForteDica}
              >
                {t.run.forte}
              </StatusBadge>
            ) : undefined
          }
          hint={
            verbosity
              ? t.run.verbosidadeDica(
                  coeficiente(verbosity.cliff_delta_excluding_ties),
                  contagem(verbosity.n)
                )
              : t.run.poucasObservacoes
          }
        />
      </div>

      <div className="space-y-3 border-t border-subtle pt-5">
        <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
          {t.run.auditoriaDoSwap}
        </p>
        <OrderTable ordens={order_table} />
      </div>
    </EnvelopeDeSecao>
  );
}

function CalibracaoHumana({ report }: { report: RunReport }) {
  const t = useT();
  const cal = report.human_calibration;
  const matriz = report.gold_set.confusion_matrix;

  if (cal.annotators === 0) {
    return (
      <EnvelopeDeSecao
        titulo={t.run.calibracaoHumana}
        subtitulo={t.run.semGoldSetDescricao}
      >
        <EmptyState
          title={t.run.semAnotadoresTitulo}
          description={t.run.semAnotadoresDescricao}
        >
          <Comando>{t.run.abraRotular}</Comando>
        </EmptyState>
      </EnvelopeDeSecao>
    );
  }

  const alphaBaixo = cal.alpha !== null && cal.alpha < LIMIAR_ALPHA;
  const kappaBaixo = cal.judge_kappa !== null && cal.judge_kappa < LIMIAR_KAPPA;

  return (
    <EnvelopeDeSecao
      titulo={t.run.calibracaoHumana}
      subtitulo={`${t.run.anotadores(cal.annotators, contagem(cal.annotators))} · ${t.run.paresAdjudicados(contagem(cal.adjudicated))}`}
    >
      <div className="grid grid-cols-1 gap-6 sm:grid-cols-3">
        <Metric
          label="Krippendorff α"
          value={coeficiente(cal.alpha)}
          status={
            alphaBaixo ? (
              <StatusBadge
                status="degradado"
                title={t.run.alphaBaixoDica(coeficiente(LIMIAR_ALPHA))}
              >
                {t.run.baixo}
              </StatusBadge>
            ) : undefined
          }
          hint={t.run.alphaDica}
        />
        <Metric
          label={t.run.tetoDaTarefa}
          value={coeficiente(tetoAgregado(cal.ceiling))}
          hint={
            <>
              {t.run.tetoDica}
              {cal.ceiling && (
                <span className="mt-1 block">
                  {Object.entries(cal.ceiling).map(([quem, r]) => (
                    <span key={quem} className="mr-3 inline-block tabular-nums">
                      {quem} {coeficiente(r.agreement)}
                      <span className="text-tertiary">
                        {" "}
                        {t.run.retestes(r.retests, contagem(r.retests))}
                      </span>
                    </span>
                  ))}
                </span>
              )}
            </>
          }
        />
        <Metric
          label={t.run.kappaDoJuiz}
          value={coeficiente(cal.judge_kappa)}
          status={
            kappaBaixo ? (
              <StatusBadge status="degradado" title={t.run.kappaBaixoDica}>
                {t.run.baixo}
              </StatusBadge>
            ) : undefined
          }
          hint={t.run.kappaDica(contagem(cal.overlap_with_judge))}
        />
      </div>

      {matriz && (
        <div className="space-y-3 border-t border-subtle pt-5">
          <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
            {t.run.matrizConfusao(matriz.positive.toUpperCase())}
          </p>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <Metric
              label={t.run.sensibilidade}
              value={coeficiente(matriz.sensitivity)}
            />
            <Metric
              label={t.run.especificidade}
              value={coeficiente(matriz.specificity)}
            />
            <Metric
              label="Informedness"
              value={coeficiente(matriz.informativeness)}
              hint={t.run.informednessDica}
            />
            <Metric
              label={t.run.padraoOuro}
              value={contagem(matriz.n)}
              hint={t.run.padraoOuroDica}
            />
          </div>
          <p className="font-mono text-xs tabular-nums text-secondary">
            tp {matriz.counts.tp} · fn {matriz.counts.fn} · fp{" "}
            {matriz.counts.fp} · tn {matriz.counts.tn}
          </p>
        </div>
      )}
    </EnvelopeDeSecao>
  );
}

function Proveniencia({ detalhe }: { detalhe: RunDetail }) {
  const t = useT();
  const m = detalhe.manifest;
  const g = m.generation ?? {};

  return (
    <aside className="space-y-4 lg:sticky lg:top-6">
      <div className="space-y-5">
        <p className="border-b border-default pb-2 text-2xs font-semibold uppercase tracking-wider text-tertiary">
          {t.run.proveniencia}
        </p>

        <div className="space-y-4">
          <KeyValue label={t.run.codigo}>
            <span className="flex flex-wrap items-center gap-2">
              <Hash value={shaCurto(m.git_sha)} />
              {m.git_dirty && (
                <StatusBadge status="degradado" title={t.run.arvoreSujaDica}>
                  {t.run.arvoreSuja}
                </StatusBadge>
              )}
            </span>
          </KeyValue>

          <KeyValue label={t.run.iniciado}>{dataHora(m.created_at)}</KeyValue>
          {detalhe.summary.finished_at && (
            <KeyValue label={t.run.duracao}>
              {duracao(m.created_at, detalhe.summary.finished_at)}
            </KeyValue>
          )}

          <KeyValue label={t.run.geracao}>
            <span className="font-mono text-xs tabular-nums text-secondary">
              temp {g.temperature ?? AUSENTE} · top_p {g.top_p ?? AUSENTE} ·
              top_k {g.top_k ?? AUSENTE} · ctx {g.num_ctx ?? AUSENTE} · seed{" "}
              {g.seed ?? AUSENTE} · n {g.n_samples ?? AUSENTE}
            </span>
          </KeyValue>

          <KeyValue label={t.run.bateria}>
            <Hash value={hashCurto(m.battery_sha256)} />
          </KeyValue>
          <KeyValue label={t.run.perfil}>
            <Hash value={hashCurto(m.profile_sha256)} />
          </KeyValue>
          {m.rubric_sha256 && (
            <KeyValue label={t.run.rubrica(m.rubric_id)}>
              <Hash value={hashCurto(m.rubric_sha256)} />
            </KeyValue>
          )}

          <KeyValue label={t.run.plataforma}>
            <span className="text-xs text-secondary">
              {Object.entries(m.platform ?? {})
                .map(([k, v]) => `${k} ${v}`)
                .join(" · ") || AUSENTE}
            </span>
          </KeyValue>
        </div>
      </div>

      <div className="space-y-4">
        <p className="border-b border-default pb-2 text-2xs font-semibold uppercase tracking-wider text-tertiary">
          {t.run.modelos}
        </p>
        {/* A identidade real é o SHA-256 do GGUF; o resto do cabeçalho serve ao
            R9 — base, quantização e template precisam bater entre os
            candidatos, senão a comparação não mede treino. */}
        {m.models.map((modelo) => (
          <div
            key={modelo.key}
            data-model={modelo.key}
            className="min-w-0 space-y-1.5"
          >
            <p className="flex items-center gap-2 text-sm font-medium text-primary">
              <span
                className="dot-model h-2.5 w-2.5 flex-none rounded-full"
                aria-hidden="true"
              />
              <span className="truncate">{modelo.label}</span>
            </p>
            <p className="pl-4 text-xs text-secondary">
              {[modelo.architecture, modelo.quantization]
                .filter(Boolean)
                .join(" · ") || AUSENTE}
            </p>
            <p className="pl-4" title={modelo.sha256}>
              <Hash value={hashCurto(modelo.sha256)} />
            </p>
          </div>
        ))}
      </div>
    </aside>
  );
}

export function RunPage() {
  const t = useT();
  const { runId = "" } = useParams();
  const recurso = useResource(() => runsApi.get(runId), [runId]);

  if (recurso.status === "loading") {
    return (
      <PageContainer maxWidth="wide">
        <Skeleton className="h-10 w-72 rounded-lg" />
        <Skeleton className="h-56 rounded-lg" />
        <Skeleton className="h-72 rounded-lg" />
      </PageContainer>
    );
  }

  if (recurso.status === "error") {
    return (
      <PageContainer maxWidth="wide">
        <PageHeader
          title={t.run.titulo}
          backTo="/runs"
          backLabel={t.run.voltarTodas}
        />
        <ErrorState error={recurso.error} retry={recurso.retry} />
      </PageContainer>
    );
  }

  const detalhe = recurso.data;
  const { summary, report } = detalhe;
  const avisos = ressalvas(summary);
  const bootstrap = report?.primary_endpoint.bootstrap ?? null;

  return (
    <PageContainer maxWidth="wide">
      <PageHeader
        eyebrow={t.run.titulo}
        title={summary.run_id}
        backTo="/runs"
        backLabel={t.run.voltarTodas}
        subtitle={
          <span className="flex flex-wrap items-center gap-x-3 gap-y-2">
            <StageRail stage={summary.stage} />
            <span>{dataHora(summary.created_at)}</span>
          </span>
        }
        actions={avisos.map((r) => (
          <StatusBadge key={r.rotulo} status={r.status} title={r.porque}>
            {r.rotulo}
          </StatusBadge>
        ))}
      />

      {/* As ressalvas invalidantes vêm ANTES dos números, não depois. Se a
          análise se recusa a sustentar tabela a partir deste run, a pessoa
          precisa saber disso antes de passar meia hora lendo os valores. */}
      {avisos
        .filter((r) => r.status === "invalido")
        .map((r) => (
          <p
            key={r.rotulo}
            role="alert"
            className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-900 dark:bg-red-900/20 dark:text-red-300"
          >
            <span className="mt-0.5 font-semibold uppercase tracking-wide">
              {r.rotulo}
            </span>
            <span className="min-w-0 max-w-[66ch]">{r.porque}</span>
          </p>
        ))}

      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[1fr_19rem]">
        <div className="min-w-0 space-y-6">
          {report === null ? (
            <EmptyState
              icon={<GaugeIcon size={24} strokeWidth={1.75} />}
              title={t.run.semAnaliseTitulo}
              description={t.run.semAnaliseDescricao(
                contagem(summary.counts.verdicts)
              )}
            >
              <Comando>{`delphi analyze --run runs/${summary.run_id} --preregistration preregistro.yaml`}</Comando>
            </EmptyState>
          ) : (
            <>
              {/*
                O desfecho primário é o herói da tela, e o tratamento diz isso:
                superfície recuada, borda, e nenhum outro bloco da página com o
                mesmo desenho. Quando ele era mais um `DataCard` entre oito, a
                única coisa que o distinguia era a ordem — e ordem sozinha não
                sobrevive a uma rolagem.
              */}
              <div className="space-y-5 rounded-xl border border-default bg-sunken p-5 sm:p-6">
                <div className="space-y-1">
                  <h2 className="text-base font-semibold tracking-tight text-primary">
                    {t.run.desfechoPrimario}
                  </h2>
                  <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
                    {report.primary_endpoint.definition}
                  </p>
                </div>
                <IntervalBar
                  label={t.run.taxaDeVitoriaModelo(
                    report.primary_endpoint.positive_model.toUpperCase()
                  )}
                  ponto={
                    bootstrap?.estimate ?? report.primary_endpoint.observed
                  }
                  baixo={bootstrap?.ci_low ?? null}
                  alto={bootstrap?.ci_high ?? null}
                  n={bootstrap?.decided}
                  confianca={bootstrap?.confidence}
                  corrigido={
                    bootstrap?.corrected
                      ? {
                          ponto: bootstrap.corrected.estimate,
                          baixo: bootstrap.corrected.ci_low,
                          alto: bootstrap.corrected.ci_high,
                        }
                      : null
                  }
                />
                {bootstrap && (
                  <p className="max-w-[66ch] border-t border-default pt-4 text-xs leading-relaxed text-secondary">
                    {t.run.reamostragem(
                      contagem(bootstrap.clusters),
                      contagem(bootstrap.decided),
                      contagem(bootstrap.total)
                    )}{" "}
                    <strong className="font-semibold">
                      {t.run.dentroDoLoop}
                    </strong>
                    {t.run.reamostragemFim}
                  </p>
                )}
                {!bootstrap && (
                  <p className="text-sm text-secondary">
                    {t.run.semIntervalo}{" "}
                    <strong className="font-semibold tabular-nums text-primary">
                      {percentual(report.primary_endpoint.observed)}
                    </strong>{" "}
                    {t.run.semIntervaloFim}
                  </p>
                )}
              </div>

              <SaudeDoJuiz report={report} />
              <CalibracaoHumana report={report} />

              {report.secondary_endpoints.latency_suppressed_reason && (
                <Secao titulo={t.run.latenciaSuprimida}>
                  <p className="max-w-[66ch] text-sm text-secondary">
                    {report.secondary_endpoints.latency_suppressed_reason}
                  </p>
                </Secao>
              )}
            </>
          )}
        </div>

        <Proveniencia detalhe={detalhe} />
      </div>
    </PageContainer>
  );
}

export default RunPage;
