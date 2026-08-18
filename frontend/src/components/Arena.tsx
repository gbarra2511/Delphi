import { useEffect, useRef } from "react";
import type { ModelInfo, Timings } from "../api";
import type { Threads, TraceEntry, Turn } from "../hooks/useArena";

function Metrics({ t }: { t: Timings }) {
  return (
    <div className="metrics">
      <span>
        <b>{t.tokens_per_second}</b> tok/s
      </span>
      <span>
        1º token <b>{Math.round(t.ttft_ms)}ms</b>
      </span>
      <span>
        <b>{t.tokens_generated}</b> tokens
      </span>
      <span>
        <b>{(t.total_ms / 1000).toFixed(1)}s</b> total
      </span>
    </div>
  );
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

  const preview = summarize(entry.payload);

  return (
    <details className="trace" data-error={String(isError)}>
      <summary className="trace-head">
        <span data-arrow>{arrow}</span>
        <span className="trace-label">{label}</span>
        <code className="trace-preview">{preview}</code>
      </summary>
      <pre>{JSON.stringify(entry.payload, null, 2)}</pre>
    </details>
  );
}

/** Resumo de uma linha para o cabecalho fechado do trace. */
function summarize(payload: Record<string, unknown>): string {
  const entries = Object.entries(payload);
  if (entries.length === 0) return "{}";
  const parts = entries.slice(0, 3).map(([k, v]) => {
    const val =
      Array.isArray(v) ? `[${v.length}]` : typeof v === "object" && v !== null ? "{…}" : String(v);
    return `${k}: ${val.length > 18 ? val.slice(0, 18) + "…" : val}`;
  });
  return parts.join("  ") + (entries.length > 3 ? "  …" : "");
}

function TurnView({ turn }: { turn: Turn }) {
  return (
    <div className="turn" data-role={turn.role}>
      <span className="turn-role">{turn.role === "user" ? "pergunta" : "resposta"}</span>
      <p className="turn-body">
        {turn.text}
        {turn.streaming && <span className="cursor" aria-hidden="true" />}
      </p>
      {turn.trace.map((entry, i) => (
        <Trace key={i} entry={entry} />
      ))}
      {turn.error && <p className="turn-error">{turn.error}</p>}
      {turn.timings && <Metrics t={turn.timings} />}
    </div>
  );
}

function EmptyState({ model }: { model: ModelInfo }) {
  return (
    <div className="empty">
      <div className="empty-mark" aria-hidden="true">
        {model.key.toUpperCase()}
      </div>
      <h3>{model.label}</h3>
      <p>
        Aguardando a primeira mensagem — <kbd>{model.ollama_name}</kbd>
      </p>
    </div>
  );
}

function Column({ model, turns }: { model: ModelInfo; turns: Turn[] }) {
  const threadRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = threadRef.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [turns]);

  return (
    <div className="column" data-model={model.key}>
      <div className="column-head">
        <strong>{model.label}</strong>
        <code>{model.ollama_name}</code>
      </div>
      <div className="thread" ref={threadRef}>
        {turns.length === 0 ? (
          <EmptyState model={model} />
        ) : (
          turns.map((turn) => <TurnView key={turn.id} turn={turn} />)
        )}
      </div>
    </div>
  );
}

export function Arena({ models, threads }: { models: ModelInfo[]; threads: Threads }) {
  return (
    <div id="columns" style={{ "--columns": models.length } as React.CSSProperties}>
      {models.map((model) => (
        <Column key={model.key} model={model} turns={threads[model.key] ?? []} />
      ))}
    </div>
  );
}
