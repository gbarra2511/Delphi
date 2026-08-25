import { useState } from "react";
import { useParams } from "react-router-dom";
import { routingApi, POLITICAS, NOTA_AUC } from "./api";
import { DeferralChart, LegendaDaCurva } from "./components/DeferralChart";
import { useResource } from "../../shared/lib/useResource";
import { contagem, percentual } from "../../shared/lib/format";
import {
  DataCard,
  DataCardHeader,
  ErrorState,
  Metric,
  ModelSeal,
  PageContainer,
  PageHeader,
  SegmentedControl,
  Skeleton,
  StatusBadge,
} from "../../shared/ui";

/**
 * A curva de deferral de uma rodada.
 *
 * O que a tela precisa deixar claro, e que uma curva sozinha não diz: **a
 * política só vale alguma coisa se bater o ALEATÓRIO na mesma taxa de
 * escalação.** É o baseline que quase todo mundo esquece, e o único que separa
 * "aprendi a reconhecer dificuldade" de "descobri que escalar ajuda".
 */
export function RoutingRunPage() {
  const { runId = "" } = useParams();
  const recurso = useResource(() => routingApi.curva(runId), [runId]);
  const [destaque, setDestaque] = useState<string>("todas");

  const cabecalho = (
    <PageHeader
      eyebrow="Roteamento"
      title={runId}
      backTo="/routing"
      backLabel="Todas as curvas"
    />
  );

  if (recurso.status === "loading") {
    return (
      <PageContainer maxWidth="wide">
        {cabecalho}
        <Skeleton className="h-80 rounded-lg" />
      </PageContainer>
    );
  }
  if (recurso.status === "error") {
    return (
      <PageContainer maxWidth="wide">
        {cabecalho}
        <ErrorState
          error={recurso.error}
          retry={recurso.retry}
          title="Esta rodada não tem curva"
        />
      </PageContainer>
    );
  }

  const d = recurso.data;
  const disponiveis = POLITICAS.filter((p) => d.policies[p.id]).map((p) => ({
    ...p,
    curva: d.policies[p.id],
  }));

  const aleatorio = d.policies["aleatorio"];
  const politica = d.policies["confianca-slm"];

  return (
    <PageContainer maxWidth="wide">
      {cabecalho}

      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-secondary">
        <span className="inline-flex items-center gap-1.5">
          <span className="text-tertiary">local</span>
          <ModelSeal modelKey={d.local} size={14} />
          <span className="mono text-primary">{d.local}</span>
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="text-tertiary">remoto</span>
          <span className="mono text-primary">{d.remote}</span>
        </span>
        {disponiveis[0] && (
          <span className="tabular">
            {contagem(disponiveis[0].curva.clusters)} conversas ·{" "}
            {contagem(disponiveis[0].curva.n)} mensagens
          </span>
        )}
      </div>

      <DataCard padding="lg" className="space-y-5">
        <DataCardHeader
          title="Curva de deferral"
          subtitle="Qualidade contra a fração de mensagens mandadas ao remoto"
          action={
            <SegmentedControl
              ariaLabel="Destacar política"
              value={destaque}
              onChange={setDestaque}
              options={[
                { value: "todas", label: "Todas" },
                ...disponiveis.map((p) => ({ value: p.id, label: p.rotulo })),
              ]}
            />
          }
        />

        <DeferralChart
          curvas={disponiveis}
          destaque={destaque === "todas" ? undefined : destaque}
        />

        <div className="border-t border-subtle pt-5">
          <LegendaDaCurva curvas={disponiveis} />
        </div>
      </DataCard>

      {/*
        A comparação que decide se a política vale. Fica em destaque e não
        enterrada na legenda, porque é a leitura que muda a conclusão.
      */}
      {politica && aleatorio && (
        <DataCard padding="lg" className="space-y-4">
          <DataCardHeader
            title="A política bate o sorteio?"
            subtitle="A única comparação que separa mérito de sorte"
          />
          <div className="grid grid-cols-1 gap-6 sm:grid-cols-3">
            <Metric
              label="Confiança do SLM"
              value={percentual(politica.auc)}
              hint="área sob a curva"
            />
            <Metric
              label="Aleatório"
              value={percentual(aleatorio.auc)}
              hint="sorteando na mesma taxa"
            />
            <Metric
              label="Diferença"
              value={
                politica.auc !== null && aleatorio.auc !== null
                  ? percentual(politica.auc - aleatorio.auc)
                  : "—"
              }
              status={
                politica.auc !== null &&
                aleatorio.auc !== null &&
                politica.auc <= aleatorio.auc ? (
                  <StatusBadge
                    status="degradado"
                    size="sm"
                    title="A política não supera o sorteio na mesma taxa: ela não aprendeu nada sobre dificuldade."
                  >
                    não supera
                  </StatusBadge>
                ) : undefined
              }
              hint="se não for positiva, a política só descobriu que escalar ajuda"
            />
          </div>
          <p className="max-w-[62ch] border-t border-subtle pt-4 text-xs leading-relaxed text-secondary">
            {NOTA_AUC}
          </p>
        </DataCard>
      )}
    </PageContainer>
  );
}

export default RoutingRunPage;
