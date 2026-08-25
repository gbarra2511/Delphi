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
      eyebrow="Configuração"
      title="Juiz"
      description="Quem compara as respostas dos dois modelos. É o único ponto da plataforma em que algo deixa a sua máquina — e por isso ele nasce desligado e diz o que envia antes de enviar."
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
        <DataCardHeader title="Por que mais de uma família" />
        <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
          A regra de composição do júri é dura: nenhum jurado da mesma família
          dos candidatos, e famílias distintas entre si. Com um provedor só,
          "júri" é o mesmo modelo respondendo três vezes — erros perfeitamente
          correlacionados, e a concordância entre jurados sairia alta por
          construção em vez de por acordo genuíno. A literatura mede cerca de
          dois votos efetivamente independentes num painel de nove juízes
          parecidos.
        </p>
        <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
          Cada assento do perfil declara o próprio provedor, e falta de
          credencial num assento é{" "}
          <strong className="font-semibold text-primary">erro</strong>, não
          substituição silenciosa: um jurado que pediu Gemini e recebeu Claude
          julgaria igual e mentiria no manifesto.
        </p>
      </DataCard>
    </PageContainer>
  );
}

export default JudgePage;
