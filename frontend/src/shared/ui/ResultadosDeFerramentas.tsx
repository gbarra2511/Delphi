import { useCallback, useEffect, useRef, useState } from "react";
import { bytesDoAtivo } from "../lib/ativos";
import { hashCurto } from "../lib/format";
import {
  imoveisDeResultados,
  midiasDeResultados,
  type ImovelApresentado,
  type MidiaApresentada,
} from "../lib/resultadosImobiliarios";
import { useIdioma } from "../i18n";
import { MiniaturaDeAtivo } from "./MiniaturaDeAtivo";

const MAX_IMOVEIS_VISIVEIS = 5;

function valorEmReais(valor: number, idioma: "en" | "pt"): string {
  return new Intl.NumberFormat(idioma === "pt" ? "pt-BR" : "en-US", {
    style: "currency",
    currency: "BRL",
    maximumFractionDigits: 0,
  }).format(valor);
}

function CartaoDeImovel({ imovel }: { imovel: ImovelApresentado }) {
  const { idioma, t } = useIdioma();
  const locaisVistos = new Set<string>();
  const local = [imovel.bairro, imovel.cidade]
    .filter((parte): parte is string => Boolean(parte))
    .filter((parte) => {
      const normalizada = parte
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .trim()
        .toLocaleLowerCase();
      if (locaisVistos.has(normalizada)) return false;
      locaisVistos.add(normalizada);
      return true;
    })
    .join(" · ");
  const atributos = [
    imovel.quartos === undefined
      ? null
      : t.midias.quartos(String(imovel.quartos)),
    imovel.banheiros === undefined
      ? null
      : t.midias.banheiros(String(imovel.banheiros)),
    imovel.areaM2 === undefined ? null : t.midias.area(String(imovel.areaM2)),
  ].filter((item): item is string => Boolean(item));

  return (
    <article className="min-w-0 rounded-xl bg-sunken p-3 ring-1 ring-inset ring-[color:var(--border-default)]">
      <div className="flex min-w-0 items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-primary">
            {imovel.titulo ?? imovel.tipo ?? imovel.id ?? t.midias.imovel}
          </p>
          {local && <p className="mt-0.5 text-xs text-secondary">{local}</p>}
        </div>
        {imovel.disponivel !== undefined && (
          <span
            className={`flex-none rounded-full px-2 py-0.5 text-2xs font-medium ${
              imovel.disponivel
                ? "bg-datum-bg text-datum-fg"
                : "bg-sunken text-tertiary ring-1 ring-inset ring-[color:var(--border-default)]"
            }`}
          >
            {imovel.disponivel ? t.midias.disponivel : t.midias.indisponivel}
          </span>
        )}
      </div>

      {imovel.precoBrl !== undefined && (
        <p className="mt-2 font-heading text-lg font-semibold tabular-nums text-primary">
          {valorEmReais(imovel.precoBrl, idioma)}
        </p>
      )}
      {imovel.endereco && (
        <p className="mt-1 text-xs leading-relaxed text-secondary">
          {imovel.endereco}
        </p>
      )}
      {atributos.length > 0 && (
        <p className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-secondary">
          {atributos.map((item) => (
            <span key={item}>{item}</span>
          ))}
        </p>
      )}
      {(imovel.id || imovel.fonte) && (
        <p className="mt-2 flex min-w-0 flex-wrap gap-x-3 gap-y-1 border-t border-subtle pt-2 text-2xs text-tertiary">
          {imovel.id && <span className="mono truncate">{imovel.id}</span>}
          {imovel.fonte && <span className="truncate">{imovel.fonte}</span>}
        </p>
      )}
    </article>
  );
}

