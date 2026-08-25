import { Link } from "react-router-dom";
import { runsApi, ressalvas, type RunListing } from "./api";
import { StageRail } from "./components/StageRail";
import { useResource } from "../../shared/lib/useResource";
import { contagem, dataHora, shaCurto } from "../../shared/lib/format";
import {
  CommitIcon,
  DataCard,
  EmptyState,
  ErrorState,
  PageContainer,
  PageHeader,
  RunsIcon,
  Skeleton,
  StatusBadge,
} from "../../shared/ui";

/** Um comando copiável — o estado vazio desta plataforma quase sempre é um. */
export function Comando({ children }: { children: string }) {
  return (
    <code className="inline-block select-all rounded-md border border-gray-200 bg-gray-50 px-2 py-1 font-mono text-xs text-gray-700 dark:border-dark-border dark:bg-dark-hover dark:text-gray-300">
      {children}
    </code>
  );
}

/**
 * O identificador de run é `<carimbo>--<rótulo>`. O carimbo é o que ordena e o
 * rótulo é o que se lembra, então o rótulo vem grande e o carimbo, como
 * metadado — invertido, a lista vira uma coluna de timestamps quase idênticos.
 */
function partesDoId(runId: string): { rotulo: string; carimbo: string } {
  const corte = runId.indexOf("--");
  if (corte === -1) return { rotulo: runId, carimbo: "" };
  return { rotulo: runId.slice(corte + 2), carimbo: runId.slice(0, corte) };
}

function CartaoDeRun({ run }: { run: RunListing }) {
  const { rotulo, carimbo } = partesDoId(run.run_id);
  const avisos = ressalvas(run);

  return (
    <Link
      to={`/runs/${encodeURIComponent(run.run_id)}`}
      className="block rounded-lg transition-transform duration-200 hover:-translate-y-0.5 focus-visible:ring-2"
    >
      <DataCard padding="lg" hoverable className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
          <div className="min-w-0">
            <h3 className="truncate text-lg font-semibold text-gray-900 dark:text-gray-100">
              {rotulo || run.run_id}
            </h3>
            <p className="mt-0.5 font-mono text-xs text-gray-500 dark:text-gray-400">
              {carimbo || dataHora(run.created_at)}
            </p>
          </div>

          <div className="flex flex-none flex-wrap items-center gap-1.5">
            {avisos.map((r) => (
              <StatusBadge key={r.rotulo} status={r.status} title={r.porque}>
                {r.rotulo}
              </StatusBadge>
            ))}
          </div>
        </div>

        <StageRail stage={run.stage} />

        {/* Contagens: a dimensão do run. Mono e tabular porque a coluna se lê
            verticalmente entre cartões. */}
        <dl className="flex flex-wrap gap-x-5 gap-y-1.5 text-xs">
          {[
            ["casos", run.counts.cases],
            ["amostras", run.counts.samples],
            ["vereditos", run.counts.verdicts],
            ["anotações", run.counts.annotations],
          ].map(([rot, n]) => (
            <div key={rot as string} className="flex items-baseline gap-1.5">
              <dt className="text-gray-500 dark:text-gray-400">{rot}</dt>
              <dd className="font-mono tabular-nums font-medium text-gray-900 dark:text-gray-100">
                {contagem(n as number)}
              </dd>
            </div>
          ))}
        </dl>

        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-gray-100 pt-3 text-xs text-gray-500 dark:border-dark-border/60 dark:text-gray-400">
          <span className="inline-flex items-center gap-1.5">
            <CommitIcon size={13} className="flex-none" />
            <span className="font-mono" title={run.git_sha}>
              {shaCurto(run.git_sha)}
            </span>
          </span>
          {run.models.map((m) => (
            <span
              key={m.key}
              data-model={m.key}
              className="inline-flex items-center gap-1.5"
            >
              <span
                className="dot-model h-2 w-2 flex-none rounded-full"
                aria-hidden="true"
              />
              <span className="truncate">{m.label}</span>
            </span>
          ))}
        </div>
      </DataCard>
    </Link>
  );
}

export function RunsPage() {
  const recurso = useResource(() => runsApi.list(), []);

  return (
    <PageContainer maxWidth="lg">
      <PageHeader
        title="Runs"
        subtitle={
          recurso.status === "ready"
            ? `${contagem(recurso.data.length)} no disco · publicar é copiar a raiz de um deles`
            : "Cada execução é um diretório imutável com proveniência completa"
        }
      />

      {recurso.status === "loading" && (
        <div className="space-y-4">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-40 rounded-lg" />
          ))}
        </div>
      )}

      {recurso.status === "error" && (
        <ErrorState
          error={recurso.error}
          retry={recurso.retry}
          title="Não consegui listar os runs"
        />
      )}

      {recurso.status === "ready" &&
        (recurso.data.length === 0 ? (
          <DataCard padding="none">
            <EmptyState
              icon={
                <div className="rounded-xl bg-gray-900 p-3.5 shadow-lg shadow-gray-900/20 dark:bg-gray-100">
                  <RunsIcon
                    size={28}
                    strokeWidth={1.75}
                    className="text-white dark:text-gray-900"
                  />
                </div>
              }
              title="Nenhum run ainda"
              description={
                <>
                  Um run nasce na linha de comando, e não aqui: é lá que a
                  proveniência existe — SHA do git, plataforma, impressão
                  digital dos GGUF.
                </>
              }
            >
              <Comando>delphi generate --profile profiles/delphi</Comando>
            </EmptyState>
          </DataCard>
        ) : (
          <div className="space-y-4">
            {recurso.data.map((run) => (
              <CartaoDeRun key={run.run_id} run={run} />
            ))}
          </div>
        ))}
    </PageContainer>
  );
}

export default RunsPage;
