import { evalApi } from "./api";
import { JudgeProviders } from "./components/JudgeProviders";
import { useResource } from "../../shared/lib/useResource";
import {
  DataCard,
  DataCardHeader,
  ErrorState,
  PageContainer,
  PageHeader,
  Skeleton,
} from "../../shared/ui";

/**
 * O juiz, como tela própria.
 *
 * O painel de provedores existia enterrado dentro da Sondagem — a tela que a
 * própria navegação marca como "sem rigor, não vira resultado". Quem quisesse
 * saber por que o julgamento não rodava precisava entrar na tela errada.
 */
export function JudgePage() {
  const recurso = useResource(() => evalApi.battery(), []);

  const cabecalho = (
    <PageHeader
      eyebrow="Settings"
      title="Judge"
      description="Who compares the answers of the two models. It is the only point in the platform where anything leaves your machine — which is why it starts switched off and says what it sends before sending it."
    />
  );

  if (recurso.status === "loading") {
    return (
      <PageContainer maxWidth="prose">
        {cabecalho}
        <Skeleton className="h-64 rounded-lg" />
      </PageContainer>
    );
  }
  if (recurso.status === "error") {
    return (
      <PageContainer maxWidth="prose">
        {cabecalho}
        <ErrorState error={recurso.error} retry={recurso.retry} />
      </PageContainer>
    );
  }

  return (
    <PageContainer maxWidth="prose">
      {cabecalho}

      <DataCard padding="lg">
        <JudgeProviders judge={recurso.data.judge} />
      </DataCard>

      <DataCard padding="lg" className="space-y-3">
        <DataCardHeader title="Why more than one family" />
        <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
          The jury composition rule is strict: no juror from the same family as
          the candidates, and the families must differ from each other. With a
          single provider, a &ldquo;jury&rdquo; is one model answering three
          times — perfectly correlated errors, and inter-juror agreement would
          come out high by construction rather than by genuine accord. The
          literature measures roughly two effectively independent votes in a
          panel of nine similar judges.
        </p>
        <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
          Every seat in the profile declares its own provider, and a missing
          credential in a seat is an{" "}
          <strong className="font-semibold text-primary">error</strong>, not a
          silent substitution: a juror that asked for Gemini and got Claude
          would judge anyway, and lie in the manifest.
        </p>
      </DataCard>
    </PageContainer>
  );
}

export default JudgePage;
