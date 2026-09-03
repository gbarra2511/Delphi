import { useState, type ReactNode } from "react";
import { toast } from "sonner";
import { useResource } from "../../shared/lib/useResource";
import {
  catalogoApi,
  ordemOcupada,
  type CatalogoDoImovel,
  type MidiaCatalogada,
} from "../../shared/lib/catalogo";
import { useT } from "../../shared/i18n";
import {
  ActionButton,
  AlertTriangleIcon,
  DataCard,
  EmptyState,
  ErrorState,
  FileIcon,
  MiniaturaDeAtivo,
  Secao,
  Skeleton,
} from "../../shared/ui";

/**
 * O catálogo de mídias visto POR IMÓVEL, que é a forma da busca.
 *
 * ## Por que esta seção mora em Ferramentas
 *
 * A tela de Ferramentas declara **quais ferramentas existem**; o catálogo declara
 * **o que elas devolvem**. `discoverAvailableMedias` e `present_property` servem
 * exatamente estes dados — é o mesmo assunto, e estava em dois mundos. E catalogar
 * é PREPARAÇÃO: acontece antes do estudo, como registrar uma ferramenta, e não é
 * leitura de artefato.
 *
 * ## Por que por imóvel, e não por ativo
 *
 * O modelo faz busca agêntica em duas etapas: pede o catálogo do imóvel, LÊ as
 * categorias, e escolhe as ordens que servem à pergunta do cliente. O objeto da
 * decisão dele é o imóvel inteiro — as categorias irmãs, a sequência de ordens.
 *
 * Catalogar um ativo isolado, que é o que a tela do acervo permite, é digitar
 * dentro desse objeto sem vê-lo: não se sabe quais ordens já existem, não se
 * veem as categorias vizinhas, e não se vê a linha que o modelo vai receber.
 *
 * ## O elemento dominante é a LINHA, e isso não é estética
 *
 * A `categoria` é o índice de busca — é a única coisa da linha que descreve o
 * conteúdo, e portanto a única sobre a qual o modelo pode decidir. Quem cura
 * precisa ver o texto que a busca vai receber, em monoespaçado, literal. É a
 * diferença entre curar um índice e preencher um formulário.
 *
 * A linha vem do SERVIDOR, pelo mesmo `linha_de_midia` que a ferramenta usa.
 * Montá-la aqui seria uma segunda definição do formato de fio, e a divergência
 * entre as duas seria muda.
 *
 * ## Uma ressalva honesta sobre "o que o modelo lê"
 *
 * No Delphi de hoje o texto de `discoverAvailableMedias` é montado a partir do
 * PERFIL (`mock_data`), e do catálogo do store só o `asset_sha` atravessa — é o
 * que `tools/midias.py` chama de "catalogar não muda um byte do que o modelo lê",
 * e existe para que um erro de digitação aqui não altere o prompt no meio de uma
 * bateria. A linha mostrada abaixo é a que ESTA entrada produz, no formato exato
 * que o modelo lê. A legenda diz isso; prometer mais seria mentir dentro da tela
 * que existe para acabar com catálogo que mente.
 */

const CAMPO =
  "w-full min-w-0 rounded-lg border border-default bg-page px-2.5 py-1.5 text-sm text-primary placeholder:text-tertiary transition-colors duration-200 focus:border-accent";
const ROTULO =
  "block text-2xs font-semibold uppercase tracking-wide text-tertiary";

/** Um aviso, sempre com rótulo — nunca só a cor. `DESIGN.md` §1. */
function Aviso({ children }: { children: ReactNode }) {
  return (
    <p className="m-0 flex items-start gap-1.5 text-2xs leading-relaxed text-degraded-fg">
      <AlertTriangleIcon size={13} className="mt-0.5 flex-none" />
      <span>{children}</span>
    </p>
  );
}

type Rascunho = { ordem: string; tipo: string; categoria: string };

const comoRascunho = (m: MidiaCatalogada): Rascunho => ({
  ordem: String(m.ordem),
  tipo: m.tipo,
  categoria: m.categoria,
});

/**
 * Uma mídia do imóvel: a miniatura, os três campos, e a linha.
 *
 * O rascunho vive AQUI e não no pai. Editar a categoria da ordem 3 não pode
 * mexer no que está digitado na ordem 1 — e com um mapa de rascunhos no pai,
 * qualquer recarga da lista teria de reconciliá-lo linha a linha para não
 * descartar o que a pessoa escreveu.
 */
