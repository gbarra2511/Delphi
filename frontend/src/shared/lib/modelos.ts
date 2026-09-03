import { z } from "zod";
import { json } from "./http";
import { validado } from "./contrato";

/**
 * Os pesos: o que está instalado, o que um `.gguf` diz de si, e o download.
 *
 * ## Por que isto está em `shared/` e não na tela de configuração
 *
 * Estava lá — `features/setup/api.ts` — e fazia sentido enquanto só a tela de
 * configuração escolhia modelo. Quando o seletor de procedência apareceu
 * (`features/models`), ele precisou das mesmas três coisas: listar o que está
 * instalado, ler o header de um `.gguf`, e baixar. Importar da feature vizinha
 * resolveria o problema imediato e cobraria depois: apagar a tela de
 * configuração quebraria o seletor, e ninguém lembraria por quê.
 *
 * Há teste de arquitetura que recusa `features/x` importando de `features/y`, e
 * foi ele que forçou esta subida. `features/setup/api.ts` reexporta o que está
 * aqui, então a tela de configuração não mudou.
 *
 * ## O download é um STREAM, e isso não é detalhe de implementação
 *
 * São gigabytes. Uma requisição que fica muda por dez minutos é indistinguível
 * de uma que travou, e quem está esperando conclui que a plataforma quebrou.
 */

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

export const Inspecao = z.object({
  path: z.string(),
  exists: z.boolean(),
  size_bytes: z.number(),
  architecture: z.string().nullable(),
  quantization: z.string().nullable(),
  error: z.string().nullable(),
});
export type Inspecao = z.infer<typeof Inspecao>;

/** Um evento do download. O Ollama manda `completed` só depois de começar. */
export type PullEvent = {
  status: string;
  digest?: string;
  total?: number;
  completed?: number;
  error?: string;
  gguf_path?: string | null;
};

export const modelosApi = {
  instalados: () =>
    validado(z.array(ModeloLocal), json<unknown>("/api/setup/ollama-models")),

  /**
   * Lê o header do `.gguf` ANTES de aceitar o arquivo, e não depois.
   *
   * Arquitetura e quantização divergentes entre os assentos invalidam a
   * comparação; descobrir isso na configuração custa um clique, e descobrir no
   * relatório custa a rodada inteira.
   */
  inspecionar: (path: string) =>
    validado(
      Inspecao,
      json<unknown>("/api/setup/inspect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path }),
      })
    ),
};

/**
 * Baixa um modelo, entregando cada evento de progresso.
 *
 * O nome pode ser do registry do Ollama (`qwen3:4b`) ou de um repositório do
 * Hugging Face (`hf.co/{repo}:{quant}`) — o Ollama resolve os dois, baixa,
 * converte e registra. É por isso que conectar o Hugging Face não exigiu cliente
 * de download nenhum.
 */
export async function pullModel(
  name: string,
  onEvent: (e: PullEvent) => void,
  signal?: AbortSignal
): Promise<void> {
  const resp = await fetch("/api/setup/pull", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
    signal,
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
      let evento: PullEvent;
      try {
        evento = JSON.parse(frame.slice(6)) as PullEvent;
      } catch {
        /* frame corrompido: ignora, não derruba o download */
        continue;
      }
      // O consumidor precisa poder transformar um evento de erro do Ollama em
      // exceção. A chamada fica fora do `try`: antes, a captura destinada ao
      // JSON engolia também esse erro e fazia um pull recusado parecer apenas
      // um download sem GGUF.
      onEvent(evento);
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
