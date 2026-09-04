import { useEffect, useRef } from "react";
import type { ModelInfo, Timings } from "../api";
import type { Answer, Exchange, TraceEntry } from "../useArena";
import {
  ArenaIcon,
  BoltIcon,
  EmptyState,
  MidiasDaResposta,
  RAIL,
} from "../../../shared/ui";
import { digestsDeResultados } from "../../../shared/lib/ativos";
import { duracaoMs } from "../../../shared/lib/format";
import { useT, type Dicionario } from "../../../shared/i18n";
import { ControleDeAutoScroll } from "../autoScroll";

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

/** Resumo de uma linha para o cabecalho fechado do trace. */
function summarize(payload: unknown): string {
  /*
    Resultado de ferramenta pode ser TEXTO — `discoverAvailableMedias` devolve o
    catálogo em texto de propósito. `Object.entries("Nome do…")` não levanta, e
    é pior por isso: devolve os CARACTERES indexados, e o cabeçalho do trace
    mostrava `0: N  1: o  2: m  …` como se fosse um objeto de três campos.
  */
  if (typeof payload === "string") {
    const limpo = payload.replace(/\s+/g, " ").trim();
    return limpo.length > 60 ? limpo.slice(0, 60) + "…" : limpo;
  }
  if (typeof payload !== "object" || payload === null) return String(payload);

  const entries = Object.entries(payload);
  if (entries.length === 0) return "{}";
  const parts = entries.slice(0, 3).map(([k, v]) => {
    const val = Array.isArray(v)
      ? `[${v.length}]`
      : typeof v === "object" && v !== null
        ? "{…}"
        : String(v);
    return `${k}: ${val.length > 16 ? val.slice(0, 16) + "…" : val}`;
  });
  return parts.join("  ") + (entries.length > 3 ? "  …" : "");
}

function Trace({
  entry,
  onConfirm,
  t,
}: {
  entry: TraceEntry;
  onConfirm: (callId: string | undefined, proposalId: string) => void;
  t: Dicionario;
}) {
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
  const payload: unknown = entry.result;
  const erroDaFerramenta =
    entry.result !== undefined &&
    typeof payload === "object" &&
    payload !== null &&
    "error" in payload
      ? String((payload as { error: unknown }).error)
      : null;
  const isError = erroDaFerramenta !== null;
  const reason =
    typeof payload === "object" && payload !== null && "reason" in payload
      ? String((payload as { reason: unknown }).reason)
      : null;
  const outcome =
    entry.outcome ?? (entry.result === undefined ? "proposed" : null);
  const status = isError
    ? t.arena.toolFalhou
    : reason === "not_writer"
      ? t.arena.toolOutroGravador
      : outcome === "written"
        ? t.arena.toolGravado
        : outcome === "pending_confirmation"
          ? t.arena.toolPendente
          : outcome === "already_committed"
            ? t.arena.toolJaGravado
            : outcome === "already_pending"
              ? t.arena.toolJaPendente
              : outcome === "dry_run"
                ? t.arena.toolSimulado
                : t.arena.toolProposto;

  return (
    <article
      className={`group overflow-hidden rounded-lg ${
        isError ? "bg-red-50 dark:bg-red-900/20" : "bg-sunken"
      }`}
    >
      <div
        className={`flex items-center gap-2 px-4 py-3 font-mono text-xs ${
          isError ? "text-red-700 dark:text-red-300" : "text-secondary"
        }`}
      >
        <span
          className={`flex-none font-bold ${isError ? "" : "text-[color:var(--m)]"}`}
          aria-hidden="true"
        >
          {isError ? "✕" : "→"}
        </span>
        <span className="min-w-0 flex-1 truncate font-semibold text-primary">
          {entry.tool}
        </span>
        <span className="text-right text-tertiary">{status}</span>
      </div>

      <details className="border-t border-subtle px-4 py-2.5">
        <summary className="trace-summary cursor-pointer text-xs font-medium text-secondary">
          {t.arena.toolArgumentos} · {summarize(entry.arguments)}
        </summary>
        <pre className="mt-2 overflow-x-auto font-mono text-xs leading-relaxed text-secondary">
          {JSON.stringify(entry.arguments, null, 2)}
        </pre>
      </details>

      {entry.result !== undefined && (
        <details className="border-t border-subtle px-4 py-2.5">
          <summary className="trace-summary cursor-pointer text-xs font-medium text-secondary">
            {t.arena.toolResultado} · {summarize(entry.result)}
          </summary>
          <pre className="mt-2 overflow-x-auto font-mono text-xs leading-relaxed text-secondary">
            {JSON.stringify(entry.result, null, 2)}
          </pre>
        </details>
      )}

      {entry.outcome === "pending_confirmation" && entry.proposalId && (
        <div className="border-t border-subtle px-4 py-3">
          <button
            type="button"
            disabled={entry.confirming}
            onClick={() => onConfirm(entry.callId, entry.proposalId!)}
            className="min-h-11 rounded-lg bg-action px-3 text-xs font-semibold text-action-fg transition-opacity duration-200 hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {entry.confirming
              ? t.arena.toolConfirmando
              : t.arena.toolConfirmarEscrita}
          </button>
          {entry.confirmationError && (
            <p
              role="alert"
              className="mt-2 text-xs text-red-700 dark:text-red-300"
            >
              {entry.confirmationError}
            </p>
          )}
        </div>
      )}
    </article>
  );
}

