import { useCallback, useState } from "react";
import { toast } from "sonner";
import {
  credentialsApi,
  type Catalogo,
  type Provedor,
  type ProvedorDoCatalogo,
  type SlotCompat,
  type SlotFoundry,
} from "./api";
import { useResource } from "../../shared/lib/useResource";
import {
  ActionButton,
  CheckIcon,
  DataCard,
  ErrorState,
  ExternalLinkIcon,
  PageContainer,
  PageHeader,
  Secao,
  Skeleton,
  StatusBadge,
  TrashIcon,
} from "../../shared/ui";
import { useT, type Dicionario } from "../../shared/i18n";

/**
 * As chaves de API, configuráveis por aqui.
 *
 * ## Por que esta tela existe
 *
 * Sem chave de juiz, `judge` não roda, `analyze` não tem verdito para cortar, a
 * curva de deferimento não existe e o roteamento não tem alvo remoto — ou seja,
 * quatro das sete telas ficam decorativas. A única saída era `export` num shell
 * e reiniciar o servidor, o que significa que a plataforma não podia ser
 * configurada por quem a estava usando.
 *
 * ## O que a tela NUNCA mostra
 *
 * O valor da chave. Nenhuma rota devolve — o tipo `Provedor` não tem campo para
 * isso. O campo de texto é `type="password"`, esvazia depois de salvar, e não é
 * repopulado ao recarregar: não há de onde repopular. Se a pessoa esquecer qual
 * chave está lá, a resposta certa é colar outra, não a plataforma guardar um
 * espelho para exibir.
 *
 * ## A origem é informação, não detalhe
 *
 * `shell` e `file` mudam o que o botão de apagar consegue fazer. Chave exportada
 * no ambiente antes de o servidor subir não é nossa para remover, e um botão que
 * diz "apagado" e não apaga é pior que um botão desabilitado com o motivo
 * escrito.
 *
 * ## O link do console é parte da instrução, não enfeite
 *
 * "Configure sua chave" sem link é uma instrução que não instrui. A chave da
 * Gemini nasce no AI Studio e não no Google Cloud; o caminho errado leva a uma
 * tela de faturamento, e a pessoa conclui que precisa de cartão para uma coisa
 * que tem camada gratuita. O endereço vem de `GET /api/credentials/catalog`, com
 * a data em que foi conferido — porque provedor muda de endereço.
 */

/** O link para onde a chave nasce. Fora do catálogo, não renderiza nada. */
function LinkDoConsole({
  cat,
  t,
}: {
  cat: ProvedorDoCatalogo | undefined;
  t: Dicionario;
}) {
  if (!cat?.console) return null;
  return (
    <a
      href={cat.console}
      target="_blank"
      rel="noreferrer noopener"
      title={t.chaves.consoleDica(cat.label)}
      className="inline-flex flex-none items-center gap-1 text-xs font-medium text-accent hover:underline"
    >
      {t.chaves.console}
      <ExternalLinkIcon size={12} />
    </a>
  );
}

