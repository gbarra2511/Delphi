import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { relayApi, type Momento, type RelayStatus } from "./api";
import { useRelay, type Chamada, type Turno } from "./useRelay";
import { contarNoLimiar, limiarRetomado } from "./redecidir";
import { RouteCard } from "./components/RouteCard";
import { PipelineRail } from "./components/PipelineRail";
import { RoutingTape } from "./components/RoutingTape";
import { useResource } from "../../shared/lib/useResource";
import { AUSENTE, duracaoMs } from "../../shared/lib/format";
import { digestsDeResultados } from "../../shared/lib/ativos";
import { midiasDeResultados } from "../../shared/lib/resultadosImobiliarios";
import type { Retomada } from "../../shared/lib/conversas";
import {
  ActionLink,
  Badge,
  ChevronRightIcon,
  ConviteDeRetomada,
  ErrorState,
  Feixe,
  IconButton,
  LayersIcon,
  MessageIcon,
  Metal,
  MidiasDaResposta,
  Orbe,
  RAIL,
  RespostaFormatada,
  ResultadosDeFerramentas,
  SegmentedControl,
  SendIcon,
  Skeleton,
  StatusBadge,
  TrashIcon,
} from "../../shared/ui";
import { Banner } from "../../app/Banner";
import { useT, type Dicionario } from "../../shared/i18n";

/**
 * Roteamento ao vivo: uma conversa, e o roteador decidindo à vista.
 *
 * **Esta é a tela que `/routing` abre**, e antes era `/relay`. A ordem inverteu
 * de propósito: a curva de escalonamento — `deferral_curve` na literatura, e o
 * nome que o código guarda — responde "quanto se economiza a cada taxa de
 * escalação", e esta responde a pergunta que se faz ANTES de acreditar naquela —
 * **o que acontece com ESTA mensagem?**. Quem clica em "Routing" na barra quer
 * ver o roteador decidir; a curva é a medição daquilo, e mora em
 * `/routing/curve`, alcançável pela linha de controle acima.
 *
 * Três coisas ficam explícitas porque escondê-las seria vender o mecanismo
 * como algo que ele não é:
 *
 * 1. **O modelo local responde sempre.** O sinal de confiança é um julgamento
 *    da resposta local — não há como decidir antes de tê-la. O que a escalação
 *    economiza é a chamada remota, não as duas.
 * 2. **O juiz custa uma chamada de API por turno.** Está escrito no cabeçalho,
 *    não numa nota de rodapé.
 * 3. **O contexto é um só.** O histórico que os dois modelos recebem carrega a
 *    resposta ENTREGUE de cada turno, então trocar de modelo no meio da
 *    conversa não perde o fio.
 *
 * ## A CONTA, em três camadas
 *
 * A pergunta que sobra depois de ver o roteador decidir é "quanto isso economiza,
 * e quanto custa em qualidade?". Ela entra em camadas, e não de uma vez:
 *
 * 1. **Uma frase**, sempre visível embaixo da conversa: quantas mensagens o local
 *    resolveu e quantas foram para o remoto. Ver `Resumo`.
 * 2. **O limiar reclassifica a conversa ao vivo**, sem gastar nada — a frase e a
 *    fita respondem ao controle, e um selo diz que aquilo é simulação.
 * 3. **A curva**, atrás de um link, para quem quiser a conta de uma rodada
 *    inteira. Ela não é desenhada aqui.
 */
