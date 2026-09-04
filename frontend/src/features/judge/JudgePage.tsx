import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { judgeApi } from "./api";
import { JudgeProviders } from "./components/JudgeProviders";
import { useResource } from "../../shared/lib/useResource";
import { useT } from "../../shared/i18n";
import {
  ActionButton,
  ActionLink,
  BackIcon,
  CheckIcon,
  DataCard,
  DataCardHeader,
  ErrorState,
  PageContainer,
  PageHeader,
  Secao,
  Skeleton,
  StatusBadge,
  TrashIcon,
} from "../../shared/ui";

const CAMPO =
  "w-full rounded-lg border border-default bg-page px-3 py-2 text-sm text-primary placeholder:text-tertiary";

function ConfigurarGpt({
  atual,
  aoMudar,
}: {
  atual: Awaited<ReturnType<typeof judgeApi.config>>["compat"];
  aoMudar: () => void;
}) {
  const t = useT();
  const [endpoint, setEndpoint] = useState(atual.base_url ?? "");
  const [deployment, setDeployment] = useState(atual.model ?? "");
  const [chave, setChave] = useState("");
  const [salvando, setSalvando] = useState(false);

  useEffect(() => {
    setEndpoint(atual.base_url ?? "");
    setDeployment(atual.model ?? "");
  }, [atual.base_url, atual.model]);

  async function salvar() {
    if (!endpoint.trim() || !deployment.trim() || !chave.trim() || salvando)
      return;
    setSalvando(true);
    try {
      await judgeApi.ligarGptFoundry(chave, deployment.trim(), endpoint.trim());
      setChave("");
      toast.success(t.provedoresDeJuiz.gptAplicado);
      aoMudar();
    } catch (erro) {
      toast.error((erro as Error).message);
    } finally {
      setSalvando(false);
    }
  }

  async function remover() {
    setSalvando(true);
    try {
      await judgeApi.desligarGptFoundry();
      toast.success(t.chaves.compatDesligadoAviso);
      aoMudar();
    } catch (erro) {
      toast.error((erro as Error).message);
    } finally {
      setSalvando(false);
    }
  }

  return (
    <DataCard padding="md" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="font-semibold text-primary">
            GPT · Microsoft Foundry
          </h3>
          <p className="text-xs text-secondary">
            {t.provedoresDeJuiz.gptFamilia}
          </p>
        </div>
        <StatusBadge status={atual.configured ? "decisivo" : "inconclusivo"}>
          {atual.configured ? t.chaves.salva : t.chaves.naoConfigurada}
        </StatusBadge>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="space-y-1.5 text-xs font-medium text-secondary">
          <span>{t.chaves.compatBasePersonalizada}</span>
          <input
            name="gpt-foundry-endpoint"
            type="url"
            value={endpoint}
            onChange={(e) => setEndpoint(e.target.value)}
            placeholder={t.chaves.compatBasePlaceholder}
            className={`${CAMPO} font-mono`}
          />
        </label>
        <label className="space-y-1.5 text-xs font-medium text-secondary">
          <span>{t.chaves.compatDeployment}</span>
          <input
            name="gpt-foundry-deployment"
            value={deployment}
            onChange={(e) => setDeployment(e.target.value)}
            placeholder={t.chaves.compatDeploymentPlaceholder}
            className={`${CAMPO} font-mono`}
          />
        </label>
      </div>
      <div className="flex flex-wrap gap-2">
        <input
          name="gpt-foundry-api-key"
          type="password"
          autoComplete="off"
          value={chave}
          onChange={(e) => setChave(e.target.value)}
          placeholder={atual.configured ? t.chaves.substituir : t.chaves.colar}
          aria-label={t.chaves.campoAriaLabel("GPT via Microsoft Foundry")}
          className={`${CAMPO} min-w-0 flex-1 font-mono`}
        />
        <ActionButton
          icon={<CheckIcon size={15} />}
          disabled={
            !endpoint.trim() || !deployment.trim() || !chave.trim() || salvando
          }
          onClick={() => void salvar()}
        >
          {t.chaves.aplicar}
        </ActionButton>
        {atual.configured && (
          <ActionButton
            variant="danger"
            icon={<TrashIcon size={15} />}
            disabled={salvando}
            onClick={() => void remover()}
          >
            {t.chaves.remover}
          </ActionButton>
        )}
      </div>
      <p className="text-xs leading-relaxed text-tertiary">
        {t.provedoresDeJuiz.chaveNaoVolta}
      </p>
    </DataCard>
  );
}