function Linha({
  imovel,
  midia,
  linha,
  categoriaFraca,
  irmas,
  aoSalvar,
}: {
  imovel: string;
  midia: MidiaCatalogada;
  /** A linha que o SERVIDOR gerou para esta mídia, byte a byte. */
  linha: string;
  /** O servidor achou que a categoria GRAVADA não serve de índice de busca. */
  categoriaFraca: boolean;
  /** As outras mídias do imóvel — para saber se a ordem digitada já é de alguém. */
  irmas: MidiaCatalogada[];
  aoSalvar: () => void;
}) {
  const t = useT();
  const c = t.catalogo;
  const [rascunho, setRascunho] = useState<Rascunho>(comoRascunho(midia));
  const [salvando, setSalvando] = useState(false);

  const ordemNova = Number.parseInt(rascunho.ordem, 10);
  const ordemValida = Number.isInteger(ordemNova) && ordemNova >= 1;
  const sujo =
    rascunho.ordem !== String(midia.ordem) ||
    rascunho.tipo !== midia.tipo ||
    rascunho.categoria !== midia.categoria;

  const colide =
    ordemValida &&
    ordemOcupada(irmas, { ordem: ordemNova, exceto: midia.ordem });

  async function salvar() {
    if (!ordemValida || !rascunho.tipo.trim() || !rascunho.categoria.trim()) {
      toast.error(c.incompleto);
      return;
    }
    setSalvando(true);
    try {
      await catalogoApi.catalogar({
        property_id: imovel,
        ordem: ordemNova,
        tipo: rascunho.tipo.trim(),
        categoria: rascunho.categoria.trim(),
        asset_sha: midia.asset_sha,
      });
      /*
        MOVER é gravar na posição nova e apagar a antiga, nesta ordem.

        Invertida, um DELETE bem-sucedido seguido de um PUT que falha perde o
        vínculo: os bytes continuam no acervo, mas ninguém mais afirma de que
        ordem eles são. Nesta ordem, a falha no meio deixa a mídia em DUAS
        posições — visível, e corrigível pela própria tela.
      */
      if (ordemNova !== midia.ordem) {
        await catalogoApi.descatalogar(imovel, midia.ordem);
      }
      toast.success(c.salvo(imovel, ordemNova));
      aoSalvar();
    } catch (err) {
      // A frase da tela E a mensagem do servidor: a primeira diz o que houve, a
      // segunda traz o motivo exato, que só o servidor conhece.
      toast.error(`${c.falhouAoSalvar} ${(err as Error).message}`);
    } finally {
      setSalvando(false);
    }
  }

  return (
    <DataCard padding="md" className="space-y-3">
      <div className="flex flex-wrap items-start gap-4">
        <MiniaturaDeAtivo
          sha={midia.asset_sha}
          alt={c.miniaturaAlt(midia.ordem, midia.categoria)}
          className="h-20 w-28 flex-none rounded-lg border border-default"
        />

        <div className="grid min-w-0 flex-1 grid-cols-2 gap-x-3 gap-y-2 sm:grid-cols-4">
          <div>
            <label
              htmlFor={`ordem-${imovel}-${midia.ordem}`}
              className={ROTULO}
            >
              {c.ordem}
            </label>
            <input
              id={`ordem-${imovel}-${midia.ordem}`}
              value={rascunho.ordem}
              inputMode="numeric"
              onChange={(e) =>
                setRascunho({ ...rascunho, ordem: e.target.value })
              }
              className={`${CAMPO} mt-1 tabular`}
            />
          </div>
          <div>
            <label htmlFor={`tipo-${imovel}-${midia.ordem}`} className={ROTULO}>
              {c.tipo}
            </label>
            <input
              id={`tipo-${imovel}-${midia.ordem}`}
              value={rascunho.tipo}
              spellCheck={false}
              onChange={(e) =>
                setRascunho({ ...rascunho, tipo: e.target.value })
              }
              className={`${CAMPO} mt-1`}
            />
          </div>
          <div className="col-span-2">
            <label
              htmlFor={`categoria-${imovel}-${midia.ordem}`}
              className={ROTULO}
            >
              {c.categoria}
            </label>
            <input
              id={`categoria-${imovel}-${midia.ordem}`}
              value={rascunho.categoria}
              onChange={(e) =>
                setRascunho({ ...rascunho, categoria: e.target.value })
              }
              className={`${CAMPO} mt-1`}
            />
          </div>
        </div>
      </div>

      {/*
        A LINHA, e ela é o ponto da tela.

        `select-all` porque a comparação que se quer fazer com ela é colar num
        editor ao lado do prompt. `overflow-wrap:anywhere` porque uma categoria
        longa não pode empurrar o cartão para fora da coluna.
      */}
      <div className="space-y-1 rounded-lg bg-sunken px-3 py-2">
        <p className={ROTULO}>{c.linhaDoModelo}</p>
        <code className="mono block select-all text-xs leading-relaxed text-primary [overflow-wrap:anywhere]">
          {linha}
        </code>
        {sujo && (
          <p className="m-0 text-2xs text-tertiary">{c.linhaDesatualizada}</p>
        )}
      </div>

      {categoriaFraca && <Aviso>{c.categoriaFraca}</Aviso>}
      {colide && <Aviso>{c.ordemOcupada(ordemNova)}</Aviso>}

      {sujo && (
        <div className="flex flex-wrap items-center gap-2">
          <ActionButton
            size="sm"
            loading={salvando}
            onClick={() => void salvar()}
          >
            {t.comum.salvar}
          </ActionButton>
          <ActionButton
            variant="ghost"
            size="sm"
            onClick={() => setRascunho(comoRascunho(midia))}
          >
            {t.comum.descartar}
          </ActionButton>
        </div>
      )}
    </DataCard>
  );
}