export function RelayPage() {
  const t = useT();
  const status = useResource(() => relayApi.status(), []);
  const { turnos, busy, error, send, reset, setError, retomada, retomar } =
    useRelay();
  const [input, setInput] = useState("");
  const [limiar, setLimiar] = useState(0.5);

  /** O backend preserva a razão diagnóstica em inglês para o CLI. A tela
   * traduz as causas que consegue provar pelos próprios campos estruturados. */
  function motivoDeBloqueio(pronto: RelayStatus): string {
    const motivos: string[] = [];
    if ("local" in pronto && !pronto.local)
      motivos.push(t.relay.faltaModeloLocal);
    if (pronto.judge && !pronto.judge.available)
      motivos.push(t.relay.faltaCredencialJuiz);
    if (pronto.reason?.includes("rubrica-suficiencia"))
      motivos.push(t.relay.faltaRubricaSuficiencia);
    return motivos.join(" · ") || pronto.reason || t.relay.motivoDesconhecido;
  }

  function motivoDoRemoto(pronto: RelayStatus): string {
    const motivo = pronto.remote_reason ?? "";
    if (motivo.includes("declares no `remote`"))
      return t.relay.perfilSemDestinoRemoto;
    if (/credential|API_KEY|FOUNDRY/i.test(motivo))
      return t.relay.faltaCredencialRemota;
    return motivo || t.relay.motivoDesconhecido;
  }
  /*
   * `antes` É O PADRÃO, e a escolha do padrão é uma afirmação.
   *
   * Era `depois`, com o argumento de que ele é o modo que MEDE — o juiz vê a
   * resposta de verdade — e é a regra que a curva de escalonamento varre. O
   * argumento continua verdadeiro, e mesmo assim o padrão estava errado: no
   * modo `depois` o local responde SEMPRE, e o juiz decide sobre uma resposta
   * que já foi gerada. Isso não é rotear, é revisar — e a tela se chama
   * Routing.
   *
   * Quem abre esta tela espera ver um roteador decidindo para onde mandar. Ver
   * a resposta chegar primeiro e a decisão depois contradiz o nome da tela e a
   * própria ideia de roteamento, e nenhuma explicação embaixo desfaz isso.
   *
   * O CUSTO DA TROCA, dito na cara: `depois` é o modo que a curva de
   * escalonamento do estudo mede, então a tela ao vivo deixa de corresponder ao
   * gráfico por padrão. É um clique de distância, e o seletor diz qual é qual.
   */
  const [momento, setMomento] = useState<Momento>("antes");
  const scroller = useRef<HTMLDivElement>(null);

  const pronto = status.status === "ready" ? status.data : null;

  useEffect(() => {
    if (pronto) setLimiar(pronto.default_threshold);
  }, [pronto?.default_threshold]);

  useEffect(() => {
    const n = scroller.current;
    if (n) n.scrollTop = n.scrollHeight;
  }, [turnos]);

  if (status.status === "error") {
    return (
      <div className={`mx-auto w-full max-w-2xl py-16 ${RAIL}`}>
        <ErrorState error={status.error} retry={status.retry} />
      </div>
    );
  }

  const remotoLabel = pronto?.remote?.model ?? null;
  const resumo = contarNoLimiar(turnos, limiar);

  return (
    <section className="flex min-h-0 flex-1 flex-col">
      {/* ── controle, uma linha ──────────────────────────────────────────── */}
      <div
        className={`flex flex-none flex-wrap items-center gap-x-5 gap-y-2 border-b border-subtle py-2.5 ${RAIL}`}
      >
        <SegmentedControl
          ariaLabel={t.relay.quandoDecideAriaLabel}
          value={momento}
          onChange={(v) => setMomento(v as Momento)}
          /*
            O PADRÃO VEM PRIMEIRO, e aqui isso não é estética.

            `before` é o que a palavra "roteador" descreve: decidir, e só então
            gerar uma vez. Pôr `after` na frente fazia o controle sugerir que
            responder-e-depois-julgar é o caminho normal.
          */
          options={[
            {
              value: "antes",
              label: t.relay.modoAntes,
              hint: t.relay.modoAntesDica,
            },
            {
              value: "depois",
              label: t.relay.modoDepois,
              hint: t.relay.modoDepoisDica,
            },
          ]}
        />

        {pronto?.profile && (
          <StatusBadge status="dado" size="sm">
            {t.relay.perfilAtivo(
              pronto.profile.split(/[\\/]/).filter(Boolean).at(-1) ??
                pronto.profile
            )}
          </StatusBadge>
        )}

        <label className="flex items-center gap-2.5">
          {/*
            O TÍTULO É PERMANENTE, não condicional.

            A tensão entre o rótulo do juiz e o limiar confundiu nas DUAS
            direções — escalar com "suficiente" e ficar com "insuficiente" —, e
            o cartão só explicava depois de acontecer. Quem está movendo o
            controle precisa saber o que ele faz antes de mover.
          */}
          <span
            className="cursor-help text-xs font-medium text-secondary underline decoration-dotted decoration-from-font underline-offset-2"
            title={t.relay.limiarTooltip}
          >
            {t.relay.limiarRotulo}
          </span>
          <input
            type="range"
            min={0}
            max={1}
            step={0.05}
            value={limiar}
            onChange={(e) => setLimiar(Number(e.target.value))}
            className="h-1 w-32 cursor-pointer accent-ink-600"
            aria-label={t.relay.limiarAriaLabel}
          />
          <span className="mono w-9 tabular-nums text-xs text-primary">
            {Math.round(limiar * 100)}%
          </span>
        </label>

        {/*
          A CONTAGEM SAIU DAQUI, e sair foi o conserto.

          Esta faixa tinha "43% escalated · 7 turns" ao lado do controle, a fita
          repetia a mesma taxa no topo da conversa, e nenhum dos dois números
          respondia ao limiar depois que ele era movido. Três lugares dizendo a
          mesma coisa, dois deles desatualizados assim que alguém mexe no
          controle — e a frase estava cravada em inglês, de quebra.

          A conta agora existe uma vez só, embaixo da conversa, onde ela é uma
          frase em vez de uma sigla. Ver `Resumo`.
        */}
        <span className="ml-auto flex flex-wrap items-center justify-end gap-3">
          {/*
            OS DOIS VIZINHOS DESTA TELA, na linha de controle e em voz baixa.

            `Routing` virou um item só na barra, e ele abre AQUI. As duas telas
            que antes tinham linha própria — a lista de curvas e as conversas
            gravadas — entram por este canto, que é onde elas são procuradas:
            uma responde "e sobre uma rodada inteira, quanto isso rende?", a
            outra "o que eu perguntei da última vez?". Nenhuma das duas é um
            terceiro modo desta tela, então nenhuma merece uma aba.

            São `Link` e não `ActionButton` porque esta tela não tem cabeçalho:
            ela é uma coluna de altura fixa com o compositor colado embaixo, e
            um botão de ação nesta faixa competiria com o seletor de modo, que é
            o controle que a tela realmente tem.
          */}
          <Link
            to="/routing/curve"
            title={t.routing.descricao}
            className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-2xs text-tertiary transition-colors duration-200 hover:bg-raised hover:text-secondary"
          >
            <LayersIcon size={13} className="flex-none" />
            {t.routing.todasAsCurvas}
          </Link>
          <Link
            to="/conversations"
            title={t.armazenamento.conversas.historicoDica}
            className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-2xs text-tertiary transition-colors duration-200 hover:bg-raised hover:text-secondary"
          >
            <MessageIcon size={13} className="flex-none" />
            {t.armazenamento.conversas.historico}
          </Link>
          {pronto?.judge.available && (
            <span
              className="text-2xs text-tertiary"
              title={t.relay.juizCustaTooltip}
            >
              {t.relay.juizCustaVisivel(pronto.judge.model)}
            </span>
          )}
          <IconButton
            icon={<TrashIcon size={15} />}
            size="sm"
            aria-label={t.relay.limparConversa}
            title={t.relay.limparConversa}
            onClick={reset}
            disabled={turnos.length === 0 || busy}
            className={
              turnos.length === 0 || busy
                ? "pointer-events-none opacity-30"
                : ""
            }
          />
        </span>
      </div>

      {/* ── avisos que impedem, ou encarecem ─────────────────────────────── */}
      {(pronto && !pronto.ready) ||
      error ||
      (pronto && !pronto.remote) ||
      pronto?.remote?.substituted ||
      pronto?.remote?.price_matches_answerer === false ? (
        <div className={`flex-none space-y-2 pt-3 ${RAIL}`}>
          {/*
            OS DOIS AVISOS ESTAVAM CRAVADOS EM INGLÊS, com as chaves já escritas
            nos dois idiomas ao lado. São os textos que aparecem exatamente
            quando a tela não funciona — o pior momento para ler num idioma que
            não é o seu.
          */}
          {pronto && !pronto.ready && (
            <Banner
              kind="error"
              action={
                pronto.judge && !pronto.judge.available ? (
                  <ActionLink to="/config/judge" variant="outline" size="sm">
                    {t.relay.configurarJuiz}
                  </ActionLink>
                ) : undefined
              }
            >
              {t.relay.roteadorNaoRoda(motivoDeBloqueio(pronto))}
            </Banner>
          )}
          {pronto?.ready && !pronto.remote && (
            <Banner kind="warning">
              {t.relay.semDestinoRemoto(motivoDoRemoto(pronto))}
            </Banner>
          )}
          {pronto?.remote?.substituted && (
            <Banner kind="warning">
              {t.relay.destinoSubstituido(
                pronto.remote.substituted,
                pronto.remote.label,
                pronto.remote.model
              )}
            </Banner>
          )}
          {pronto?.remote?.price_matches_answerer === false && (
            <Banner kind="warning">{t.relay.precoNaoComparavel}</Banner>
          )}
          {error && <Banner kind="error">{error}</Banner>}
        </div>
      ) : null}

      {/* ── a conversa ───────────────────────────────────────────────────── */}
      <div
        ref={scroller}
        className={`min-h-0 flex-1 overflow-y-auto scrollbar-thin pb-6 ${RAIL}`}
      >
        {status.status === "loading" ? (
          <div className="space-y-4 pt-6">
            <Skeleton className="h-24 rounded-xl" />
            <Skeleton className="h-32 rounded-xl" />
          </div>
        ) : turnos.length === 0 ? (
          <Abertura
            pronto={pronto}
            momento={momento}
            retomada={retomada}
            aoRetomar={() => {
              /*
                O CONTROLE ADOTA O LIMIAR DA CONVERSA, e antes de retomar.

                Ordem invertida — `retomar()` primeiro e `setLimiar` depois —
                daria o mesmo resultado, porque os dois estados entram na mesma
                renderização; a ordem escrita segue a leitura: o corte é o
                contexto em que os turnos voltam a ser lidos. Ver
                `limiarRetomado` para o defeito que isto evita.
              */
              const gravado =
                retomada.estado === "pronta"
                  ? limiarRetomado(retomada.turnos)
                  : null;
              if (gravado !== null) setLimiar(gravado);
              retomar();
            }}
          />
        ) : (
          <div className="mx-auto w-full max-w-3xl space-y-8 pb-6">
            {/*
              A FITA GRUDA NO TOPO do scroller.

              Ela é o índice da conversa, e um índice que sai de vista com a
              rolagem deixa de ser índice — é justamente rolando que se perde a
              noção do padrão que ela existe para dar.
            */}
            <div className="sticky top-0 z-10 -mx-1 bg-page/95 px-1 pb-3 pt-6 backdrop-blur-sm">
              <RoutingTape
                t={t}
                turnos={turnos}
                limiar={limiar}
                aoEscolher={(id) =>
                  document
                    .getElementById(`turno-${id}`)
                    ?.scrollIntoView({ behavior: "smooth", block: "start" })
                }
              />
            </div>

            {/*
              A variável do `map` se chama `turno` e NÃO `t`.

              Ela se chamava `t`, e isso passou a colidir com o dicionário —
              `t={t}` aqui passaria o turno no lugar dos textos, e o TypeScript
              reclamaria de um jeito que não aponta para a causa. O hábito de
              nomear turno como `t` está espalhado neste arquivo; onde ele
              encontra o dicionário, o dicionário ganha.
            */}
            {turnos.map((turno, i) => (
              <TurnoView
                key={turno.id}
                t={t}
                turno={turno}
                anterior={turnos[i - 1] ?? null}
                limiarAtual={limiar}
                localLabel={pronto?.local_label ?? t.relay.papelLocal}
                remotoLabel={remotoLabel}
              />
            ))}
          </div>
        )}
      </div>

      {/* ── a conta, uma linha ───────────────────────────────────────────── */}
      <Resumo t={t} resumo={resumo} limiar={limiar} remotoLabel={remotoLabel} />

      {/* ── compositor ───────────────────────────────────────────────────── */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const v = input;
          setInput("");
          setError(null);
          void send(v, limiar, momento);
        }}
        className={`flex-none pb-4 pt-3 sm:pb-5 ${RAIL}`}
      >
        <div className="mx-auto w-full min-w-0 max-w-3xl">
          {/* O mesmo compositor da Arena, com o mesmo feixe e o mesmo anel. */}
          <Feixe tipo="line" ativo={busy} fundo="invertido">
            <div className="flex items-end gap-2 rounded-2xl bg-inverse px-4 py-2.5 shadow-md transition-shadow duration-200 focus-within:shadow-lg">
              <label htmlFor="relay-input" className="sr-only">
                {t.relay.mensagem}
              </label>
              <textarea
                id="relay-input"
                rows={1}
                disabled={!pronto?.ready}
                placeholder={
                  pronto?.ready
                    ? t.relay.perguntarPronto
                    : t.relay.roteadorIndisponivel
                }
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    e.currentTarget.form?.requestSubmit();
                  }
                }}
                className="max-h-40 min-w-0 flex-1 resize-none border-0 bg-transparent px-1 py-1.5 text-base leading-relaxed text-inverse outline-none placeholder:text-inverse-muted focus-visible:ring-0"
              />
              <Metal
                variante="circle"
                fundo="invertido"
                forca={!busy && input.trim() && pronto?.ready ? 1 : 0.3}
              >
                <button
                  type="submit"
                  disabled={busy || !input.trim() || !pronto?.ready}
                  aria-label={busy ? t.relay.rodandoTurno : t.relay.enviar}
                  className="grid h-9 w-9 flex-none place-items-center rounded-xl bg-page text-primary transition-all duration-200 hover:opacity-90 disabled:opacity-25 focus-visible:ring-0"
                >
                  {busy ? <Orbe estado="connecting" /> : <SendIcon size={16} />}
                </button>
              </Metal>
            </div>
          </Feixe>
          {/*
            A LINHA DEPENDE DO MODO, e estava cravada em inglês no componente.

            Dois defeitos numa linha só: ela afirmava o comportamento do modo
            `depois` como se fosse universal — no `antes` o local NÃO responde
            todo turno —, e por não passar pelo dicionário não traduzia, ficando
            em inglês no meio de uma tela em português.
          */}
          <p className="mt-2 text-center text-2xs text-tertiary">
            {momento === "antes" ? t.relay.rodapeAntes : t.relay.rodapeDepois}
          </p>
        </div>
      </form>
    </section>
  );
}

