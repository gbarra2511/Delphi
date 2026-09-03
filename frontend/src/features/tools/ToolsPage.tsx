import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useResource } from "../../shared/lib/useResource";
import { toolsApi, type Tool } from "./api";
import { CatalogoDeMidias } from "./CatalogoDeMidias";
import { useT } from "../../shared/i18n";
import {
  ActionButton,
  AlertCircleIcon,
  CheckCircleIcon,
  ChevronRightIcon,
  DataCard,
  DataCardHeader,
  EmptyState,
  FileIcon,
  PlusIcon,
  ToolsIcon,
  TrashIcon,
  ErrorState,
  PageContainer,
  PageHeader,
  Skeleton,
  StatusBadge,
} from "../../shared/ui";

const BLANK = {
  name: "",
  description: "",
  parameters: '{"type":"object","properties":{}}',
  mock_result: '{"status":"ok"}',
};

const LABEL =
  "block text-xs font-semibold uppercase tracking-wide text-secondary";
const INPUT =
  "w-full rounded-md border border-strong bg-card px-3 py-2 font-mono text-sm text-primary transition-colors duration-200 focus:border-accent";

function StatusLine({ status }: { status: { text: string; ok: boolean } }) {
  return (
    <span
      role="status"
      className={`inline-flex items-center gap-1.5 text-sm ${
        status.ok
          ? "text-green-600 dark:text-green-400"
          : "text-red-600 dark:text-red-400"
      }`}
    >
      {status.ok ? (
        <CheckCircleIcon size={16} />
      ) : (
        <AlertCircleIcon size={16} />
      )}
      {status.text}
    </span>
  );
}

/**
 * Contrato da ferramenta, recolhido.
 *
 * O que se escaneia numa lista de ferramentas é NOME e DESCRIÇÃO; o JSON é o
 * que se inspeciona depois, numa de cada vez. Aberto por padrão em todas, ele
 * empilhava dois blocos de código por ferramenta e a página virava um muro —
 * cinco ferramentas somavam dez caixas de texto antes do formulário.
 *
 * Usa o mesmo desenho de `<details>` do trace da arena: um vocabulário só.
 */
function Contrato({
  nome,
  parameters,
  mock,
}: {
  nome: string;
  parameters: unknown;
  mock: unknown;
}) {
  // `useT` faltava neste componente, e por isso os dois textos abaixo estavam
  // cravados: "Contrato" em portugues dentro de uma interface que sai em ingles
  // por padrao, e a interpolacao do `semParametro` escrita dentro das aspas.
  const t = useT();
  return (
    <details className="group overflow-hidden rounded-md bg-sunken">
      <summary className="trace-summary flex cursor-pointer select-none items-center gap-2 px-3 py-2 text-xs font-medium text-secondary transition-colors duration-200 hover:bg-sunken">
        <ChevronRightIcon
          size={14}
          className="flex-none transition-transform duration-200 group-open:rotate-90"
        />
        {t.ferramentas.contrato}
        <code className="ml-auto truncate font-mono text-tertiary">
          {Object.keys(
            (parameters as Record<string, unknown>)?.properties ?? {}
          ).join(", ") || t.ferramentas.semParametro}
        </code>
      </summary>

      <div className="grid grid-cols-1 gap-4 p-3 pt-1 md:grid-cols-2">
        <div>
          <label htmlFor={`${nome}-parameters`} className={LABEL}>
            parameters
          </label>
          <textarea
            id={`${nome}-parameters`}
            rows={5}
            readOnly
            value={JSON.stringify(parameters, null, 2)}
            className={`${INPUT} mt-2 resize-y text-secondary`}
          />
        </div>
        <div>
          <label htmlFor={`${nome}-mock`} className={LABEL}>
            mock_result
          </label>
          <textarea
            id={`${nome}-mock`}
            rows={5}
            readOnly
            value={JSON.stringify(mock, null, 2)}
            className={`${INPUT} mt-2 resize-y text-secondary`}
          />
        </div>
      </div>
    </details>
  );
}