function ConfigurarClaude({
  atual,
  aoMudar,
}: {
  atual: Awaited<ReturnType<typeof judgeApi.config>>["claude"];
  aoMudar: () => void;
}) {
  const t = useT();
  const [recurso, setRecurso] = useState(
    atual.resource ?? atual.base_url ?? ""
  );
  const [deployment, setDeployment] = useState(atual.model);
  const [chave, setChave] = useState("");
  const [salvando, setSalvando] = useState(false);

  useEffect(() => {
    setRecurso(atual.resource ?? atual.base_url ?? "");
    setDeployment(atual.model);
  }, [atual.resource, atual.base_url, atual.model]);

  async function salvar() {
    if (!recurso.trim() || !deployment.trim() || !chave.trim() || salvando)
      return;
    setSalvando(true);
    try {
      await judgeApi.ligarClaudeFoundry(
        chave,
        recurso.trim(),
        deployment.trim()
      );
      setChave("");
      toast.success(t.provedoresDeJuiz.claudeAplicado);
      aoMudar();
    } catch (erro) {
      toast.error((erro as Error).message);
    } finally {
      setSalvando(false);
    }
  }

  async function remover() {
    setSalvando(true);
    try {
      await judgeApi.desligarClaudeFoundry();
      toast.success(t.chaves.compatDesligadoAviso);
      aoMudar();
    } catch (erro) {
      toast.error((erro as Error).message);
    } finally {
      setSalvando(false);
    }
  }

  return (
    <DataCard padding="md" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="font-semibold text-primary">
            Claude Sonnet 5 · Microsoft Foundry
          </h3>
          <p className="text-xs text-secondary">
            {t.provedoresDeJuiz.claudeFamilia}
          </p>
        </div>
        <StatusBadge status={atual.configured ? "decisivo" : "inconclusivo"}>
          {atual.configured ? t.chaves.salva : t.chaves.naoConfigurada}
        </StatusBadge>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block space-y-1.5 text-xs font-medium text-secondary">
          <span>{t.chaves.foundryRecurso}</span>
          <input
            name="claude-foundry-resource"
            value={recurso}
            onChange={(e) => setRecurso(e.target.value)}
            placeholder={t.chaves.foundryRecursoPlaceholder}
            className={`${CAMPO} font-mono`}
          />
        </label>
        <label className="block space-y-1.5 text-xs font-medium text-secondary">
          <span>{t.chaves.compatDeployment}</span>
          <input
            name="claude-foundry-deployment"
            value={deployment}
            onChange={(e) => setDeployment(e.target.value)}
            placeholder="claude-sonnet-5"
            className={`${CAMPO} font-mono`}
          />
        </label>
      </div>
      <div className="flex flex-wrap gap-2">
        <input
          name="claude-foundry-api-key"
          type="password"
          autoComplete="off"
          value={chave}
          onChange={(e) => setChave(e.target.value)}
          placeholder={atual.configured ? t.chaves.substituir : t.chaves.colar}
          aria-label={t.chaves.campoAriaLabel("Claude via Microsoft Foundry")}
          className={`${CAMPO} min-w-0 flex-1 font-mono`}
        />
        <ActionButton
          icon={<CheckIcon size={15} />}
          disabled={
            !recurso.trim() || !deployment.trim() || !chave.trim() || salvando
          }
          onClick={() => void salvar()}
        >
          {t.chaves.aplicar}
        </ActionButton>
        {atual.configured && (
          <ActionButton
            variant="danger"
            icon={<TrashIcon size={15} />}
            disabled={salvando}
            onClick={() => void remover()}
          >
            {t.chaves.remover}
          </ActionButton>
        )}
      </div>
      <p className="text-xs leading-relaxed text-tertiary">
        {t.provedoresDeJuiz.chaveNaoVolta}
      </p>
    </DataCard>
  );
}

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
  const [busca] = useSearchParams();
  const voltaAoGuia = busca.get("returnTo") === "/start";
  const recurso = useResource(
    () => Promise.all([judgeApi.status(), judgeApi.config()]),
    []
  );

  const cabecalho = (
    <PageHeader
      eyebrow={t.nav.settings}
      title="Judge"
      description={t.provedoresDeJuiz.juizDescricao}
      actions={
        voltaAoGuia ? (
          <ActionLink
            to="/start"
            variant="outline"
            icon={<BackIcon size={15} />}
          >
            {t.onboarding.voltarAosPrimeirosPassos}
          </ActionLink>
        ) : undefined
      }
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

      <Secao
        titulo={t.provedoresDeJuiz.configurarTitulo}
        descricao={t.provedoresDeJuiz.configurarDescricao}
      >
        <div className="space-y-3">
          <ConfigurarGpt
            atual={recurso.data[1].compat}
            aoMudar={recurso.refresh}
          />
          <ConfigurarClaude
            atual={recurso.data[1].claude}
            aoMudar={recurso.refresh}
          />
        </div>
      </Secao>

      <DataCard padding="lg">
        <JudgeProviders judge={recurso.data[0]} />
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
