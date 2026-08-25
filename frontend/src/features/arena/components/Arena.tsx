import { useEffect, useRef } from "react";
import type { ModelInfo, Timings } from "../api";
import type { Answer, Exchange, TraceEntry } from "../useArena";
import { ArenaIcon, BoltIcon, EmptyState, RAIL } from "../../../shared/ui";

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
      <span className="flex-none text-xs font-normal text-gray-400 dark:text-gray-500">
        {m[2]}
      </span>
    </span>
  );
}

function Metrics({ t, best }: { t: Timings; best: boolean }) {
  return (
    <div
      className={`flex w-fit flex-wrap items-center gap-4 rounded-md px-3 py-1.5 font-mono text-xs tabular-nums ${
        best
          ? "bg-[color:var(--m-soft)] text-[color:var(--m)] ring-1 ring-[color:var(--m-line)]"
          : "bg-gray-100 text-gray-500 dark:bg-dark-elevated dark:text-gray-400"
      }`}
      title={best ? "Mais rapido do turno" : undefined}
    >
      <span className="inline-flex items-center gap-1.5">
        {best && <BoltIcon size={12} className="flex-none" />}
        <b
          className={
            best
              ? "font-semibold"
              : "font-semibold text-gray-900 dark:text-gray-100"
          }
        >
          {t.tokens_per_second}
        </b>{" "}
        tok/s
      </span>
      <span>
        <b className="font-semibold text-gray-900 dark:text-gray-100">
          {Math.round(t.ttft_ms)}ms
        </b>{" "}
        ate o 1º
      </span>
      <span>
        <b className="font-semibold text-gray-900 dark:text-gray-100">
          {t.tokens_generated}
        </b>{" "}
        tokens
      </span>
      <span>
        <b className="font-semibold text-gray-900 dark:text-gray-100">
          {(t.total_ms / 1000).toFixed(1)}s
        </b>
      </span>
    </div>
  );
}

