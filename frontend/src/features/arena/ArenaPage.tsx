import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { arenaApi, type Scenario, type WriteMode } from "./api";
import { Arena } from "./components/Arena";
import { useArena } from "./useArena";
import { useJuri } from "./useJuri";
import { Convocacao } from "./components/Convocacao";
import { SalaDoJuri } from "./components/SalaDoJuri";
import { platformApi } from "../../shared/lib/platform";
import { useResource } from "../../shared/lib/useResource";
import type { Config, ModelInfo } from "../../shared/lib/domain";
import {
  ActionButton,
  BackIcon,
  ArenaSkeleton,
  ConviteDeRetomada,
  Dialogo,
  ErrorState,
  Feixe,
  IconButton,
  JudgeIcon,
  MessageIcon,
  Metal,
  Orbe,
  RAIL,
  SegmentedControl,
  SendIcon,
  TextoMetalico,
  ToolsIcon,
  TrashIcon,
} from "../../shared/ui";
import { Banner } from "../../app/Banner";
import { useT } from "../../shared/i18n";

type Target = "a" | "b" | "both";

const DEFAULTS: Record<string, number> = {
  temperature: 0.7,
  top_p: 0.8,
  top_k: 20,
  num_ctx: 8192,
};

/**
 * A arena: dois modelos lado a lado, em streaming.
 *
 * É a única tela da aplicação que NÃO rola como página — é uma coluna de
 * altura fixa com um scroller interno e o compositor colado embaixo. Por isso
 * ela usa `RAIL` direto em vez de `PageContainer`.
 */
