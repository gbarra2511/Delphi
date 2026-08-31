import { asPut, json } from "./http";

/**
 * O catálogo de mídias: contrato de `store/assets/api.py`.
 *
 * ## Por que mora em `shared/` e não em `features/assets/`
 *
 * Duas telas o usam — o acervo, onde se vincula um ativo recém-subido, e a visão
 * por imóvel dentro de Ferramentas, onde se cura o índice — e `features/` não
 * importa de `features/` (regra verificada em `test_frontend_architecture.py`).
 * A alternativa era uma cópia das rotas em cada uma, e a cópia esquecida seria a
 * que continua chamando a rota velha no dia em que ela mudar.
 *
 * ## A LINHA e os AVISOS vêm do servidor, e isso é o ponto
 *
 * `linha` é o formato de fio: os modelos foram fine-tunados lendo
 * `- T: {tipo}, O: {ordem}, C: {categoria};` byte a byte. Uma interpolação aqui
 * seria uma segunda definição do formato, e a divergência entre as duas seria
 * muda — a tela mostraria uma linha e o modelo leria outra, que é pior do que a
 * tela não mostrar nada.
 *
 * Os avisos chegam como CÓDIGO e dados, nunca como frase pronta, pela mesma
 * razão de `Prontidao.tsx`: uma sentença montada no servidor não tem como ser
 * traduzida, e apareceria em inglês no meio de uma tela em português.
 */

/** Uma linha de `property_media`: o que está GRAVADO, e nada derivado. */
export type MidiaCatalogada = {
  /** 1-based. É o `O` da linha, e o índice que `present_property` consome. */
  ordem: number;
  tipo: string;
  /** O `C` da linha — a única coisa que a busca agêntica lê para escolher. */
  categoria: string;
  asset_sha: string;
};

/**
 * O que o servidor achou de errado neste catálogo.
 *
 * `buraco-na-sequencia` é do IMÓVEL e não de uma linha: não há linha na posição
 * que falta. `categoria-fraca` aponta uma ordem.
 */
export type AvisoDoCatalogo =
  | { code: "categoria-fraca"; ordem: number }
  | { code: "buraco-na-sequencia"; missing: number[] };

export type CatalogoDoImovel = {
  property_id: string;
  media: MidiaCatalogada[];
  /**
   * PARALELO a `media`: `lines[i]` é a linha que `media[i]` produz.
   *
   * Separado do registro de propósito — `media[i]` é o que está no banco,
   * `lines[i]` é derivado. Dentro do registro, o primeiro efeito seria alguém
   * tentar mandar `linha` de volta num PUT.
   */
  lines: string[];
  warnings: AvisoDoCatalogo[];
};

/** Um imóvel que TEM catálogo, e quantas mídias ele tem. */
export type ImovelCatalogado = { property_id: string; media: number };

/** O que se afirma ao catalogar: ESTE ativo é a ordem N deste imóvel. */
export type EntradaDoCatalogo = {
  property_id: string;
  ordem: number;
  tipo: string;
  categoria: string;
  asset_sha: string;
};

const rota = (property_id: string, ordem?: number) =>
  `/api/catalog/${encodeURIComponent(property_id)}` +
  (ordem === undefined ? "" : `/${ordem}`);

export const catalogoApi = {
  /** Quais imóveis têm catálogo. Alimenta o seletor da visão de curadoria. */
  imoveis: () => json<{ properties: ImovelCatalogado[] }>("/api/catalog"),

  doImovel: (property_id: string) =>
    json<CatalogoDoImovel>(rota(property_id)),

  /**
   * Diz que um ativo É a ordem N de um imóvel. Idempotente por (imóvel, ordem).
   *
   * PUT porque o par `(imóvel, ordem)` é o recurso e o corpo é o estado dele —
   * o store faz `ON CONFLICT … DO UPDATE`. Com POST, corrigir um erro de
   * digitação criaria uma segunda linha, e a ordem 3 passaria a ter duas fotos.
   */
  catalogar: (entrada: EntradaDoCatalogo) =>
    json<MidiaCatalogada & { property_id: string }>(
      rota(entrada.property_id, entrada.ordem),
      asPut({
        tipo: entrada.tipo,
        categoria: entrada.categoria,
        asset_sha: entrada.asset_sha,
      })
    ),

  /**
   * Tira a mídia da posição. Só é chamado para que MOVER seja mover.
   *
   * Trocar a ordem de uma mídia é um PUT na posição nova; sem o DELETE na
   * antiga, a mesma foto ficaria em duas posições e a tela que existe para achar
   * catálogo errado seria a que o produz. Não toca no ativo: os bytes ficam no
   * acervo e as conversas que os mostraram continuam afirmando o digest.
   */
  descatalogar: (property_id: string, ordem: number) =>
    json<void>(rota(property_id, ordem), { method: "DELETE" }),
};

/**
 * A ordem que se quer gravar já é de OUTRA mídia deste imóvel?
 *
 * É o terceiro aviso da tela, e o único que não vem do servidor — de propósito.
 * O par `(imóvel, ordem)` é único no armazenamento, então "ordem repetida" não é
 * um estado que exista gravado: ele existe no RASCUNHO, no instante entre mudar
 * o campo e clicar em salvar. O `PUT` faz `ON CONFLICT DO UPDATE`, então salvar
 * aqui substitui a outra linha **em silêncio** — e ninguém pediria isso de
 * propósito ao corrigir uma numeração.
 *
 * Calculá-lo no servidor sobre o que já está gravado responderia sempre "não
 * há", que é o aviso que nunca dispara.
 */
export function ordemOcupada(
  midias: MidiaCatalogada[],
  { ordem, exceto }: { ordem: number; exceto: number }
): boolean {
  return midias.some((m) => m.ordem === ordem && m.ordem !== exceto);
}
