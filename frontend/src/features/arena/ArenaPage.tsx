import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { arenaApi, type Scenario } from "./api";
import { Arena } from "./components/Arena";
import { useArena } from "./useArena";
import { platformApi } from "../../shared/lib/platform";
import { useResource } from "../../shared/lib/useResource";
import type { Config, ModelInfo } from "../../shared/lib/domain";
import {
  ArenaSkeleton,
  ChevronRightIcon,
  ErrorState,
  IconButton,
  RAIL,
  SegmentedControl,
  SendIcon,
  SpinnerIcon,
  TrashIcon,
} from "../../shared/ui";
import { Banner } from "../../app/Banner";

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
  const base = useResource(
    () => Promise.all([platformApi.models(), platformApi.config()]),
    []
  );

  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [warning, setWarning] = useState<string | null>(null);
  const [target, setTarget] = useState<Target>("both");
  const [input, setInput] = useState("");

  const { exchanges, busy, error, send, reset, setError } = useArena();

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
        className={`flex flex-none items-center gap-2 border-b border-subtle py-2 ${RAIL}`}
      >
        <SegmentedControl
          ariaLabel="Modelos alvo"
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
              label: "Ambos",
              // O aviso do R8 vira `title` em vez de parágrafo de largura
              // inteira. Ele importa, mas só quando este modo é escolhido — e
              // um bloco de texto permanente vira mobília que ninguém lê.
              hint: "As colunas podem divergir com a mesma seed: dois modelos disputando a GPU alteram a ordem de redução em ponto flutuante. Para afirmar que um é melhor, rode uma coluna por vez.",
            },
          ]}
        />

        {config && (
          <Link
            to="/config/params"
            title="Parâmetros ativos, idênticos para os dois modelos. Clique para editar."
            className="mono hidden items-center gap-2.5 rounded-lg px-2.5 py-1 text-2xs text-tertiary transition-colors duration-200 hover:bg-raised hover:text-secondary sm:inline-flex"
          >
            <span>temp {config.temperature}</span>
            <span>top_p {config.top_p}</span>
            <span>ctx {config.num_ctx}</span>
            {drifted.length > 0 && (
              <span className="rounded bg-degraded-bg px-1.5 text-degraded-fg">
                alterado
              </span>
            )}
          </Link>
        )}

        <div className="ml-auto">
          <IconButton
            icon={<TrashIcon size={15} />}
            size="sm"
            aria-label="Limpar a conversa"
            title="Limpar a conversa"
            onClick={reset}
            disabled={vazio || busy}
            className={vazio || busy ? "pointer-events-none opacity-30" : ""}
          />
        </div>
      </div>

      {(warning || error) && (
        <div className={`flex-none space-y-2 pt-3 ${RAIL}`}>
          {warning && <Banner kind="warning">{warning}</Banner>}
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
              <h2 className="text-xl font-semibold tracking-tight text-primary">
                A mesma pergunta, dois modelos
              </h2>
              <p className="mx-auto max-w-[46ch] text-sm leading-relaxed text-secondary">
                Os parâmetros são idênticos nas duas colunas — a diferença que
                você vir vem do treino.
              </p>
            </div>

            {scenarios.length > 0 && (
              <div className="space-y-2 text-left">
                <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
                  Comece por um cenário
                </p>
                <div className="grid gap-1.5">
                  {scenarios.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      disabled={busy}
                      onClick={() => {
                        setError(null);
                        send(s.message, targetKeys, s.history);
                      }}
                      className="group flex w-full items-center gap-2.5 rounded-xl bg-card px-3.5 py-2.5 text-left shadow-sm ring-1 ring-black/[0.04] transition-shadow duration-200 hover:shadow-md disabled:opacity-40"
                    >
                      <span className="min-w-0 flex-1 truncate text-sm text-primary">
                        {s.title}
                      </span>
                      <ChevronRightIcon
                        size={14}
                        className="flex-none text-tertiary"
                      />
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      ) : (
        <Arena models={activeModels} exchanges={exchanges} busy={busy} />
      )}

      {/* Compositor: caixa única de largura contida, com o envio DENTRO dela —
          a ação e o campo são o mesmo objeto. */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const value = input;
          setInput("");
          send(value, targetKeys);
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
          <div className="flex items-end gap-2 rounded-2xl bg-inverse px-4 py-2.5 shadow-md transition-shadow duration-200 focus-within:shadow-lg">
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
              className="max-h-40 min-w-0 flex-1 resize-none border-0 bg-transparent px-1 py-1.5 text-base leading-relaxed text-inverse outline-none placeholder:text-inverse-muted focus-visible:ring-0 focus-visible:ring-offset-0"
            />
            <button
              type="submit"
              disabled={busy || !input.trim()}
              aria-label={busy ? "Gerando resposta" : "Enviar pergunta"}
              className="grid h-9 w-9 flex-none place-items-center rounded-xl bg-page text-primary transition-all duration-200 hover:opacity-90 disabled:opacity-25 focus-visible:ring-0 focus-visible:ring-offset-0"
            >
              {busy ? (
                <SpinnerIcon size={16} className="animate-spin" />
              ) : (
                <SendIcon size={16} />
              )}
            </button>
          </div>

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
            <kbd>Enter</kbd> envia
          </p>
        </div>
      </form>
    </section>
  );
}

export default ArenaPage;