/**
 * A CONTA DA CONVERSA: uma frase, e nada além dela.
 *
 * ## Por que uma frase e não um gráfico
 *
 * A pergunta que esta tela tem de responder é "quanto isso economiza, e quanto
 * custa em qualidade?" — e a resposta sobre ESTA conversa cabe numa oração:
 * quantas mensagens o local resolveu e quantas foram para o remoto. Um eixo, um
 * percentual ou uma curva aqui responderiam a mesma pergunta com um instrumento
 * que precisa ser aprendido antes de ser lido, dentro de uma tela que já pede
 * atenção para a conversa. A curva existe, mede a rodada inteira, e fica a um
 * clique — no link ao fim desta linha.
 *
 * ## Por que ela responde ao limiar
 *
 * Cada turno já tem a nota do juiz gravada em `route`. Mover o limiar reconta
 * essas notas com a regra de `routing/live.py:redecidir` e **não chama nada** —
 * é aritmética sobre o que já foi pago. É a peça de maior valor da tela: ver a
 * conta mudar enquanto o controle se move é o que ensina o que o limiar é.
 *
 * ## Por que ela diz que é simulação
 *
 * Números que mudam quando se arrasta um controle parecem números que custaram
 * uma rodada nova. Três sinais dizem que não, em ordem de custo de leitura: o
 * TEMPO VERBAL muda para o condicional, o limiar aparece por escrito na frase, e
 * um selo `simulação` carrega a explicação inteira na dica. Nenhum deles
 * acrescenta uma segunda linha.
 *
 * ## Conversa vazia
 *
 * A linha inteira some — não diz "0 de 0". Zero de zero não é uma taxa: é uma
 * afirmação sobre mensagens que não existem, a mesma distinção que
 * `format.ts:taxa` e `live.py:taxa_de_escalacao` fazem devolvendo ausência. E o
 * lugar já está ocupado: com a conversa vazia quem manda na tela é a `Abertura`,
 * que explica o mecanismo inteiro. Uma linha de contagem embaixo dela seria
 * ruído sobre uma tela que ainda não tem o que contar.
 */
