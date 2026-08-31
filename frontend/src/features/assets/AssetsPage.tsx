import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import {
  assetsApi,
  bytesDoAtivo,
  pesoDoAtivo,
  RecusaDeEnvio,
  type Ativo,
} from "./api";
import { useResource } from "../../shared/lib/useResource";
import { AUSENTE, contagem, hashCurto } from "../../shared/lib/format";
import {
  ActionButton,
  CopyIcon,
  DataCard,
  EmptyState,
  ErrorState,
  FileIcon,
  Hash,
  IconButton,
  PageContainer,
  PageHeader,
  Skeleton,
} from "../../shared/ui";
import { useT } from "../../shared/i18n";

/**
 * O acervo de imagens, endereçado por digest.
 *
 * ## A miniatura é o elemento dominante, e isso não é estética
 *
 * Um ativo se reconhece olhando. O digest é a identidade — é ele que permite a
 * uma rodada afirmar que mostrou a mesma imagem que outra —, mas ninguém
 * reconhece uma foto por `9f2a1b3c4d5e`. A imagem ganha o maior tamanho; o
 * digest ganha mono, doze caracteres e o valor inteiro no `title`, como manda o
 * `DESIGN.md`.
 *
 * ## 413 e 422 não são o mesmo erro
 *
 * "Grande demais" pede redimensionar; "esse conteúdo não serve" pede outro
 * arquivo. Uma mensagem só para os dois manda a pessoa tentar a correção errada
 * — e a segunda tentativa falha igual, o que ensina que a tela está quebrada.
 */

/** Quantos ativos por página. O teto do servidor é 200. */
const POR_PAGINA = 60;

/**
 * Catalogar: dizer que ESTE ativo é a ordem N de um imóvel.
 *
 * ## Por que mora aqui e não numa tela nova
 *
 * É o único caminho pelo qual uma foto chega a uma conversa. `discoverAvailableMedias`
 * lista ordens, `present_property` recebe as ordens escolhidas, e o catálogo é o
 * que transforma o número numa imagem — sem ele, ordem 3 é um índice apontando
 * para nada. Uma tela separada faria "subir" e "dizer o que é" ficarem a dois
 * cliques uma da outra, e a segunda seria a esquecida: subir sem catalogar
 * produz exatamente o estado de hoje, o acervo cheio e a conversa sem imagem.
 *
 * ## Os quatro campos são obrigatórios
 *
 * `tipo` e `categoria` são o `T` e o `C` da linha que o modelo lê. Um default
 * aqui inventaria metade do que ele vai ler, e a rodada mediria leitura de um
 * catálogo que ninguém escreveu.
 */
