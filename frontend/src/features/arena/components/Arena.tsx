import { useEffect, useRef } from "react";
import type { ModelInfo, Timings } from "../api";
import type { Answer, Exchange, TraceEntry } from "../useArena";
import {
  ArenaIcon,
  BoltIcon,
  EmptyState,
  MidiasDaResposta,
  ModelSeal,
  Orbe,
  RAIL,
  RespostaFormatada,
  ResultadosDeFerramentas,
} from "../../../shared/ui";
import { digestsDeResultados } from "../../../shared/lib/ativos";
import { midiasDeResultados } from "../../../shared/lib/resultadosImobiliarios";
import { duracaoMs } from "../../../shared/lib/format";
import { useT, type Dicionario } from "../../../shared/i18n";

/**
 * Rótulo do modelo.
 *
 * `models.yaml` traz coisas como "Com augmentation (placeholder)". O
 * parentético é ressalva, não nome: no cabeçalho ele competia com o rótulo em
 * peso igual e empurrava o nome real para fora em telas estreitas. Aqui ele
 * desce um degrau de peso e cor, e o nome fica sozinho na primeira leitura.
 */
function RotuloModelo({
  label,
  className = "",
}: {
  label: string;
  className?: string;
}) {
  const m = label.match(/^(.*?)\s*\(([^)]+)\)\s*$/);
  if (!m) return <span className={`truncate ${className}`}>{label}</span>;
  return (
    <span className={`inline-flex min-w-0 items-baseline gap-1.5 ${className}`}>
      <span className="truncate">{m[1]}</span>
      <span className="flex-none text-xs font-normal text-tertiary">
        {m[2]}
      </span>
    </span>
  );
}

function IdentidadeDoModelo({
  model,
  streaming = false,
  compacta = false,
  t,
}: {
  model: ModelInfo;
  streaming?: boolean;
  compacta?: boolean;
  t: Dicionario;
}) {
  return (
    <div
      data-model={model.key}
      className={
        compacta
          ? "inline-flex w-fit max-w-full items-center gap-2.5 rounded-lg border border-default bg-card px-2.5 py-1.5 shadow-sm"
          : "flex min-h-10 w-fit max-w-full min-w-0 items-center gap-2.5 rounded-lg border border-default bg-card px-3 py-2 shadow-sm"
      }
    >
      <ModelSeal modelKey={model.key} size={compacta ? 20 : 24} />
      <div className="min-w-0 flex-1">
        <RotuloModelo
          label={model.label}
          className={`block font-semibold leading-tight text-primary ${
            compacta ? "text-xs" : "text-sm"
          }`}
        />
        {!compacta && (
          <code className="mt-0.5 block truncate font-mono text-2xs leading-tight text-tertiary">
            {model.ollama_name}
          </code>
        )}
      </div>
      {streaming && (
        <span className="inline-flex flex-none items-center gap-1 whitespace-nowrap rounded-full bg-[color:var(--m-soft)] py-0.5 pl-0.5 pr-2 text-2xs font-medium text-[color:var(--m)]">
          <Orbe estado="composing" />
          {t.arena.gerando}
        </span>
      )}
    </div>
  );
}

function Metrics({
  t: timings,
  best,
  dic,
}: {
  t: Timings;
  best: boolean;
  dic: Dicionario;
}) {
  return (
    <div
      className={`flex w-fit flex-wrap items-center gap-4 rounded-md px-3 py-1.5 font-mono text-xs tabular-nums ${
        best
          ? "bg-[color:var(--m-soft)] text-[color:var(--m)] ring-1 ring-[color:var(--m-line)]"
          : "bg-sunken text-secondary"
      }`}
      title={best ? dic.arena.turnoMaisRapido : undefined}
    >
      <span className="inline-flex items-center gap-1.5">
        {best && <BoltIcon size={12} className="flex-none" />}
        <b className={best ? "font-semibold" : "font-semibold text-primary"}>
          {timings.tokens_per_second}
        </b>{" "}
        tok/s
      </span>
      <span>
        <b className="font-semibold text-primary">
          {Math.round(timings.ttft_ms)}ms
        </b>{" "}
        {dic.arena.ateOPrimeiroToken}
      </span>
      <span>
        <b className="font-semibold text-primary">{timings.tokens_generated}</b>{" "}
        tokens
      </span>
      <span>
        <b className="font-semibold text-primary">
          {duracaoMs(timings.total_ms)}
        </b>
      </span>
    </div>
  );
}