function Resumo({
  resumo,
  limiar,
  remotoLabel,
  t,
}: {
  resumo: { total: number; local: number; remoto: number; simulado: boolean };
  limiar: number;
  remotoLabel: string | null;
  t: Dicionario;
}) {
  if (resumo.total === 0) return null;

  // O nome do modelo quando ele existe, o papel quando não: "3 foram para o
  // claude-sonnet-4" é a frase que se quer, e "3 foram para o remoto" é a que
  // sobra numa máquina sem credencial — sem a segunda, a linha ficaria com um
  // buraco no lugar do destino.
  const alvo = remotoLabel ?? t.relay.papelRemoto;
  const pct = `${Math.round(limiar * 100)}%`;

  return (
    <div className={`flex-none pt-1 ${RAIL}`}>
      <p className="mx-auto flex w-full max-w-3xl flex-wrap items-center gap-x-3 gap-y-1 text-xs leading-relaxed text-secondary">
        <span>
          {resumo.simulado
            ? t.relay.resumoDoQueAconteceria(
                resumo.local,
                resumo.total,
                resumo.remoto,
                alvo,
                pct
              )
            : t.relay.resumoDoQueAconteceu(
                resumo.local,
                resumo.total,
                resumo.remoto,
                alvo
              )}
        </span>

        {resumo.simulado && (
          /*
            `Badge` e não `StatusBadge`: simulação não é estado epistêmico.
            O âmbar do `StatusBadge` está reservado para "o instrumento
            falhou" — a abstenção do juiz —, e gastá-lo aqui faria mover um
            controle ler como um defeito.
          */
          <Badge size="sm" title={t.relay.simulacaoTooltip}>
            {t.relay.simulacao}
          </Badge>
        )}

        {/*
          CAMADA 3, e ela é um link e não um gráfico.

          O destino repete o "Todas as curvas" da faixa de controle, e a
          repetição é deliberada: lá é NAVEGAÇÃO — o inventário do que existe
          nesta seção, alcançável com a conversa ainda vazia —, aqui é a
          continuação de uma frase que acabou de levantar uma pergunta. Um
          link contextual que só aparece depois que há o que perguntar não
          substitui a navegação, e a navegação não responde à pergunta.
        */}
        <Link
          to="/routing/curve"
          title={t.relay.verAContaDica}
          className="inline-flex items-center gap-0.5 rounded text-tertiary underline decoration-dotted decoration-from-font underline-offset-2 transition-colors duration-200 hover:text-secondary"
        >
          {t.relay.verAConta}
          <ChevronRightIcon size={12} className="flex-none" />
        </Link>
      </p>
    </div>
  );
}