function Catalogar({ sha }: { sha: string }) {
  const t = useT();
  const [aberto, setAberto] = useState(false);
  const [imovel, setImovel] = useState("");
  const [ordem, setOrdem] = useState("");
  const [tipo, setTipo] = useState("");
  const [categoria, setCategoria] = useState("");
  const [salvando, setSalvando] = useState(false);

  const campo =
    "min-w-0 rounded-lg border border-default bg-page px-2.5 py-1.5 text-xs text-primary placeholder:text-tertiary";

  async function vincular() {
    const n = Number.parseInt(ordem, 10);
    if (!imovel.trim() || !tipo.trim() || !categoria.trim() || !(n >= 1)) {
      toast.error(t.armazenamento.ativos.catalogarIncompleto);
      return;
    }
    setSalvando(true);
    try {
      await assetsApi.catalogar({
        property_id: imovel.trim(),
        ordem: n,
        tipo: tipo.trim(),
        categoria: categoria.trim(),
        asset_sha: sha,
      });
      toast.success(t.armazenamento.ativos.catalogarPronto(imovel.trim(), n));
      setAberto(false);
    } catch (err) {
      // A frase da tela E a mensagem do servidor: a primeira diz o que houve, a
      // segunda traz o motivo exato, que só o servidor conhece.
      toast.error(
        `${t.armazenamento.ativos.catalogarFalhou} ${(err as Error).message}`
      );
    } finally {
      setSalvando(false);
    }
  }

  if (!aberto) {
    return (
      <ActionButton
        variant="outline"
        size="sm"
        onClick={() => setAberto(true)}
        title={t.armazenamento.ativos.catalogarDica}
      >
        {t.armazenamento.ativos.catalogar}
      </ActionButton>
    );
  }

  return (
    <div className="space-y-2 rounded-lg bg-sunken p-3">
      <p className="m-0 text-2xs leading-relaxed text-secondary">
        {t.armazenamento.ativos.catalogarDica}
      </p>
      <div className="grid grid-cols-2 gap-2">
        <input
          value={imovel}
          autoFocus
          spellCheck={false}
          onChange={(e) => setImovel(e.target.value)}
          aria-label={t.armazenamento.ativos.catalogarImovel}
          placeholder={t.armazenamento.ativos.catalogarImovel}
          className={campo}
        />
        <input
          value={ordem}
          inputMode="numeric"
          onChange={(e) => setOrdem(e.target.value)}
          aria-label={t.armazenamento.ativos.catalogarOrdem}
          placeholder={t.armazenamento.ativos.catalogarOrdem}
          className={campo}
        />
        <input
          value={tipo}
          spellCheck={false}
          onChange={(e) => setTipo(e.target.value)}
          aria-label={t.armazenamento.ativos.catalogarTipo}
          placeholder={t.armazenamento.ativos.catalogarTipo}
          className={campo}
        />
        <input
          value={categoria}
          onChange={(e) => setCategoria(e.target.value)}
          aria-label={t.armazenamento.ativos.catalogarCategoria}
          placeholder={t.armazenamento.ativos.catalogarCategoria}
          className={campo}
        />
      </div>
      <div className="flex flex-wrap gap-2">
        <ActionButton
          size="sm"
          loading={salvando}
          onClick={() => void vincular()}
        >
          {t.armazenamento.ativos.catalogarSalvar}
        </ActionButton>
        <ActionButton
          variant="ghost"
          size="sm"
          onClick={() => setAberto(false)}
        >
          {t.comum.cancelar}
        </ActionButton>
      </div>
    </div>
  );
}

function CartaoDeAtivo({ ativo }: { ativo: Ativo }) {
  const t = useT();
  /*
    DIGEST SEM BYTES É ESTADO LEGÍTIMO, e a grade não o tratava.

    O vínculo entre linha e arquivo é o digest, não uma chave estrangeira: o
    metadado pode existir com os bytes fora do acervo — foi o que aconteceu com
    um ativo cadastrado enquanto `DELPHI_ASSETS_DIR` apontava para outro lugar.

    O padrão do navegador para isso é o ícone de imagem quebrada com o texto
    alternativo, que lê como DEFEITO DA TELA. O `MidiasDaResposta` já resolvia
    isso na bolha da conversa; aqui a mesma falha ficava crua — a mesma condição
    tratada num lugar e não no outro.
  */
  const [semBytes, setSemBytes] = useState(false);

  function copiar() {
    navigator.clipboard
      .writeText(ativo.sha256)
      .then(() => toast.success(t.armazenamento.ativos.copiou))
      .catch(() => toast.error(t.armazenamento.ativos.naoCopiou));
  }

  return (
    <DataCard padding="none" className="overflow-hidden">
      {/*
        `loading="lazy"` porque a grade pode ter centenas de linhas e o
        navegador buscaria todas de uma vez. `object-contain` sobre fundo
        rebaixado: `cover` cortaria a imagem, e uma miniatura que corta faz
        duas fotos diferentes parecerem a mesma.
      */}
      {semBytes ? (
        /*
          O quadro ocupa o MESMO espaço da miniatura e afirma o que houve.
          Sumir com o cartão faria o acervo mentir sobre o próprio tamanho: a
          linha existe, e a ausência é informação sobre os BYTES, não sobre ela.
        */
        <div className="flex aspect-[4/3] w-full flex-col items-center justify-center gap-1 bg-sunken px-3 text-center">
          <span className="text-xs font-medium text-secondary">
            {t.armazenamento.ativos.semBytes}
          </span>
          <code className="font-mono text-[11px] text-tertiary">
            {hashCurto(ativo.sha256)}
          </code>
        </div>
      ) : (
        <img
          src={bytesDoAtivo(ativo.sha256)}
          alt={t.armazenamento.ativos.miniaturaAlt(
            ativo.source ?? hashCurto(ativo.sha256)
          )}
          loading="lazy"
          onError={() => setSemBytes(true)}
          className="aspect-[4/3] w-full bg-sunken object-contain"
        />
      )}

      <div className="min-w-0 space-y-2 p-4">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <span className="tabular text-sm font-semibold text-primary">
            {t.armazenamento.ativos.dimensoes(ativo.width, ativo.height)}
          </span>
          <span className="tabular text-xs text-secondary">
            {pesoDoAtivo(ativo.bytes)}
          </span>
        </div>

        <p
          className="min-w-0 truncate text-xs text-secondary"
          title={ativo.source ?? undefined}
        >
          {ativo.source ?? AUSENTE}
        </p>

        <div className="flex min-w-0 items-center justify-between gap-2 border-t border-default pt-2">
          {/* Doze caracteres na tela, os 64 no `title` — `DESIGN.md` §4. */}
          <div className="min-w-0" title={ativo.sha256}>
            <p className="text-2xs font-semibold uppercase tracking-wide text-tertiary">
              {t.armazenamento.ativos.digest}
            </p>
            <Hash value={hashCurto(ativo.sha256)} className="select-all" />
          </div>
          <IconButton
            size="sm"
            icon={<CopyIcon size={14} />}
            aria-label={t.armazenamento.ativos.copiar}
            title={ativo.sha256}
            onClick={copiar}
          />
        </div>

        <Catalogar sha={ativo.sha256} />
      </div>
    </DataCard>
  );
}

