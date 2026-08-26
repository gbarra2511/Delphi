import { z } from "zod";
import { json } from "../../shared/lib/http";

/**
 * Contrato de `delphi_app/setup_api.py`, validado em TEMPO DE EXECUÇÃO.
 *
 * Aqui o Zod não é preferência de estilo — ele paga uma dívida concreta. Dois
 * bugs chegaram à tela de runs porque o tipo TypeScript do relatório estava
 * errado e o compilador não tinha como saber: `ceiling` era um dicionário por
 * anotador e o tipo dizia `number`, o que renderizava `NaN`; e `n_pairs` não
 * existia no JSON, o que renderizava `undefined`. Tipo é promessa de compilação;
 * schema é verificação de execução, e só o segundo pega backend que mudou.
 *
 * `parse` falha alto e a mensagem vai para o `ErrorState`. Isso é melhor que
 * `NaN` na tela: a falha aponta para o campo e para o arquivo do servidor.
 */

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

export const ModeloLocal = z.object({
  name: z.string(),
  size_bytes: z.number(),
  family: z.string().nullable(),
  parameter_size: z.string().nullable(),
  quantization: z.string().nullable(),
  gguf_path: z.string().nullable(),
  /** Sem `.gguf` resolvido serve para conversar, mas não entra no estudo. */
  usable: z.boolean(),
});
export type ModeloLocal = z.infer<typeof ModeloLocal>;

export const Sugestao = z.object({
  name: z.string(),
  label: z.string(),
  size_hint: z.string(),
  note: z.string(),
});
export type Sugestao = z.infer<typeof Sugestao>;

export const Inspecao = z.object({
  path: z.string(),
  exists: z.boolean(),
  size_bytes: z.number(),
  architecture: z.string().nullable(),
  quantization: z.string().nullable(),
  error: z.string().nullable(),
});
export type Inspecao = z.infer<typeof Inspecao>;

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

/** Um evento do download. O Ollama manda `completed` só depois de começar. */
export type PullEvent = {
  status: string;
  digest?: string;
  total?: number;
  completed?: number;
  error?: string;
  gguf_path?: string | null;
};

async function validado<T extends z.ZodTypeAny>(
  schema: T,
  promessa: Promise<unknown>
): Promise<z.infer<T>> {
  const bruto = await promessa;
  const r = schema.safeParse(bruto);
  if (!r.success) {
    throw new Error(
      "The server response did not match this screen's contract. " +
        "This is a bug, not a misconfiguration.\n" +
        r.error.issues
          .map((i) => `  ${i.path.join(".") || "(root)"}: ${i.message}`)
          .join("\n")
    );
  }
  return r.data;
}

export const setupApi = {
  status: () => validado(SetupStatus, json<unknown>("/api/setup/status")),

  ollamaModels: () =>
    validado(z.array(ModeloLocal), json<unknown>("/api/setup/ollama-models")),

  suggestions: () =>
    validado(z.array(Sugestao), json<unknown>("/api/setup/suggestions")),

  inspect: (path: string) =>
    validado(
      Inspecao,
      json<unknown>("/api/setup/inspect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path }),
      })
    ),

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

/**
 * Baixa um modelo, entregando cada evento de progresso.
 *
 * São gigabytes: uma requisição que fica muda por dez minutos é
 * indistinguível de uma que travou, e é por isso que isto é stream e não
 * `fetch` comum.
 */
export async function pullModel(
  name: string,
  onEvent: (e: PullEvent) => void
): Promise<void> {
  const resp = await fetch("/api/setup/pull", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });

  if (!resp.ok || !resp.body) {
    const detalhe = await resp
      .json()
      .catch(() => ({ detail: resp.statusText }));
    throw new Error(detalhe.detail ?? "Falha ao iniciar o download.");
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      if (!frame.startsWith("data: ")) continue;
      try {
        onEvent(JSON.parse(frame.slice(6)) as PullEvent);
      } catch {
        /* frame corrompido: ignora, não derruba o download */
      }
    }
  }
}

/** Bytes em unidade legível. Modelo se mede em GB, e `2497278912` não se lê. */
export function tamanho(bytes: number | null | undefined): string {
  if (!bytes || bytes <= 0) return "—";
  const gb = bytes / 1024 ** 3;
  // Ponto decimal, não vírgula: a plataforma é em inglês, e `2,5 GB` lê
  // como dois valores separados por vírgula para quem espera ponto.
  if (gb >= 1) return `${gb.toFixed(1)} GB`;
  return `${Math.round(bytes / 1024 ** 2)} MB`;
}
