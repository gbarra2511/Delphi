import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { conversationsApi, type Conversa, type TipoDeConversa } from "./api";
import { useResource } from "../../shared/lib/useResource";
import { dataHora } from "../../shared/lib/format";
import {
  ActionButton,
  ArenaIcon,
  DataCard,
  Dialogo,
  EmptyState,
  ErrorState,
  FileIcon,
  IconButton,
  MessageIcon,
  MidiasDaResposta,
  PageContainer,
  PageHeader,
  RelayIcon,
  SaveIcon,
  SegmentedControl,
  Skeleton,
  StatusBadge,
  TrashIcon,
  XIcon,
} from "../../shared/ui";
import { useT, type Dicionario } from "../../shared/i18n";

/**
 * As conversas gravadas — o arquétipo de listagem desta plataforma.
 *
 * ## O título nulo é uma AFIRMAÇÃO
 *
 * `title === null` significa que ninguém nomeou a conversa, e a tela não
 * inventa um nome. Ela mostra a identificação provisória que o dado sustenta —
 * o tipo e a contagem de turnos — com peso tipográfico MENOR que o de um título
 * de verdade. Um provisório com o mesmo peso do nome real ensinaria que a
 * conversa já se chama assim, e renomear pareceria editar o que a pessoa
 * escreveu.
 *
 * ## O cursor é opaco, e é por isso que a paginação acumula
 *
 * `next_cursor` carrega instante e id juntos. A tela devolve o valor inteiro e
 * nunca o remonta: foi por presumir que era só o instante que a primeira versão
 * do servidor perdia itens que compartilhavam o segundo.
 *
 * ## Mutação recarrega, e não corrige a lista por dentro
 *
 * Arquivar com o filtro em "só ativas" tira o item de vista; desarquivar
 * devolve. Reproduzir essa regra no cliente criaria uma SEGUNDA verdade sobre o
 * que o filtro mostra, que divergiria da do servidor no dia em que uma das duas
 * mudasse. O preço é perder as páginas já carregadas, e ele é pequeno: mutação
 * aqui é rara e a lista é cronológica.
 */

/** Quantas conversas por página. O teto do servidor é 200. */
const POR_PAGINA = 50;

type Filtro = "todas" | TipoDeConversa;

/** O que identifica a conversa quando ninguém a nomeou. */
function IdentificacaoProvisoria({
  conversa,
  t,
}: {
  conversa: Conversa;
  t: Dicionario;
}) {
  const tipo =
    conversa.kind === "arena"
      ? t.armazenamento.conversas.arena
      : t.armazenamento.conversas.relay;
  /*
    Continua sendo o `h2` do cartão — a estrutura de cabeçalhos não pode
    depender de a conversa ter sido nomeada —, mas com PESO menor. É a
    diferença que diz "isto não é o nome dela".
  */
  return (
    <h2
      className="min-w-0 truncate text-lg font-normal text-tertiary"
      title={t.armazenamento.conversas.semNomeDica}
    >
      {t.armazenamento.conversas.semNome(tipo, conversa.turns)}
    </h2>
  );
}

/** Os turnos gravados, lidos sob demanda — a rota `/turns` do contrato. */
function Turnos({ id }: { id: string }) {
  const t = useT();
  const recurso = useResource(() => conversationsApi.turnos(id), [id]);

  if (recurso.status === "loading") {
    return (
      <div className="space-y-4" aria-hidden="true">
        {[0, 1].map((i) => (
          <div key={i} className="space-y-2">
            <Skeleton className="h-3 w-20" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-16 w-full rounded-lg" />
          </div>
        ))}
      </div>
    );
  }

  if (recurso.status === "error") {
    return (
      <ErrorState
        error={recurso.error}
        retry={recurso.retry}
        title={t.armazenamento.conversas.erroTurnos}
      />
    );
  }

  if (recurso.data.turns.length === 0) {
    return (
      <EmptyState
        icon={<MessageIcon size={22} strokeWidth={1.75} />}
        title={t.armazenamento.conversas.turnosVazio}
      />
    );
  }

  return (
    <ol className="space-y-6">
      {recurso.data.turns.map((turno) => (
        <li key={turno.ordinal} className="min-w-0 space-y-3">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <h3 className="text-sm font-semibold text-primary">
              {t.armazenamento.conversas.turnoOrdinal(turno.ordinal)}
            </h3>
            <span className="text-2xs text-tertiary">
              {dataHora(turno.created_at)}
            </span>
            {turno.delivered_by && (
              <span className="text-2xs text-tertiary">
                {t.armazenamento.conversas.entreguePor}:{" "}
                <span className="mono">{turno.delivered_by}</span>
              </span>
            )}
          </div>

          <p className="min-w-0 whitespace-pre-wrap break-words text-sm leading-relaxed text-primary">
            {turno.question}
          </p>

          <div className="space-y-3">
            {turno.answers.map((resposta, i) => (
              <div
                key={`${resposta.role}-${i}`}
                className="min-w-0 space-y-1.5 border-l border-default pl-4"
              >
                <p className="mono text-2xs uppercase tracking-wide text-tertiary">
                  {resposta.model ?? resposta.role}
                </p>
                {resposta.error && (
                  <StatusBadge status="degradado" size="sm">
                    {t.armazenamento.conversas.erroNaResposta}
                  </StatusBadge>
                )}
                <p className="min-w-0 whitespace-pre-wrap break-words text-sm leading-relaxed text-secondary">
                  {resposta.text}
                </p>
                {/*
                  Aqui os digests vêm GRAVADOS, e não derivados do rastro como
                  na Arena e no Roteamento: esta tela lê o turno que já está no
                  store, e `assets` é exatamente o que aquela resposta mostrou.
                  Derivar de novo a partir de `tool_calls` produziria o mesmo
                  valor hoje e passaria a divergir no dia em que um turno for
                  importado sem rastro — e a versão gravada é a auditável.
                */}
                <MidiasDaResposta digests={resposta.assets} />
              </div>
            ))}
          </div>
        </li>
      ))}
    </ol>
  );
}

