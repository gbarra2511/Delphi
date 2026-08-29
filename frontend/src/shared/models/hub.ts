import { json } from "../lib/http";

/**
 * De onde os pesos vêm — as quatro procedências.
 *
 * Não há procedência por marca de repackager (Unsloth e afins): aquelas
 * organizações publicam dentro do próprio Hugging Face e não têm registry, então
 * uma aba por marca seria esta mesma busca com `author` diferente, mantida em
 * dobro. Quem quer os pesos de um autor específico digita o nome dele na busca.
 *
 * - `instalado` — já está no Ollama desta máquina. Nada a baixar.
 * - `arquivo` — um `.gguf` no disco, apontado por caminho.
 * - `huggingface` — o catálogo público. O Delphi baixa por você.
 * - `api` — não há peso: é um provedor remoto, e o que falta é a chave.
 */
export type Procedencia = "instalado" | "arquivo" | "huggingface" | "api";

export type EscolhaDeModelo = {
  procedencia: Procedencia;
  /** O rótulo que vai para o assento. */
  nome: string;
  /** Para `huggingface`: o nome que `POST /api/setup/pull` entende. */
  pull?: string;
  /** Para `arquivo`: o caminho do `.gguf` no disco. */
  caminho?: string;
};

export type RepositorioDoHub = {
  id: string;
  downloads: number;
  /**
   * Licença a aceitar no site antes de baixar.
   *
   * A tela mostra isto ANTES do clique. Sem token do Hugging Face o download
   * morre com a mensagem crua do Ollama, três telas adiante do lugar onde daria
   * para entender o que aconteceu.
   */
  gated: boolean;
};

export type QuantizacaoDoHub = {
  arquivo: string;
  rotulo: string;
  /**
   * O nome pronto para o download, montado pelo SERVIDOR.
   *
   * A tela não interpola `hf.co/{repo}:{quant}`: poria a regra em duas
   * linguagens, e a cópia duplicada seria justamente a que nenhum teste cobre.
   * No dia em que o prefixo mudar, o Python continuaria verde e a tela passaria
   * a pedir um repositório que não existe.
   */
  pull: string;
};

export const hubApi = {
  /**
   * Repositórios com GGUF, ordenados por download.
   *
   * Ordenar por download não é popularidade por popularidade: é a proxy barata
   * de "este repositório funciona". GGUF quebrado não acumula download.
   */
  buscar: (q: string, autor?: string) =>
    json<RepositorioDoHub[]>(
      `/api/hub/search?q=${encodeURIComponent(q)}` +
        (autor ? `&author=${encodeURIComponent(autor)}` : "")
    ),

  /** As quantizações de um repositório, da MENOR para a maior. */
  arquivos: (repo: string) =>
    json<{ repo: string; gated: boolean; quants: QuantizacaoDoHub[] }>(
      `/api/hub/files?repo=${encodeURIComponent(repo)}`
    ),
};

/** `1234567` → `1.2M`. Contagem de download não se lê dígito por dígito. */
export function contagem(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${Math.round(n / 1_000)}k`;
  return String(n);
}