/** A caixa de envio: arrastar-e-soltar E seletor de arquivo. */
function Envio({ aoTerminar }: { aoTerminar: () => void }) {
  const t = useT();
  const [arrastando, setArrastando] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const campo = useRef<HTMLInputElement | null>(null);

  async function enviarTodos(arquivos: File[]) {
    if (arquivos.length === 0 || enviando) return;
    setEnviando(true);
    let entrou = false;
    /*
      UM DE CADA VEZ, e não `Promise.all`.

      Cada envio é o arquivo inteiro subindo, e disparar vinte em paralelo
      compete pela mesma banda: todos ficam lentos e o primeiro erro chega
      depois de o navegador já ter mandado os outros dezenove. Em série, quem
      falha falha sozinho e a mensagem chega junto do arquivo que a causou.
    */
    for (const arquivo of arquivos) {
      try {
        const { ativo, novo } = await assetsApi.enviar(arquivo);
        entrou = true;
        const nome = ativo.source ?? arquivo.name;
        if (novo) toast.success(t.armazenamento.ativos.enviado(nome));
        else toast.info(t.armazenamento.ativos.jaExistia(nome));
      } catch (err) {
        const recusa = err instanceof RecusaDeEnvio ? err : null;
        const cabeca =
          recusa?.motivo === "grande"
            ? t.armazenamento.ativos.erroGrande(arquivo.name)
            : recusa?.motivo === "conteudo"
              ? t.armazenamento.ativos.erroConteudo(arquivo.name)
              : t.armazenamento.ativos.erroEnvio(arquivo.name);
        // A frase da tela E a mensagem do servidor. A primeira diz o que
        // fazer; a segunda traz o limite exato, que só o servidor conhece.
        toast.error(`${cabeca} ${(err as Error).message}`);
      }
    }
    setEnviando(false);
    if (entrou) aoTerminar();
  }

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setArrastando(true);
      }}
      onDragLeave={() => setArrastando(false)}
      onDrop={(e) => {
        e.preventDefault();
        setArrastando(false);
        void enviarTodos(Array.from(e.dataTransfer.files));
      }}
      className={`rounded-2xl border-2 border-dashed p-6 text-center transition-colors duration-200 ${
        arrastando ? "border-accent bg-accent-soft" : "border-default bg-sunken"
      }`}
    >
      <div className="flex flex-col items-center gap-3">
        <p className="text-sm font-semibold text-primary">
          {t.armazenamento.ativos.soltar}
        </p>
        <p className="max-w-md text-xs leading-relaxed text-secondary">
          {t.armazenamento.ativos.soltarDica}
        </p>

        {/*
          O `<input>` fica escondido e o botão o aciona: arrastar não é uma
          alternativa a escolher arquivo, é um atalho para quem tem o mouse
          sobre a pasta. Quem navega por teclado precisa do seletor, e um
          `<input type="file">` estilizado é a única forma de tê-lo.
        */}
        <input
          ref={campo}
          type="file"
          multiple
          accept="image/jpeg,image/png"
          className="sr-only"
          aria-label={t.armazenamento.ativos.escolherAria}
          onChange={(e) => {
            void enviarTodos(Array.from(e.target.files ?? []));
            // Zera para que escolher O MESMO arquivo de novo dispare o evento.
            e.target.value = "";
          }}
        />
        <ActionButton
          size="md"
          loading={enviando}
          onClick={() => campo.current?.click()}
        >
          {enviando
            ? t.armazenamento.ativos.enviando
            : t.armazenamento.ativos.escolher}
        </ActionButton>
      </div>
    </div>
  );
}