function CartaoDeConversa({
  conversa,
  aoMudar,
  aoPedirApagar,
}: {
  conversa: Conversa;
  aoMudar: () => void;
  aoPedirApagar: () => void;
}) {
  const t = useT();
  const [editando, setEditando] = useState(false);
  const [rascunho, setRascunho] = useState(conversa.title ?? "");
  const [ocupado, setOcupado] = useState(false);
  const [vendoTurnos, setVendoTurnos] = useState(false);

  const arquivada = conversa.archived_at !== null;
  const Glifo = conversa.kind === "arena" ? ArenaIcon : RelayIcon;

  async function salvarTitulo() {
    if (ocupado) return;
    setOcupado(true);
    try {
      // Campo vazio LIMPA — é a regra do store, e mandar `null` em vez de `""`
      // deixa isso dito na chamada em vez de depender de o servidor normalizar.
      await conversationsApi.renomear(conversa.id, rascunho.trim() || null);
      setEditando(false);
      toast.success(t.armazenamento.conversas.renomeou);
      aoMudar();
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setOcupado(false);
    }
  }

  async function alternarArquivo() {
    if (ocupado) return;
    setOcupado(true);
    try {
      if (arquivada) await conversationsApi.desarquivar(conversa.id);
      else await conversationsApi.arquivar(conversa.id);
      aoMudar();
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setOcupado(false);
    }
  }

  return (
    <DataCard padding="md" className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="flex min-w-0 flex-1 items-start gap-3">
          <Glifo
            size={17}
            className="mt-1 flex-none text-tertiary"
            aria-hidden="true"
          />

          {editando ? (
            <div className="min-w-0 flex-1 space-y-1.5">
              <div className="flex min-w-0 items-center gap-2">
                <input
                  value={rascunho}
                  autoFocus
                  spellCheck={false}
                  onChange={(e) => setRascunho(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") void salvarTitulo();
                    if (e.key === "Escape") setEditando(false);
                  }}
                  aria-label={t.armazenamento.conversas.campoTitulo}
                  placeholder={t.armazenamento.conversas.campoTitulo}
                  className="min-w-0 flex-1 rounded-lg border border-default bg-page px-3 py-1.5 text-sm text-primary placeholder:text-tertiary"
                />
                <IconButton
                  icon={<SaveIcon size={15} />}
                  aria-label={t.armazenamento.conversas.salvarTitulo}
                  disabled={ocupado}
                  onClick={() => void salvarTitulo()}
                />
                <IconButton
                  icon={<XIcon size={15} />}
                  aria-label={t.comum.cancelar}
                  onClick={() => setEditando(false)}
                />
              </div>
              <p className="text-2xs text-tertiary">
                {t.armazenamento.conversas.limparTitulo}
              </p>
            </div>
          ) : (
            <div className="min-w-0 flex-1 space-y-1">
              <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
                {conversa.title ? (
                  <h2 className="min-w-0 truncate text-lg font-semibold text-primary">
                    {conversa.title}
                  </h2>
                ) : (
                  <IdentificacaoProvisoria conversa={conversa} t={t} />
                )}
                {arquivada && (
                  <StatusBadge status="inconclusivo" size="sm">
                    {t.armazenamento.conversas.arquivada}
                  </StatusBadge>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-secondary">
                <span className="tabular">
                  {t.armazenamento.conversas.turnos(conversa.turns)}
                </span>
                <span>{dataHora(conversa.updated_at)}</span>
                {conversa.profile && (
                  <span className="mono text-2xs text-tertiary">
                    {conversa.profile}
                  </span>
                )}
              </div>
            </div>
          )}
        </div>

        <div className="flex flex-none flex-wrap items-center gap-2">
          <ActionButton
            variant="outline"
            size="sm"
            onClick={() => setVendoTurnos(true)}
          >
            {t.armazenamento.conversas.verTurnos}
          </ActionButton>
          {!editando && (
            <ActionButton
              variant="ghost"
              size="sm"
              onClick={() => {
                setRascunho(conversa.title ?? "");
                setEditando(true);
              }}
            >
              {t.armazenamento.conversas.renomear}
            </ActionButton>
          )}
          <ActionButton
            variant="ghost"
            size="sm"
            disabled={ocupado}
            onClick={() => void alternarArquivo()}
          >
            {arquivada
              ? t.armazenamento.conversas.desarquivar
              : t.armazenamento.conversas.arquivar}
          </ActionButton>
          <IconButton
            icon={<TrashIcon size={15} />}
            aria-label={t.armazenamento.conversas.apagar}
            onClick={aoPedirApagar}
          />
        </div>
      </div>

      <Dialogo
        aberto={vendoTurnos}
        aoFechar={() => setVendoTurnos(false)}
        titulo={conversa.title ?? t.armazenamento.conversas.turnosTitulo}
        descricao={t.armazenamento.conversas.turnos(conversa.turns)}
        largura="lg"
      >
        <Turnos id={conversa.id} />
      </Dialogo>
    </DataCard>
  );
}

export function ConversationsPage() {
  const t = useT();
  const navegar = useNavigate();
  const [filtro, setFiltro] = useState<Filtro>("todas");
  const [comArquivadas, setComArquivadas] = useState(false);

  const recurso = useResource(
    () =>
      conversationsApi.listar({
        kind: filtro === "todas" ? null : filtro,
        incluirArquivadas: comArquivadas,
        limite: POR_PAGINA,
      }),
    [filtro, comArquivadas]
  );

  /*
    As páginas seguintes, e a CHAVE do filtro que as produziu.

    Sem a chave, trocar de filtro deixaria as páginas antigas na tela até a
    primeira voltar — a lista mostraria arena e relay misturados por um instante
    e ninguém saberia por quê. Comparar a chave é mais barato e mais honesto que
    um efeito que limpa: não há janela em que o estado esteja errado.
  */
  const chave = `${filtro}:${comArquivadas}`;
  const [extras, setExtras] = useState<{
    chave: string;
    itens: Conversa[];
    cursor: string | null;
  } | null>(null);
  const [buscandoMais, setBuscandoMais] = useState(false);
  const [aApagar, setAApagar] = useState<Conversa | null>(null);
  const [apagando, setApagando] = useState(false);

  const acumuladas = extras?.chave === chave ? extras : null;
  const primeiraPagina =
    recurso.status === "ready" ? recurso.data.conversations : [];
  const conversas = acumuladas
    ? [...primeiraPagina, ...acumuladas.itens]
    : primeiraPagina;
  const cursor = acumuladas
    ? acumuladas.cursor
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
      const pagina = await conversationsApi.listar({
        kind: filtro === "todas" ? null : filtro,
        incluirArquivadas: comArquivadas,
        limite: POR_PAGINA,
        desde: cursor,
      });
      setExtras({
        chave,
        itens: [...(acumuladas?.itens ?? []), ...pagina.conversations],
        cursor: pagina.next_cursor,
      });
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBuscandoMais(false);
    }
  }

  async function apagar() {
    if (!aApagar || apagando) return;
    setApagando(true);
    try {
      await conversationsApi.apagar(aApagar.id);
      toast.success(t.armazenamento.conversas.apagou);
      setAApagar(null);
      recarregar();
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setApagando(false);
    }
  }

  return (
    <PageContainer maxWidth="wide">
      <PageHeader
        eyebrow={t.armazenamento.conversas.secao}
        title={t.armazenamento.conversas.titulo}
        description={t.armazenamento.conversas.descricao}
        /*
          O ACERVO DE IMAGENS ENTRA POR AQUI, e não mais pela barra lateral.

          "Assets" sozinho num menu não diz de que acervo se trata — e a
          resposta é a que esta tela dá de graça: são as imagens que apareceram
          nestas conversas. O mesmo rótulo, dito daqui, deixa de ser adivinhação.
        */
        actions={
          <ActionButton
            variant="outline"
            size="sm"
            title={t.armazenamento.conversas.ativosDica}
            icon={<FileIcon size={14} />}
            onClick={() => navegar("/assets")}
          >
            {t.nav.ativos}
          </ActionButton>
        }
        meta={
          <>
            <SegmentedControl
              ariaLabel={t.armazenamento.conversas.filtroAria}
              value={filtro}
              onChange={(v) => setFiltro(v as Filtro)}
              options={[
                { value: "todas", label: t.armazenamento.conversas.todas },
                { value: "arena", label: t.armazenamento.conversas.arena },
                { value: "relay", label: t.armazenamento.conversas.relay },
              ]}
            />
            <SegmentedControl
              ariaLabel={t.armazenamento.conversas.arquivadasAria}
              value={comArquivadas ? "com" : "sem"}
              onChange={(v) => setComArquivadas(v === "com")}
              options={[
                { value: "sem", label: t.armazenamento.conversas.soAtivas },
                {
                  value: "com",
                  label: t.armazenamento.conversas.comArquivadas,
                },
              ]}
            />
          </>
        }
      />

      {recurso.status === "loading" && (
        <div className="space-y-3">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-24 rounded-2xl" />
          ))}
        </div>
      )}

      {recurso.status === "error" && (
        <div className="space-y-4">
          <ErrorState
            error={recurso.error}
            retry={recurso.retry}
            title={t.armazenamento.conversas.erroListar}
          />
          {/*
            O CAMINHO PARA O ARMAZENAMENTO, e não só a mensagem.

            O modo de falha mais provável desta tela é o store indisponível — o
            servidor responde 503 dizendo que o Postgres configurado não atende.
            Quem lê isso precisa de um lugar para ir, e o lugar é a tela que
            ensina a configurar.
          */}
          <p className="text-sm text-secondary">
            {t.armazenamento.comum.indisponivelDica}{" "}
            <Link
              to="/config/storage"
              className="font-medium text-accent hover:underline"
            >
              {t.armazenamento.comum.irParaArmazenamento}
            </Link>
          </p>
        </div>
      )}

      {recurso.status === "ready" &&
        (conversas.length === 0 ? (
          filtro === "todas" && !comArquivadas ? (
            <EmptyState
              icon={<MessageIcon size={24} strokeWidth={1.75} />}
              title={t.armazenamento.conversas.vazioTitulo}
              description={t.armazenamento.conversas.vazioDescricao}
            >
              <div className="flex flex-wrap items-center justify-center gap-2">
                <ActionButton
                  variant="outline"
                  size="sm"
                  onClick={() => navegar("/arena")}
                >
                  {t.nav.arena}
                </ActionButton>
                {/* `/routing` — o endereço do roteador ao vivo desde que
                    "Relay" e "Routing" viraram um item só. */}
                <ActionButton
                  variant="outline"
                  size="sm"
                  onClick={() => navegar("/routing")}
                >
                  {t.nav.relay}
                </ActionButton>
              </div>
            </EmptyState>
          ) : (
            <EmptyState
              icon={<MessageIcon size={24} strokeWidth={1.75} />}
              title={t.armazenamento.conversas.vazioFiltroTitulo}
              description={t.armazenamento.conversas.vazioFiltroDescricao}
            >
              <ActionButton
                variant="outline"
                size="sm"
                onClick={() => {
                  setFiltro("todas");
                  setComArquivadas(true);
                }}
              >
                {t.armazenamento.conversas.todas}
              </ActionButton>
            </EmptyState>
          )
        ) : (
          <div className="space-y-4">
            <div className="anim-stagger space-y-3">
              {conversas.map((c) => (
                <CartaoDeConversa
                  key={c.id}
                  conversa={c}
                  aoMudar={recarregar}
                  aoPedirApagar={() => setAApagar(c)}
                />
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

      <Dialogo
        aberto={aApagar !== null}
        aoFechar={() => setAApagar(null)}
        titulo={t.armazenamento.conversas.apagarTitulo}
        descricao={t.armazenamento.conversas.apagarDescricao}
        rodape={
          <>
            <ActionButton
              variant="ghost"
              size="md"
              onClick={() => setAApagar(null)}
            >
              {t.comum.cancelar}
            </ActionButton>
            <ActionButton
              variant="danger"
              size="md"
              icon={<TrashIcon size={15} />}
              loading={apagando}
              onClick={() => void apagar()}
            >
              {t.armazenamento.conversas.apagarConfirmar}
            </ActionButton>
          </>
        }
      >
        <div className="space-y-2">
          <p className="text-sm leading-relaxed text-secondary">
            {t.armazenamento.conversas.apagarAlternativa}
          </p>
          {aApagar && (
            <p className="mono min-w-0 break-words text-2xs text-tertiary">
              {aApagar.id}
            </p>
          )}
        </div>
      </Dialogo>
    </PageContainer>
  );
}

export default ConversationsPage;
