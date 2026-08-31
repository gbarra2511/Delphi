import { PainelDeAptidao } from "./PainelDeAptidao";
import { setupApi } from "../api";
import { useResource } from "../../../shared/lib/useResource";
import { useT } from "../../../shared/i18n";
import {
  ErrorState,
  PageContainer,
  PageHeader,
  Skeleton,
} from "../../../shared/ui";

/**
 * `/probe`, como tela própria — e por que ela continua existindo.
 *
 * ## A decisão: apontar para a nova visão, e não redirecionar para Models
 *
 * `/probe` era o Bench. O Bench saiu, e havia duas saídas: redirecionar para
 * `/models` ou apontar o endereço para o que substituiu o Bench.
 *
 * Redirecionar seria mais barato de escrever e pior de usar. `/models` é uma
 * tela longa — estado do Ollama, dois cartões de assento com seletor de origem,
 * busca no Hugging Face, gravação — e a seção de aptidão fica abaixo da dobra.
 * Um link colado num chat que leva a uma tela onde você tem de PROCURAR o que o
 * link prometia é só um pouco melhor que um 404: a pessoa conclui que o link
 * está velho.
 *
 * Então `/probe` renderiza a seção com endereço próprio, e a MESMA seção aparece
 * dentro de Models. Um componente, dois lugares: sem segunda implementação, que
 * é exatamente o defeito que o Bench era.
 *
 * O `eyebrow` continua "Explore" e o "Back" leva a Models. Não é contradição:
 * `Explore` é a CATEGORIA de trabalho — o que se olha sem publicar —, e o "Back"
 * é o CAMINHO, porque quem chega aqui chegou por Models. Sem o caminho de volta,
 * uma tela sem item de menu vira um beco.
 */
export function AptidaoPage() {
  const t = useT();
  const status = useResource(() => setupApi.status(), []);
  const instalados = useResource(() => setupApi.ollamaModels(), []);

  const cabecalho = (
    <PageHeader
      eyebrow={t.nav.grupoExplorar}
      backTo="/models"
      backLabel={t.nav.models}
      title={t.aptidao.titulo}
      description={t.aptidao.descricao}
    />
  );

  if (status.status === "loading" || instalados.status === "loading") {
    return (
      <PageContainer maxWidth="prose">
        {cabecalho}
        <Skeleton className="h-64 rounded-lg" />
      </PageContainer>
    );
  }
  if (instalados.status === "error") {
    return (
      <PageContainer maxWidth="prose">
        {cabecalho}
        <ErrorState error={instalados.error} retry={instalados.retry} />
      </PageContainer>
    );
  }
  if (status.status === "error") {
    return (
      <PageContainer maxWidth="prose">
        {cabecalho}
        <ErrorState error={status.error} retry={status.retry} />
      </PageContainer>
    );
  }

  const assentos = Object.fromEntries(
    status.data.configured.map((m) => [m.ollama_name, m.key])
  );

  return (
    <PageContainer maxWidth="prose">
      {cabecalho}
      {/*
        `comSecao={false}`: o cabeçalho da página já diz o título e a descrição.
        Com a seção ligada, a tela mostrava "What is this model good for?" duas
        vezes e repetia o mesmo parágrafo abaixo de cada um.
      */}
      <PainelDeAptidao
        modelos={instalados.data.map((m) => m.name)}
        assentos={assentos}
        comSecao={false}
      />
    </PageContainer>
  );
}

export default AptidaoPage;