export function ArenaPage() {
  const t = useT();
  const base = useResource(
    () => Promise.all([platformApi.models(), platformApi.config()]),
    []
  );

  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [warning, setWarning] = useState<string | null>(null);
  const [target, setTarget] = useState<Target>("both");
  const [input, setInput] = useState("");
  const [writeMode, setWriteMode] = useState<WriteMode>("dry_run");
  const [writer, setWriter] = useState("a");

  const {
    exchanges,
    busy,
    error,
    aviso,
    send,
    reset,
    setError,
    retomada,
    retomar,
    effectivePolicy,
    confirmProposal,
  } = useArena();
  const juri = useJuri();

  /*
    A SALA SUBSTITUI A TRANSCRIÇÃO, e não abre por cima dela.

    O júri julga UM par — o último —, e o par é o objeto da tela naquele
    momento. Um modal por cima da conversa deixaria a pergunta e as duas
    respostas visíveis atrás do overlay, competindo com o desenho; e um segundo
    lugar para o mesmo par significaria duas fontes para "o que está sendo
    julgado". A transcrição volta com um clique.
  */
  const [naSala, setNaSala] = useState(false);
  const [seletorDeJuriAberto, setSeletorDeJuriAberto] = useState(false);

  useEffect(() => {
    arenaApi
      .scenarios()
      .then(setScenarios)
      .catch(() => undefined);
    platformApi
      .health()
      .then((h) => setWarning(h.warning))
      .catch(() => undefined);
  }, []);

  const models: ModelInfo[] = base.status === "ready" ? base.data[0] : [];
  const config: Config | null = base.status === "ready" ? base.data[1] : null;
  const controleIdentidade =
    models.length >= 2 &&
    new Set(models.map((model) => model.ollama_name)).size === 1;

  useEffect(() => {
    if (models.length > 0) setTarget(models.length > 1 ? "both" : "a");
  }, [models.length]);

  const targetKeys = useMemo(
    () => (target === "both" ? models.map((m) => m.key) : [target]),
    [target, models]
  );

  const activeModels = useMemo(
    () => models.filter((m) => targetKeys.includes(m.key)),
    [models, targetKeys]
  );

  useEffect(() => {
    if (targetKeys.length > 0 && !targetKeys.includes(writer)) {
      setWriter(targetKeys[0]);
    }
  }, [targetKeys, writer]);

  const toolPolicy = useMemo(
    () => ({
      write_mode: writeMode,
      writer: writeMode === "dry_run" ? null : writer,
    }),
    [writeMode, writer]
  );

  const drifted = config
    ? Object.keys(DEFAULTS).filter(
        (k) => config[k as keyof Config] !== DEFAULTS[k]
      )
    : [];

  if (base.status === "error") {
    return (
      <div className={`mx-auto w-full max-w-2xl py-16 ${RAIL}`}>
        <ErrorState error={base.error} retry={base.retry} />
      </div>
    );
  }

  const vazio = exchanges.length === 0;

  /*
    O PAR É O ÚLTIMO EXCHANGE, e o júri julga UM par.

    Julgar a conversa inteira exigiria um protocolo diferente — `group_samples`
    levanta para aritmética que não é 1 ou 2 —, e um júri sobre "tudo" não é o
    que o estudo mede. O último par é o que a pessoa acabou de ler.
  */
  const ultimo = exchanges[exchanges.length - 1];
  const respostaA = ultimo?.answers["a"]?.text ?? "";
  const respostaB = ultimo?.answers["b"]?.text ?? "";
  const temPar = Boolean(
    ultimo && respostaA.trim() && respostaB.trim() && !busy
  );
  const rotuloA = models.find((m) => m.key === "a")?.label ?? "A";
  const rotuloB = models.find((m) => m.key === "b")?.label ?? "B";

  return (
    <section className="flex min-h-0 flex-1 flex-col">
      {/*
        UMA linha de controle, de 32px.

        Eram três coisas em pesos diferentes espalhadas por duas linhas: o
        seletor de modelo em pílulas grossas, os parâmetros soltos em mono sem
        contêiner, e "Limpar" flutuando na direita. Num chat, controle é
        chrome — ele recua para o conteúdo aparecer.
      */}
      <div
        className={`relative flex flex-none items-center gap-2 border-b border-subtle py-2 ${RAIL}`}
      >
        <SegmentedControl
          ariaLabel={t.arena.alvoModelos}
          value={target}
          onChange={(v) => setTarget(v as Target)}
          options={[
            {
              value: "a",
              label: "A",
              disabled: !models.some((m) => m.key === "a"),
            },
            {
              value: "b",
              label: "B",
              disabled: !models.some((m) => m.key === "b"),
            },
            {
              value: "both",
              label: t.arena.ambos,
              // O aviso do R8 vira `title` em vez de parágrafo de largura
              // inteira. Ele importa, mas só quando este modo é escolhido — e
              // um bloco de texto permanente vira mobília que ninguém lê.
              hint: t.arena.dicaAmbos,
            },
          ]}
        />

        <details className="group">
          <summary className="flex min-h-9 cursor-pointer list-none items-center gap-1.5 rounded-lg px-2 text-2xs font-medium text-tertiary transition-colors duration-200 hover:bg-raised hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus">
            <ToolsIcon size={13} aria-hidden="true" />
            <span className="hidden sm:inline">
              {t.arena.politicaFerramentas}
            </span>
            <span className="rounded bg-sunken px-1.5 py-0.5 font-mono">
              {writeMode === "dry_run"
                ? t.arena.modoSimulacaoCurto
                : writeMode === "confirm"
                  ? t.arena.modoConfirmacaoCurto
                  : t.arena.modoAutomaticoCurto}
            </span>
          </summary>

          <div className="absolute left-4 right-4 top-full z-40 mt-2 max-h-[min(70vh,32rem)] space-y-3 overflow-y-auto rounded-xl border border-default bg-card p-4 shadow-lg sm:left-6 sm:right-auto sm:w-[22rem] lg:left-8">
            <fieldset className="space-y-1">
              <legend className="mb-1 text-xs font-semibold text-primary">
                {t.arena.modoDeEscrita}
              </legend>
              {(["dry_run", "confirm", "automatic"] as const).map((mode) => (
                <label
                  key={mode}
                  className="flex min-h-11 cursor-pointer items-start gap-3 rounded-lg px-2 py-2 hover:bg-raised"
                >
                  <input
                    type="radio"
                    name="arena-write-mode"
                    value={mode}
                    checked={writeMode === mode}
                    onChange={() => setWriteMode(mode)}
                    className="mt-0.5"
                  />
                  <span>
                    <span className="block text-sm font-medium text-primary">
                      {mode === "dry_run"
                        ? t.arena.modoSimulacao
                        : mode === "confirm"
                          ? t.arena.modoConfirmacao
                          : t.arena.modoAutomatico}
                    </span>
                    <span className="block text-xs leading-relaxed text-tertiary">
                      {mode === "dry_run"
                        ? t.arena.modoSimulacaoDica
                        : mode === "confirm"
                          ? t.arena.modoConfirmacaoDica
                          : t.arena.modoAutomaticoDica}
                    </span>
                  </span>
                </label>
              ))}
            </fieldset>

            {writeMode !== "dry_run" && activeModels.length > 1 && (
              <div className="space-y-1.5 border-t border-subtle pt-3">
                <label
                  htmlFor="arena-tool-writer"
                  className="block text-xs font-semibold text-primary"
                >
                  {t.arena.modeloGravador}
                </label>
                <select
                  id="arena-tool-writer"
                  value={writer}
                  onChange={(event) => setWriter(event.target.value)}
                  className="min-h-10 w-full rounded-lg border border-default bg-page px-3 text-sm text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus"
                >
                  {activeModels.map((model) => (
                    <option key={model.key} value={model.key}>
                      {model.key.toUpperCase()} — {model.label}
                    </option>
                  ))}
                </select>
                <p className="text-xs leading-relaxed text-tertiary">
                  {t.arena.modeloGravadorDica}
                </p>
              </div>
            )}

            {writeMode !== "dry_run" &&
              effectivePolicy?.databaseAvailable === false && (
                <p role="status" className="text-xs text-invalid-fg">
                  {t.arena.bancoIndisponivelParaEscrita}
                </p>
              )}
          </div>
        </details>

        {config && (
          <Link
            to="/config/params"
            title={t.arena.parametrosAtivos}
            className="mono hidden items-center gap-2.5 rounded-lg px-2.5 py-1 text-2xs text-tertiary transition-colors duration-200 hover:bg-raised hover:text-secondary sm:inline-flex"
          >
            <span>temp {config.temperature}</span>
            <span>top_p {config.top_p}</span>
            <span>ctx {config.num_ctx}</span>
            {drifted.length > 0 && (
              <span className="rounded bg-degraded-bg px-1.5 text-degraded-fg">
                {t.arena.alterado}
              </span>
            )}
          </Link>
        )}

        <div className="ml-auto flex items-center gap-3">
          {/*
            O HISTÓRICO ENTRA POR AQUI, e não mais por uma linha na barra.

            "Conversations" numa coluna de 224px não diz de quais conversas se
            trata, e a resposta é: destas. Quem acabou de conversar e quer a
            anterior procura no canto da tela em que está — não num item de menu
            que parece anunciar uma feature separada.

            `Link` e não botão: é navegação, e um botão aqui competiria com o
            seletor de modelo, que é o controle que a faixa existe para carregar.
          */}
          <Link
            to="/conversations"
            title={t.armazenamento.conversas.historicoDica}
            className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-2xs text-tertiary transition-colors duration-200 hover:bg-raised hover:text-secondary"
          >
            <MessageIcon size={13} className="flex-none" />
            {t.armazenamento.conversas.historico}
          </Link>
          <IconButton
            icon={<TrashIcon size={15} />}
            size="sm"
            aria-label={t.arena.limparConversa}
            title={t.arena.limparConversa}
            onClick={reset}
            disabled={vazio || busy}
            className={vazio || busy ? "pointer-events-none opacity-30" : ""}
          />
        </div>
      </div>

      {(warning || aviso || error) && (
        <div className={`flex-none space-y-2 pt-3 ${RAIL}`}>
          {warning && <Banner kind="warning">{warning}</Banner>}
          {/*
            Falha de gravação é AVISO e não erro: a conversa aconteceu e está
            na tela, só não vai sobreviver ao F5. Pintá-la de vermelho junto
            com "o modelo não respondeu" faria as duas parecerem a mesma coisa,
            e uma delas custou a resposta e a outra não.
          */}
          {aviso && <Banner kind="warning">{aviso}</Banner>}
          {error && <Banner kind="error">{error}</Banner>}
        </div>
      )}

      {base.status === "loading" ? (
        <div className="min-h-0 flex-1 overflow-y-auto pt-6">
          <ArenaSkeleton columns={2} />
        </div>
      ) : vazio ? (
        /*
          Os cenários moram DENTRO do estado vazio.

          Eram uma faixa permanente de pílulas pretas no topo — a coisa mais
          pesada da tela, e ela é só um atalho para começar. Aqui eles são a
          própria ação do estado vazio, e somem assim que há conversa. Quem
          quiser outro cenário limpa e escolhe de novo.
        */
        <div className="flex min-h-0 flex-1 items-center justify-center overflow-y-auto p-6">
          <div className="w-full max-w-xl space-y-6 text-center">
            <div className="space-y-2">
              <h1 className="text-xl font-semibold tracking-tight text-primary">
                <TextoMetalico fonte="var(--type-page-title)">
                  {t.arena.tituloAbertura}
                </TextoMetalico>
              </h1>
              <p className="mx-auto max-w-[46ch] text-sm leading-relaxed text-secondary">
                {controleIdentidade
                  ? t.arena.descricaoControle
                  : t.arena.descricaoAbertura}
              </p>
            </div>

            {/*
              O CONVITE PARA RETOMAR mora aqui, acima dos cenários.

              A ordem é a das perguntas: "continuo o que eu já estava fazendo?"
              vem antes de "começo de qual cenário?", e é a única das duas que
              some quando não há o que continuar. Retomar sozinho ao montar
              apagaria esta tela inteira — a explicação e os cenários — em toda
              abertura; ver `ConviteDeRetomada` para o resto do argumento.
            */}
            <ConviteDeRetomada retomada={retomada} aoRetomar={retomar} />

            {scenarios.length > 0 && (
              <div className="space-y-2 text-left">
                <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
                  {t.arena.comecarDeCenario}
                </p>
                <div className="grid gap-1.5">
                  {scenarios.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      disabled={busy}
                      onClick={() => {
                        setError(null);
                        send(s.message, targetKeys, s.history, toolPolicy);
                      }}
                      className="group flex w-full items-center gap-2.5 rounded-xl bg-card px-3.5 py-2.5 text-left shadow-sm ring-1 ring-black/[0.04] transition-shadow duration-200 hover:shadow-md disabled:opacity-40"
                    >
                      <span className="min-w-0 flex-1 truncate text-sm text-primary">
                        {s.title}
                      </span>
                      <SendIcon size={14} className="flex-none text-tertiary" />
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      ) : naSala ? (
        <div className={`min-h-0 flex-1 overflow-y-auto py-4 ${RAIL}`}>
          <div className="mx-auto w-full max-w-3xl space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="flex items-center gap-2 text-base font-semibold tracking-tight text-primary">
                {juri.deliberando && (
                  <Orbe estado="weaving" rotulo={t.juri.deliberando} />
                )}
                <TextoMetalico fonte="var(--type-card-title)">
                  {t.juri.tituloDaSala}
                </TextoMetalico>
              </h2>
              <div className="flex items-center gap-2">
                {juri.deliberando && (
                  <ActionButton
                    variant="ghost"
                    size="sm"
                    onClick={juri.desistir}
                  >
                    {t.juri.desistir}
                  </ActionButton>
                )}
                <ActionButton
                  variant="outline"
                  size="sm"
                  icon={<BackIcon size={14} />}
                  onClick={() => setNaSala(false)}
                >
                  {t.juri.voltar}
                </ActionButton>
              </div>
            </div>

            {/* A pergunta julgada fica visível: sem ela o desenho é abstrato. */}
            <p className="max-w-[70ch] border-l-2 border-default pl-3 text-sm leading-relaxed text-secondary">
              {ultimo?.question}
            </p>

            {juri.erro && <Banner kind="error">{juri.erro}</Banner>}

            <SalaDoJuri
              assentos={juri.assentos}
              painel={juri.painel}
              veredito={juri.veredito}
              rotuloA={rotuloA}
              rotuloB={rotuloB}
              deliberando={juri.deliberando}
            />
          </div>
        </div>
      ) : (
        <div className="flex min-h-0 flex-1 flex-col">
          <Arena
            models={activeModels}
            exchanges={exchanges}
            busy={busy}
            writer={effectivePolicy?.writer ?? toolPolicy.writer}
            onConfirm={confirmProposal}
          />
          {/*
            A convocação vive DEPOIS da transcrição, e só quando há par.

            Antes dela seria um controle pedindo uma decisão sobre algo que
            ainda não existe; permanente, seria mobília numa tela cujo objeto é
            a conversa.
          */}
          {temPar && (
            <div className={`flex-none pt-3 ${RAIL}`}>
              <div className="mx-auto flex w-full max-w-3xl justify-end">
                {/* Sem halo: este botão fica colado no compositor, e a mancha
                    de luz cairia dentro da caixa de texto. */}
                <Metal brilho={false}>
                  <ActionButton
                    variant="outline"
                    size="sm"
                    icon={<JudgeIcon size={15} />}
                    onClick={() => setSeletorDeJuriAberto(true)}
                  >
                    {t.juri.avaliarRespostas}
                  </ActionButton>
                </Metal>
              </div>
            </div>
          )}

          <Dialogo
            aberto={seletorDeJuriAberto}
            aoFechar={() => setSeletorDeJuriAberto(false)}
            titulo={t.juri.escolherJurados}
            descricao={t.juri.avaliarRespostasDescricao}
            largura="lg"
          >
            <Convocacao
              embutida
              temPar={temPar}
              ocupado={juri.deliberando}
              candidatos={models.map((m) => ({
                label: m.label,
                ollama_name: m.ollama_name,
              }))}
              aoConvocar={(jurados, candidatos) => {
                setSeletorDeJuriAberto(false);
                setNaSala(true);
                void juri.convocar({
                  message: ultimo.question,
                  responses: { a: respostaA, b: respostaB },
                  jurors: jurados,
                  // Os candidatos entram na conta da FAMÍLIA: jurado da
                  // família de um candidato mede afinidade com o próprio
                  // treino junto com qualidade, e o relatório não tem como
                  // descontar isso depois.
                  candidates: candidatos,
                });
              }}
            />
          </Dialogo>
        </div>
      )}

      {/* Compositor: caixa única de largura contida, com o envio DENTRO dela —
          a ação e o campo são o mesmo objeto. */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const value = input;
          setInput("");
          send(value, targetKeys, undefined, toolPolicy);
        }}
        className={`flex-none pb-4 pt-3 sm:pb-5 ${RAIL}`}
      >
        <div className="mx-auto w-full min-w-0 max-w-3xl">
          {/*
            A CAIXA É ESCURA, e isto estava quebrado.

            O nome da classe era `bg-surface-inverse` — o nome da CSS var, não
            o do utilitário, que é `bg-inverse`. Tailwind não gera nada para
            uma classe que não existe, então a caixa saía transparente: o
            compositor virava um contorno claríssimo sobre a página branca,
            com placeholder cinza em cima. Um campo sem fundo não parece
            campo, e era exatamente essa a queixa.

            Escura é o desenho pretendido: `--surface-inverse` diz
            literalmente "the composer, primary action". Numa tela em que todo
            o resto é branco sobre branco, é a única superfície invertida — o
            olho a encontra sem procurar, e ela não compete com nada porque
            não há outra igual.

            Sem anel de foco no textarea: o `:focus-visible` global já desenha
            um, e a caixa desenhava outro por fora — dois retângulos
            concêntricos são ruído, não affordance.
          */}
          {/*
            O FEIXE CORRE EMBAIXO DA CAIXA enquanto os modelos respondem.

            A caixa é invertida — escura no tema claro, clara no escuro —, então
            o feixe desenha para o fundo `invertido`. O mesmo vale para o anel
            de metal do envio, que fica fraco enquanto não há o que enviar: um
            anel brilhando em volta de um botão desabilitado convida a um clique
            que não faz nada.
          */}
          <Feixe tipo="line" ativo={busy} fundo="invertido">
            <div className="flex items-end gap-2 rounded-2xl bg-inverse px-4 py-2.5 shadow-md transition-shadow duration-200 focus-within:shadow-lg">
              <label htmlFor="arena-input" className="sr-only">
                {t.arena.mensagem}
              </label>
              <textarea
                id="arena-input"
                name="message"
                rows={1}
                placeholder={
                  models.length > 1
                    ? t.arena.perguntarAmbos
                    : t.arena.perguntarUm
                }
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    e.currentTarget.form?.requestSubmit();
                  }
                }}
                className="max-h-40 min-w-0 flex-1 resize-none border-0 bg-transparent px-1 py-1.5 text-base leading-relaxed text-inverse outline-none placeholder:text-inverse-muted focus-visible:ring-0 focus-visible:ring-offset-0"
              />
              <Metal
                variante="circle"
                fundo="invertido"
                forca={!busy && input.trim() ? 1 : 0.3}
              >
                <button
                  type="submit"
                  disabled={busy || !input.trim()}
                  aria-label={
                    busy ? t.arena.gerandoResposta : t.arena.enviarPergunta
                  }
                  className="grid h-9 w-9 flex-none place-items-center rounded-xl bg-page text-primary transition-all duration-200 hover:opacity-90 disabled:opacity-25 focus-visible:ring-0 focus-visible:ring-offset-0"
                >
                  {busy ? <Orbe estado="composing" /> : <SendIcon size={16} />}
                </button>
              </Metal>
            </div>
          </Feixe>

          {/*
            UM fato, e só quando ele importa.

            A linha dizia "Enter envia · Shift Enter nova linha · mesmos
            parâmetros nas duas colunas" — a terceira já está no leitor de
            parâmetros acima, e a segunda é convenção universal. Sobrou uma, e
            ela só aparece com texto digitado: com o campo vazio não há nada
            para enviar, e a dica é mobília abaixo da caixa.
          */}
          <p
            className={`mt-2 text-center text-2xs text-tertiary transition-opacity duration-200 ${
              input.trim() ? "opacity-100" : "opacity-0"
            }`}
            aria-hidden={!input.trim()}
          >
            <kbd>Enter</kbd> {t.arena.enterEnvia}
          </p>
        </div>
      </form>
    </section>
  );
}

export default ArenaPage;