function AnswerView({
  answer,
  best,
  t,
  onConfirm,
}: {
  answer: Answer;
  best: boolean;
  t: Dicionario;
  onConfirm: (callId: string | undefined, proposalId: string) => void;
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
  const digests =
    answer.assets ??
    digestsDeResultados(
      answer.trace.filter((e) => e.result !== undefined).map((e) => e.result)
    );

  return (
    <div className="flex flex-col gap-3">
      <p className="m-0 whitespace-pre-wrap text-base leading-relaxed text-primary [overflow-wrap:anywhere]">
        {answer.text}
        {answer.streaming && (
          <span className="cursor-stream" aria-hidden="true" />
        )}
      </p>
      <MidiasDaResposta digests={digests} />
      {answer.trace.map((entry, i) => (
        <Trace
          key={entry.callId ?? i}
          entry={entry}
          onConfirm={onConfirm}
          t={t}
        />
      ))}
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
  onConfirm,
}: {
  exchange: Exchange;
  models: ModelInfo[];
  t: Dicionario;
  onConfirm: (
    model: string,
    callId: string | undefined,
    proposalId: string
  ) => void;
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
              <div className="mb-2 flex items-center gap-2 md:hidden">
                <span
                  className={`grid h-5 w-5 flex-none place-items-center rounded text-[0.625rem] font-bold ${
                    m.key === "a"
                      ? "bg-action text-action-fg"
                      : "border-2 border-[color:var(--text-primary)] text-primary"
                  }`}
                  aria-hidden="true"
                >
                  {m.key.toUpperCase()}
                </span>
                <RotuloModelo
                  label={m.label}
                  className="text-xs font-semibold text-secondary"
                />
              </div>

              {answer ? (
                <AnswerView
                  answer={answer}
                  best={best}
                  t={t}
                  onConfirm={(callId, proposalId) =>
                    onConfirm(m.key, callId, proposalId)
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
  onConfirm,
}: {
  models: ModelInfo[];
  exchanges: Exchange[];
  busy: boolean;
  onConfirm: (
    model: string,
    callId: string | undefined,
    proposalId: string
  ) => void;
}) {
  const t = useT();
  const scrollRef = useRef<HTMLDivElement>(null);
  const autoScrollRef = useRef<ControleDeAutoScroll | null>(null);
  autoScrollRef.current ??= new ControleDeAutoScroll();

  useEffect(() => {
    const node = scrollRef.current;
    if (node) autoScrollRef.current?.atualizarConteudo(node);
  }, [exchanges]);

  const last = exchanges[exchanges.length - 1];

  return (
    <div
      ref={scrollRef}
      onScroll={(event) =>
        autoScrollRef.current?.registrarScroll(event.currentTarget)
      }
      className={`flex flex-1 min-h-0 flex-col overflow-y-auto scrollbar-thin pb-6 ${RAIL}`}
    >
      {/* Cabecalhos grudam no topo — a coluna continua identificada ao rolar. */}
      <div
        className="answers-grid sticky top-0 z-10 hidden border-b border-default bg-card pb-3 pt-1 md:grid"
        style={{ "--columns": models.length } as React.CSSProperties}
      >
        {models.map((m) => {
          const streaming = busy && Boolean(last?.answers[m.key]?.streaming);
          return (
            <div
              key={m.key}
              data-model={m.key}
              className="flex min-w-0 items-center gap-3 rounded-lg border border-default bg-card px-3 py-2.5 shadow-sm dark:shadow-dark-sm"
            >
              {/*
                Selo A/B. Em preto e branco a letra é o identificador mais
                direto que existe — o ponto colorido de antes não dizia QUAL
                coluna era, só que havia duas. Preenchido no A, vazado no B:
                a mesma distinção por forma dos filetes.
              */}
              <span
                className={`grid h-7 w-7 flex-none place-items-center rounded-md text-xs font-bold ${
                  m.key === "a"
                    ? "bg-action text-action-fg"
                    : "border-2 border-[color:var(--text-primary)] text-primary"
                } ${streaming ? "dot-stream" : ""}`}
                aria-hidden="true"
              >
                {m.key.toUpperCase()}
              </span>

              {/*
                Nome e id empilhados. Lado a lado com `ml-auto`, o id ficava a
                900px do nome numa tela larga — dois dados do mesmo objeto sem
                nada que os ligasse. Empilhados, a proximidade faz o trabalho.
              */}
              <div className="min-w-0 flex-1">
                <RotuloModelo
                  label={m.label}
                  className="block text-sm font-semibold leading-tight text-primary"
                />
                <code className="mt-0.5 block truncate font-mono text-xs leading-tight text-tertiary">
                  {m.ollama_name}
                </code>
              </div>

              {streaming && (
                <span className="flex-none whitespace-nowrap rounded-full bg-action px-2 py-0.5 text-xs font-medium text-action-fg">
                  {t.arena.gerando}
                </span>
              )}
            </div>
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
              onConfirm={onConfirm}
            />
          ))}
        </div>
      )}
    </div>
  );
}
