import { useState } from "react";
import { useResource } from "../../shared/lib/useResource";
import { toolsApi, type Tool } from "./api";
import {
  ActionButton,
  AlertCircleIcon,
  CheckCircleIcon,
  ChevronRightIcon,
  DataCard,
  DataCardHeader,
  EmptyState,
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
  "block text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400";
const INPUT =
  "w-full rounded-md border border-gray-300 bg-white px-3 py-2 font-mono text-sm text-gray-900 transition-colors duration-200 focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/20 dark:border-dark-border dark:bg-dark-500 dark:text-gray-100";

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
  return (
    <details className="group overflow-hidden rounded-md bg-gray-50 dark:bg-dark-hover/40">
      <summary className="trace-summary flex cursor-pointer select-none items-center gap-2 px-3 py-2 text-xs font-medium text-gray-600 transition-colors duration-200 hover:bg-gray-100 dark:text-gray-400 dark:hover:bg-dark-hover">
        <ChevronRightIcon
          size={14}
          className="flex-none transition-transform duration-200 group-open:rotate-90"
        />
        Contrato
        <code className="ml-auto truncate font-mono text-gray-400 dark:text-gray-500">
          {Object.keys(
            (parameters as Record<string, unknown>)?.properties ?? {},
          ).join(", ") || "sem parametros"}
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
            className={`${INPUT} mt-2 resize-y text-gray-500 dark:text-gray-400`}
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
            className={`${INPUT} mt-2 resize-y text-gray-500 dark:text-gray-400`}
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
      <PageContainer maxWidth="md">
        <Skeleton className="h-10 w-56 rounded-lg" />
        <Skeleton className="h-64 rounded-lg" />
      </PageContainer>
    );
  }
  if (recurso.status === "error") {
    return (
      <PageContainer maxWidth="md">
        <ErrorState error={recurso.error} retry={recurso.retry} />
      </PageContainer>
    );
  }
  return <Catalogo tools={recurso.data} reload={recurso.refresh} />;
}

function Catalogo({ tools, reload }: { tools: Tool[]; reload: () => void }) {
  const [draft, setDraft] = useState(BLANK);
  const [status, setStatus] = useState<{ text: string; ok: boolean } | null>(
    null,
  );
  const [saving, setSaving] = useState(false);

  const ativas = tools.filter((t) => t.enabled).length;

  async function add() {
    if (!draft.name.trim()) {
      setStatus({ text: "Informe um nome.", ok: false });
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
      setStatus({ text: "Ferramenta adicionada.", ok: true });
      reload();
    } catch (err) {
      setStatus({ text: (err as Error).message, ok: false });
    } finally {
      setSaving(false);
    }
  }

  return (
    <PageContainer maxWidth="md">
      <PageHeader
        title="Ferramentas"
        subtitle={
          tools.length > 0 ? (
            <span className="inline-flex items-center gap-2">
              <span className="tabular-nums">
                {ativas} de {tools.length} ativa{tools.length > 1 ? "s" : ""}
              </span>
              {ativas === 0 && (
                <StatusBadge
                  status="degradado"
                  title="Sem ferramenta ativa, os modelos respondem só com o que sabem — e a comparação deixa de medir escolha de ferramenta."
                >
                  nenhuma ativa
                </StatusBadge>
              )}
            </span>
          ) : undefined
        }
      />

      <p className="max-w-[66ch] text-base leading-relaxed text-gray-600 dark:text-gray-300">
        O conjunto ativo é sempre idêntico entre os modelos comparados. Os
        executores são mockados e determinísticos — resultado variável
        invalidaria a comparação. O que se observa aqui é <em>qual</em>
        ferramenta cada modelo escolheu chamar, e com quais argumentos.
      </p>

      {tools.length === 0 ? (
        <DataCard padding="none">
          <EmptyState
            icon={
              <div className="rounded-xl bg-gray-900 p-3.5 shadow-lg shadow-gray-900/20 dark:bg-gray-100">
                <ToolsIcon
                  size={28}
                  strokeWidth={1.75}
                  className="text-white dark:text-gray-900"
                />
              </div>
            }
            title="Nenhuma ferramenta registrada"
            description="Sem ferramentas, os modelos respondem so com o que sabem. Cadastre a primeira no formulario abaixo."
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
                  <h3 className="font-mono text-base font-semibold text-gray-900 [overflow-wrap:anywhere] dark:text-gray-100">
                    {tool.name}
                  </h3>
                  <p className="mt-1 line-clamp-2 text-sm text-gray-500 dark:text-gray-400">
                    {tool.description}
                  </p>
                </div>

                <div className="flex flex-none items-center gap-1">
                  <label className="inline-flex min-h-[44px] cursor-pointer select-none items-center gap-2 px-2 text-xs text-gray-500 dark:text-gray-400">
                    <input
                      type="checkbox"
                      checked={tool.enabled}
                      onChange={async (e) => {
                        await toolsApi.toggle(tool.name, e.target.checked);
                        reload();
                      }}
                      className="h-4 w-4 cursor-pointer accent-accent-600"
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
          title="Nova ferramenta"
          subtitle="Ela entra ativa e visivel para os dois modelos."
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
              placeholder="minhaFerramenta"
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
              placeholder="O que ela faz"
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
    </PageContainer>
  );
}