/** Resumo estrutural: nunca coloca valores potencialmente pessoais no header. */
function summarize(payload: unknown): string {
  /*
    Resultado de ferramenta pode ser TEXTO — `discoverAvailableMedias` devolve o
    catálogo em texto de propósito. `Object.entries("Nome do…")` não levanta, e
    é pior por isso: devolve os CARACTERES indexados, e o cabeçalho do trace
    mostrava `0: N  1: o  2: m  …` como se fosse um objeto de três campos.
  */
  if (typeof payload === "string") {
    return "text";
  }
  if (typeof payload !== "object" || payload === null) return String(payload);

  const entries = Object.entries(payload);
  if (entries.length === 0) return "{}";
  return (
    entries
      .slice(0, 4)
      .map(([key]) => key)
      .join(" · ") + (entries.length > 4 ? " · …" : "")
  );
}

function nomesDosCamposDoLead(argumentos: Record<string, unknown>): string[] {
  const content = ["patch", "values", "data"].reduce<unknown>(
    (found, key) =>
      found ??
      (typeof argumentos[key] === "object" && argumentos[key] !== null
        ? argumentos[key]
        : undefined),
    undefined
  );
  const source =
    typeof content === "object" && content !== null
      ? (content as Record<string, unknown>)
      : argumentos;
  return Object.keys(source).filter(
    (key) => !["operation", "lead_context_id", "lead_id"].includes(key)
  );
}

function argumentosVisiveis(entry: TraceEntry): unknown {
  if (entry.tool !== "update_lead_data") return entry.arguments;
  // Dados pessoais nunca chegam ao DOM. A auditoria visual só precisa saber
  // quais campos o modelo tentou atualizar, não os seus valores.
  return { fields: nomesDosCamposDoLead(entry.arguments) };
}

function erroDoResultado(entry: TraceEntry): string | null {
  const payload = entry.result;
  return entry.hasResult &&
    typeof payload === "object" &&
    payload !== null &&
    "error" in payload
    ? String((payload as { error: unknown }).error)
    : null;
}

function statusDaTool(entry: TraceEntry, t: Dicionario): string {
  const payload = entry.result;
  const reason =
    typeof payload === "object" && payload !== null && "reason" in payload
      ? String((payload as { reason: unknown }).reason)
      : null;
  if (erroDoResultado(entry)) return t.arena.toolFalhou;
  if (reason === "not_writer") return t.arena.toolOutroGravador;
  switch (entry.outcome) {
    case "written":
      return t.arena.toolGravado;
    case "pending_confirmation":
      return t.arena.toolPendente;
    case "already_committed":
      return t.arena.toolJaGravado;
    case "already_pending":
      return t.arena.toolJaPendente;
    case "dry_run":
      return t.arena.toolSimulado;
    case "rejected":
      return t.arena.toolRejeitado;
    case "skipped":
      return t.arena.toolIgnorado;
    case "failed":
      return t.arena.toolFalhou;
    default:
      return entry.hasResult ? t.arena.toolConcluido : t.arena.toolEmExecucao;
  }
}

