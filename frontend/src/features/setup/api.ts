import { z } from "zod";
import { json } from "../../shared/lib/http";
import { validado } from "../../shared/lib/contrato";
import { modelosApi } from "../../shared/lib/modelos";

/**
 * Contrato de `delphi_app/setup_api.py`, validado em TEMPO DE EXECUÇÃO.
 *
 * A validação em si mora em `shared/lib/contrato.ts`, e o motivo dela está lá.
 *
 * ## O que saiu deste arquivo, e por quê
 *
 * `ModeloLocal`, `Inspecao`, `pullModel` e `tamanho` subiram para
 * `shared/lib/modelos.ts` quando o seletor de procedência (`features/models`)
 * passou a precisar dos mesmos três endpoints. Importar da feature vizinha
 * resolveria o problema imediato e cobraria depois — apagar esta tela quebraria
 * o seletor —, e há teste de arquitetura que recusa isso.
 *
 * Eles continuam reexportados aqui: esta tela e o onboarding os importam por
 * este caminho, e trocar dez importações para provar um ponto de organização
 * seria churn.
 */

export {
  Inspecao,
  ModeloLocal,
  pullModel,
  tamanho,
  type PullEvent,
} from "../../shared/lib/modelos";

const OllamaStatus = z.object({
  available: z.boolean(),
  error: z.string().nullable(),
});

const ModeloConfigurado = z.object({
  key: z.string(),
  label: z.string(),
  ollama_name: z.string(),
  gguf_path: z.string(),
  gguf_ok: z.boolean(),
  architecture: z.string().nullable(),
  quantization: z.string().nullable(),
});

export const SetupStatus = z.object({
  ollama: OllamaStatus,
  models_yaml: z.string(),
  models_yaml_exists: z.boolean(),
  configured: z.array(ModeloConfigurado),
  warnings: z.array(z.string()),
  ready: z.boolean(),
});
export type SetupStatus = z.infer<typeof SetupStatus>;
export type ModeloConfigurado = z.infer<typeof ModeloConfigurado>;

export const Sugestao = z.object({
  name: z.string(),
  label: z.string(),
  size_hint: z.string(),
  note: z.string(),
});
export type Sugestao = z.infer<typeof Sugestao>;

export const Salvamento = z.object({
  ok: z.boolean(),
  models_yaml: z.string(),
  warnings: z.array(z.string()),
  restart_required: z.boolean(),
});

export type SlotEscolhido = {
  key: string;
  label: string;
  ollama_name: string;
  gguf_path: string;
};

export const setupApi = {
  status: () => validado(SetupStatus, json<unknown>("/api/setup/status")),

  // Delegam para `shared/lib/modelos`: o seletor de procedência chama as
  // mesmas duas rotas, e duas cópias do mesmo cliente divergem em silêncio.
  ollamaModels: () => modelosApi.instalados(),

  suggestions: () =>
    validado(z.array(Sugestao), json<unknown>("/api/setup/suggestions")),

  inspect: (path: string) => modelosApi.inspecionar(path),

  save: (slots: SlotEscolhido[]) =>
    validado(
      Salvamento,
      json<unknown>("/api/setup/models", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ slots }),
      })
    ),
};