function CartaoDeMidia({
  midia,
  mostrarImovel,
}: {
  midia: MidiaApresentada;
  mostrarImovel: boolean;
}) {
  const { t } = useIdioma();
  const titulo = midia.categoria ?? midia.arquivo ?? t.midias.midia;

  /*
   * `type` DO CATÁLOGO NÃO É MIME TYPE, e tratar como se fosse escondia todas
   * as fotos.
   *
   * `property_media.tipo` vale `"foto"` — é o TIPO de mídia, vocabulário do
   * catálogo. O MIME real vive no ativo (`image/jpeg`, `image/png`), e chega
   * por `/api/assets/{sha}`, não aqui. A checagem antiga era
   * `!mediaType.startsWith("image/")`, então `"foto"` dava "não é imagem": os
   * quatro cartões de um imóvel viravam links "Open file", com o digest e a
   * legenda corretos ao lado. O backend servia o JPEG com HTTP 200 o tempo
   * todo.
   *
   * Agora só desiste da miniatura quando o valor é um MIME de verdade — tem
   * barra — e não é de imagem. Tipo desconhecido TENTA a miniatura, porque
   * `MiniaturaDeAtivo` já cai para "sem bytes" quando o `<img>` falha: errar
   * para o lado de tentar mostra a foto quando ela existe, e não mostra nada
   * pior quando não existe.
   */
  const pareceMime = midia.mediaType?.includes("/") ?? false;
  const naoEImagem = pareceMime && !midia.mediaType!.startsWith("image/");

  return (
    <figure className="m-0 w-40 max-w-[72vw] min-w-0 flex-none snap-start overflow-hidden rounded-xl bg-sunken ring-1 ring-inset ring-[color:var(--border-default)]">
      {midia.sha && !naoEImagem ? (
        <MiniaturaDeAtivo
          sha={midia.sha}
          alt=""
          className="aspect-[4/3] w-full"
        />
      ) : midia.sha ? (
        <a
          href={bytesDoAtivo(midia.sha)}
          target="_blank"
          rel="noreferrer"
          className="flex aspect-[4/3] w-full flex-col items-center justify-center gap-1 border border-dashed border-default px-3 text-center text-xs text-secondary hover:bg-pressed"
        >
          <span className="font-medium text-primary">
            {midia.mediaType ?? t.midias.arquivo}
          </span>
          <span>{t.midias.abrirArquivo}</span>
        </a>
      ) : (
        <div className="flex aspect-[4/3] w-full flex-col items-center justify-center gap-1 border border-dashed border-default px-3 text-center">
          <span className="text-xs text-secondary">
            {t.midias.semArquivoCatalogado}
          </span>
        </div>
      )}

      <figcaption className="min-w-0 px-2.5 py-2">
        <p className="truncate text-xs font-medium text-primary" title={titulo}>
          {titulo}
        </p>
        <p className="mt-0.5 truncate text-2xs text-tertiary">
          {(mostrarImovel ? midia.propertyId : undefined) ??
            (midia.arquivo !== titulo ? midia.arquivo : undefined) ??
            (midia.sha ? hashCurto(midia.sha) : t.midias.semDigest)}
        </p>
      </figcaption>
    </figure>
  );
}

function GaleriaDeMidias({ midias }: { midias: MidiaApresentada[] }) {
  const { t } = useIdioma();
  const faixa = useRef<HTMLDivElement>(null);
  const [podeVoltar, setPodeVoltar] = useState(false);
  const [podeAvancar, setPodeAvancar] = useState(false);
  const ids = new Set(
    midias.flatMap((midia) => (midia.propertyId ? [midia.propertyId] : []))
  );
  const imovelUnico = ids.size === 1 ? [...ids][0] : null;

  const atualizar = useCallback(() => {
    const node = faixa.current;
    if (!node) return;
    setPodeVoltar(node.scrollLeft > 2);
    setPodeAvancar(node.scrollLeft + node.clientWidth < node.scrollWidth - 2);
  }, []);

  useEffect(() => {
    atualizar();
    const node = faixa.current;
    if (!node) return;
    const observador = new ResizeObserver(atualizar);
    observador.observe(node);
    node.addEventListener("scroll", atualizar, { passive: true });
    return () => {
      observador.disconnect();
      node.removeEventListener("scroll", atualizar);
    };
  }, [atualizar, midias.length]);

  const mover = (direcao: -1 | 1) => {
    const node = faixa.current;
    if (!node) return;
    node.scrollBy({
      left: direcao * node.clientWidth * 0.75,
      behavior: "smooth",
    });
  };

  return (
    <>
      <div className="mb-1.5 flex min-w-0 items-center justify-between gap-3">
        <p className="min-w-0 truncate text-2xs font-semibold uppercase tracking-wide text-tertiary">
          {t.midias.mostradas(midias.length)}
          {imovelUnico && (
            <span className="ml-2 font-mono font-normal normal-case tracking-normal">
              {imovelUnico}
            </span>
          )}
        </p>
        {(podeVoltar || podeAvancar) && (
          <div className="flex flex-none gap-1">
            <button
              type="button"
              onClick={() => mover(-1)}
              disabled={!podeVoltar}
              aria-label={t.midias.fotoAnterior}
              className="grid h-8 w-8 place-items-center rounded-lg border border-default bg-card text-secondary hover:bg-raised disabled:opacity-30"
            >
              ←
            </button>
            <button
              type="button"
              onClick={() => mover(1)}
              disabled={!podeAvancar}
              aria-label={t.midias.proximaFoto}
              className="grid h-8 w-8 place-items-center rounded-lg border border-default bg-card text-secondary hover:bg-raised disabled:opacity-30"
            >
              →
            </button>
          </div>
        )}
      </div>
      <div
        ref={faixa}
        tabIndex={0}
        aria-label={t.midias.galeriaRolavel}
        className="flex w-full max-w-full snap-x snap-mandatory gap-2 overflow-x-auto overscroll-x-contain pb-2 scrollbar-thin"
      >
        {midias.map((midia) => (
          <CartaoDeMidia
            key={midia.chave}
            midia={midia}
            mostrarImovel={ids.size > 1}
          />
        ))}
      </div>
    </>
  );
}