function Trace({ entry, t }: { entry: TraceEntry; t: Dicionario }) {
  /*
    `in` SÓ VALE SOBRE OBJETO, e o resultado de ferramenta nem sempre é um.

    `ToolRegistry.execute` devolve `dict | str`, e `discoverAvailableMedias`
    devolve TEXTO de propósito — é assim que o dataset real responde, e os
    modelos foram fine-tunados lendo essa forma. `"error" in "Nome do
    empreendimento: …"` levanta `TypeError`, e o `ErrorBoundary` do router
    trocava a Arena inteira por uma tela de erro.

    O defeito é antigo e nunca tinha aparecido porque ninguém tinha exercitado
    uma ferramenta de texto na Arena — só apareceu quando as fotos passaram a
    chegar na conversa e alguém finalmente pediu o catálogo.
  */
  const erroDaFerramenta = erroDoResultado(entry);
  const isError = erroDaFerramenta !== null;
  const argumentos = argumentosVisiveis(entry);

  return (
    <div
      className={`overflow-hidden rounded-lg ${
        isError ? "bg-red-50 dark:bg-red-900/20" : "bg-sunken"
      }`}
    >
      <div
        className={`flex items-center gap-2 px-4 py-3 font-mono text-xs ${
          isError ? "text-red-700 dark:text-red-300" : "text-secondary"
        }`}
      >
        <span className="min-w-0 flex-1 truncate font-semibold text-primary">
          {entry.tool}
        </span>
        <span className="flex-none text-right text-tertiary">
          {statusDaTool(entry, t)}
        </span>
      </div>

      <details className="border-t border-subtle px-4 py-2.5">
        <summary className="trace-summary cursor-pointer text-xs font-medium text-secondary">
          {t.arena.toolArgumentos} · {summarize(argumentos)}
        </summary>
        <pre className="mt-2 overflow-x-auto font-mono text-xs leading-relaxed text-secondary">
          {JSON.stringify(argumentos, null, 2)}
        </pre>
      </details>

      {entry.hasResult && (
        <details className="border-t border-subtle px-4 py-2.5">
          <summary className="trace-summary cursor-pointer text-xs font-medium text-secondary">
            {t.arena.toolResultado} · {summarize(entry.result)}
          </summary>
          <pre className="mt-2 overflow-x-auto font-mono text-xs leading-relaxed text-secondary">
            {JSON.stringify(entry.result, null, 2)}
          </pre>
        </details>
      )}
    </div>
  );
}

function StatusDoLead({
  entry,
  podeConfirmar,
  onConfirm,
  t,
}: {
  entry: TraceEntry;
  podeConfirmar: boolean;
  onConfirm: (traceId: string, proposalId: string) => void;
  t: Dicionario;
}) {
  const pendente =
    entry.outcome === "pending_confirmation" && Boolean(entry.proposalId);
  return (
    <div
      aria-live="polite"
      className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-lg border border-default bg-card px-3 py-2.5 text-xs shadow-sm"
    >
      <span className="font-semibold text-primary">{t.arena.leadTitulo}</span>
      <span className="min-w-0 flex-1 text-secondary">
        {statusDaTool(entry, t)}
      </span>
      {pendente && podeConfirmar && entry.proposalId && (
        <button
          type="button"
          disabled={entry.confirming}
          onClick={() => onConfirm(entry.id, entry.proposalId!)}
          className="min-h-9 rounded-lg bg-action px-3 font-semibold text-action-fg transition-opacity duration-200 hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {entry.confirming
            ? t.arena.toolConfirmando
            : t.arena.toolConfirmarEscrita}
        </button>
      )}
      {entry.confirmationError && (
        <p role="alert" className="w-full text-invalid-fg">
          {entry.confirmationError}
        </p>
      )}
    </div>
  );
}

