import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type Config, type ModelInfo, type Scenario, type Tool } from "./api";
import { Arena } from "./components/Arena";
import { OrchestrationPanel } from "./components/OrchestrationPanel";
import { EvalPanel } from "./components/EvalPanel";
import { ToolsPanel } from "./components/ToolsPanel";
import { AnnotatePanel } from "./components/AnnotatePanel";
import { useArena } from "./hooks/useArena";
import {
  ActionButton,
  AlertCircleIcon,
  AlertTriangleIcon,
  ArenaIcon,
  ArenaSkeleton,
  GaugeIcon,
  AnnotateIcon,
  SendIcon,
  SlidersIcon,
  SpinnerIcon,
  ToolsIcon,
  TrashIcon,
} from "./shared/ui";
import "./styles/base.css";

type Tab = "arena" | "tools" | "orq" | "eval" | "anot";
type Target = "a" | "b" | "both";

const TABS: { id: Tab; label: string; icon: typeof ArenaIcon }[] = [
  { id: "arena", label: "Arena", icon: ArenaIcon },
  { id: "tools", label: "Tools", icon: ToolsIcon },
  { id: "orq", label: "Orquestracao", icon: SlidersIcon },
  { id: "eval", label: "Avaliacao", icon: GaugeIcon },
  { id: "anot", label: "Anotacao", icon: AnnotateIcon },
];

const DEFAULTS: Record<string, number> = {
  temperature: 0.7,
  top_p: 0.8,
  top_k: 20,
  num_ctx: 8192,
};

/** Faixa horizontal do topo: mesma altura e mesmo padding em todas as seções. */
const RAIL = "px-4 sm:px-6 lg:px-8";

/** Pílula de um grupo segmentado (abas e alvo de modelo usam o mesmo desenho). */
function segmentClasses(active: boolean) {
  return [
    "inline-flex items-center gap-2 rounded-md px-3 py-1.5 min-h-[36px] text-sm font-medium",
    "transition-all duration-200 touch-manipulation disabled:opacity-30 disabled:cursor-not-allowed",
    // Chip selecionado: preto sólido com texto branco. Num fundo branco é o
    // maior contraste disponível, então o olho acha o item ativo de longe —
    // branco-sobre-cinza claro não era estado nenhum. No escuro inverte.
    active
      ? "bg-gray-900 text-white shadow-sm dark:bg-gray-100 dark:text-gray-900"
      : "text-gray-500 hover:bg-gray-200/60 hover:text-gray-900 dark:text-gray-400 dark:hover:bg-dark-hover dark:hover:text-gray-100",
  ].join(" ");
}

