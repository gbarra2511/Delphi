import { useState } from "react";
import { useParams } from "react-router-dom";
import { routingApi, POLITICAS, NOTA_AUC } from "./api";
import { DeferralChart, LegendaDaCurva } from "./components/DeferralChart";
import { useResource } from "../../shared/lib/useResource";
import { contagem, percentual } from "../../shared/lib/format";
import { useT } from "../../shared/i18n";
import {
  Comando,
  DataCard,
  DataCardHeader,
  EmptyState,
  ErrorState,
  Metric,
  ModelSeal,
  PageContainer,
  PageHeader,
  SegmentedControl,
  Secao,
  SlidersIcon,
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
  const t = useT();
  const { runId = "" } = useParams();
  const recurso = useResource(() => routingApi.curva(runId), [runId]);
  const [destaque, setDestaque] = useState<string>("todas");

  const cabecalho = (
    <PageHeader
      eyebrow={t.nav.routing}
      title={runId}
      // `/routing` passou a ser o roteador ao vivo, e a lista de curvas desceu
      // para `/routing/curve`. O "Back" tem de seguir a lista — voltar para o
      // chat ao vivo a partir da curva de uma rodada não é voltar, é ir para
      // outro lugar.
      backTo="/routing/curve"
      backLabel={t.routing.todasAsCurvas}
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
    /*
      CURVA AUSENTE NÃO É ERRO, e desenhá-la em vermelho afirma o contrário.

      `delphi route` é um estágio OPCIONAL: um run julgado e analisado é
      completo sem ele. A tela mostrava um cartão vermelho com ícone de alerta
      para o estado normal de todo run que nunca passou por aquele comando — e
      nesta aplicação cor carrega estado epistêmico, então vermelho diz "não
      sustenta afirmação". Aqui não há afirmação nenhuma para não sustentar.

      O que distingue os dois casos é o 404: a rota o usa exatamente para "esta
      curva não existe", e reserva 422 para "existe e está ilegível". Ler isso da
      mensagem é frágil, mas é o que o `useResource` entrega — e um estado
      inventado no cliente seria pior que uma heurística declarada.
    */
    const naoTemCurva = /no deferral curve/i.test(recurso.error.message);

    return (
      <PageContainer maxWidth="wide">
        {cabecalho}
        {naoTemCurva ? (
          <EmptyState
            icon={<SlidersIcon size={28} />}
            title={t.routing.semCurvaTitulo}
            /*
              O MESMO texto que a LISTA usa para o estado vazio.

              Ele ja explicava que a curva sai de tres comandos, cada um lendo o
              que o anterior escreveu, e que quem quer VER o roteador decidir tem
              o roteador ao vivo. Escrever uma segunda explicacao aqui daria duas
              versoes da mesma coisa para divergirem.
            */
            description={t.routing.semCurvaDescricao}
          >
            <Comando>{`delphi route --run runs/${runId} --profile profiles/<profile>`}</Comando>
          </EmptyState>
        ) : (
          <ErrorState
            error={recurso.error}
            retry={recurso.retry}
            title={t.routing.semCurvaErro}
          />
        )}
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

      {/*
        Os três rótulos desta faixa estavam CRAVADOS, e dois deles em português
        no meio de uma tela que também roda em inglês — "remoto", "conversas ·
        mensagens". As chaves existiam nos dois idiomas e não tinham consumidor.
      */}
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-secondary">
        <span className="inline-flex items-center gap-1.5">
          <span className="text-tertiary">{t.routing.local}</span>
          <ModelSeal modelKey={d.local} size={14} />
          <span className="mono text-primary">{d.local}</span>
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="text-tertiary">{t.routing.remoto}</span>
          <span className="mono text-primary">{d.remote}</span>
        </span>
        {disponiveis[0] && (
          <span className="tabular">
            {t.routing.conversasEMensagens(
              contagem(disponiveis[0].curva.clusters),
              contagem(disponiveis[0].curva.n)
            )}
          </span>
        )}
      </div>

      <DataCard padding="lg" className="space-y-5">
        <DataCardHeader
          title={t.routing.curvaDeEscalonamento}
          subtitle={t.routing.curvaSubtitulo}
          action={
            <SegmentedControl
              ariaLabel={t.routing.destacarPolitica}
              value={destaque}
              onChange={setDestaque}
              options={[
                { value: "todas", label: t.routing.todas },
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
        <Secao
          titulo={t.routing.bateOSorteio}
          descricao={t.routing.bateOSorteioDescricao}
          className="space-y-4"
        >
          <div className="grid grid-cols-1 gap-6 sm:grid-cols-3">
            <Metric
              label={t.routing.confiancaSLM}
              value={percentual(politica.auc)}
              hint={t.routing.areaSobACurva}
            />
            <Metric
              label={t.routing.aleatorio}
              value={percentual(aleatorio.auc)}
              hint={t.routing.sorteioMesmaTaxa}
            />
            <Metric
              label={t.routing.diferenca}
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
                    title={t.routing.naoSuperaDica}
                  >
                    {t.routing.naoSupera}
                  </StatusBadge>
                ) : undefined
              }
              hint={t.routing.diferencaDica}
            />
          </div>
          <p className="max-w-[62ch] border-t border-subtle pt-4 text-xs leading-relaxed text-secondary">
            {NOTA_AUC}
          </p>
        </Secao>
      )}
    </PageContainer>
  );
}

export default RoutingRunPage;