export function AssetsPage() {
  const t = useT();
  const recurso = useResource(
    () => assetsApi.listar({ limite: POR_PAGINA }),
    []
  );

  const [extras, setExtras] = useState<{
    itens: Ativo[];
    cursor: string | null;
  } | null>(null);
  const [buscandoMais, setBuscandoMais] = useState(false);

  const primeiraPagina = recurso.status === "ready" ? recurso.data.assets : [];
  const ativos = extras ? [...primeiraPagina, ...extras.itens] : primeiraPagina;
  const cursor = extras
    ? extras.cursor
    : recurso.status === "ready"
      ? recurso.data.next_cursor
      : null;

  function recarregar() {
    setExtras(null);
    if (recurso.status === "ready") recurso.refresh();
  }

  async function carregarMais() {
    if (!cursor || buscandoMais) return;
    setBuscandoMais(true);
    try {
      const pagina = await assetsApi.listar({
        limite: POR_PAGINA,
        desde: cursor,
      });
      setExtras({
        itens: [...(extras?.itens ?? []), ...pagina.assets],
        cursor: pagina.next_cursor,
      });
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBuscandoMais(false);
    }
  }

  return (
    <PageContainer maxWidth="wide">
      <PageHeader
        eyebrow={t.armazenamento.ativos.secao}
        /*
          O caminho de volta, porque o acervo saiu da barra lateral.

          Ele entra por Conversations — as imagens do acervo são as que
          apareceram nas conversas —, e uma tela sem item de menu e sem "Back" é
          um beco: quem chega só sai pelo botão do navegador.
        */
        backTo="/conversations"
        backLabel={t.armazenamento.conversas.titulo}
        title={t.armazenamento.ativos.titulo}
        description={t.armazenamento.ativos.descricao}
        meta={
          recurso.status === "ready" && ativos.length > 0 ? (
            <span className="tabular text-xs text-secondary">
              {t.armazenamento.ativos.noAcervo(contagem(ativos.length))}
            </span>
          ) : undefined
        }
      />

      {/*
        O envio fica ACIMA da grade, e aparece mesmo com o acervo vazio: é a
        única ação da tela, e escondê-la atrás de um estado vazio faria a
        primeira visita não ter o que fazer.
      */}
      <Envio aoTerminar={recarregar} />

      {recurso.status === "loading" && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="space-y-2" aria-hidden="true">
              <Skeleton className="aspect-[4/3] w-full rounded-2xl" />
              <Skeleton className="h-4 w-24" />
              <Skeleton className="h-3 w-32" />
            </div>
          ))}
        </div>
      )}

      {recurso.status === "error" && (
        <div className="space-y-4">
          <ErrorState
            error={recurso.error}
            retry={recurso.retry}
            title={t.armazenamento.ativos.erroListar}
          />
          <p className="text-sm text-secondary">
            {t.armazenamento.comum.indisponivelDica}{" "}
            <Link
              to="/store"
              className="font-medium text-accent hover:underline"
            >
              {t.armazenamento.comum.irParaArmazenamento}
            </Link>
          </p>
        </div>
      )}

      {recurso.status === "ready" &&
        (ativos.length === 0 ? (
          <EmptyState
            icon={<FileIcon size={24} strokeWidth={1.75} />}
            title={t.armazenamento.ativos.vazioTitulo}
            description={t.armazenamento.ativos.vazioDescricao}
          />
        ) : (
          <div className="space-y-4">
            <div className="anim-stagger grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              {ativos.map((a) => (
                <CartaoDeAtivo key={a.sha256} ativo={a} />
              ))}
            </div>

            {cursor && (
              <div className="flex justify-center">
                <ActionButton
                  variant="outline"
                  size="sm"
                  loading={buscandoMais}
                  onClick={() => void carregarMais()}
                >
                  {t.armazenamento.comum.carregarMais}
                </ActionButton>
              </div>
            )}
          </div>
        ))}
    </PageContainer>
  );
}

export default AssetsPage;
