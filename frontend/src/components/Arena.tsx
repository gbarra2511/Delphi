import { useEffect, useRef } from "react";
import type { ModelInfo, Timings } from "../api";
import type { Answer, Exchange, TraceEntry } from "../hooks/useArena";

function Metrics({ t, best }: { t: Timings; best: boolean }) {
  return (
    <div className="metrics" data-best={String(best)}>
      <span>
        <b>{t.tokens_per_second}</b> tok/s
      </span>
      <span>
        <b>{Math.round(t.ttft_ms)}ms</b> ate o 1º
      </span>
      <span>
        <b>{t.tokens_generated}</b> tokens
      </span>
      <span>
        <b>{(t.total_ms / 1000).toFixed(1)}s</b>
      </span>
    </div>
  );
}

/** Resumo de uma linha para o cabecalho fechado do trace. */
function summarize(payload: Record<string, unknown>): string {
  const entries = Object.entries(payload);
  if (entries.length === 0) return "{}";
  const parts = entries.slice(0, 3).map(([k, v]) => {
    const val =
      Array.isArray(v) ? `[${v.length}]` : typeof v === "object" && v !== null ? "{…}" : String(v);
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
    <details className="trace" data-error={String(isError)}>
      <summary className="trace-head">
        <span data-arrow>{arrow}</span>
        <span className="trace-label">{label}</span>
        <code className="trace-preview">{summarize(entry.payload)}</code>
      </summary>
      <pre>{JSON.stringify(entry.payload, null, 2)}</pre>
    </details>
  );
}

function AnswerView({ answer, best }: { answer: Answer; best: boolean }) {
  return (
    <div className="answer-body">
      <p className="answer-text">
        {answer.text}
        {answer.streaming && <span className="cursor" aria-hidden="true" />}
      </p>
      {answer.trace.map((entry, i) => (
        <Trace key={i} entry={entry} />
      ))}
      {answer.error && <p className="turn-error">{answer.error}</p>}
      {answer.timings && <Metrics t={answer.timings} best={best} />}
    </div>
  );
}

function ExchangeView({ exchange, models }: { exchange: Exchange; models: ModelInfo[] }) {
  // Marca a coluna mais rapida, mas so quando as duas ja concluiram.
  const rates = models
    .map((m) => exchange.answers[m.key]?.timings?.tokens_per_second)
    .filter((v): v is number => typeof v === "number");
  const fastest =
    models.length > 1 && rates.length === models.length ? Math.max(...rates) : null;

  return (
    <article className="exchange">
      <div className="question">
        <span className="question-label">Pergunta</span>
        <p>{exchange.question}</p>
      </div>

      <div className="answers" style={{ "--columns": models.length } as React.CSSProperties}>
        {models.map((m) => {
          const answer = exchange.answers[m.key];
          const best = fastest !== null && answer?.timings?.tokens_per_second === fastest;
          return (
            <div className="answer" data-model={m.key} key={m.key}>
              {answer ? (
                <AnswerView answer={answer} best={best} />
              ) : (
                <p className="answer-absent">Nao participou deste turno.</p>
              )}
            </div>
          );
        })}
      </div>
    </article>
  );
}

function EmptyState({ models }: { models: ModelInfo[] }) {
  return (
    <div className="empty">
      <div className="empty-marks" aria-hidden="true">
        {models.map((m) => (
          <span className="empty-mark" data-model={m.key} key={m.key}>
            {m.key.toUpperCase()}
          </span>
        ))}
      </div>
      <h3>
        {models.length > 1
          ? "A mesma pergunta, dois modelos"
          : `Conversando com ${models[0]?.label ?? "o modelo"}`}
      </h3>
      <p>
        Escolha um cenário acima, ou escreva abaixo e pressione <kbd>Enter</kbd>.
        {models.length > 1 && " Os parâmetros são idênticos nas duas colunas."}
      </p>
    </div>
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
    <div className="arena" ref={scrollRef}>
      <div className="arena-heads" style={{ "--columns": models.length } as React.CSSProperties}>
        {models.map((m) => {
          const streaming = busy && Boolean(last?.answers[m.key]?.streaming);
          return (
            <div className="col-head" data-model={m.key} key={m.key}>
              <span className="col-dot" data-streaming={String(streaming)} />
              <strong>{m.label}</strong>
              {streaming ? (
                <span className="col-status">gerando…</span>
              ) : (
                <code>{m.ollama_name}</code>
              )}
            </div>
          );
        })}
      </div>

      {exchanges.length === 0 ? (
        <EmptyState models={models} />
      ) : (
        <div className="exchanges">
          {exchanges.map((x) => (
            <ExchangeView key={x.id} exchange={x} models={models} />
          ))}
        </div>
      )}
    </div>
  );
}
