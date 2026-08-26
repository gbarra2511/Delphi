import { useEffect, useState } from "react";
import { useResource } from "../../shared/lib/useResource";
import { platformApi } from "../../shared/lib/platform";
import type { Config } from "../../shared/lib/domain";
import { useT } from "../../shared/i18n";
import {
  ActionButton,
  AlertCircleIcon,
  CheckCircleIcon,
  SaveIcon,
  UndoIcon,
  ErrorState,
  PageContainer,
  PageHeader,
  Secao,
  Skeleton,
  StatusBadge,
} from "../../shared/ui";

/**
 * Arquétipo "formulário longo": seções em cards, campos que se leem juntos na
 * mesma linha, ações grudadas no rodapé.
 *
 * A versão anterior era um card único com system prompt, quatro números e a
 * nota de memória empilhados — quinze centímetros de campo sem hierarquia
 * nenhuma. Os três blocos abaixo respondem a três perguntas diferentes, e é
 * isso que a separação torna visível.
 */

/** Campos de amostragem: mudam COMO o modelo escolhe o próximo token. */
const AMOSTRAGEM = [
  {
    key: "temperature",
    label: "temperature",
    step: 0.05,
    min: 0,
    max: 2,
    hint: "aleatoriedade" as const,
  },
  {
    key: "top_p",
    label: "top_p",
    step: 0.05,
    min: 0.01,
    max: 1,
    hint: "massaAcumulada" as const,
  },
  {
    key: "top_k",
    label: "top_k",
    step: 1,
    min: 0,
    hint: "candidatos" as const,
  },
] as const;

/** KV cache do Qwen3-4B: 36 camadas x 2 x (8 x 128) x 2 bytes = 144 KiB/token. */
const KV_BYTES_PER_TOKEN = 147456;

const LABEL =
  "block text-xs font-semibold uppercase tracking-wide text-secondary";
const INPUT =
  "w-full rounded-md border border-strong bg-card px-3 py-2 font-mono text-sm tabular-nums text-primary transition-colors duration-200 focus:border-accent";

