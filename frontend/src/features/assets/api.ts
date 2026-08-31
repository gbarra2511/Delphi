import { asPut, json } from "../../shared/lib/http";
import { AUSENTE } from "../../shared/lib/format";

/**
 * Contrato de `store/assets/api.py`.
 *
 * Nenhum tipo aqui carrega bytes. `Ativo` é metadado: uma grade de cem
 * miniaturas que trouxesse o conteúdo junto baixaria centenas de megabytes para
 * desenhar uma grade. Quem quer os bytes pede por digest, em
 * `/api/assets/{sha}/bytes`, que responde com `ETag` e `immutable` — o único
 * lugar da aplicação onde `immutable` não é aposta, porque o conteúdo sob um
 * digest não pode mudar por definição.
 */

export type Ativo = {
  /** A identidade. Os mesmos bytes têm o mesmo nome em qualquer máquina. */
  sha256: string;
  media_type: string;
  /** Tamanho em bytes. O nome sombreia o builtin e é o nome da coluna. */
  bytes: number;
  width: number;
  height: number;
  created_at: string;
  /** Rastro, não chave: o nome do arquivo enviado, quando se sabe. */
  source: string | null;
};

export type PaginaDeAtivos = {
  assets: Ativo[];
  /** OPACO — devolvido inteiro em `desde`, nunca remontado. */
  next_cursor: string | null;
};

/** Por que o upload não entrou. Cada motivo pede uma frase diferente. */
export type MotivoDaRecusa =
  /** 413 — passou do teto de bytes. O arquivo serve; o tamanho não. */
  | "grande"
  /** 422 — o CONTEÚDO não serve: só JPEG e PNG, decididos pelos bytes. */
  | "conteudo"
  | "outro";

/**
 * A recusa carrega o motivo SEPARADO da mensagem.
 *
 * "Grande demais" e "esse conteúdo não serve" pedem reações opostas — a
 * primeira é redimensionar, a segunda é escolher outro arquivo — e distinguir
 * pelo texto da mensagem faria a tela reconhecer o erro por substring, que é
 * como uma tradução do servidor quebra a tela em silêncio.
 */
export class RecusaDeEnvio extends Error {
  readonly motivo: MotivoDaRecusa;

  constructor(motivo: MotivoDaRecusa, mensagem: string, causa?: unknown) {
    super(mensagem, { cause: causa });
    this.name = "RecusaDeEnvio";
    this.motivo = motivo;
  }
}

/** O ativo, e se ele é NOVO no acervo. Ver `enviar`. */
export type ResultadoDoEnvio = { ativo: Ativo; novo: boolean };

async function detalhe(resp: Response, url: string): Promise<string> {
  const corpo = (await resp.json().catch(() => ({}))) as { detail?: unknown };
  if (typeof corpo.detail === "string") return corpo.detail;
  return `POST ${url} was refused (HTTP ${resp.status}).`;
}

/**
 * Envia UM arquivo, com o corpo CRU.
 *
 * ## Por que não passa por `json()`
 *
 * Duas razões, e as duas são do contrato e não de conveniência:
 *
 * - **O STATUS é informação.** `201` é ativo novo, `200` é digest que já estava
 *   no acervo. `json()` devolve só o corpo, e os dois casos devolvem o mesmo
 *   `Ativo` — por desenho, porque `guardar` é idempotente. Sem o status a tela
 *   não consegue dizer "essa imagem já existia", que é justamente o que se
 *   quer saber ao arrastar a mesma pasta duas vezes.
 * - **413 e 422 pedem frases diferentes**, e `json()` entrega uma `Error` sem
 *   status para distingui-las.
 *
 * ## O corpo é cru, e não multipart
 *
 * `fetch(url, { method: "POST", body: file })` manda os bytes. O servidor
 * decide o tipo pelo CONTEÚDO, então o nome do arquivo e o `Content-Type` que o
 * multipart carregaria nunca foram confiáveis. O nome vai em `?source=`, que é
 * rastro e não chave.
 */