function AnswerView({
  answer,
  best,
  t,
  modelKey,
  writer,
  onConfirm,
}: {
  answer: Answer;
  best: boolean;
  t: Dicionario;
  modelKey: string;
  writer: string | null;
  onConfirm: (traceId: string, proposalId: string) => void;
}) {
  /*
    As imagens saem do RESULTADO das ferramentas desta resposta.

    Não há evento próprio no stream, e não deveria haver: quem mostrou a imagem
    foi a ferramenta, e o digest já veio no retorno dela (`medias[].sha256`).
    Derivar aqui é o que garante que a bolha nunca desenhe uma foto que o modelo
    não recebeu — e é a mesma derivação que o servidor faz para gravar
    `RespostaGravada.assets`, contra o mesmo campo.
  */
  /*
    A LISTA GRAVADA GANHA da derivada, quando ela existe.

    `answer.assets` só existe em turno que voltou do disco, e ali ela é a fonte
    melhor: é a mesma lista que a auditoria usa, ordenada e sem repetição nos
    dois backends do store, e sobrevive a um `tool_calls` podado. Ao vivo não há
    outra fonte que a derivação abaixo — o turno ainda não foi gravado.

    Digest sem bytes não quebra a bolha: `MidiasDaResposta` troca a imagem por um
    quadro do mesmo tamanho que mostra o digest e diz que os bytes saíram do
    acervo.
  */
  const resultados = answer.trace
    .filter((e) => e.hasResult)
    .map((e) => e.result);
  const digests = answer.assets ?? digestsDeResultados(resultados);
  const descritos = new Set(
    midiasDeResultados(resultados).midias.flatMap((midia) =>
      midia.sha ? [midia.sha] : []
    )
  );
  const digestsSemDescricao = digests.filter((sha) => !descritos.has(sha));

  /*
    O QUE O MODELO ESTÁ FAZENDO enquanto não há texto para ler.

    Uma ferramenta sem resultado é a espera mais longa do turno — a busca no
    catálogo, a foto — e ela ficava invisível: a coluna parada com um cursor
    piscando, e o rastro que diria o motivo dobrado dentro de um `details`.
  */
  const ferramentaRodando = answer.streaming
    ? answer.trace.find((entry) => !entry.hasResult)
    : undefined;

  return (
    <div className="flex flex-col gap-3">
      {ferramentaRodando ? (
        <p className="m-0 flex min-w-0 items-center gap-2 text-xs text-tertiary">
          <Orbe estado="searching" />
          <span className="mono min-w-0 truncate text-primary">
            {ferramentaRodando.tool}
          </span>
          <span className="flex-none">{t.arena.toolEmExecucao}</span>
        </p>
      ) : answer.streaming && !answer.text ? (
        <p className="m-0 flex items-center gap-2 text-xs text-tertiary">
          <Orbe estado="breathing" />
          {t.arena.gerando}
        </p>
      ) : null}
      <RespostaFormatada texto={answer.text} streaming={answer.streaming} />
      <ResultadosDeFerramentas resultados={resultados} />
      <MidiasDaResposta digests={digestsSemDescricao} />
      {answer.trace
        .filter((entry) => entry.tool === "update_lead_data")
        .map((entry) => (
          <StatusDoLead
            key={entry.id}
            entry={entry}
            podeConfirmar={(entry.writer ?? writer) === modelKey}
            onConfirm={onConfirm}
            t={t}
          />
        ))}
      {answer.trace.length > 0 && (
        <details className="group rounded-lg bg-sunken">
          <summary className="trace-summary cursor-pointer select-none px-4 py-3 text-xs font-medium text-secondary transition-colors duration-200 hover:bg-pressed">
            {t.midias.rastroTecnico} · {answer.trace.length}
          </summary>
          <div className="space-y-2 border-t border-subtle p-2">
            {answer.trace.map((entry) => (
              <Trace key={entry.id} entry={entry} t={t} />
            ))}
          </div>
        </details>
      )}
      {answer.error && (
        <p
          role="alert"
          className="m-0 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-300"
        >
          {answer.error}
        </p>
      )}
      {answer.timings && <Metrics t={answer.timings} best={best} dic={t} />}
    </div>
  );
}