function Linha({
  p,
  cat,
  aoAtualizar,
  t,
}: {
  p: Provedor;
  cat: ProvedorDoCatalogo | undefined;
  aoAtualizar: (lista: Provedor[]) => void;
  t: Dicionario;
}) {
  const [chave, setChave] = useState("");
  const [persistir, setPersistir] = useState(true);
  const [salvando, setSalvando] = useState(false);

  const doShell = p.source === "shell";

  async function salvar() {
    if (!chave.trim() || salvando) return;
    setSalvando(true);
    try {
      aoAtualizar(await credentialsApi.salvar(p.provider, chave, persistir));
      // Esvazia SEMPRE, inclusive em caso de sucesso. Deixar a chave no campo
      // a mantém visível no DOM e numa captura de tela, sem ganho nenhum: ela
      // já está aplicada, e reenviar a mesma chave não faz nada.
      setChave("");
      toast.success(t.chaves.aplicada(p.label));
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setSalvando(false);
    }
  }

  async function remover() {
    try {
      aoAtualizar(await credentialsApi.remover(p.provider));
    } catch (err) {
      toast.error((err as Error).message);
    }
  }

  return (
    <DataCard padding="md" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
          <h3 className="text-base font-semibold text-primary">{p.label}</h3>
          {p.configured ? (
            <StatusBadge
              status={doShell ? "dado" : "decisivo"}
              size="sm"
              title={doShell ? t.chaves.doShellDica : t.chaves.salvaDica}
            >
              {doShell ? t.chaves.doShell : t.chaves.salva}
            </StatusBadge>
          ) : (
            <StatusBadge status="inconclusivo" size="sm">
              {t.chaves.naoConfigurada}
            </StatusBadge>
          )}
          {p.shadowing && (
            <StatusBadge
              status="degradado"
              size="sm"
              title={t.chaves.sombreadaDica}
            >
              {t.chaves.sombreada}
            </StatusBadge>
          )}
          {cat?.free_tier && (
            <StatusBadge
              status="dado"
              size="sm"
              title={t.chaves.camadaGratisDica}
            >
              {t.chaves.camadaGratis}
            </StatusBadge>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-3">
          <LinkDoConsole cat={cat} t={t} />
          <code className="mono text-2xs text-tertiary">{p.env}</code>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {/*
          `type="password"` e `autoComplete="off"`: sem o segundo, o navegador
          oferece salvar a chave no gerenciador de senhas dele, e a partir daí
          existe uma terceira cópia que ninguém controla.
        */}
        <input
          name={`credential-${p.provider}`}
          type="password"
          autoComplete="off"
          spellCheck={false}
          value={chave}
          onChange={(e) => setChave(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") void salvar();
          }}
          placeholder={p.configured ? t.chaves.substituir : t.chaves.colar}
          aria-label={t.chaves.campoAriaLabel(p.label)}
          className="min-w-0 flex-1 rounded-lg border border-default bg-page px-3 py-2 font-mono text-sm text-primary placeholder:text-tertiary"
        />
        <ActionButton
          size="md"
          icon={<CheckIcon size={15} />}
          disabled={!chave.trim() || salvando}
          onClick={() => void salvar()}
        >
          {t.chaves.aplicar}
        </ActionButton>
        {p.configured && !doShell && (
          <ActionButton
            variant="danger"
            size="md"
            icon={<TrashIcon size={15} />}
            onClick={() => void remover()}
          >
            {t.chaves.remover}
          </ActionButton>
        )}
      </div>

      <label className="flex w-fit cursor-pointer items-center gap-2 text-xs text-secondary">
        <input
          name={`persist-${p.provider}`}
          type="checkbox"
          checked={persistir}
          onChange={(e) => setPersistir(e.target.checked)}
          className="h-4 w-4 rounded border-default"
        />
        {t.chaves.guardar}
      </label>
    </DataCard>
  );
}

/**
 * O slot compatível com OpenAI — a porta de entrada de quem não tem cartão.
 *
 * ## O que ele resolve
 *
 * O backend `openai-compat` já existia e já falava com qualquer endpoint que
 * implemente `chat/completions` — que é todo agregador do mercado. O que faltava
 * era configurável: exigia saber que a base do OpenRouter é
 * `https://openrouter.ai/api/v1`, dado que mora no console dele a três cliques,
 * num lugar que quem está começando não sabe procurar.
 *
 * A tabela do servidor JÁ tem o endereço. Então a tela pede duas coisas — qual
 * provedor e qual modelo — e a base URL é preenchida por dentro. Pedir para
 * digitar seria pedir para copiar um dado que o Delphi possui.
 *
 * ## UM slot, e a limitação é real
 *
 * As três variáveis (`JUDGE_BASE_URL`, `JUDGE_API_KEY`, `JUDGE_MODEL`) valem
 * para o processo inteiro, então não existe "OpenRouter e Groq ao mesmo tempo".
 * E um júri de três agregadores também não faria sentido: não se sabe qual
 * provedor atendeu, então dois jurados podem ser o mesmo peso.
 *
 * ## As duas ressalvas ficam ONDE a escolha é feita
 *
 * Agregador não pode ser jurado, e camada gratuita costuma treinar com o que
 * você manda. As duas mudam a decisão, e uma ressalva que aparece na
 * documentação depois do fato não é ressalva — é desculpa.
 */
function SlotCompativel({
  catalogo,
  t,
}: {
  catalogo: Catalogo;
  t: Dicionario;
}) {
  const recurso = useResource(() => credentialsApi.compat(), []);
  const [slot, setSlot] = useState<SlotCompat | null>(null);
  // A PoC usa o deployment OpenAI do Foundry. Deixá-lo selecionado elimina
  // uma decisão sem valor na hora da apresentação, sem impedir a troca para
  // outro endpoint compatível.
  const [provedor, setProvedor] = useState(() =>
    catalogo.providers.some((p) => p.provider === "foundry-openai")
      ? "foundry-openai"
      : ""
  );
  const [modelo, setModelo] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [chave, setChave] = useState("");
  const [ocupado, setOcupado] = useState(false);

  // Só quem fala `chat/completions` e tem console entra na lista. O Ollama fica
  // fora por um motivo específico: ele é compatível, mas não tem chave para
  // pedir, e um formulário que exige credencial para um servidor local pede um
  // dado que não existe. O júri local é assunto da Parte F do plano.
  const opcoes = catalogo.providers.filter(
    (p) => p.openai_compatible && p.console
  );
  const escolhido = opcoes.find((p) => p.provider === provedor);

  const atual = slot ?? (recurso.status === "ready" ? recurso.data : null);

  async function ligar() {
    if (
      !escolhido ||
      !chave.trim() ||
      !modelo.trim() ||
      (!escolhido.base_url && !baseUrl.trim()) ||
      ocupado
    )
      return;
    setOcupado(true);
    try {
      setSlot(
        await credentialsApi.ligarCompat(
          escolhido.provider,
          chave,
          modelo.trim(),
          baseUrl.trim() || undefined
        )
      );
      setChave("");
      toast.success(t.chaves.compatLigado(escolhido.label));
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setOcupado(false);
    }
  }

  async function desligar() {
    setOcupado(true);
    try {
      setSlot(await credentialsApi.desligarCompat());
      toast.success(t.chaves.compatDesligadoAviso);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setOcupado(false);
    }
  }

  return (
    <DataCard padding="md" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
          {atual?.configured ? (
            <StatusBadge status="decisivo" size="sm">
              {atual.label ?? t.chaves.salva}
            </StatusBadge>
          ) : (
            <StatusBadge status="inconclusivo" size="sm">
              {t.chaves.naoConfigurada}
            </StatusBadge>
          )}
        </div>
        <LinkDoConsole cat={escolhido} t={t} />
      </div>

      <p className="max-w-[70ch] text-sm leading-relaxed text-secondary">
        {escolhido?.provider === "foundry-openai"
          ? t.chaves.compatFoundryDescricao
          : t.chaves.compatDescricao}
      </p>

      {atual?.configured ? (
        <>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-xs">
            <dt className="text-tertiary">{t.chaves.compatBase}</dt>
            <dd className="mono min-w-0 truncate text-primary">
              {atual.base_url ?? "—"}
            </dd>
            <dt className="text-tertiary">{t.chaves.compatModelo}</dt>
            <dd className="mono min-w-0 truncate text-primary">
              {atual.model ?? "—"}
            </dd>
          </dl>
          <ActionButton
            variant="danger"
            size="md"
            icon={<TrashIcon size={15} />}
            disabled={ocupado}
            onClick={() => void desligar()}
          >
            {t.chaves.compatDesligar}
          </ActionButton>
        </>
      ) : (
        <div className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block">
              <span className="mb-1.5 block text-xs font-medium text-secondary">
                {t.chaves.compatProvedor}
              </span>
              <select
                name="compat-provider"
                value={provedor}
                onChange={(e) => {
                  setProvedor(e.target.value);
                  setBaseUrl("");
                }}
                className="w-full rounded-lg border border-default bg-page px-3 py-2 text-sm text-primary"
              >
                <option value="">{t.chaves.compatEscolha}</option>
                {opcoes.map((p) => (
                  <option key={p.provider} value={p.provider}>
                    {p.label}
                    {p.free_tier ? ` — ${t.chaves.camadaGratis}` : ""}
                  </option>
                ))}
              </select>
            </label>

            <label className="block">
              <span className="mb-1.5 block text-xs font-medium text-secondary">
                {escolhido?.provider === "foundry-openai"
                  ? t.chaves.compatDeployment
                  : t.chaves.compatModelo}
              </span>
              <input
                name="compat-model"
                value={modelo}
                onChange={(e) => setModelo(e.target.value)}
                placeholder={
                  escolhido?.provider === "foundry-openai"
                    ? t.chaves.compatDeploymentPlaceholder
                    : t.chaves.compatModeloPlaceholder
                }
                spellCheck={false}
                className="mono w-full rounded-lg border border-default bg-page px-3 py-2 text-sm text-primary placeholder:text-tertiary"
              />
            </label>
          </div>

          {/*
            A base URL aparece PREENCHIDA, e não como campo.

            Mostrá-la é o que ensina que o Delphi já sabia o endereço; esconder
            deixaria a pessoa achando que faltou configurar algo.
          */}
          {escolhido?.base_url && (
            <p className="text-2xs text-tertiary">
              {t.chaves.compatBase}:{" "}
              <code className="mono text-tertiary">{escolhido.base_url}</code> ·{" "}
              {t.chaves.compatBaseDica}
            </p>
          )}

          {escolhido && !escolhido.base_url && (
            <label className="block">
              <span className="mb-1.5 block text-xs font-medium text-secondary">
                {t.chaves.compatBasePersonalizada}
              </span>
              <input
                name="compat-base-url"
                type="url"
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                placeholder={t.chaves.compatBasePlaceholder}
                spellCheck={false}
                className="mono w-full rounded-lg border border-default bg-page px-3 py-2 text-sm text-primary placeholder:text-tertiary"
              />
              <span className="mt-1.5 block max-w-[70ch] text-2xs leading-relaxed text-tertiary">
                {t.chaves.compatBasePersonalizadaDica}
              </span>
            </label>
          )}

          <div className="flex flex-wrap items-center gap-2">
            <input
              name="compat-api-key"
              type="password"
              autoComplete="off"
              spellCheck={false}
              value={chave}
              onChange={(e) => setChave(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") void ligar();
              }}
              placeholder={t.chaves.colar}
              aria-label={t.chaves.campoAriaLabel(
                escolhido?.label ?? t.chaves.compatTitulo
              )}
              className="mono min-w-0 flex-1 rounded-lg border border-default bg-page px-3 py-2 text-sm text-primary placeholder:text-tertiary"
            />
            <ActionButton
              size="md"
              icon={<CheckIcon size={15} />}
              disabled={
                !escolhido ||
                !chave.trim() ||
                !modelo.trim() ||
                ocupado ||
                (!escolhido.base_url && !baseUrl.trim())
              }
              onClick={() => void ligar()}
            >
              {t.chaves.compatLigar}
            </ActionButton>
          </div>

          <p className="max-w-[70ch] text-2xs leading-relaxed text-tertiary">
            {escolhido?.provider === "foundry-openai"
              ? t.chaves.compatDeploymentDica
              : t.chaves.compatModeloDica}
          </p>
        </div>
      )}

      <ul className="max-w-[70ch] space-y-1.5 border-t border-default pt-3 text-xs leading-relaxed text-secondary">
        {escolhido?.provider !== "foundry-openai" && (
          <li>{t.chaves.compatUmSo}</li>
        )}
        <li>
          <strong className="font-semibold text-primary">
            {escolhido?.can_be_juror
              ? t.chaves.compatDiretoJurado
              : t.chaves.compatNaoJurado}
          </strong>
        </li>
        {(!escolhido || escolhido.free_tier) && (
          <li>{t.chaves.compatGratisAviso}</li>
        )}
      </ul>
    </DataCard>
  );
}

/**
 * O Claude via Microsoft Foundry — dois campos, e a família é a da Anthropic.
 *
 * ## Por que ele tem cartão próprio
 *
 * Ele precisa de DOIS valores: a chave e o recurso da Azure AI (ou a URL do
 * endpoint). O fluxo de uma chave só grava uma variável, e sem a segunda o SDK
 * levanta na primeira chamada — falando de variável de ambiente para quem acabou
 * de preencher um formulário.
 *
 * Antes disto, ligar o Foundry exigia `export` num shell e reiniciar o servidor,
 * que é exatamente a regra que esta tela existe para abandonar.
 *
 * ## A família dele é `anthropic`, e a tela DIZ isso
 *
 * O Foundry é um deployment de Claude. Ele aparece com outro nome, outra
 * credencial e outro endereço, então parece um provedor independente — e sentado
 * ao lado da Claude API num júri seria **o mesmo modelo contado duas vezes**, com
 * a concordância entre os dois saindo quase perfeita. Um número alto por
 * construção é pior que número nenhum, porque ele convence.
 *
 * Quem recusa o painel é o servidor. O que a tela faz é não deixar a pessoa
 * descobrir isso só depois de montar o júri.
 */
function CartaoDoFoundry({
  cat,
  t,
}: {
  cat: ProvedorDoCatalogo | undefined;
  t: Dicionario;
}) {
  const recurso = useResource(() => credentialsApi.foundry(), []);
  const [slot, setSlot] = useState<SlotFoundry | null>(null);
  const [chave, setChave] = useState("");
  const [alvo, setAlvo] = useState("");
  const [ocupado, setOcupado] = useState(false);

  const atual = slot ?? (recurso.status === "ready" ? recurso.data : null);

  async function ligar() {
    if (!chave.trim() || !alvo.trim() || ocupado) return;
    setOcupado(true);
    try {
      setSlot(await credentialsApi.ligarFoundry(chave, alvo.trim()));
      setChave("");
      toast.success(t.chaves.aplicada(t.chaves.foundryTitulo));
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setOcupado(false);
    }
  }

  async function desligar() {
    setOcupado(true);
    try {
      setSlot(await credentialsApi.desligarFoundry());
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setOcupado(false);
    }
  }

  if (recurso.status === "loading")
    return <Skeleton className="h-40 rounded-2xl" />;

  const doShell = atual?.source === "shell";

  return (
    <DataCard padding="md" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
          {atual?.configured ? (
            <StatusBadge
              status={doShell ? "dado" : "decisivo"}
              size="sm"
              title={doShell ? t.chaves.doShellDica : t.chaves.salvaDica}
            >
              {doShell ? t.chaves.doShell : t.chaves.salva}
            </StatusBadge>
          ) : (
            <StatusBadge status="inconclusivo" size="sm">
              {t.chaves.naoConfigurada}
            </StatusBadge>
          )}
          {/*
            A FAMÍLIA APARECE NO CARTÃO, e não num rodapé.

            É o dado que decide se ele pode sentar ao lado da Claude API, e
            descobrir isso depois de montar o júri é descobrir tarde.
          */}
          <StatusBadge
            status="dado"
            size="sm"
            title={t.chaves.foundryFamiliaDica}
          >
            {t.chaves.familia}: {cat?.family ?? "anthropic"}
          </StatusBadge>
        </div>
        <LinkDoConsole cat={cat} t={t} />
      </div>

      <p className="max-w-[70ch] text-sm leading-relaxed text-secondary">
        {t.chaves.foundryDescricao}
      </p>

      {atual?.configured ? (
        <>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-xs">
            <dt className="text-tertiary">{t.chaves.foundryRecurso}</dt>
            <dd className="mono min-w-0 truncate text-primary">
              {atual.resource ?? atual.base_url ?? "—"}
            </dd>
          </dl>
          {!doShell && (
            <ActionButton
              variant="danger"
              size="md"
              icon={<TrashIcon size={15} />}
              disabled={ocupado}
              onClick={() => void desligar()}
            >
              {t.chaves.remover}
            </ActionButton>
          )}
        </>
      ) : (
        <div className="space-y-3">
          <label className="block">
            <span className="mb-1.5 block text-xs font-medium text-secondary">
              {t.chaves.foundryRecurso}
            </span>
            <input
              name="foundry-resource"
              value={alvo}
              onChange={(e) => setAlvo(e.target.value)}
              placeholder={t.chaves.foundryRecursoPlaceholder}
              spellCheck={false}
              className="mono w-full rounded-lg border border-default bg-page px-3 py-2 text-sm text-primary placeholder:text-tertiary"
            />
            <span className="mt-1.5 block max-w-[70ch] text-2xs leading-relaxed text-tertiary">
              {t.chaves.foundryRecursoDica}
            </span>
          </label>

          <div className="flex flex-wrap items-center gap-2">
            <input
              name="foundry-api-key"
              type="password"
              autoComplete="off"
              spellCheck={false}
              value={chave}
              onChange={(e) => setChave(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") void ligar();
              }}
              placeholder={t.chaves.colar}
              aria-label={t.chaves.campoAriaLabel(t.chaves.foundryTitulo)}
              className="mono min-w-0 flex-1 rounded-lg border border-default bg-page px-3 py-2 text-sm text-primary placeholder:text-tertiary"
            />
            <ActionButton
              size="md"
              icon={<CheckIcon size={15} />}
              disabled={!chave.trim() || !alvo.trim() || ocupado}
              onClick={() => void ligar()}
            >
              {t.chaves.aplicar}
            </ActionButton>
          </div>
        </div>
      )}
    </DataCard>
  );
}

export function CredentialsPage() {
  const t = useT();
  const recurso = useResource(
    () => Promise.all([credentialsApi.list(), credentialsApi.catalog()]),
    []
  );
  const [lista, setLista] = useState<Provedor[] | null>(null);

  const atualizar = useCallback((nova: Provedor[]) => setLista(nova), []);

  const cabecalho = (
    <PageHeader title={t.chaves.titulo} description={t.chaves.descricao} />
  );

  if (recurso.status === "loading") {
    return (
      <PageContainer maxWidth="prose">
        {cabecalho}
        <div className="space-y-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-40 rounded-2xl" />
          ))}
        </div>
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

  const [inicial, catalogo] = recurso.data;
  const provedores = lista ?? inicial;
  const porNome = new Map(catalogo.providers.map((p) => [p.provider, p]));

  return (
    <PageContainer maxWidth="prose">
      {cabecalho}

      {/* O caminho da demonstração vem primeiro. Quem abriu esta tela pelo
          bloqueio da rodada encontra exatamente os dois jurados prometidos,
          sem atravessar três integrações que não participam da PoC. */}
      <Secao titulo={t.chaves.foundryTitulo}>
        <CartaoDoFoundry cat={porNome.get("foundry")} t={t} />
      </Secao>

      <Secao titulo={t.chaves.compatTitulo}>
        <SlotCompativel catalogo={catalogo} t={t} />
      </Secao>

      <Secao
        titulo={t.chaves.provedores}
        descricao={t.chaves.provedoresDescricao}
      >
        <div className="space-y-3">
          {provedores.map((p) => (
            <Linha
              key={p.provider}
              p={p}
              cat={porNome.get(p.provider)}
              aoAtualizar={atualizar}
              t={t}
            />
          ))}
        </div>
        <p className="text-2xs text-tertiary">
          {t.chaves.conferido(catalogo.checked_at)}
        </p>
      </Secao>

      {/*
        A RESSALVA VEM DEPOIS, e é honesta sobre o que mudou.

        A regra do projeto era que credencial não atravessa a API. Ela mudou
        para esta tela existir, e quem usa merece saber exatamente o que passou
        a ser verdade — em vez de descobrir lendo o código.
      */}
      <Secao titulo={t.chaves.oQueAcontece}>
        <ul className="max-w-[70ch] space-y-2 text-sm leading-relaxed text-secondary">
          <li>{t.chaves.aplicadaAgora}</li>
          <li>
            <strong className="font-semibold text-primary">
              {t.chaves.nuncaVolta}
            </strong>{" "}
            {t.chaves.nuncaVoltaFim}
          </li>
          <li>
            {t.chaves.ondeFicaInicio}{" "}
            <code className="mono text-xs">~/.delphi/credentials.json</code>{" "}
            {t.chaves.ondeFicaMeio} <code className="mono text-xs">0600</code>{" "}
            {t.chaves.ondeFicaFim}
          </li>
          <li>{t.chaves.shellGanha}</li>
        </ul>
      </Secao>
    </PageContainer>
  );
}

export default CredentialsPage;
