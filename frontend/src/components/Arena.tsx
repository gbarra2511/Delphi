import { useEffect, useRef } from "react";
import type { ModelInfo, Timings } from "../api";
import type { Threads, TraceEntry, Turn } from "../hooks/useArena";

function Metrics({ t }: { t: Timings }) {
  return (
    <div className="metrics">
      <span>
        tok/s <b>{t.tokens_per_second}</b>
      </span>
      <span>
        1º token <b>{Math.round(t.ttft_ms)} ms</b>
      </span>
      <span>
        tokens <b>{t.tokens_generated}</b>
      </span>
      <span>
        total <b>{(t.total_ms / 1000).toFixed(1)} s</b>
      </span>
    </div>
  );
}

function Trace({ entry }: { entry: TraceEntry }) {
  const isError = entry.kind === "result" && "error" in entry.payload;
  const head =
    entry.kind === "call"
      ? `→ chamou ${entry.tool}`
      : isError
        ? `✕ ${entry.tool} — ${String(entry.payload.error)}`
        : `← ${entry.tool} respondeu`;

  return (
    <div className="trace" data-error={String(isError)}>
      <div className="trace-head">{head}</div>
      <pre>{JSON.stringify(entry.payload, null, 2)}</pre>
    </div>
  );
}

function TurnView({ turn }: { turn: Turn }) {
  return (
    <div className="turn" data-role={turn.role}>
      <span className="turn-role">{turn.role === "user" ? "voce" : "modelo"}</span>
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

function Column({ model, turns }: { model: ModelInfo; turns: Turn[] }) {
  const threadRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = threadRef.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [turns]);

  return (
    <div className="column" data-model={model.key}>
      <div className="column-head">
        {model.label}
        <code>{model.ollama_name}</code>
      </div>
      <div className="thread" ref={threadRef}>
        {turns.length === 0 ? (
          <p className="empty">Sem mensagens ainda.</p>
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