/**
 * Camada humana dos retornos de ferramentas. O JSON bruto continua no trace;
 * aqui entram apenas os campos que ajudam a entender o resultado imobiliario.
 */
export function ResultadosDeFerramentas({
  resultados,
  fallbackDigests = [],
  className = "",
}: {
  resultados: unknown[];
  /** Digests gravados no turno, usados quando o trace foi podado. */
  fallbackDigests?: string[];
  className?: string;
}) {
  const { t } = useIdioma();
  const consulta = imoveisDeResultados(resultados);
  const consultaDeMidias = midiasDeResultados(resultados);
  const shaConhecidos = new Set(
    consultaDeMidias.midias.flatMap((midia) => (midia.sha ? [midia.sha] : []))
  );
  const midias = [
    ...consultaDeMidias.midias,
    ...fallbackDigests
      .filter((sha) => !shaConhecidos.has(sha))
      .map((sha) => ({ chave: sha, sha })),
  ];
  const imoveisVisiveis = consulta.imoveis.slice(0, MAX_IMOVEIS_VISIVEIS);

  if (!consulta.consultou && !consultaDeMidias.consultou && midias.length === 0)
    return null;

  return (
    <div className={`min-w-0 space-y-3 ${className}`}>
      {consulta.consultou && (
        <section aria-label={t.midias.resultadosDeImoveis}>
          <details className="group rounded-xl border border-default bg-card">
            <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-3 py-2.5 text-xs text-secondary transition-colors hover:bg-raised [&::-webkit-details-marker]:hidden">
              <span className="font-semibold text-primary">
                {t.midias.dadosDoCatalogo}
              </span>
              <span>{t.midias.encontrados(consulta.imoveis.length)}</span>
            </summary>
            <div className="space-y-2 border-t border-subtle p-2">
              {consulta.imoveis.length > 0 ? (
                <div className="grid min-w-0 grid-cols-1 gap-2">
                  {imoveisVisiveis.map((imovel, indice) => (
                    <CartaoDeImovel
                      key={
                        imovel.id ?? `${imovel.tipo ?? "property"}-${indice}`
                      }
                      imovel={imovel}
                    />
                  ))}
                </div>
              ) : (
                <p className="rounded-lg bg-sunken px-3 py-2 text-xs text-secondary">
                  {t.midias.nenhumImovel}
                </p>
              )}
              {consulta.imoveis.length > imoveisVisiveis.length && (
                <p className="text-xs leading-relaxed text-tertiary">
                  {t.midias.resultadosOcultos(
                    imoveisVisiveis.length,
                    consulta.imoveis.length - imoveisVisiveis.length
                  )}
                </p>
              )}
            </div>
          </details>
        </section>
      )}

      {(consultaDeMidias.consultou || midias.length > 0) && (
        <section aria-label={t.midias.imagensApresentadas}>
          {midias.length > 0 ? (
            <GaleriaDeMidias midias={midias} />
          ) : (
            <p className="rounded-lg bg-sunken px-3 py-2 text-xs text-secondary">
              {t.midias.nenhumaMidia}
            </p>
          )}
        </section>
      )}
    </div>
  );
}

export default ResultadosDeFerramentas;
