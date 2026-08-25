import { json, asJson } from "./http";
import type { Config, ModelInfo } from "./domain";

/**
 * Recursos de PLATAFORMA — os que não pertencem a nenhuma feature.
 *
 * Modelos, parâmetros de geração e aceleração são estado do servidor inteiro:
 * a arena os exibe, `settings` os edita, a bateria os herda. Pendurá-los em
 * qualquer uma dessas features obrigaria as outras duas a importar de uma
 * irmã, que é exatamente a dependência que o `ARCHITECTURE.md` proíbe.
 */
export const platformApi = {
  models: () => json<ModelInfo[]>("/api/models"),
  config: () => json<Config>("/api/config"),
  updateConfig: (patch: Partial<Config>) =>
    json<Config>("/api/config", asJson(patch)),
  health: () =>
    json<{ using_gpu: boolean | null; warning: string | null }>("/api/health"),
};