function Banner({ kind, children }: { kind: "warning" | "error"; children: React.ReactNode }) {
  const tone =
    kind === "error"
      ? "bg-red-50 text-red-700 border-red-200 dark:bg-red-900/20 dark:text-red-300 dark:border-red-900"
      : "bg-yellow-50 text-yellow-800 border-yellow-200 dark:bg-yellow-900/20 dark:text-yellow-300 dark:border-yellow-900";
  const Icon = kind === "error" ? AlertCircleIcon : AlertTriangleIcon;

  return (
    <p
      role={kind === "error" ? "alert" : undefined}
      className={`flex items-start gap-2 rounded-lg border px-4 py-3 text-sm whitespace-pre-wrap ${tone}`}
    >
      <Icon size={16} className="mt-0.5 flex-shrink-0" />
      <span className="min-w-0">{children}</span>
    </p>
  );
}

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
  const [booting, setBooting] = useState(true);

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
      } finally {
        setBooting(false);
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
      <main className={`max-w-2xl w-full min-w-0 mx-auto ${RAIL} py-16 space-y-6`}>
        <h1 className="text-2xl sm:text-3xl font-bold text-gray-900 dark:text-gray-100">
          Morada Arena
        </h1>
        <Banner kind="error">Nao consegui falar com o servidor: {bootError}</Banner>
      </main>
    );
  }

  return (
    <>
      <header
        className={`flex-none flex items-center justify-between gap-4 py-3 ${RAIL} border-b border-gray-200 bg-white/80 backdrop-blur-md dark:border-dark-border dark:bg-dark-500/80`}
      >
        <div className="flex items-center gap-3 min-w-0">
          {/* Marca: o unico lugar do cabecalho que carrega a cor. */}
          <span className="grid h-7 w-7 flex-none place-items-center rounded-lg bg-gray-900 shadow-sm dark:bg-gray-100">
            <ArenaIcon size={15} className="text-white dark:text-gray-900" strokeWidth={2.25} />
          </span>
          <h1 className="text-lg font-semibold tracking-tight text-gray-900 dark:text-gray-100 whitespace-nowrap">
            Morada Arena
          </h1>
          <span className="hidden sm:inline text-xs text-gray-500 dark:text-gray-400 whitespace-nowrap">
            {models.length > 1 ? "comparacao de SLMs locais" : "SLM local"}
          </span>
        </div>

        <nav
          role="tablist"
          aria-label="Secoes"
          className="flex gap-0.5 rounded-lg bg-gray-100 p-1 dark:bg-dark-elevated"
        >
          {TABS.map((t) => {
            const Icon = t.icon;
            return (
              <button
                key={t.id}
                role="tab"
                aria-selected={tab === t.id}
                className={segmentClasses(tab === t.id)}
                onClick={() => {
                  setTab(t.id);
                  if (t.id === "tools") reloadTools();
                }}
              >
                <Icon size={16} className="flex-shrink-0" />
                <span className="hidden sm:inline">{t.label}</span>
              </button>
            );
          })}
        </nav>
      </header>

      <main className="flex-1 min-h-0 flex flex-col">
        {/* ── Arena ── */}
        <section
          role="tabpanel"
          hidden={tab !== "arena"}
          className={tab === "arena" ? "flex-1 min-h-0 flex flex-col" : "hidden"}
        >
          <div className={`flex-none flex flex-wrap items-center gap-3 pt-2 pb-3 ${RAIL}`}>
            <div
              role="group"
              aria-label="Modelos alvo"
              className="inline-flex gap-0.5 rounded-lg bg-gray-100 p-1 dark:bg-dark-elevated"
            >
              {(["a", "b", "both"] as Target[]).map((t) => (
                <button
                  key={t}
                  aria-pressed={target === t}
                  disabled={t !== "both" && !models.some((m) => m.key === t)}
                  className={segmentClasses(target === t)}
                  onClick={() => setTarget(t)}
                >
                  {/*
                    A 375px, "Modelo A | Modelo B | Ambos" ocupa a linha
                    inteira e empurra `Limpar` para baixo. A palavra "Modelo"
                    e redundante: o grupo ja se anuncia como "Modelos alvo".
                  */}
                  {t === "both" ? (
                    "Ambos"
                  ) : (
                    <>
                      <span className="hidden sm:inline">Modelo </span>
                      {t.toUpperCase()}
                    </>
                  )}
                </button>
              ))}
            </div>

            {config && (
              <button
                type="button"
                onClick={() => setTab("orq")}
                title="Parametros ativos, identicos para os dois modelos. Clique para editar."
                className="order-3 inline-flex flex-wrap items-center gap-3 rounded-md border border-transparent px-3 py-1.5 font-mono text-xs sm:order-2 text-gray-500 transition-colors duration-200 hover:border-gray-200 hover:bg-gray-100 dark:text-gray-400 dark:hover:border-dark-border dark:hover:bg-dark-elevated"
              >
                <span>
                  temp <b className="font-medium text-gray-700 dark:text-gray-200">{config.temperature}</b>
                </span>
                <span>
                  top_p <b className="font-medium text-gray-700 dark:text-gray-200">{config.top_p}</b>
                </span>
                <span>
                  top_k <b className="font-medium text-gray-700 dark:text-gray-200">{config.top_k}</b>
                </span>
                <span>
                  ctx <b className="font-medium text-gray-700 dark:text-gray-200">{config.num_ctx}</b>
                </span>
                {drifted.length > 0 && (
                  <span className="rounded bg-yellow-100 px-2 py-0.5 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-300">
                    alterado: {drifted.join(", ")}
                  </span>
                )}
              </button>
            )}

            {/*
              No mobile, `Limpar` sobe para a mesma linha do seletor de modelo
              (`order-2`) e o leitor de parametros desce (`order-3`): duas
              linhas de controle em vez de tres. A partir de `sm` a ordem volta
              a ser a de leitura e o botao vai para a direita.

              Antes, o `ml-auto` incondicional dava uma linha inteira e vazia
              so para o botao — com o cabecalho e a faixa de cenarios, sobravam
              menos de 300px de conteudo numa tela de 812px.
            */}
            <div className="order-2 ml-auto sm:order-3">
              <ActionButton
                variant="ghost"
                size="sm"
                icon={<TrashIcon size={14} />}
                onClick={reset}
                disabled={exchanges.length === 0 || busy}
              >
                Limpar
              </ActionButton>
            </div>
          </div>

          {(warning || error) && (
            <div className={`flex-none space-y-2 pb-3 ${RAIL}`}>
              {warning && <Banner kind="warning">{warning}</Banner>}
              {error && <Banner kind="error">{error}</Banner>}
            </div>
          )}

          {/*
            R8 da spec: no modo Ambos a concorrencia na GPU altera a ordem de
            reducao em ponto flutuante, e as colunas podem divergir com a
            MESMA seed. A spec justifica o painel de paridade dizendo que ele
            "antecipa a objecao" — este aviso faz o mesmo pelo limite oposto,
            para que ninguem leia ruido numerico como efeito do treino.
          */}
          {target === "both" && models.length > 1 && (
            <p className={`flex-none pb-3 text-xs text-gray-500 dark:text-gray-400 ${RAIL}`}>
              <span className="font-medium text-gray-700 dark:text-gray-300">Modo Ambos:</span>{" "}
              diferenca entre colunas pode vir da disputa pela GPU, nao do treino. Para afirmar
              que um modelo e melhor, use uma coluna por vez com seed fixa.
            </p>
          )}

          {scenarios.length > 0 && (
            <div
              aria-label="Cenarios prontos"
              className={`flex-none flex gap-2 overflow-x-auto scrollbar-hide fade-edges-x pb-3 ${RAIL}`}
            >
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
                  className="flex-none whitespace-nowrap rounded-md bg-gray-900 px-3 py-1.5 min-h-[36px] text-sm font-medium text-white transition-all duration-200 hover:bg-gray-700 active:scale-[0.98] disabled:opacity-40 disabled:hover:bg-gray-900 touch-manipulation dark:bg-gray-100 dark:text-gray-900 dark:hover:bg-gray-300 dark:disabled:hover:bg-gray-100"
                >
                  {s.title}
                </button>
              ))}
            </div>
          )}

          {booting ? (
            <div className="flex-1 min-h-0 overflow-y-auto pt-6">
              <ArenaSkeleton columns={2} />
            </div>
          ) : (
            <Arena models={activeModels} exchanges={exchanges} busy={busy} rail={RAIL} />
          )}

          {/*
            Compositor.
            
            A primeira versao era uma faixa de 1440px de largura com um botao
            "Enviar" solto do lado de fora: uma laje cinza ocupando a base
            inteira da tela, sem nada que dissesse onde clicar. Agora e uma
            caixa unica de largura contida, com o envio DENTRO dela e o foco
            marcado em azul da marca — a acao e o campo sao o mesmo objeto.
          */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const value = input;
              setInput("");
              send(value, targetKeys);
            }}
            className={`flex-none border-t border-gray-200 bg-white/90 pt-3 pb-4 backdrop-blur-md sm:pb-6 ${RAIL} dark:border-dark-border dark:bg-dark-500/90`}
          >
            <div className="mx-auto w-full min-w-0 max-w-3xl">
              {/*
                Caixa preta arredondada, no mesmo vocabulario do balao de
                pergunta e das pilulas de cenario: preto = superficie do
                usuario.

                Sem anel de foco no textarea. O `:focus-visible` global do
                base.css desenha `ring-2` + `ring-offset-2`, e a caixa
                desenhava outro anel por fora — os dois juntos viravam um
                retangulo dentro do outro, que e ruido, nao affordance. Quem
                comunica foco aqui e a propria caixa, clareando de leve.
              */}
              <div className="flex items-end gap-2 rounded-3xl bg-gray-900 px-4 py-2.5 shadow-sm transition-colors duration-200 focus-within:bg-gray-800 dark:bg-gray-100 dark:focus-within:bg-white">
                <label htmlFor="arena-input" className="sr-only">
                  Mensagem
                </label>
                <textarea
                  id="arena-input"
                  name="message"
                  rows={1}
                  placeholder={
                    models.length > 1
                      ? "Pergunte aos dois modelos…"
                      : "Pergunte ao modelo…"
                  }
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      e.currentTarget.form?.requestSubmit();
                    }
                  }}
                  className="flex-1 min-w-0 max-h-40 resize-none border-0 bg-transparent px-1 py-1.5 text-base leading-relaxed text-white outline-none placeholder:text-gray-400 focus-visible:ring-0 focus-visible:ring-offset-0 dark:text-gray-900 dark:placeholder:text-gray-500"
                />
                <button
                  type="submit"
                  disabled={busy || !input.trim()}
                  aria-label={busy ? "Gerando resposta" : "Enviar pergunta"}
                  className="grid h-9 w-9 flex-none place-items-center rounded-full bg-white text-gray-900 transition-all duration-200 hover:bg-gray-200 active:scale-95 disabled:bg-white/20 disabled:text-white/40 focus-visible:ring-0 focus-visible:ring-offset-0 dark:bg-gray-900 dark:text-white dark:hover:bg-gray-700 dark:disabled:bg-gray-900/20 dark:disabled:text-gray-900/40"
                >
                  {busy ? (
                    <SpinnerIcon size={16} className="animate-spin" />
                  ) : (
                    <SendIcon size={16} />
                  )}
                </button>
              </div>

              <p className="mt-2 flex flex-wrap items-center justify-center gap-x-2 gap-y-1 text-xs text-gray-400 dark:text-gray-500">
                <span className="inline-flex items-center gap-1.5">
                  <kbd>Enter</kbd> envia
                </span>
                <span aria-hidden="true">·</span>
                <span className="inline-flex items-center gap-1.5">
                  <kbd>Shift</kbd>
                  <kbd>Enter</kbd> nova linha
                </span>
                {models.length > 1 && (
                  <>
                    <span aria-hidden="true">·</span>
                    <span>mesmos parâmetros nas duas colunas</span>
                  </>
                )}
              </p>
            </div>
          </form>
        </section>

        {/* ── Tools ── */}
        <section
          role="tabpanel"
          hidden={tab !== "tools"}
          className={tab === "tools" ? "flex-1 min-h-0 flex flex-col" : "hidden"}
        >
          <ToolsPanel tools={tools} reload={reloadTools} rail={RAIL} />
        </section>

        {/* ── Avaliacao ── */}
        <section
          role="tabpanel"
          hidden={tab !== "eval"}
          className={tab === "eval" ? "flex-1 min-h-0 flex flex-col" : "hidden"}
        >
          {tab === "eval" && <EvalPanel rail={RAIL} />}
        </section>

        <section
          role="tabpanel"
          hidden={tab !== "anot"}
          className={tab === "anot" ? "flex-1 min-h-0 flex flex-col" : "hidden"}
        >
          {tab === "anot" && <AnnotatePanel rail={RAIL} />}
        </section>

        {/* ── Orquestracao ── */}
        <section
          role="tabpanel"
          hidden={tab !== "orq"}
          className={tab === "orq" ? "flex-1 min-h-0 flex flex-col" : "hidden"}
        >
          {config && <OrchestrationPanel config={config} onApplied={setConfig} rail={RAIL} />}
        </section>
      </main>
    </>
  );
}