/**
 * O estado vazio explica o mecanismo, porque é o que a tela existe para mostrar.
 *
 * Tudo aqui passa pelo dicionário, e isso teve de ser consertado: o título e o
 * parágrafo estavam cravados em inglês, e as três notas dos papéis estavam
 * escritas como `t.relay.notaLocal` — a interpolação DENTRO das aspas.
 * Renderizavam com as chaves à mostra.
 *
 * Era a primeira coisa que alguém via nesta tela, e ela é a que a barra passou a
 * chamar de Routing.
 */
function Abertura({
  pronto,
  momento,
  retomada,
  aoRetomar,
}: {
  pronto: RelayStatus | null;
  momento: Momento;
  /**
   * A conversa gravada que se pode retomar, se houver.
   *
   * Ela entra AQUI, no estado vazio, e não numa faixa permanente no topo:
   * quando há conversa na tela o convite não tem o que oferecer, e um convite
   * que sobrevive à conversa competiria com a fita — que é o elemento de
   * assinatura desta tela.
   */
  retomada: Retomada;
  aoRetomar: () => void;
}) {
  const t = useT();
  return (
    <div className="mx-auto flex min-h-full w-full max-w-xl flex-col items-center justify-center gap-6 py-12 text-center">
      {/* A constelação que se liga sozinha: local, juiz e remoto, que é o que
          o parágrafo embaixo vai explicar. */}
      <Orbe estado="connecting" tamanho={64} />
      <div className="space-y-2">
        <h2 className="text-xl font-semibold tracking-tight text-primary">
          {t.relay.aberturaTitulo}
        </h2>
        <p className="mx-auto max-w-[52ch] text-sm leading-relaxed text-secondary">
          {t.relay.aberturaTexto}
        </p>
      </div>

      {/*
        O CONVITE VEM ANTES DOS PAPÉIS, e depois da explicação.

        Depois do parágrafo porque quem abre esta tela pela primeira vez precisa
        saber o que ela é antes de decidir continuar algo; antes da lista de
        papéis porque é a única AÇÃO do estado vazio, e ação embaixo de três
        linhas de inventário técnico não é encontrada.
      */}
      <ConviteDeRetomada
        className="w-full"
        retomada={retomada}
        aoRetomar={aoRetomar}
      />

      {pronto?.ready && (
        <ol className="w-full space-y-1.5 text-left">
          {/*
            A CHAVE DE REACT E O RÓTULO NA TELA SÃO CAMPOS DIFERENTES.

            Eram a mesma string — `"local"`, `"judge"`, `"remote"` —, o que
            deixava três rótulos e o `"unavailable"` do remoto ausente cravados
            em inglês. Separá-los é o que permite traduzir o que se lê sem que a
            identidade da linha dependa do idioma ativo.
          */}
          {[
            {
              chave: "local",
              papel: t.relay.papelLocal,
              nome: pronto.local_label ?? AUSENTE,
              nota:
                momento === "antes"
                  ? t.relay.notaLocalAntes
                  : t.relay.notaLocal,
            },
            {
              chave: "judge",
              papel: t.relay.papelJuiz,
              nome: pronto.judge.model ?? AUSENTE,
              nota:
                momento === "antes" ? t.relay.notaJuizAntes : t.relay.notaJuiz,
            },
            {
              chave: "remote",
              papel: t.relay.papelRemoto,
              nome: pronto.remote?.model ?? t.relay.indisponivel,
              nota: pronto.remote
                ? t.relay.notaRemoto
                : (pronto.remote_reason ?? ""),
            },
          ].map(({ chave, papel, nome, nota }) => (
            <li
              key={chave}
              className="flex flex-wrap items-baseline gap-x-3 rounded-lg bg-card px-3.5 py-2.5 shadow-sm ring-1 ring-black/[0.04]"
            >
              <span className="mono w-14 flex-none text-2xs uppercase tracking-wider text-tertiary">
                {papel}
              </span>
              <span className="mono min-w-0 flex-1 truncate text-sm text-primary">
                {nome}
              </span>
              <span className="text-xs text-secondary">{nota}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function TurnoView({
  turno,
  anterior,
  limiarAtual,
  localLabel,
  remotoLabel,
  t,
}: {
  turno: Turno;
  /** O turno anterior, para saber se a mão trocou. `null` no primeiro. */
  anterior: Turno | null;
  limiarAtual: number;
  localLabel: string;
  remotoLabel: string | null;
  /** O dicionário por PROP e não por hook: este componente já recebe tudo por
   *  prop, e um `useT` no meio esconderia uma dependência que as outras
   *  declaram. */
  t: Dicionario;
}) {
  /*
   * A troca de destino em relação ao turno anterior. É a leitura que a aba
   * existe para dar, e ela só existe ENTRE dois turnos — nenhum dos dois
   * sozinho a contém.
   *
   * Lê a DECISÃO, não a entrega, pelo mesmo motivo da fita: sem credencial
   * remota o turno escalado é entregue pelo local, e ler a entrega apagaria
   * toda troca exatamente quando o roteador estava trabalhando.
   */
  const destino = (t: Turno) =>
    t.rota ? (t.rota.escalate ? "remote" : "local") : null;
  const aqui = destino(turno);
  const antes = anterior ? destino(anterior) : null;
  const virou = aqui !== null && antes !== null && aqui !== antes;

  /*
    O CARTÃO DA DECISÃO carrega o feixe enquanto o turno ainda corre.

    A decisão já foi tomada, e o que ainda está acontecendo é a CONSEQUÊNCIA
    dela — a geração no destino escolhido. O feixe some quando o último passo
    termina, e é isso que diz "esta decisão já produziu a resposta embaixo".
  */
  const andando = Object.values(turno.estagios).includes("correndo");
  const cartao = turno.rota && (
    <Feixe ativo={andando}>
      <RouteCard
        t={t}
        rota={turno.rota}
        limiarAtual={limiarAtual}
        remotoLabel={remotoLabel}
      />
    </Feixe>
  );

  return (
    <article id={`turno-${turno.id}`} className="scroll-mt-20 space-y-3">
      {virou && (
        <p className="flex items-center gap-2 text-2xs font-medium uppercase tracking-wider text-tertiary">
          <span
            className="h-px flex-1 bg-[color:var(--border-default)]"
            aria-hidden="true"
          />
          {aqui === "remote"
            ? t.relay.passouParaRemoto
            : t.relay.voltouParaLocal}
          <span
            className="h-px flex-1 bg-[color:var(--border-default)]"
            aria-hidden="true"
          />
        </p>
      )}
      {/* A pergunta como balão à direita: a posição substitui o rótulo. */}
      <div className="flex justify-end">
        <p className="m-0 max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-action px-4 py-2.5 text-base leading-relaxed text-action-fg [overflow-wrap:anywhere] sm:max-w-[70%]">
          {turno.question}
        </p>
      </div>

      {/* A trilha primeiro: ela é o que diz o que está acontecendo AGORA. */}
      <PipelineRail
        t={t}
        estagios={turno.estagios}
        ms={turno.ms}
        momento={turno.momento}
      />

      {/*
        A ORDEM SEGUE O MOMENTO.

        No `antes` o cartão do roteador vem antes da resposta, porque foi essa a
        ordem dos fatos — e pôr a resposta primeiro nos dois modos apagaria a
        única diferença que o seletor de modo produz na tela.
      */}
      {turno.momento === "antes" && cartao}

      {turno.estagios.local !== "pulado" && (
        <Resposta
          t={t}
          papel="local"
          nome={localLabel}
          resposta={turno.local}
          entregue={turno.entregue === "local"}
        />
      )}

      {turno.momento === "depois" && cartao}

      {turno.remote && (
        <Resposta
          t={t}
          papel="remote"
          nome={turno.remote.model ?? remotoLabel ?? t.relay.papelRemoto}
          resposta={turno.remote}
          entregue={turno.entregue === "remote"}
        />
      )}

      {turno.aviso && <Banner kind="warning">{turno.aviso}</Banner>}
    </article>
  );
}

/**
 * Uma resposta, com o selo de ENTREGUE.
 *
 * O selo é o que impede a leitura errada: num turno que escalou, as duas
 * respostas estão na tela, e sem dizer qual foi entregue a pessoa lê a
 * primeira — que é justamente a que foi descartada.
 */
function Resposta({
  papel,
  nome,
  resposta,
  entregue,
  t,
}: {
  /**
   * O papel é DADO, não texto: ele escolhe a coluna A/B do trilho de cor. O que
   * se lê vem do dicionário — `papel` era impresso direto, e isso deixava
   * "local" e "remote" em inglês numa tela em português.
   */
  papel: "local" | "remote";
  nome: string;
  resposta: {
    text: string;
    trace: Chamada[];
    streaming: boolean;
    error?: string;
    ms?: number;
    /** Os digests GRAVADOS. Só existem em turno que voltou do disco. */
    assets?: string[];
  };
  entregue: boolean;
  t: Dicionario;
}) {
  const resultados = resposta.trace
    .map((chamada) => chamada.result)
    .filter((resultado) => resultado !== undefined);
  const digests =
    resposta.assets ?? digestsDeResultados(resposta.trace.map((c) => c.result));
  const descritos = new Set(
    midiasDeResultados(resultados).midias.flatMap((midia) =>
      midia.sha ? [midia.sha] : []
    )
  );
  const digestsSemDescricao = digests.filter((sha) => !descritos.has(sha));

  return (
    <div
      data-model={papel === "local" ? "a" : "b"}
      className={`rail-model min-w-0 border-l-2 pl-4 ${
        entregue ? "border-[color:var(--m)]" : "border-[color:var(--m-line)]"
      }`}
    >
      <div className="mb-1.5 flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="mono text-2xs uppercase tracking-wider text-tertiary">
          {papel === "local" ? t.relay.papelLocal : t.relay.papelRemoto}
        </span>
        <span className="mono min-w-0 truncate text-xs text-secondary">
          {nome}
        </span>
        {entregue && (
          <StatusBadge status="dado" size="sm">
            {t.relay.entregue}
          </StatusBadge>
        )}
        {resposta.ms !== undefined && (
          <span className="mono text-2xs tabular-nums text-tertiary">
            {duracaoMs(resposta.ms)}
          </span>
        )}
      </div>

      {resposta.streaming && !resposta.text && !resposta.error && (
        <p className="m-0 mb-1.5 flex items-center gap-2 text-xs text-tertiary">
          <Orbe estado={papel === "local" ? "composing" : "connecting"} />
          {t.arena.gerando}
        </p>
      )}

      {resposta.error ? (
        <p role="alert" className="text-sm text-invalid-fg">
          {resposta.error}
        </p>
      ) : (
        <RespostaFormatada
          texto={resposta.text}
          streaming={resposta.streaming}
        />
      )}

      {/*
        A LISTA GRAVADA GANHA da derivada, quando ela existe.

        Ao vivo não há outra fonte: o turno ainda não foi gravado, e o digest só
        existe dentro do retorno da ferramenta. Retomado do disco, `assets` é o
        que o servidor derivou e gravou — a mesma lista que a auditoria usa, sem
        repetição e na ordem do modelo —, e ela sobrevive a um `tool_calls` que
        tenha sido podado. Digest sem bytes não quebra a bolha: `MidiasDaResposta`
        troca a imagem por um quadro que mostra o digest e diz que os bytes
        saíram do acervo.
      */}
      <ResultadosDeFerramentas className="mt-2" resultados={resultados} />
      <MidiasDaResposta className="mt-2" digests={digestsSemDescricao} />

      {resposta.trace.length > 0 && (
        <details className="mt-2 rounded-lg bg-sunken">
          <summary className="trace-summary cursor-pointer select-none px-3 py-2 text-xs font-medium text-secondary transition-colors duration-200 hover:bg-pressed">
            {t.midias.rastroTecnico}
          </summary>
          <ul className="space-y-1 border-t border-subtle p-2">
            {resposta.trace.map((c, i) => (
              <li
                key={`${c.tool}-${i}`}
                className="mono min-w-0 rounded-md bg-card px-2.5 py-2 text-2xs text-secondary"
              >
                <p className="font-semibold text-primary">→ {c.tool}</p>
                <pre className="mt-1 overflow-x-auto whitespace-pre-wrap break-words text-tertiary">
                  {JSON.stringify(
                    { arguments: c.arguments ?? {}, result: c.result },
                    null,
                    2
                  )}
                </pre>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

export default RelayPage;
