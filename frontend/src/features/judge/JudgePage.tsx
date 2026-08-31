import { judgeApi } from "./api";
import { JudgeProviders } from "./components/JudgeProviders";
import { useResource } from "../../shared/lib/useResource";
import { useT } from "../../shared/i18n";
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
 * própria navegação marcava como "sem rigor, não vira resultado". Quem quisesse
 * saber por que o julgamento não rodava precisava entrar na tela errada.
 *
 * Esta tela sobreviveu à remoção do Bench, e a rota `/config/judge` não mudou:
 * o que mudou é de onde os dados vêm. Antes era `/api/eval/battery`, que
 * misturava a lista de casos da bateria com o estado do juiz; agora é
 * `/api/aptitude/judge`, que só responde a segunda pergunta.
 *
 * **Ela responde por metade da aptidão.** A outra metade — modelo LOCAL — mora
 * em Models, porque lá a resposta só sai gerando. Aqui ela sai do ambiente e não
 * custa chamada nenhuma: ou há credencial, ou não há assento.
 */
export function JudgePage() {
  const t = useT();
  const recurso = useResource(() => judgeApi.status(), []);

  const cabecalho = (
    <PageHeader
      eyebrow={t.nav.settings}
      title="Judge"
      description={t.provedoresDeJuiz.juizDescricao}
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
        <JudgeProviders judge={recurso.data} />
      </DataCard>

      <DataCard padding="lg" className="space-y-3">
        <DataCardHeader title={t.provedoresDeJuiz.porqueMaisDeUmaFamilia} />
        {/*
          A explicação vinha CRAVADA em inglês aqui, com a chave
          `regraJuriTexto` já escrita nos dois idiomas e sem consumidor — o
          mesmo defeito que a tela do Bench tinha em cinquenta e uma chaves.
        */}
        <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
          {t.provedoresDeJuiz.regraJuriTexto}
        </p>
        <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
          {t.provedoresDeJuiz.assentoNaoSubstitui}
        </p>
      </DataCard>
    </PageContainer>
  );
}

export default JudgePage;
