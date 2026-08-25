import { useNavigate } from "react-router-dom";
import { listarRuns } from "../../shared/lib/runs";
import { useResource } from "../../shared/lib/useResource";
import { contagem, dataHora } from "../../shared/lib/format";
import {
  ActionButton,
  ChevronRightIcon,
  DataCard,
  EmptyState,
  ErrorState,
  LayersIcon,
  PageContainer,
  PageHeader,
  Skeleton,
  StatusBadge,
} from "../../shared/ui";

/**
 * Roteamento — a lista.
 *
 * A feature existia no backend (`delphi label`, `remote`, `route`) e nunca
 * teve tela. Quem rodava os três comandos ficava com um `deferral.json` no
 * disco e nenhum lugar para lê-lo.
 */
function Comando({ children }: { children: string }) {
  return (
    <code className="inline-block select-all overflow-x-auto rounded-md border border-default bg-sunken px-2.5 py-1.5 font-mono text-xs text-primary">
      {children}
    </code>
  );
}

export function RoutingPage() {
  const navegar = useNavigate();
  const recurso = useResource(() => listarRuns(), []);

  const cabecalho = (
    <PageHeader
      eyebrow="Estudo"
      title="Roteamento"
      description="Vale mandar ao modelo remoto só as mensagens que precisam? E — mais interessante para um estudo — o data augmentation muda a roteabilidade do modelo? Modelo melhor escala menos, e isso vira dinheiro."
    />
  );

  if (recurso.status === "loading") {
    return (
      <PageContainer maxWidth="wide">
        {cabecalho}
        <Skeleton className="h-40 rounded-lg" />
      </PageContainer>
    );
  }
  if (recurso.status === "error") {
    return (
      <PageContainer maxWidth="wide">
        {cabecalho}
        <ErrorState error={recurso.error} retry={recurso.retry} />
      </PageContainer>
    );
  }

  const comCurva = recurso.data.filter((r) => r.has_deferral);
  const semCurva = recurso.data.filter((r) => !r.has_deferral);

  return (
    <PageContainer maxWidth="wide">
      {cabecalho}

      {comCurva.length === 0 ? (
        <DataCard padding="none">
          <EmptyState
            icon={
              <div className="rounded-xl bg-action p-3.5 shadow-lg shadow-gray-900/20">
                <LayersIcon
                  size={26}
                  strokeWidth={1.75}
                  className="text-action-fg"
                />
              </div>
            }
            title="Nenhuma curva ainda"
            description={
              <>
                O roteamento precisa de três passos, nesta ordem: rotular a
                suficiência de cada mensagem por modelo, buscar as respostas do
                destino remoto, e então varrer o orçamento de escalação.
              </>
            }
          >
            <div className="space-y-2 text-left">
              <Comando>
                delphi label --run runs/&lt;id&gt; --profile &lt;perfil&gt;
              </Comando>
              <Comando>
                delphi remote --run runs/&lt;id&gt; --profile &lt;perfil&gt;
              </Comando>
              <Comando>
                delphi route --run runs/&lt;id&gt; --profile &lt;perfil&gt;
              </Comando>
            </div>
          </EmptyState>
        </DataCard>
      ) : (
        <div className="anim-stagger space-y-4">
          {comCurva.map((r) => (
            <DataCard key={r.run_id} padding="lg" hoverable>
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="min-w-0 space-y-2">
                  <h3 className="truncate text-lg font-semibold text-primary">
                    {r.run_id.split("--")[1] ?? r.run_id}
                  </h3>
                  <p className="mono text-2xs text-secondary">{r.run_id}</p>
                  <p className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-secondary">
                    <span>{dataHora(r.created_at)}</span>
                    <span className="tabular">
                      {contagem(r.counts.decisions)} decisões gravadas
                    </span>
                  </p>
                </div>
                <ActionButton
                  variant="outline"
                  size="sm"
                  iconAfter={<ChevronRightIcon size={14} />}
                  onClick={() =>
                    navegar(`/routing/${encodeURIComponent(r.run_id)}`)
                  }
                >
                  Abrir curva
                </ActionButton>
              </div>
            </DataCard>
          ))}
        </div>
      )}

      {semCurva.length > 0 && comCurva.length > 0 && (
        <p className="text-xs text-secondary">
          {contagem(semCurva.length)} rodada
          {semCurva.length === 1 ? "" : "s"} sem curva.{" "}
          <StatusBadge status="inconclusivo" size="sm">
            rode label · remote · route
          </StatusBadge>
        </p>
      )}
    </PageContainer>
  );
}

export default RoutingPage;