/** Resumo de uma linha para o cabecalho fechado do trace. */
function summarize(payload: Record<string, unknown>): string {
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

function Trace({ entry }: { entry: TraceEntry }) {
  const isError = entry.kind === "result" && "error" in entry.payload;
  const arrow = entry.kind === "call" ? "→" : isError ? "✕" : "←";
  const label =
    entry.kind === "call"
      ? `chamou ${entry.tool}`
      : isError
        ? `${entry.tool} — ${String(entry.payload.error)}`
        : `${entry.tool} respondeu`;

  return (
    <details
      className={`group overflow-hidden rounded-lg ${
        isError
          ? "bg-red-50 dark:bg-red-900/20"
          : "bg-gray-100 dark:bg-dark-elevated"
      }`}
    >
      <summary
        className={`trace-summary flex cursor-pointer select-none items-center gap-2 px-4 py-3 font-mono text-xs transition-colors duration-200 ${
          isError
            ? "text-red-700 dark:text-red-300"
            : "text-gray-600 hover:bg-gray-200 dark:text-gray-300 dark:hover:bg-dark-hover"
        }`}
      >
        <span
          className={`flex-none font-bold ${isError ? "" : "text-[color:var(--m)]"}`}
          aria-hidden="true"
        >
          {arrow}
        </span>
        <span className="flex-none">{label}</span>
        <code className="min-w-0 flex-1 truncate text-right text-gray-400 group-open:hidden dark:text-gray-500">
          {summarize(entry.payload)}
        </code>
      </summary>
      <pre className="overflow-x-auto px-4 pb-4 font-mono text-xs leading-relaxed text-gray-600 dark:text-gray-300">
        {JSON.stringify(entry.payload, null, 2)}
      </pre>
    </details>
  );
}

function AnswerView({ answer, best }: { answer: Answer; best: boolean }) {
  return (
    <div className="flex flex-col gap-3">
      <p className="m-0 whitespace-pre-wrap text-[17px] leading-[1.68] text-gray-900 [overflow-wrap:anywhere] dark:text-gray-100">
        {answer.text}
        {answer.streaming && (
          <span className="cursor-stream" aria-hidden="true" />
        )}
      </p>
      {answer.trace.map((entry, i) => (
        <Trace key={i} entry={entry} />
      ))}
      {answer.error && (
        <p
          role="alert"
          className="m-0 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-300"
        >
          {answer.error}
        </p>
      )}
      {answer.timings && <Metrics t={answer.timings} best={best} />}
    </div>
  );
}

function ExchangeView({
  exchange,
  models,
}: {
  exchange: Exchange;
  models: ModelInfo[];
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
    <article className="flex flex-col gap-5 border-b border-gray-200 py-6 last:border-b-0 dark:border-dark-border">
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
        <p className="m-0 max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-gray-900 px-4 py-2.5 text-base leading-relaxed text-white [overflow-wrap:anywhere] sm:max-w-[70%] dark:bg-gray-100 dark:text-gray-900">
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
                      ? "bg-gray-900 text-white dark:bg-gray-100 dark:text-gray-900"
                      : "border-2 border-gray-900 text-gray-900 dark:border-gray-100 dark:text-gray-100"
                  }`}
                  aria-hidden="true"
                >
                  {m.key.toUpperCase()}
                </span>
                <RotuloModelo
                  label={m.label}
                  className="text-xs font-semibold text-gray-700 dark:text-gray-300"
                />
              </div>

              {answer ? (
                <AnswerView answer={answer} best={best} />
              ) : (
                <p className="m-0 text-sm italic text-gray-400 dark:text-gray-500">
                  Nao participou deste turno.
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
}: {
  models: ModelInfo[];
  exchanges: Exchange[];
  busy: boolean;
}) {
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
      {/* Cabecalhos grudam no topo — a coluna continua identificada ao rolar. */}
      <div
        className="answers-grid sticky top-0 z-10 hidden border-b border-gray-200 bg-white pb-3 pt-1 md:grid dark:border-dark-border dark:bg-dark-500"
        style={{ "--columns": models.length } as React.CSSProperties}
      >
        {models.map((m) => {
          const streaming = busy && Boolean(last?.answers[m.key]?.streaming);
          return (
            <div
              key={m.key}
              data-model={m.key}
              className="flex min-w-0 items-center gap-3 rounded-lg border border-gray-200 bg-white px-3 py-2.5 shadow-sm dark:border-dark-border dark:bg-dark-elevated dark:shadow-dark-sm"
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
                    ? "bg-gray-900 text-white dark:bg-gray-100 dark:text-gray-900"
                    : "border-2 border-gray-900 text-gray-900 dark:border-gray-100 dark:text-gray-100"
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
                  className="block text-sm font-semibold leading-tight text-gray-900 dark:text-gray-100"
                />
                <code className="mt-0.5 block truncate font-mono text-xs leading-tight text-gray-400 dark:text-gray-500">
                  {m.ollama_name}
                </code>
              </div>

              {streaming && (
                <span className="flex-none whitespace-nowrap rounded-full bg-gray-900 px-2 py-0.5 text-xs font-medium text-white dark:bg-gray-100 dark:text-gray-900">
                  gerando…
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
          icon={
            <div className="rounded-xl bg-gray-900 p-3.5 shadow-lg shadow-gray-900/20 dark:bg-gray-100">
              <ArenaIcon
                size={28}
                strokeWidth={1.75}
                className="text-white dark:text-gray-900"
              />
            </div>
          }
          title={
            models.length > 1
              ? "A mesma pergunta, dois modelos"
              : `Conversando com ${models[0]?.label ?? "o modelo"}`
          }
          description={
            <>
              Escolha um cenário acima, ou escreva abaixo e pressione{" "}
              <kbd>Enter</kbd>.
              {models.length > 1 &&
                " Os parâmetros são idênticos nas duas colunas."}
            </>
          }
        />
      ) : (
        <div className="flex flex-col">
          {exchanges.map((x) => (
            <ExchangeView key={x.id} exchange={x} models={models} />
          ))}
        </div>
      )}
    </div>
  );
}
