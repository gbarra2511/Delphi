/**
 * Projecao tolerante dos retornos de ferramentas imobiliarias para a interface.
 *
 * O fio continua pertencendo as ferramentas: alguns perfis devolvem
 * `properties`, outros usam o handler generico e devolvem `itens`. A camada de
 * apresentacao nao deve obrigar um modelo a aprender um terceiro formato so
 * para que a tela consiga desenhar um cartao.
 */

type Registro = Record<string, unknown>;

const registro = (valor: unknown): Registro | null =>
  typeof valor === "object" && valor !== null && !Array.isArray(valor)
    ? (valor as Registro)
    : null;

const texto = (...valores: unknown[]): string | undefined => {
  for (const valor of valores) {
    if (typeof valor === "string" && valor.trim()) return valor.trim();
  }
  return undefined;
};

const numero = (...valores: unknown[]): number | undefined => {
  for (const valor of valores) {
    if (typeof valor === "number" && Number.isFinite(valor)) return valor;
    if (typeof valor === "string" && valor.trim()) {
      const limpo = valor.trim();
      const convertido = Number(
        limpo.includes(",") ? limpo.replace(/\./g, "").replace(",", ".") : limpo
      );
      if (Number.isFinite(convertido)) return convertido;
    }
  }
  return undefined;
};

const booleano = (...valores: unknown[]): boolean | undefined => {
  for (const valor of valores) {
    if (typeof valor === "boolean") return valor;
  }
  return undefined;
};

/** `source` e texto nos mocks simples e objeto no snapshot CSV real. */
const rotuloDaFonte = (valor: unknown): string | undefined => {
  const direta = texto(valor);
  if (direta) return direta;
  const objeto = registro(valor);
  return objeto
    ? texto(objeto.name, objeto.nome, objeto.label, objeto.title, objeto.url)
    : undefined;
};

export type ImovelApresentado = {
  id?: string;
  titulo?: string;
  tipo?: string;
  cidade?: string;
  bairro?: string;
  endereco?: string;
  precoBrl?: number;
  quartos?: number;
  banheiros?: number;
  areaM2?: number;
  disponivel?: boolean;
  fonte?: string;
};

export type ConsultaDeImoveis = {
  consultou: boolean;
  imoveis: ImovelApresentado[];
};

function pareceImovel(item: Registro): boolean {
  const temId = texto(item.id, item.property_id, item.propertyId) !== undefined;
  const sinais = [
    item.city,
    item.cidade,
    item.neighborhood,
    item.bairro,
    item.price_brl,
    item.preco,
    item.bedrooms,
    item.quartos,
    item.address,
    item.endereco,
  ].filter((valor) => valor !== undefined).length;
  return temId && sinais > 0;
}

function comoImovel(item: Registro, fonte?: string): ImovelApresentado {
  return {
    id: texto(item.id, item.property_id, item.propertyId),
    titulo: texto(item.title, item.titulo, item.name, item.nome),
    tipo: texto(item.type, item.tipo, item.property_type),
    cidade: texto(item.city, item.cidade),
    bairro: texto(item.neighborhood, item.bairro),
    endereco: texto(item.address, item.endereco),
    precoBrl: numero(item.price_brl, item.preco_brl, item.price, item.preco),
    quartos: numero(item.bedrooms, item.quartos),
    banheiros: numero(item.bathrooms, item.banheiros),
    areaM2: numero(item.area_m2, item.area, item.square_meters),
    disponivel: booleano(item.available, item.disponivel),
    fonte: fonte ?? rotuloDaFonte(item.source ?? item.fonte),
  };
}

