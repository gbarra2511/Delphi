import { useState, type ReactNode } from "react";
import { toast } from "sonner";
import { serve, storeApi, temPendencia, type Armazenamento } from "./api";
import { useResource } from "../../shared/lib/useResource";
import { contagem } from "../../shared/lib/format";
import {
  ActionButton,
  AlertTriangleIcon,
  Comando,
  DataCard,
  DiskIcon,
  ErrorState,
  KeyValue,
  PageContainer,
  PageHeader,
  Secao,
  Skeleton,
  StatusBadge,
  TrashIcon,
  type Status,
} from "../../shared/ui";
import { useT, type Dicionario } from "../../shared/i18n";

/**
 * O armazenamento, e a razão de esta tela existir está no README.
 *
 * O servidor passou a subir com ambiente incompleto porque **a tela que ensina
 * a configurar só existe dentro do servidor** — a ferramenta exigia o problema
 * resolvido antes de ajudar a resolvê-lo. Um banco configurável só por variável
 * de ambiente repetiria exatamente esse erro.
 *
 * ## `filesystem` NÃO é falha, e a tela não empurra Postgres
 *
 * O README promete que `uv sync && uv run delphi` basta, e com o backend em
 * disco a promessa continua exata. Então o modo disco aparece como o que é —
 * modo suportado, selo acromático, sem aviso nenhum — e a seção de conectar é
 * declaradamente opcional, com o caso de uso escrito ("teste massivo, anotação
 * concorrente"). Pintar `filesystem` de âmbar ensinaria que há algo a
 * consertar, e não há.
 *
 * Isso também é a primeira lei do `DESIGN.md`: cor é estado epistêmico. Verde
 * significa "o intervalo exclui o nulo" e nada mais, então `ready` não é verde;
 * âmbar significa "o instrumento está degradado", que é o que a SOMBRA é, e não
 * o que um banco conectado é.
 *
 * ## A tela não executa Docker (`SUP-005`)
 *
 * `compose_command` vem pronto do servidor e é mostrado para copiar. Um servidor
 * que roda comando de shell a pedido do navegador é outra classe de problema, e
 * não é a que esta tela resolve.
 *
 * ## O aviso do `SUP-006` é PRÉVIO
 *
 * A contagem em disco chega junto do estado, e não numa rota separada, justamente
 * para poder ser mostrada ANTES do clique. Depois da troca o store em disco não
 * está mais montado e o número seria impossível de obter — e um aviso depois do
 * fato não é aviso, é justificativa.
 */

/** Como cada estado se chama e de que cor ele é — ver a nota do módulo. */
function leitura(
  estado: Armazenamento,
  t: Dicionario
): { rotulo: string; status: Status } {
  const b = t.armazenamento.banco;
  switch (estado.state) {
    case "filesystem":
      return { rotulo: b.disco, status: "dado" };
    case "ready":
      return { rotulo: b.postgres, status: "dado" };
    case "connecting":
      return { rotulo: b.conectando, status: "inconclusivo" };
    case "migrating":
      return { rotulo: b.migrando, status: "inconclusivo" };
    case "unavailable":
      return { rotulo: b.indisponivel, status: "invalido" };
    case "migration_failed":
      return { rotulo: b.migracaoFalhou, status: "invalido" };
    case "incompatible_schema":
      return { rotulo: b.schemaIncompativel, status: "invalido" };
    default:
      return { rotulo: b.desligado, status: "invalido" };
  }
}

/** Um bloco de alerta com rótulo — cor nunca é o único canal. */
function Aviso({
  tom,
  titulo,
  children,
}: {
  tom: "degradado" | "dado";
  titulo: string;
  children: ReactNode;
}) {
  const classes =
    tom === "degradado"
      ? "border-degraded-border bg-degraded-bg text-degraded-fg"
      : "border-datum-border bg-datum-bg text-datum-fg";
  return (
    <div className={`rounded-lg border p-4 ${classes}`}>
      <div className="flex items-start gap-3">
        <AlertTriangleIcon size={17} className="mt-0.5 flex-none" />
        <div className="min-w-0 space-y-1">
          <h3 className="text-sm font-semibold">{titulo}</h3>
          <div className="max-w-[66ch] text-sm leading-relaxed opacity-90">
            {children}
          </div>
        </div>
      </div>
    </div>
  );
}