function Imovel({
  imovel,
  dados,
  recarregar,
}: {
  imovel: string;
  dados: CatalogoDoImovel;
  recarregar: () => void;
}) {
  const t = useT();
  const c = t.catalogo;
  const buraco = dados.warnings.find((a) => a.code === "buraco-na-sequencia");

  if (dados.media.length === 0) {
    return (
      <EmptyState
        icon={<FileIcon size={24} strokeWidth={1.75} />}
        title={c.imovelVazioTitulo}
        description={c.imovelVazioDescricao}
      />
    );
  }

  return (
    <div className="space-y-3">
      {buraco && buraco.code === "buraco-na-sequencia" && (
        <Aviso>{c.buracoNaSequencia(buraco.missing.join(", "))}</Aviso>
      )}

      {dados.media.map((m, i) => (
        <Linha
          /*
            A chave é o DIGEST e a ordem juntos.

            Só a ordem faria o React reusar o estado da linha 2 para a mídia que
            passou a ocupar a posição 2 depois de um salvamento — e o rascunho da
            foto antiga apareceria dentro dos campos da nova.
          */
          key={`${m.ordem}-${m.asset_sha}`}
          imovel={imovel}
          midia={m}
          linha={dados.lines[i]}
          categoriaFraca={dados.warnings.some(
            (a) => a.code === "categoria-fraca" && a.ordem === m.ordem
          )}
          irmas={dados.media}
          aoSalvar={recarregar}
        />
      ))}
    </div>
  );
}

/**
 * A seção inteira: escolher o imóvel, e ver o catálogo dele.
 *
 * `inicial` vem da URL (`?property=…`), que é o que permite ao botão do acervo
 * levar direto ao imóvel que a pessoa acabou de catalogar em vez de deixá-la
 * procurar na lista.
 */
export function CatalogoDeMidias({ inicial }: { inicial?: string | null }) {
  const t = useT();
  const c = t.catalogo;
  const lista = useResource(() => catalogoApi.imoveis(), []);
  const [escolhido, setEscolhido] = useState<string | null>(inicial ?? null);

  const imoveis = lista.status === "ready" ? lista.data.properties : [];
  // O primeiro da lista quando ninguém escolheu: uma seção que abre vazia com um
  // seletor cheio faz a pessoa clicar para ver o que a tela já podia mostrar.
  const atual =
    escolhido && imoveis.some((i) => i.property_id === escolhido)
      ? escolhido
      : (imoveis[0]?.property_id ?? null);

  const catalogo = useResource(
    () => (atual ? catalogoApi.doImovel(atual) : Promise.resolve(null)),
    [atual]
  );

  return (
    <Secao
      titulo={c.titulo}
      descricao={c.descricao}
      acao={
        imoveis.length > 0 ? (
          <div>
            <label htmlFor="catalogo-imovel" className="sr-only">
              {c.imovel}
            </label>
            <select
              id="catalogo-imovel"
              value={atual ?? ""}
              onChange={(e) => setEscolhido(e.target.value)}
              className={CAMPO}
            >
              {imoveis.map((i) => (
                <option key={i.property_id} value={i.property_id}>
                  {c.imovelNaLista(i.property_id, i.media)}
                </option>
              ))}
            </select>
          </div>
        ) : undefined
      }
    >
      {lista.status === "loading" && <Skeleton className="h-32 rounded-2xl" />}

      {lista.status === "error" && (
        <ErrorState
          error={lista.error}
          retry={lista.retry}
          title={c.erroListar}
        />
      )}

      {lista.status === "ready" && imoveis.length === 0 && (
        <EmptyState
          icon={<FileIcon size={24} strokeWidth={1.75} />}
          title={c.vazioTitulo}
          description={c.vazioDescricao}
        />
      )}

      {catalogo.status === "loading" && atual && (
        <Skeleton className="h-32 rounded-2xl" />
      )}
      {catalogo.status === "error" && (
        <ErrorState
          error={catalogo.error}
          retry={catalogo.retry}
          title={c.erroImovel}
        />
      )}
      {catalogo.status === "ready" && catalogo.data && (
        <Imovel
          imovel={catalogo.data.property_id}
          dados={catalogo.data}
          recarregar={catalogo.refresh}
        />
      )}
    </Secao>
  );
}

export default CatalogoDeMidias;
