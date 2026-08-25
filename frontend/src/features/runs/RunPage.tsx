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
  DataCard,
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
      titulo="Saúde do juiz"
      subtitulo="O instrumento também é medido — estas três métricas dizem o quanto confiar no número acima"
    >
      <div className="grid grid-cols-1 gap-6 sm:grid-cols-3">
        <Metric
          label="Inconsistência"
          value={percentual(inconsistency?.rate, inconsistency?.n)}
          status={
            inconsistenciaAlta ? (
              <StatusBadge
                status="degradado"
                title={`Acima de ${percentual(LIMIAR_INCONSISTENCIA)}: o juiz muda de opinião com a ordem em uma fração grande dos pares.`}
              >
                alta
              </StatusBadge>
            ) : undefined
          }
          hint={
            inconsistency
              ? `em que fração dos pares as duas ordens discordam · convenção ${inconsistency.convention} · ${contagem(inconsistency.n)} pares`
              : "sem pares julgados nas duas ordens"
          }
        />

        <Metric
          label="Viés posicional"
          value={coeficiente(positional_bias?.lift)}
          status={
            viesSignificativo ? (
              <StatusBadge
                status="degradado"
                title="A preferência pela posição não é ruído."
              >
                significativo
              </StatusBadge>
            ) : undefined
          }
          hint={
            positional_bias
              ? `lift sobre 1/2 — favorece a ${positional_bias.favours} posição · ${valorP(positional_bias.p_value)} · ${contagem(positional_bias.decisive)} pares decisivos`
              : "não estimável sem pares decisivos nas duas ordens"
          }
        />

        <Metric
          label="Verbosidade"
          value={coeficiente(verbosity?.tau_b)}
          status={
            verbosidadeForte ? (
              <StatusBadge
                status="degradado"
                title="O comprimento da resposta explica boa parte do voto."
              >
                forte
              </StatusBadge>
            ) : undefined
          }
          hint={
            verbosity
              ? `τ_b entre diferença de comprimento e veredito · δ de Cliff ${coeficiente(verbosity.cliff_delta_excluding_ties)} · ${contagem(verbosity.n)} pares`
              : "sem observações suficientes"
          }
        />
      </div>

      <div className="space-y-3 border-t border-gray-100 pt-5 dark:border-dark-border/60">
        <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
          Auditoria do swap
        </p>
        <OrderTable ordens={order_table} />
      </div>
    </EnvelopeDeSecao>
  );
}

function CalibracaoHumana({ report }: { report: RunReport }) {
  const cal = report.human_calibration;
  const matriz = report.gold_set.confusion_matrix;

  if (cal.annotators === 0) {
    return (
      <EnvelopeDeSecao
        titulo="Calibração humana"
        subtitulo="Sem gold set não há como saber o quanto o juiz erra"
      >
        <EmptyState
          title="Ninguém anotou este run"
          description={
            <>
              O α mede se a rubrica é operacionalizável, o reteste dá o teto da
              tarefa, e a matriz de confusão é o que corrige a taxa observada.
              Sem anotação, o número principal fica sem correção.
            </>
          }
        >
          <Comando>abra a aba Anotação e escolha este run</Comando>
        </EmptyState>
      </EnvelopeDeSecao>
    );
  }

  const alphaBaixo = cal.alpha !== null && cal.alpha < LIMIAR_ALPHA;
  const kappaBaixo = cal.judge_kappa !== null && cal.judge_kappa < LIMIAR_KAPPA;

  return (
    <EnvelopeDeSecao
      titulo="Calibração humana"
      subtitulo={`${contagem(cal.annotators)} anotador(es) · ${contagem(cal.adjudicated)} pares adjudicados`}
    >
      <div className="grid grid-cols-1 gap-6 sm:grid-cols-3">
        <Metric
          label="α de Krippendorff"
          value={coeficiente(cal.alpha)}
          status={
            alphaBaixo ? (
              <StatusBadge
                status="degradado"
                title={`Abaixo de ${coeficiente(LIMIAR_ALPHA)}: os anotadores não estão aplicando a mesma régua.`}
              >
                baixo
              </StatusBadge>
            ) : undefined
          }
          hint="entre anotadores, sobre rótulos independentes — mede se a rubrica é operacionalizável"
        />
        <Metric
          label="Teto da tarefa"
          value={coeficiente(tetoAgregado(cal.ceiling))}
          hint={
            <>
              confiabilidade intra-anotador, do reteste — nenhum juiz pode
              passar disto
              {cal.ceiling && (
                <span className="mt-1 block">
                  {Object.entries(cal.ceiling).map(([quem, r]) => (
                    <span key={quem} className="mr-3 inline-block tabular-nums">
                      {quem} {coeficiente(r.agreement)}
                      <span className="text-gray-400 dark:text-gray-500">
                        {" "}
                        ({r.retests} reteste{r.retests === 1 ? "" : "s"})
                      </span>
                    </span>
                  ))}
                </span>
              )}
            </>
          }
        />
        <Metric
          label="κ do juiz"
          value={coeficiente(cal.judge_kappa)}
          status={
            kappaBaixo ? (
              <StatusBadge
                status="degradado"
                title="O juiz concorda pouco com o consenso humano."
              >
                baixo
              </StatusBadge>
            ) : undefined
          }
          hint={`contra o consenso adjudicado · ${contagem(cal.overlap_with_judge)} pares em comum`}
        />
      </div>

      {matriz && (
        <div className="space-y-3 border-t border-gray-100 pt-5 dark:border-dark-border/60">
          <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
            Matriz de confusão do juiz · positivo = modelo{" "}
            {matriz.positive.toUpperCase()}
          </p>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <Metric
              label="Sensibilidade"
              value={coeficiente(matriz.sensitivity)}
            />
            <Metric
              label="Especificidade"
              value={coeficiente(matriz.specificity)}
            />
            <Metric
              label="Informatividade"
              value={coeficiente(matriz.informativeness)}
              hint="sens + esp − 1; zero significa juiz sem informação"
            />
            <Metric
              label="Gold set"
              value={contagem(matriz.n)}
              hint="pares com juiz e consenso"
            />
          </div>
          <p className="font-mono text-xs tabular-nums text-secondary">
            vp {matriz.counts.tp} · fn {matriz.counts.fn} · fp{" "}
            {matriz.counts.fp} · vn {matriz.counts.tn}
          </p>
        </div>
      )}
    </EnvelopeDeSecao>
  );
}