export function StorePage() {
  const t = useT();
  const b = t.armazenamento.banco;
  const recurso = useResource(() => storeApi.ler(), []);

  /*
    O estado que as mutações devolvem ganha do que o `useResource` trouxe.

    Conectar, migrar e desconectar respondem com o estado NOVO — o mesmo objeto
    de `GET /api/store`. Recarregar em vez de usar a resposta faria a tela dar
    um segundo pedido para saber o que a primeira resposta já dizia, e abriria
    uma janela em que ela mostra o estado antigo.
  */
  const [aplicado, setAplicado] = useState<Armazenamento | null>(null);
  const [url, setUrl] = useState("");
  const [persistir, setPersistir] = useState(true);
  const [ocupado, setOcupado] = useState(false);

  const estado = aplicado ?? (recurso.status === "ready" ? recurso.data : null);

  const cabecalho = (
    <PageHeader eyebrow={b.secao} title={b.titulo} description={b.descricao} />
  );

  if (recurso.status === "loading") {
    return (
      <PageContainer maxWidth="prose">
        {cabecalho}
        <Skeleton className="h-44 rounded-2xl" />
        <Skeleton className="h-56 rounded-2xl" />
        <Skeleton className="h-32 rounded-2xl" />
      </PageContainer>
    );
  }

  if (recurso.status === "error" || estado === null) {
    return (
      <PageContainer maxWidth="prose">
        {cabecalho}
        <ErrorState
          error={
            recurso.status === "error" ? recurso.error : new Error(b.erroLer)
          }
          retry={recurso.status === "error" ? recurso.retry : () => {}}
          title={b.erroLer}
        />
      </PageContainer>
    );
  }

  const { rotulo, status } = leitura(estado, t);
  const emDisco = estado.state === "filesystem";
  const desligado = estado.state === "disabled";
  const pendencia = temPendencia(estado);
  const emDiscoAgora = estado.on_disk_conversations;

  async function conectar() {
    const limpa = url.trim();
    if (!limpa || ocupado) return;
    setOcupado(true);
    try {
      const novo = await storeApi.conectar(limpa, persistir);
      setAplicado(novo);
      // O campo esvazia SEMPRE. Deixar a URL ali a mantém no DOM e numa captura
      // de tela, com a senha dentro, e sem ganho nenhum: ela já está aplicada.
      setUrl("");
      toast.success(b.conectou);
      if (novo.warning) toast.info(novo.warning);
    } catch (err) {
      toast.error(`${b.erroConectar} ${(err as Error).message}`);
    } finally {
      setOcupado(false);
    }
  }

  async function desconectar() {
    if (ocupado) return;
    setOcupado(true);
    try {
      setAplicado(await storeApi.desconectar());
      toast.success(b.desconectou);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setOcupado(false);
    }
  }

  async function migrar() {
    if (ocupado) return;
    setOcupado(true);
    try {
      setAplicado(await storeApi.migrar());
      toast.success(b.migrou);
    } catch (err) {
      toast.error(`${b.erroMigrar} ${(err as Error).message}`);
    } finally {
      setOcupado(false);
    }
  }

  return (
    <PageContainer maxWidth="prose">
      {cabecalho}

      {/*
        O MODO É O ELEMENTO DOMINANTE da tela.

        A pergunta que traz alguém aqui é "o que estou usando agora?", e ela é
        respondida em texto grande, acromático, com o selo ao lado dizendo a
        mesma coisa por escrito — cor acompanha rótulo, nunca o substitui.
      */}
      <DataCard padding="lg" className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <div className="min-w-0 space-y-1">
            <p className="text-xs font-semibold uppercase tracking-wide text-secondary">
              {b.modo}
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <h2 className="text-2xl font-semibold tracking-tight text-primary">
                {rotulo}
              </h2>
              <StatusBadge status={status} size="sm">
                {serve(estado) ? b.atende : b.naoAtende}
              </StatusBadge>
            </div>
          </div>
          <DiskIcon
            size={26}
            strokeWidth={1.5}
            className="flex-none text-tertiary"
            aria-hidden="true"
          />
        </div>

        {emDisco && (
          <p className="max-w-[66ch] text-sm leading-relaxed text-secondary">
            {b.discoDica}
          </p>
        )}

        {estado.reason && (
          <p className="max-w-[66ch] text-sm leading-relaxed text-secondary">
            {estado.reason}
          </p>
        )}

        {!emDisco && !desligado && (
          <div className="grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2">
            {estado.url && (
              <KeyValue label={b.conectadoA} className="sm:col-span-2">
                <span className="mono break-all">{estado.url}</span>
                <span className="mt-1 block text-2xs text-tertiary">
                  {b.senhaMascarada}
                </span>
              </KeyValue>
            )}

            <KeyValue label={b.versao}>
              <span className="tabular">
                {contagem(estado.current_version)} /{" "}
                {contagem(estado.latest_version)}
              </span>
              <span className="mt-1 block text-2xs text-tertiary">
                {b.versaoDica}
              </span>
            </KeyValue>

            {estado.source && (
              <KeyValue label={b.origem}>
                {estado.source === "shell" ? b.origemShell : b.origemArquivo}
                <span className="mt-1 block text-2xs text-tertiary">
                  {estado.source === "shell"
                    ? b.origemShellDica
                    : b.origemArquivoDica}
                </span>
              </KeyValue>
            )}
          </div>
        )}

        {pendencia && (
          <div className="flex flex-wrap items-center gap-3 border-t border-default pt-4">
            <StatusBadge status="degradado" size="sm">
              {b.migracaoPendente}
            </StatusBadge>
            <ActionButton
              size="sm"
              loading={ocupado}
              onClick={() => void migrar()}
            >
              {b.migrar}
            </ActionButton>
          </div>
        )}
      </DataCard>

      {/*
        A SOMBRA, e por que ela é âmbar.

        Há um `export DELPHI_DATABASE_URL` ativo que a URL salva substituiu. Sem
        este aviso a pessoa passa a tarde mudando a variável e vendo a tela não
        mudar — e concluindo que a plataforma ignora o ambiente, que é meia
        verdade da pior espécie.
      */}
      {estado.shadowing && (
        <Aviso tom="degradado" titulo={b.sombraTitulo}>
          {b.sombraTexto}
        </Aviso>
      )}

      <Secao titulo={b.conectarTitulo} descricao={b.conectarDescricao}>
        <div className="space-y-4">
          {/*
            O AVISO VEM ANTES DO BOTÃO (`SUP-006`), e não depois do clique.

            Ligar o banco com quarenta conversas gravadas deixa as quarenta
            invisíveis. Elas continuam em disco, intactas — o que muda é de onde
            o Delphi lê. Trocar em silêncio seria a mesma split-brain que o
            backend recusa, causada pela interface.
          */}
          {emDiscoAgora !== null && emDiscoAgora > 0 && (
            <Aviso tom="dado" titulo={b.avisoTitulo}>
              <p>
                {b.avisoConversas(
                  contagem(emDiscoAgora),
                  estado.on_disk_at_least
                )}
              </p>
              <p className="mt-1">{b.avisoIntactas}</p>
            </Aviso>
          )}

          {desligado ? (
            <p className="max-w-[66ch] text-sm leading-relaxed text-secondary">
              {b.desligadoDica}
            </p>
          ) : (
            <div className="space-y-3">
              <label className="block">
                <span className="mb-1.5 block text-xs font-medium text-secondary">
                  {b.campoUrl}
                </span>
                {/*
                  `type="password"` porque a URL CARREGA A SENHA, e `SUP-001`
                  diz que ela não aparece em tela nenhuma, em estado nenhum —
                  inclusive digitada. `autoComplete="off"` impede que o
                  navegador ofereça guardá-la, o que criaria uma terceira cópia
                  que ninguém controla.
                */}
                <input
                  type="password"
                  autoComplete="off"
                  spellCheck={false}
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") void conectar();
                  }}
                  placeholder={b.campoUrlPlaceholder}
                  aria-label={b.campoUrlAria}
                  className="mono w-full rounded-lg border border-default bg-page px-3 py-2 text-sm text-primary placeholder:text-tertiary"
                />
                <span className="mt-1.5 block max-w-[66ch] text-2xs leading-relaxed text-tertiary">
                  {b.campoOculto}
                </span>
              </label>

              <div className="flex flex-wrap items-center gap-2">
                <ActionButton
                  size="md"
                  disabled={!url.trim()}
                  loading={ocupado}
                  onClick={() => void conectar()}
                >
                  {b.conectar}
                </ActionButton>
                {/*
                  A URL de exemplo é a que casa com o `compose.yaml`, e a
                  credencial dela é local e fictícia — sugeri-la não vaza nada.
                  Ela vem do servidor: montá-la aqui poria a mesma regra em duas
                  linguagens, e a cópia sem teste seria esta.
                */}
                <ActionButton
                  variant="ghost"
                  size="md"
                  title={b.usarExemploDica}
                  onClick={() => setUrl(estado.example_url)}
                >
                  {b.usarExemplo}
                </ActionButton>
              </div>

              <label className="flex w-fit cursor-pointer items-center gap-2 text-xs text-secondary">
                <input
                  type="checkbox"
                  checked={persistir}
                  onChange={(e) => setPersistir(e.target.checked)}
                  className="h-4 w-4 rounded border-default"
                />
                {b.guardar}
              </label>
            </div>
          )}

          {!emDisco && !desligado && (
            <div className="space-y-2 border-t border-default pt-4">
              <p className="max-w-[66ch] text-sm leading-relaxed text-secondary">
                {b.desconectarDica}
              </p>
              <ActionButton
                variant="danger"
                size="md"
                icon={<TrashIcon size={15} />}
                loading={ocupado}
                onClick={() => void desconectar()}
              >
                {b.desconectar}
              </ActionButton>
            </div>
          )}
        </div>
      </Secao>

      <Secao titulo={b.dockerTitulo} descricao={b.dockerDescricao}>
        <div className="space-y-3">
          <Comando>{estado.compose_command}</Comando>
          <p className="max-w-[66ch] text-sm leading-relaxed text-secondary">
            {b.dockerNaoExecuta}
          </p>
        </div>
      </Secao>
    </PageContainer>
  );
}

export default StorePage;