export async function enviar(arquivo: File): Promise<ResultadoDoEnvio> {
  const url = `/api/assets?source=${encodeURIComponent(arquivo.name)}`;

  let resp: Response;
  try {
    resp = await fetch(url, { method: "POST", body: arquivo });
  } catch (causa) {
    throw new RecusaDeEnvio(
      "outro",
      `Could not reach the server (${url}). Is it up? ` +
        "Suba com `uv run delphi`.",
      causa
    );
  }

  if (resp.status === 413)
    throw new RecusaDeEnvio("grande", await detalhe(resp, url));
  if (resp.status === 422)
    throw new RecusaDeEnvio("conteudo", await detalhe(resp, url));
  if (!resp.ok) throw new RecusaDeEnvio("outro", await detalhe(resp, url));

  return { ativo: (await resp.json()) as Ativo, novo: resp.status === 201 };
}

export const assetsApi = {
  enviar,

  /*
    A `?` fica SEMPRE no literal, mesmo com a busca vazia.

    Um `/api/assets?` sem nada depois é a mesma requisição para o servidor, e o
    literal com a query separada por `?` é o que deixa o CAMINHO legível para
    quem lê o arquivo — inclusive o teste de contrato de método, que corta a
    chamada no `?`. Escondendo a `?` dentro de uma interpolação condicional, o
    caminho vira `/api/assets{p}` e deixa de casar com rota nenhuma.
  */
  listar: (opcoes: { limite?: number; desde?: string | null } = {}) => {
    const q = new URLSearchParams();
    if (opcoes.limite !== undefined) q.set("limit", String(opcoes.limite));
    if (opcoes.desde) q.set("since", opcoes.desde);
    return json<PaginaDeAtivos>(`/api/assets?${q}`);
  },

  obter: (sha: string) => json<Ativo>(`/api/assets/${encodeURIComponent(sha)}`),

  /**
   * Diz que um ativo É a ordem N de um imóvel. Idempotente por (imóvel, ordem).
   *
   * PUT porque o par `(imóvel, ordem)` é o recurso e o corpo é o estado dele —
   * o store faz `ON CONFLICT … DO UPDATE`. Com POST, corrigir um erro de
   * digitação criaria uma segunda linha, e a ordem 3 passaria a ter duas fotos.
   */
  catalogar: (entrada: MidiaDoCatalogo) =>
    json<MidiaDoCatalogo & { property_id: string; ordem: number }>(
      `/api/catalog/${encodeURIComponent(entrada.property_id)}/${entrada.ordem}`,
      asPut({
        tipo: entrada.tipo,
        categoria: entrada.categoria,
        asset_sha: entrada.asset_sha,
      })
    ),
};

/**
 * O que se afirma ao catalogar.
 *
 * `tipo` e `categoria` NÃO são decoração: são o `T` e o `C` da linha que o
 * catálogo em texto mostra ao modelo — `- T: {tipo}, O: {ordem}, C: {categoria};`.
 */
export type MidiaDoCatalogo = {
  property_id: string;
  /** 1-based. `O: 0` é uma linha que os modelos nunca viram. */
  ordem: number;
  tipo: string;
  categoria: string;
  asset_sha: string;
};

/*
  A URL dos bytes MUDOU DE CASA, e o reexport aqui é o caminho de volta.

  Quatro telas mostram imagem de ativo, e `features/` não importa de
  `features/` — regra verificada em `test_frontend_architecture.py`. A definição
  única subiu para `shared/lib/ativos.ts`; este reexport existe para que a tela
  do acervo continue pedindo à própria API, que é onde alguém a procura.
*/
export { bytesDoAtivo } from "../../shared/lib/ativos";

/**
 * Tamanho de arquivo, com a resolução que a grandeza pede.
 *
 * `shared/lib/modelos.tamanho` existe e NÃO serve aqui: ele arredonda para MB,
 * o que está certo para um GGUF de gigabytes e erra por completo para um PNG de
 * quarenta kilobytes, que sairia como `0 MB` — "medido e deu zero", que é
 * exatamente a leitura que o `DESIGN.md` proíbe produzir por engano.
 *
 * Quando um segundo consumidor aparecer, isto sobe para `shared/lib/format.ts`,
 * junto das outras regras de formatação de número.
 */
export function pesoDoAtivo(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes))
    return AUSENTE;
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${Math.round(kb)} kB`;
  const mb = kb / 1024;
  if (mb < 1024) return `${mb.toFixed(1)} MB`;
  return `${(mb / 1024).toFixed(1)} GB`;
}
