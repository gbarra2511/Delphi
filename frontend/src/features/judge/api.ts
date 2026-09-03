import { asPut, json } from "../../shared/lib/http";

/**
 * Um provedor de juiz.
 *
 * `key_env` e `model_env` são NOMES de variável de ambiente, nunca valores —
 * credencial não atravessa a API (afirmado em `tests/test_api.py`).
 */
export type JudgeProvider = {
  name: string;
  label: string;
  /** Família do modelo. A regra do júri exige assentos de famílias distintas. */
  family: string;
  configured: boolean;
  key_env: string;
  model_env: string;
  default_model: string;
  selected: boolean;
};

export type JudgeInfo = {
  model: string | null;
  available: boolean;
  provider: string | null;
  provider_label: string;
  reason: string | null;
  providers: JudgeProvider[];
};

export type JudgeFoundryConfig = {
  compat: {
    provider: string | null;
    label: string | null;
    base_url: string | null;
    model: string | null;
    configured: boolean;
  };
  claude: {
    configured: boolean;
    resource: string | null;
    base_url: string | null;
    model: string;
    source: "shell" | "file" | null;
  };
};

/**
 * O estado do juiz REMOTO — quem julga aqui, e o que falta para os outros.
 *
 * O endereço era `/api/eval/battery`, que devolvia isto dentro de um campo
 * `judge` ao lado da lista de casos do Bench. As duas coisas não tinham
 * relação: o Bench foi removido, e o estado do juiz tem três consumidores que
 * nada têm a ver com bateria.
 *
 * Mora sob `/api/aptitude` porque responde à mesma pergunta que a sonda de
 * modelo local — "isto pode ocupar um assento?" —, só que para provedor remoto
 * a resposta sai do AMBIENTE e não custa chamada nenhuma.
 */
export const judgeApi = {
  status: () => json<JudgeInfo>("/api/aptitude/judge"),
  config: async (): Promise<JudgeFoundryConfig> => {
    const [compat, claude] = await Promise.all([
      json<JudgeFoundryConfig["compat"]>("/api/credentials/compat"),
      json<JudgeFoundryConfig["claude"]>("/api/credentials/foundry"),
    ]);
    return { compat, claude };
  },
  ligarGptFoundry: (key: string, model: string, base_url: string) =>
    json<JudgeFoundryConfig["compat"]>(
      "/api/credentials/compat",
      asPut({
        provider: "foundry-openai",
        key,
        model,
        base_url,
        persist: true,
      })
    ),
  desligarGptFoundry: () =>
    json<JudgeFoundryConfig["compat"]>("/api/credentials/compat", {
      method: "DELETE",
    }),
  ligarClaudeFoundry: (key: string, resource: string, model: string) =>
    json<JudgeFoundryConfig["claude"]>(
      "/api/credentials/foundry",
      asPut({ key, resource, model, persist: true })
    ),
  desligarClaudeFoundry: () =>
    json<JudgeFoundryConfig["claude"]>("/api/credentials/foundry", {
      method: "DELETE",
    }),
};