function Proveniencia({ detalhe }: { detalhe: RunDetail }) {
  const m = detalhe.manifest;
  const g = m.generation ?? {};

  return (
    <aside className="space-y-4 lg:sticky lg:top-6">
      <div className="space-y-5">
        <p className="border-b border-default pb-2 text-2xs font-semibold uppercase tracking-wider text-tertiary">
          Proveniência
        </p>

        <div className="space-y-4">
          <KeyValue label="Código">
            <span className="flex flex-wrap items-center gap-2">
              <Hash value={shaCurto(m.git_sha)} />
              {m.git_dirty && (
                <StatusBadge
                  status="degradado"
                  title="Havia mudança não commitada. O SHA não reconstrói este run."
                >
                  árvore suja
                </StatusBadge>
              )}
            </span>
          </KeyValue>

          <KeyValue label="Início">{dataHora(m.created_at)}</KeyValue>
          {detalhe.summary.finished_at && (
            <KeyValue label="Duração">
              {duracao(m.created_at, detalhe.summary.finished_at)}
            </KeyValue>
          )}

          <KeyValue label="Geração">
            <span className="font-mono text-xs tabular-nums text-gray-600 dark:text-gray-400">
              temp {g.temperature ?? AUSENTE} · top_p {g.top_p ?? AUSENTE} ·
              top_k {g.top_k ?? AUSENTE} · ctx {g.num_ctx ?? AUSENTE} · seed{" "}
              {g.seed ?? AUSENTE} · n {g.n_samples ?? AUSENTE}
            </span>
          </KeyValue>

          <KeyValue label="Bateria">
            <Hash value={hashCurto(m.battery_sha256)} />
          </KeyValue>
          <KeyValue label="Perfil">
            <Hash value={hashCurto(m.profile_sha256)} />
          </KeyValue>
          {m.rubric_sha256 && (
            <KeyValue
              label={`Rubrica${m.rubric_id ? ` · ${m.rubric_id}` : ""}`}
            >
              <Hash value={hashCurto(m.rubric_sha256)} />
            </KeyValue>
          )}

          <KeyValue label="Plataforma">
            <span className="text-xs text-gray-600 dark:text-gray-400">
              {Object.entries(m.platform ?? {})
                .map(([k, v]) => `${k} ${v}`)
                .join(" · ") || AUSENTE}
            </span>
          </KeyValue>
        </div>
      </div>

      <div className="space-y-4">
        <p className="border-b border-default pb-2 text-2xs font-semibold uppercase tracking-wider text-tertiary">
          Modelos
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
        <PageHeader title="Run" backTo="/runs" backLabel="Todos os runs" />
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
        eyebrow="Run"
        title={summary.run_id}
        backTo="/runs"
        backLabel="Todos os runs"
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
            <DataCard padding="none">
              <EmptyState
                icon={
                  <div className="rounded-xl bg-gray-900 p-3.5 shadow-lg shadow-gray-900/20 dark:bg-gray-100">
                    <GaugeIcon
                      size={28}
                      strokeWidth={1.75}
                      className="text-white dark:text-gray-900"
                    />
                  </div>
                }
                title="A análise ainda não rodou"
                description={
                  <>
                    Este run tem {contagem(summary.counts.verdicts)} veredito(s)
                    no disco, e nenhum relatório. Análise não custa GPU nem API
                    — só lê o run — mas exige pré-registro, para que o desfecho
                    primário fique fixado antes de alguém ver o resultado.
                  </>
                }
              >
                <Comando>{`delphi analyze --run runs/${summary.run_id} --preregistration preregistro.yaml`}</Comando>
              </EmptyState>
            </DataCard>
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
                    Desfecho primário
                  </h2>
                  <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
                    {report.primary_endpoint.definition}
                  </p>
                </div>
                <IntervalBar
                  label={`Taxa de vitória do modelo ${report.primary_endpoint.positive_model.toUpperCase()}`}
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
                    Reamostragem hierárquica de fora para dentro —{" "}
                    {contagem(bootstrap.clusters)} clusters de conversa,{" "}
                    {contagem(bootstrap.decided)} pares decididos de{" "}
                    {contagem(bootstrap.total)}. A correção pelo erro do juiz
                    entra{" "}
                    <strong className="font-semibold">dentro do laço</strong>: a
                    cada iteração o gold set também é reamostrado, então o
                    intervalo carrega a incerteza do instrumento junto com a do
                    experimento.
                  </p>
                )}
                {!bootstrap && (
                  <p className="text-sm text-secondary">
                    Sem intervalo: o bootstrap exige um mínimo de clusters de
                    conversa distintos. A taxa observada foi{" "}
                    <strong className="font-semibold tabular-nums text-primary">
                      {percentual(report.primary_endpoint.observed)}
                    </strong>{" "}
                    — um ponto sem intervalo não sustenta afirmação.
                  </p>
                )}
              </div>

              <SaudeDoJuiz report={report} />
              <CalibracaoHumana report={report} />

              {report.secondary_endpoints.latency_suppressed_reason && (
                <Secao titulo="Latência suprimida">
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
