import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type Config, type ModelInfo, type Scenario, type Tool } from "./api";
import { Arena } from "./components/Arena";
import { OrchestrationPanel } from "./components/OrchestrationPanel";
import { ToolsPanel } from "./components/ToolsPanel";
import { useArena } from "./hooks/useArena";
import "./styles/app.css";

type Tab = "arena" | "tools" | "orq";
type Target = "a" | "b" | "both";

const TABS: { id: Tab; label: string }[] = [
  { id: "arena", label: "Arena" },
  { id: "tools", label: "Tools" },
  { id: "orq", label: "Orquestracao" },
];

const DEFAULTS: Record<string, number> = {
  temperature: 0.7,
  top_p: 0.8,
  top_k: 20,
  num_ctx: 8192,
};

export default function App() {
  const [tab, setTab] = useState<Tab>("arena");
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [config, setConfig] = useState<Config | null>(null);
  const [tools, setTools] = useState<Tool[]>([]);
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [warning, setWarning] = useState<string | null>(null);
  const [target, setTarget] = useState<Target>("both");
  const [input, setInput] = useState("");
  const [bootError, setBootError] = useState<string | null>(null);

  const { exchanges, busy, error, send, reset, setError } = useArena();

  const reloadTools = useCallback(() => {
    api.tools().then(setTools).catch(() => undefined);
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const [m, c] = await Promise.all([api.models(), api.config()]);
        setModels(m);
        setConfig(c);
        setTarget(m.length > 1 ? "both" : "a");
      } catch (err) {
        setBootError((err as Error).message);
        return;
      }
      api.scenarios().then(setScenarios).catch(() => undefined);
      reloadTools();
      api
        .health()
        .then((h) => setWarning(h.warning))
        .catch(() => undefined);
    })();
  }, [reloadTools]);

  const targetKeys = useMemo(
    () => (target === "both" ? models.map((m) => m.key) : [target]),
    [target, models]
  );

  const activeModels = useMemo(
    () => models.filter((m) => targetKeys.includes(m.key)),
    [models, targetKeys]
  );

  const drifted = config
    ? Object.keys(DEFAULTS).filter((k) => config[k as keyof Config] !== DEFAULTS[k])
    : [];

  if (bootError) {
    return (
      <main className="boot-error">
        <h1>Morada Arena</h1>
        <p className="banner" data-kind="error">
          Nao consegui falar com o servidor: {bootError}
        </p>
      </main>
    );
  }

  return (
    <>
      <header>
        <div className="brand">
          <h1>Morada Arena</h1>
          <span className="brand-sub">
            {models.length > 1 ? "comparacao de SLMs locais" : "SLM local"}
          </span>
        </div>
        <nav id="tabs" role="tablist" aria-label="Secoes">
          {TABS.map((t) => (
            <button
              key={t.id}
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => {
                setTab(t.id);
                if (t.id === "tools") reloadTools();
              }}
            >
              {t.label}
            </button>
          ))}
        </nav>
      </header>

      <main>
        <section className="panel" data-active={String(tab === "arena")} role="tabpanel">
          <div className="controls">
            <div className="segmented" role="group" aria-label="Modelos alvo">
              {(["a", "b", "both"] as Target[]).map((t) => (
                <button
                  key={t}
                  aria-pressed={target === t}
                  disabled={t !== "both" && !models.some((m) => m.key === t)}
                  onClick={() => setTarget(t)}
                >
                  {t === "both" ? "Ambos" : `Modelo ${t.toUpperCase()}`}
                </button>
              ))}
            </div>

            {config && (
              <button
                type="button"
                className="config-readout"
                onClick={() => setTab("orq")}
                title="Parametros ativos, identicos para os dois modelos. Clique para editar."
              >
                <span>
                  temp <b>{config.temperature}</b>
                </span>
                <span>
                  top_p <b>{config.top_p}</b>
                </span>
                <span>
                  top_k <b>{config.top_k}</b>
                </span>
                <span>
                  ctx <b>{config.num_ctx}</b>
                </span>
                {drifted.length > 0 && (
                  <span className="parity-flag">alterado: {drifted.join(", ")}</span>
                )}
              </button>
            )}

            <div className="actions" style={{ marginLeft: "auto" }}>
              <button
                className="btn"
                data-variant="quiet"
                type="button"
                onClick={reset}
                disabled={exchanges.length === 0 || busy}
              >
                Limpar
              </button>
            </div>
          </div>

          <div id="banners">
            {warning && (
              <p className="banner" data-kind="warning">
                {warning}
              </p>
            )}
            {error && (
              <p className="banner" data-kind="error">
                {error}
              </p>
            )}
          </div>

          <div className="scenarios" aria-label="Cenarios prontos">
            {scenarios.map((s) => (
              <button
                key={s.id}
                type="button"
                title={s.message}
                disabled={busy}
                onClick={() => {
                  setError(null);
                  send(s.message, targetKeys, s.history);
                }}
              >
                {s.title}
              </button>
            ))}
          </div>

          <Arena models={activeModels} exchanges={exchanges} busy={busy} />

          <form
            id="composer"
            onSubmit={(e) => {
              e.preventDefault();
              const value = input;
              setInput("");
              send(value, targetKeys);
            }}
          >
            <div className="composer-field">
              <textarea
                id="input"
                rows={1}
                placeholder="Pergunte alguma coisa aos dois modelos…"
                aria-label="Mensagem"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    e.currentTarget.form?.requestSubmit();
                  }
                }}
              />
              <span className="composer-hint">⇧↵ nova linha</span>
            </div>
            <button className="btn" type="submit" disabled={busy || !input.trim()}>
              {busy ? "Gerando…" : "Enviar"}
            </button>
          </form>
        </section>

        <section className="panel" data-active={String(tab === "tools")} role="tabpanel">
          <ToolsPanel tools={tools} reload={reloadTools} />
        </section>

        <section className="panel" data-active={String(tab === "orq")} role="tabpanel">
          {config && <OrchestrationPanel config={config} onApplied={setConfig} />}
        </section>
      </main>
    </>
  );
}