export function SettingsPage() {
  const recurso = useResource(() => platformApi.config(), []);

  if (recurso.status === "loading") {
    return (
      <PageContainer maxWidth="prose">
        <Skeleton className="h-10 w-64 rounded-lg" />
        <Skeleton className="h-80 rounded-lg" />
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
  // `key` remonta o formulário quando a config recarrega: sem isso o rascunho
  // do `useState` sobreviveria a um refresh e mostraria valores antigos como
  // se fossem os do servidor.
  return (
    <Formulario
      key={JSON.stringify(recurso.data)}
      config={recurso.data}
      onApplied={recurso.refresh}
    />
  );
}

function Formulario({
  config,
  onApplied,
}: {
  config: Config;
  onApplied: (next: Config) => void;
}) {
  const t = useT();
  const [draft, setDraft] = useState<Config>(config);
  const [status, setStatus] = useState<{ text: string; ok: boolean } | null>(
    null
  );
  const [saving, setSaving] = useState(false);

  useEffect(() => setDraft(config), [config]);

  const kvGiB = ((draft.num_ctx * KV_BYTES_PER_TOKEN) / 1024 ** 3).toFixed(2);
  const sujo = JSON.stringify(draft) !== JSON.stringify(config);

  async function apply() {
    setSaving(true);
    try {
      const next = await platformApi.updateConfig(draft);
      onApplied(next);
      setStatus({ text: t.parametros.aplicados, ok: true });
      setTimeout(() => setStatus(null), 3000);
    } catch (err) {
      setStatus({ text: (err as Error).message, ok: false });
    } finally {
      setSaving(false);
    }
  }

  return (
    <PageContainer maxWidth="prose">
      <PageHeader
        title={t.parametros.titulo}
        subtitle={
          sujo ? (
            <StatusBadge
              status="degradado"
              title={t.parametros.naoAplicadoDica}
            >
              {t.parametros.naoAplicado}
            </StatusBadge>
          ) : (
            t.parametros.identicos
          )
        }
      />

      <p className="max-w-[66ch] text-base leading-relaxed text-secondary">
        {t.parametros.prefacio}{" "}
        <strong className="font-semibold text-primary">
          {t.parametros.prefacioForte}
        </strong>
        .{t.parametros.prefacioFim}
      </p>

      <Secao
        titulo={t.parametros.instrucao}
        descricao={t.parametros.instrucaoDescricao}
      >
        <label htmlFor="system_prompt" className="sr-only">
          system prompt
        </label>
        <textarea
          id="system_prompt"
          name="system_prompt"
          rows={4}
          value={draft.system_prompt}
          onChange={(e) =>
            setDraft({ ...draft, system_prompt: e.target.value })
          }
          className={`${INPUT} resize-y leading-relaxed`}
        />
      </Secao>

      <Secao
        titulo={t.parametros.amostragem}
        descricao={t.parametros.amostragemDescricao}
      >
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {AMOSTRAGEM.map(({ key, label, hint, ...attrs }) => (
            <div key={key}>
              <label htmlFor={key} className={LABEL}>
                {label}
              </label>
              <input
                id={key}
                name={key}
                type="number"
                {...attrs}
                value={draft[key]}
                onChange={(e) =>
                  setDraft({ ...draft, [key]: Number(e.target.value) })
                }
                className={`${INPUT} mt-2`}
              />
              <p className="mt-1.5 text-xs text-secondary">
                {t.parametros[hint]}
              </p>
            </div>
          ))}
        </div>
      </Secao>

      <Secao
        titulo={t.parametros.reprodutibilidade}
        descricao={t.parametros.reprodutibilidadeDescricao}
      >
        <div className="grid grid-cols-1 sm:grid-cols-[12rem_1fr] gap-4 sm:items-start">
          <div>
            <label htmlFor="seed" className={LABEL}>
              seed
            </label>
            <input
              id="seed"
              name="seed"
              type="number"
              min={0}
              placeholder={t.parametros.aleatoria}
              value={draft.seed ?? ""}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  seed: e.target.value === "" ? null : Number(e.target.value),
                })
              }
              className={`${INPUT} mt-2`}
            />
            <p className="mt-1.5 text-xs text-secondary">
              {t.parametros.vazioAleatorio}
            </p>
          </div>

          {/*
              O R8 da spec vive aqui: a seed fixa e condicao NECESSARIA para
              uma afirmacao avaliativa, mas nao suficiente — no modo Ambos a
              disputa pela GPU altera a ordem de reducao em ponto flutuante e
              as colunas podem divergir mesmo com tudo igual.
            */}
          <div className="rounded-lg border border-default bg-sunken p-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-secondary">
              Para afirmar que um modelo e melhor
            </p>
            <p className="mt-1.5 text-sm leading-relaxed text-secondary">
              Fixe a seed{" "}
              <strong className="font-semibold text-primary">e</strong> use o
              modo single, uma coluna por vez, repetindo. No modo Ambos os dois
              modelos disputam a GPU e as saidas podem divergir por ruido
              numerico, nao por treino.
            </p>
          </div>
        </div>
      </Secao>

      <Secao
        titulo={t.parametros.contexto}
        descricao={t.parametros.contextoDescricao}
      >
        <div className="grid grid-cols-1 sm:grid-cols-[12rem_1fr] gap-4 sm:items-start">
          <div>
            <label htmlFor="num_ctx" className={LABEL}>
              num_ctx
            </label>
            <input
              id="num_ctx"
              name="num_ctx"
              type="number"
              step={1024}
              min={512}
              value={draft.num_ctx}
              onChange={(e) =>
                setDraft({ ...draft, num_ctx: Number(e.target.value) })
              }
              className={`${INPUT} mt-2`}
            />
          </div>

          {/* O custo é a consequência do campo ao lado: fica colado nele, não solto no fim da tela. */}
          <div className="rounded-lg border border-default bg-sunken p-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-secondary">
              KV cache por modelo
            </p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-primary">
              {kvGiB}{" "}
              <span className="text-base font-semibold text-secondary">
                GiB
              </span>
            </p>
            <p className="mt-1.5 text-xs leading-relaxed text-secondary">
              No modo Ambos, dobre esse valor e some ~5 GiB de pesos.
            </p>
          </div>
        </div>
      </Secao>

      {/*
          Rodapé grudado: num formulário que rola, a ação não pode depender de
          o usuário chegar ao fim para existir.
        */}
      <div className="sticky bottom-0 -mx-4 flex flex-wrap items-center gap-3 border-t border-default bg-card/90 px-4 py-4 backdrop-blur-md sm:-mx-6 sm:px-6">
        <ActionButton
          icon={<SaveIcon size={16} />}
          loading={saving}
          disabled={!sujo}
          onClick={apply}
        >
          Aplicar aos dois
        </ActionButton>
        <ActionButton
          variant="secondary"
          icon={<UndoIcon size={16} />}
          disabled={!sujo}
          onClick={() => setDraft(config)}
        >
          {t.comum.descartar}
        </ActionButton>
        {status && (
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
        )}
        {sujo && !status && (
          <span className="ml-auto text-xs text-secondary">
            alteracoes nao aplicadas
          </span>
        )}
      </div>
    </PageContainer>
  );
}