/**
 * A feature busca os próprios dados.
 *
 * Antes, `tools` e `reload` desciam do `App`, que carregava tudo no boot: a
 * aplicação inteira esperava pelo catálogo de ferramentas para desenhar
 * qualquer tela. Agora quem precisa, busca — e os três estados ficam onde o
 * dado é usado.
 */
export function ToolsPage() {
  const recurso = useResource(() => toolsApi.list(), []);

  if (recurso.status === "loading") {
    return (
      <PageContainer maxWidth="prose">
        <Skeleton className="h-10 w-56 rounded-lg" />
        <Skeleton className="h-64 rounded-lg" />
      </PageContainer>
    );
  }
  if (recurso.status === "error") {
    return (
      <PageContainer maxWidth="prose">
        <ErrorState error={recurso.error} retry={recurso.retry} />
      </PageContainer>
    );
  }
  return <Catalogo tools={recurso.data} reload={recurso.refresh} />;
}

function Catalogo({ tools, reload }: { tools: Tool[]; reload: () => void }) {
  const t = useT();
  const navegar = useNavigate();
  // `?property=…` é como a tela de Ativos entrega o imóvel que a pessoa acabou
  // de catalogar. Sem ele, o atalho de lá desembocaria numa lista onde ela teria
  // de procurar o que acabou de digitar.
  const [busca] = useSearchParams();
  const imovelDaUrl = busca.get("property");
  const [draft, setDraft] = useState(BLANK);
  const [status, setStatus] = useState<{ text: string; ok: boolean } | null>(
    null
  );
  const [saving, setSaving] = useState(false);

  const ativas = tools.filter((t) => t.enabled).length;

  async function add() {
    if (!draft.name.trim()) {
      setStatus({ text: t.ferramentas.deNome, ok: false });
      return;
    }
    let parameters: unknown;
    let mock: unknown;
    try {
      parameters = JSON.parse(draft.parameters);
      mock = JSON.parse(draft.mock_result);
    } catch (err) {
      setStatus({
        text: `JSON invalido: ${(err as Error).message}`,
        ok: false,
      });
      return;
    }

    setSaving(true);
    try {
      await toolsApi.upsert(draft.name.trim(), {
        description: draft.description,
        parameters,
        mock_result: mock,
      });
      setDraft(BLANK);
      setStatus({ text: t.ferramentas.adicionada, ok: true });
      reload();
    } catch (err) {
      setStatus({ text: (err as Error).message, ok: false });
    } finally {
      setSaving(false);
    }
  }

  return (
    <PageContainer maxWidth="prose">
      <PageHeader
        title={t.ferramentas.titulo}
        actions={
          <ActionButton
            variant="outline"
            size="sm"
            icon={<FileIcon size={14} />}
            title={t.ferramentas.ativosDica}
            onClick={() => navegar("/assets")}
          >
            {t.ferramentas.abrirAtivos}
          </ActionButton>
        }
        subtitle={
          tools.length > 0 ? (
            <span className="inline-flex items-center gap-2">
              <span className="tabular-nums">
                {t.ferramentas.ativasDeTotal(ativas, tools.length)}
              </span>
              {ativas === 0 && (
                <StatusBadge
                  status="degradado"
                  title={t.ferramentas.semAtivaDica}
                >
                  {t.ferramentas.nenhumaAtiva}
                </StatusBadge>
              )}
            </span>
          ) : undefined
        }
      />

      <p className="max-w-[66ch] text-base leading-relaxed text-secondary">
        {t.ferramentas.intro}
      </p>

      {tools.length === 0 ? (
        <DataCard padding="none">
          <EmptyState
            icon={<ToolsIcon size={24} strokeWidth={1.75} />}
            title={t.ferramentas.nenhumaTitulo}
            description={t.ferramentas.nenhumaDescricao}
          />
        </DataCard>
      ) : (
        <div className="space-y-3">
          {tools.map((tool) => (
            <DataCard
              key={tool.name}
              padding="lg"
              className={`space-y-3 transition-opacity duration-200 ${
                tool.enabled ? "" : "opacity-60"
              }`}
            >
              {/* O nome domina; descrição e ações vêm depois. */}
              <div className="flex flex-wrap items-start gap-x-3 gap-y-2">
                <div className="min-w-0 flex-1">
                  <h3 className="font-mono text-base font-semibold text-primary [overflow-wrap:anywhere]">
                    {tool.name}
                  </h3>
                  <p className="mt-1 line-clamp-2 text-sm text-secondary">
                    {tool.description}
                  </p>
                </div>

                <div className="flex flex-none items-center gap-1">
                  <label className="inline-flex min-h-[44px] cursor-pointer select-none items-center gap-2 px-2 text-xs text-secondary">
                    <input
                      type="checkbox"
                      checked={tool.enabled}
                      onChange={async (e) => {
                        await toolsApi.toggle(tool.name, e.target.checked);
                        reload();
                      }}
                      className="h-4 w-4 cursor-pointer accent-ink-600"
                    />
                    {tool.enabled ? "ativa" : "inativa"}
                  </label>

                  <ActionButton
                    variant="danger"
                    size="sm"
                    icon={<TrashIcon size={14} />}
                    onClick={async () => {
                      await toolsApi.remove(tool.name);
                      reload();
                    }}
                  >
                    Excluir
                  </ActionButton>
                </div>
              </div>

              <Contrato
                nome={tool.name}
                parameters={tool.parameters}
                mock={tool.mock_result}
              />
            </DataCard>
          ))}
        </div>
      )}

      <DataCard padding="lg" className="space-y-4">
        <DataCardHeader
          title={t.ferramentas.nova}
          subtitle={t.ferramentas.novaSubtitulo}
        />

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label htmlFor="new-tool-name" className={LABEL}>
              nome
            </label>
            <input
              id="new-tool-name"
              name="name"
              type="text"
              placeholder={t.ferramentas.placeholderNome}
              value={draft.name}
              onChange={(e) => setDraft({ ...draft, name: e.target.value })}
              className={`${INPUT} mt-2`}
            />
          </div>
          <div>
            <label htmlFor="new-tool-description" className={LABEL}>
              descricao
            </label>
            <input
              id="new-tool-description"
              name="description"
              type="text"
              placeholder="What it does"
              value={draft.description}
              onChange={(e) =>
                setDraft({ ...draft, description: e.target.value })
              }
              className={`${INPUT} mt-2`}
            />
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label htmlFor="new-tool-parameters" className={LABEL}>
              parameters (JSON Schema)
            </label>
            <textarea
              id="new-tool-parameters"
              name="parameters"
              rows={5}
              value={draft.parameters}
              onChange={(e) =>
                setDraft({ ...draft, parameters: e.target.value })
              }
              className={`${INPUT} mt-2 resize-y`}
            />
          </div>
          <div>
            <label htmlFor="new-tool-mock" className={LABEL}>
              mock_result (JSON fixo devolvido ao modelo)
            </label>
            <textarea
              id="new-tool-mock"
              name="mock_result"
              rows={5}
              value={draft.mock_result}
              onChange={(e) =>
                setDraft({ ...draft, mock_result: e.target.value })
              }
              className={`${INPUT} mt-2 resize-y`}
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <ActionButton
            icon={<PlusIcon size={16} />}
            loading={saving}
            onClick={add}
          >
            Adicionar
          </ActionButton>
          {status && <StatusLine status={status} />}
        </div>
      </DataCard>

      {/*
        O catálogo de mídias, DEPOIS das ferramentas e não antes.

        A tela declara quais ferramentas existem; o catálogo declara o que duas
        delas devolvem. A ordem é a da dependência: `discoverAvailableMedias` e
        `present_property` precisam existir para o catálogo significar alguma
        coisa, e ler o contrato delas primeiro é o que explica por que a linha
        abaixo tem a forma que tem.
      */}
      <CatalogoDeMidias inicial={imovelDaUrl} />
    </PageContainer>
  );
}