function ExchangeView({
  exchange,
  models,
  t,
  writer,
  onConfirm,
}: {
  exchange: Exchange;
  models: ModelInfo[];
  t: Dicionario;
  writer: string | null;
  onConfirm: (model: string, traceId: string, proposalId: string) => void;
}) {
  // Marca a coluna mais rapida, mas so quando as duas ja concluiram.
  const rates = models
    .map((m) => exchange.answers[m.key]?.timings?.tokens_per_second)
    .filter((v): v is number => typeof v === "number");
  const fastest =
    models.length > 1 && rates.length === models.length
      ? Math.max(...rates)
      : null;

  return (
    <article className="flex flex-col gap-5 border-b border-default py-6 last:border-b-0">
      {/*
        Pergunta como balao de chat: preto, alinhado a direita.

        A posicao substitui o rotulo. Balao escuro encostado a direita e a
        convencao universal de "isto foi o usuario que disse" — o "PERGUNTA"
        em versalete e o icone ao lado viraram redundancia pura, e sairam.

        A pergunta continua aparecendo UMA vez, em largura total, e nao
        duplicada por coluna: ela e a mesma para os dois modelos, que e o
        argumento inteiro da arena.
      */}
      <div className="flex justify-end">
        <p className="m-0 max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-action px-4 py-2.5 text-base leading-relaxed text-action-fg [overflow-wrap:anywhere] sm:max-w-[70%]">
          {exchange.question}
        </p>
      </div>

      <div
        className="answers-grid items-start"
        style={{ "--columns": models.length } as React.CSSProperties}
      >
        {models.map((m) => {
          const answer = exchange.answers[m.key];
          const best =
            fastest !== null && answer?.timings?.tokens_per_second === fastest;
          return (
            <div
              key={m.key}
              data-model={m.key}
              className="rail-model min-w-0 border-l-2 border-[color:var(--m-line)] pl-4 md:pl-5"
            >
              {/*
                Empilhado no celular, o cabecalho fixo do topo nao identifica
                mais qual coluna e qual. O rotulo abaixo de `md` faz esse papel.
              */}
              <div className="mb-3 md:hidden">
                <IdentidadeDoModelo model={m} compacta t={t} />
              </div>

              {answer ? (
                <AnswerView
                  answer={answer}
                  best={best}
                  t={t}
                  modelKey={m.key}
                  writer={writer}
                  onConfirm={(traceId, proposalId) =>
                    onConfirm(m.key, traceId, proposalId)
                  }
                />
              ) : (
                <p className="m-0 text-sm italic text-tertiary">
                  {t.arena.naoParticipouTurno}
                </p>
              )}
            </div>
          );
        })}
      </div>
    </article>
  );
}

export function Arena({
  models,
  exchanges,
  busy,
  writer,
  onConfirm,
}: {
  models: ModelInfo[];
  exchanges: Exchange[];
  busy: boolean;
  writer: string | null;
  onConfirm: (model: string, traceId: string, proposalId: string) => void;
}) {
  const t = useT();
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = scrollRef.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [exchanges]);

  const last = exchanges[exchanges.length - 1];

  return (
    <div
      ref={scrollRef}
      className={`flex flex-1 min-h-0 flex-col overflow-y-auto scrollbar-thin pb-6 ${RAIL}`}
    >
      {/*
        Cards compactos, sem preencher a coluna. A cor fica contida no selo
        A/B; o fundo neutro não se expande nem cria uma faixa concorrendo com
        a conversa.
      */}
      <div
        className="answers-grid sticky top-0 z-10 hidden border-b border-default bg-page py-2 md:grid"
        style={{ "--columns": models.length } as React.CSSProperties}
      >
        {models.map((m) => {
          const streaming = busy && Boolean(last?.answers[m.key]?.streaming);
          return (
            <IdentidadeDoModelo
              key={m.key}
              model={m}
              streaming={streaming}
              t={t}
            />
          );
        })}
      </div>

      {exchanges.length === 0 ? (
        // `m-auto` centra o vazio no scroller; com trocas, a lista manda no fluxo.
        <EmptyState
          className="m-auto"
          icon={<ArenaIcon size={24} strokeWidth={1.75} />}
          title={
            models.length > 1
              ? t.arena.tituloAbertura
              : t.arena.conversandoCom(models[0]?.label ?? t.arena.oModelo)
          }
          description={
            <>
              {t.arena.escolhaCenarioOuEscreva} <kbd>Enter</kbd>.
              {models.length > 1 && ` ${t.arena.parametrosIguaisNasColunas}`}
            </>
          }
        />
      ) : (
        <div className="flex flex-col">
          {exchanges.map((x) => (
            <ExchangeView
              key={x.id}
              exchange={x}
              models={models}
              t={t}
              writer={writer}
              onConfirm={onConfirm}
            />
          ))}
        </div>
      )}
    </div>
  );
}