/** Resultados de busca/detalhe, sem assumir uma unica convencao de nomes. */
export function imoveisDeResultados(resultados: unknown[]): ConsultaDeImoveis {
  const imoveis: ImovelApresentado[] = [];
  let consultou = false;

  for (const resultado of resultados) {
    const raiz = registro(resultado);
    if (!raiz) continue;
    const fonteDoResultado = rotuloDaFonte(raiz.source ?? raiz.fonte);
    const lista = Array.isArray(raiz.properties)
      ? raiz.properties
      : Array.isArray(raiz.itens)
        ? raiz.itens
        : null;

    if (lista) {
      consultou = true;
      for (const bruto of lista) {
        const item = registro(bruto);
        if (item && pareceImovel(item))
          imoveis.push(comoImovel(item, fonteDoResultado));
      }
      continue;
    }

    // `get_property_details` devolve a ficha diretamente, sem uma lista.
    if (pareceImovel(raiz)) {
      consultou = true;
      imoveis.push(comoImovel(raiz, fonteDoResultado));
    }
  }

  // Busca e detalhe costumam aparecer no mesmo turno. A ficha posterior
  // completa o cartao da busca; descartar o segundo item pelo mesmo id faria
  // endereco/banheiros sumirem justamente depois da consulta de detalhes.
  const porId = new Map<string, ImovelApresentado>();
  const semId: ImovelApresentado[] = [];
  for (const item of imoveis) {
    if (!item.id) {
      semId.push(item);
      continue;
    }
    const anterior = porId.get(item.id);
    porId.set(
      item.id,
      anterior
        ? {
            id: item.id,
            titulo: item.titulo ?? anterior.titulo,
            tipo: item.tipo ?? anterior.tipo,
            cidade: item.cidade ?? anterior.cidade,
            bairro: item.bairro ?? anterior.bairro,
            endereco: item.endereco ?? anterior.endereco,
            precoBrl: item.precoBrl ?? anterior.precoBrl,
            quartos: item.quartos ?? anterior.quartos,
            banheiros: item.banheiros ?? anterior.banheiros,
            areaM2: item.areaM2 ?? anterior.areaM2,
            disponivel: item.disponivel ?? anterior.disponivel,
            fonte: item.fonte ?? anterior.fonte,
          }
        : item
    );
  }

  const vistosSemId = new Set<string>();
  return {
    consultou,
    imoveis: [
      ...porId.values(),
      ...semId.filter((item) => {
        const chave = JSON.stringify(item);
        if (vistosSemId.has(chave)) return false;
        vistosSemId.add(chave);
        return true;
      }),
    ],
  };
}

export type MidiaApresentada = {
  chave: string;
  sha?: string;
  propertyId?: string;
  categoria?: string;
  arquivo?: string;
  mediaType?: string;
};

export type ConsultaDeMidias = {
  consultou: boolean;
  midias: MidiaApresentada[];
};

/**
 * Preserva a descricao que viajou junto dos bytes. Diferente da lista de
 * digests, uma midia sem `sha256` continua existindo e precisa aparecer como
 * "nao catalogada", em vez de sumir da conversa.
 */
export function midiasDeResultados(resultados: unknown[]): ConsultaDeMidias {
  const midias: MidiaApresentada[] = [];
  let consultou = false;

  for (const resultado of resultados) {
    const raiz = registro(resultado);
    if (!raiz || !Array.isArray(raiz.medias)) continue;
    consultou = true;
    const propertyId = texto(raiz.property_id, raiz.propertyId, raiz.id);

    raiz.medias.forEach((bruto, indice) => {
      const item = registro(bruto);
      if (!item) return;
      const sha = texto(item.sha256);
      const categoria = texto(item.categoria, item.category);
      const arquivo = texto(item.filename, item.arquivo);
      const mediaType = texto(item.type, item.media_type, item.mime);
      midias.push({
        chave:
          sha ??
          `${propertyId ?? "property"}:${categoria ?? arquivo ?? mediaType ?? indice}`,
        sha,
        propertyId,
        categoria,
        arquivo,
        mediaType,
      });
    });
  }

  const vistos = new Set<string>();
  return {
    consultou,
    midias: midias.filter((item) => {
      if (vistos.has(item.chave)) return false;
      vistos.add(item.chave);
      return true;
    }),
  };
}
