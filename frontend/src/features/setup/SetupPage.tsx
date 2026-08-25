import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import {
  pullModel,
  setupApi,
  tamanho,
  type Inspecao,
  type ModeloLocal,
  type PullEvent,
  type SetupStatus,
  type SlotEscolhido,
  type Sugestao,
} from "./api";
import { useResource } from "../../shared/lib/useResource";
import {
  ActionButton,
  AlertTriangleIcon,
  CheckCircleIcon,
  DataCard,
  DiskIcon,
  DownloadIcon,
  ErrorState,
  FileIcon,
  PageContainer,
  PageHeader,
  Skeleton,
  SpinnerIcon,
  StatusBadge,
} from "../../shared/ui";

/**
 * O passo zero: colocar um modelo para rodar.
 *
 * Antes desta tela, começar exigia editar `models.yaml` à mão, adivinhar o
 * caminho do `.gguf` e descobrir o erro só quando o servidor recusava subir —
 * e o servidor recusava subir justamente para quem ainda não tinha
 * configurado. A ferramenta exigia que o problema já estivesse resolvido para
 * poder ajudar a resolvê-lo.
 *
 * Três origens, e as três terminam no mesmo lugar: um `.gguf` no disco. A
 * convergência não é detalhe de implementação — é o que permite a um modelo
 * baixado do registry entrar no estudo com a mesma proveniência de um arquivo
 * colocado à mão.
 */

const CAMPO =
  "w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 transition-colors duration-200 focus:border-accent-500 focus:outline-none focus:ring-4 focus:ring-accent-500/15 dark:border-dark-border dark:bg-dark-elevated dark:text-gray-100";

const LABEL =
  "block text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400";

type Origem = "instalado" | "baixar" | "arquivo";

/** Um assento em construção. `gguf_path` vazio significa "ainda não resolvido". */
type Rascunho = SlotEscolhido & { origem: Origem };

const VAZIO = (key: string, label: string): Rascunho => ({
  key,
  label,
  ollama_name: "",
  gguf_path: "",
  origem: "instalado",
});

/* ── passo 1: Ollama ────────────────────────────────────────────────────── */

function PassoOllama({ status }: { status: SetupStatus }) {
  const ok = status.ollama.available;
  return (
    <DataCard padding="lg" className="space-y-3">
      <div className="flex items-start gap-3">
        <Numero n={1} feito={ok} />
        <div className="min-w-0 flex-1 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
              O Ollama está rodando
            </h3>
            {ok ? (
              <StatusBadge status="dado">no ar</StatusBadge>
            ) : (
              <StatusBadge status="invalido">parado</StatusBadge>
            )}
          </div>

          {ok ? (
            <p className="max-w-[66ch] text-sm text-gray-500 dark:text-gray-400">
              É o Ollama que carrega os modelos e gera as respostas. A
              plataforma nunca fala direto com a GPU.
            </p>
          ) : (
            <div className="space-y-2">
              <p className="max-w-[66ch] text-sm text-gray-600 dark:text-gray-300">
                {status.ollama.error ??
                  "Não consegui falar com o Ollama em localhost:11434."}
              </p>
              <p className="text-sm text-gray-600 dark:text-gray-300">
                Instale em{" "}
                <a
                  href="https://ollama.com/download"
                  target="_blank"
                  rel="noreferrer"
                  className="font-medium underline underline-offset-2"
                >
                  ollama.com/download
                </a>{" "}
                e depois rode, num terminal:
              </p>
              <Comando>ollama serve</Comando>
              <p className="text-xs text-gray-500 dark:text-gray-400">
                Deixe esse terminal aberto e recarregue esta página.
              </p>
            </div>
          )}
        </div>
      </div>
    </DataCard>
  );
}

function Numero({ n, feito }: { n: number; feito: boolean }) {
  return (
    <span
      className={`grid h-7 w-7 flex-none place-items-center rounded-full text-sm font-bold tabular-nums ${
        feito
          ? "bg-gray-900 text-white dark:bg-gray-100 dark:text-gray-900"
          : "border-2 border-gray-300 text-gray-400 dark:border-dark-border dark:text-gray-500"
      }`}
      aria-hidden="true"
    >
      {feito ? <CheckCircleIcon size={15} /> : n}
    </span>
  );
}

function Comando({ children }: { children: string }) {
  return (
    <code className="inline-block select-all rounded-md border border-gray-200 bg-gray-50 px-2.5 py-1.5 font-mono text-xs text-gray-700 dark:border-dark-border dark:bg-dark-hover dark:text-gray-300">
      {children}
    </code>
  );
}

/* ── seletor de origem ──────────────────────────────────────────────────── */

const ORIGENS: {
  id: Origem;
  label: string;
  hint: string;
  icon: typeof DiskIcon;
}[] = [
  {
    id: "instalado",
    label: "Já no Ollama",
    hint: "escolher entre os que você já tem",
    icon: DiskIcon,
  },
  {
    id: "baixar",
    label: "Baixar",
    hint: "puxar do registry, com progresso",
    icon: DownloadIcon,
  },
  {
    id: "arquivo",
    label: "Arquivo .gguf",
    hint: "apontar para um arquivo no disco",
    icon: FileIcon,
  },
];

function EscolhaDeOrigem({
  valor,
  onChange,
}: {
  valor: Origem;
  onChange: (o: Origem) => void;
}) {
  return (
    <div
      role="group"
      aria-label="Origem do modelo"
      className="grid grid-cols-1 gap-2 sm:grid-cols-3"
    >
      {ORIGENS.map((o) => {
        const Icon = o.icon;
        const ativo = valor === o.id;
        return (
          <button
            key={o.id}
            type="button"
            aria-pressed={ativo}
            onClick={() => onChange(o.id)}
            className={`flex min-h-[44px] items-start gap-2.5 rounded-lg border p-3 text-left transition-all duration-200 ${
              ativo
                ? "border-gray-900 bg-gray-900 text-white dark:border-gray-100 dark:bg-gray-100 dark:text-gray-900"
                : "border-gray-200 bg-white hover:border-gray-300 hover:bg-gray-50 dark:border-dark-border dark:bg-dark-elevated dark:hover:bg-dark-hover"
            }`}
          >
            <Icon size={16} className="mt-0.5 flex-none" />
            <span className="min-w-0">
              <span className="block text-sm font-medium">{o.label}</span>
              <span
                className={`block text-xs ${ativo ? "opacity-70" : "text-gray-500 dark:text-gray-400"}`}
              >
                {o.hint}
              </span>
            </span>
          </button>
        );
      })}
    </div>
  );
}

/* ── origem: já instalado ───────────────────────────────────────────────── */

function ListaInstalados({
  modelos,
  escolhido,
  onEscolher,
}: {
  modelos: ModeloLocal[];
  escolhido: string;
  onEscolher: (m: ModeloLocal) => void;
}) {
  if (modelos.length === 0) {
    return (
      <p className="text-sm text-gray-500 dark:text-gray-400">
        O Ollama não tem nenhum modelo ainda. Use <strong>Baixar</strong> ou
        aponte para um arquivo.
      </p>
    );
  }

  return (
    <ul className="max-h-72 space-y-1 overflow-y-auto scrollbar-thin">
      {modelos.map((m) => {
        const ativo = m.name === escolhido;
        return (
          <li key={m.name}>
            <button
              type="button"
              onClick={() => onEscolher(m)}
              disabled={!m.usable}
              className={`flex w-full items-center gap-3 rounded-lg border px-3 py-2 text-left transition-colors duration-200 disabled:cursor-not-allowed disabled:opacity-50 ${
                ativo
                  ? "border-gray-900 bg-gray-100 dark:border-gray-100 dark:bg-dark-hover"
                  : "border-transparent hover:bg-gray-50 dark:hover:bg-dark-hover/60"
              }`}
            >
              <span className="min-w-0 flex-1">
                <span className="block truncate font-mono text-sm text-gray-900 dark:text-gray-100">
                  {m.name}
                </span>
                <span className="block text-xs text-gray-500 dark:text-gray-400">
                  {[m.parameter_size, m.quantization, tamanho(m.size_bytes)]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              </span>
              {/* Sem `.gguf` resolvido o modelo conversa mas não entra no
                  estudo: `delphi generate` precisa do arquivo para a impressão
                  digital. Dizer isso aqui evita a descoberta três passos
                  adiante. */}
              {!m.usable && (
                <StatusBadge
                  status="degradado"
                  title="Não achei o arquivo .gguf deste modelo no disco do Ollama. Ele serve para conversar, mas não para o estudo."
                >
                  sem arquivo
                </StatusBadge>
              )}
              {ativo && m.usable && (
                <CheckCircleIcon
                  size={16}
                  className="flex-none text-gray-900 dark:text-gray-100"
                />
              )}
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/* ── origem: baixar ─────────────────────────────────────────────────────── */

function Baixar({
  sugestoes,
  onPronto,
}: {
  sugestoes: Sugestao[];
  onPronto: (nome: string, ggufPath: string) => void;
}) {
  const [nome, setNome] = useState("");
  const [baixando, setBaixando] = useState(false);
  const [progresso, setProgresso] = useState<PullEvent | null>(null);

  async function baixar(alvo: string) {
    if (!alvo.trim()) return;
    setBaixando(true);
    setProgresso({ status: "iniciando" });
    try {
      let resolvido: string | null = null;
      await pullModel(alvo.trim(), (e) => {
        setProgresso(e);
        if (e.status === "resolved") resolvido = e.gguf_path ?? null;
        if (e.status === "error")
          throw new Error(e.error ?? "Falha no download.");
      });

      if (progressoTemErro(progresso)) return;
      if (!resolvido) {
        toast.error(
          "O modelo baixou, mas não achei o arquivo .gguf dele no disco. " +
            "Ele serve para conversar, mas não para o estudo."
        );
        return;
      }
      toast.success(`${alvo} baixado.`);
      onPronto(alvo.trim(), resolvido);
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBaixando(false);
    }
  }

  const pct =
    progresso?.total && progresso.total > 0
      ? Math.round(((progresso.completed ?? 0) / progresso.total) * 100)
      : null;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {sugestoes.map((s) => (
          <button
            key={s.name}
            type="button"
            disabled={baixando}
            onClick={() => {
              setNome(s.name);
              void baixar(s.name);
            }}
            className="rounded-lg border border-gray-200 p-3 text-left transition-colors duration-200 hover:border-gray-300 hover:bg-gray-50 disabled:opacity-40 dark:border-dark-border dark:hover:bg-dark-hover"
          >
            <span className="flex items-baseline justify-between gap-2">
              <span className="text-sm font-medium text-gray-900 dark:text-gray-100">
                {s.label}
              </span>
              <span className="font-mono text-xs text-gray-500 dark:text-gray-400">
                {s.size_hint}
              </span>
            </span>
            <span className="mt-0.5 block font-mono text-xs text-gray-500 dark:text-gray-400">
              {s.name}
            </span>
            <span className="mt-1 block text-xs text-gray-500 dark:text-gray-400">
              {s.note}
            </span>
          </button>
        ))}
      </div>

      <div className="space-y-2">
        <label htmlFor="pull-nome" className={LABEL}>
          Ou qualquer nome do registry
        </label>
        <div className="flex flex-wrap gap-2">
          <input
            id="pull-nome"
            value={nome}
            onChange={(e) => setNome(e.target.value)}
            placeholder="qwen3:8b"
            disabled={baixando}
            autoComplete="off"
            spellCheck={false}
            className={`${CAMPO} min-w-0 flex-1 font-mono`}
          />
          <ActionButton
            onClick={() => void baixar(nome)}
            loading={baixando}
            disabled={!nome.trim()}
            icon={<DownloadIcon size={15} />}
          >
            Baixar
          </ActionButton>
        </div>
        <p className="text-xs text-gray-500 dark:text-gray-400">
          O catálogo completo está em{" "}
          <a
            href="https://ollama.com/library"
            target="_blank"
            rel="noreferrer"
            className="underline underline-offset-2"
          >
            ollama.com/library
          </a>
          . A lista acima é sugestão, não limite.
        </p>
      </div>

      {baixando && progresso && (
        <div className="space-y-2 rounded-lg border border-gray-200 bg-gray-50 p-3 dark:border-dark-border dark:bg-dark-hover/40">
          <div className="flex items-center justify-between gap-2 text-xs">
            <span className="inline-flex items-center gap-2 text-gray-600 dark:text-gray-300">
              <SpinnerIcon size={13} className="animate-spin" />
              {progresso.status}
            </span>
            {pct !== null && (
              <span className="font-mono tabular-nums text-gray-500 dark:text-gray-400">
                {pct}% · {tamanho(progresso.completed)} de{" "}
                {tamanho(progresso.total)}
              </span>
            )}
          </div>
          {/* `completed` chega ausente nos primeiros eventos de cada camada. A
              barra trata isso como 0 em vez de sumir — senão ela pisca a cada
              camada nova e parece que travou. */}
          <div className="h-1.5 overflow-hidden rounded-full bg-gray-200 dark:bg-dark-border">
            <div
              className="h-full bg-gray-900 transition-[width] duration-300 dark:bg-gray-100"
              style={{ width: `${pct ?? 0}%` }}
            />
          </div>
        </div>
      )}
    </div>
  );
}

function progressoTemErro(p: PullEvent | null): boolean {
  return p?.status === "error";
}

/* ── origem: arquivo ────────────────────────────────────────────────────── */

function ApontarArquivo({
  onPronto,
}: {
  onPronto: (nomeSugerido: string, ggufPath: string) => void;
}) {
  const [caminho, setCaminho] = useState("");
  const [insp, setInsp] = useState<Inspecao | null>(null);
  const [checando, setChecando] = useState(false);

  async function checar() {
    if (!caminho.trim()) return;
    setChecando(true);
    try {
      const r = await setupApi.inspect(caminho.trim());
      setInsp(r);
      if (!r.error) {
        const base = r.path.split("/").pop() ?? "modelo";
        const sugerido = base
          .replace(/\.gguf$/i, "")
          .toLowerCase()
          .replace(/[^a-z0-9._-]+/g, "-")
          .replace(/^-+|-+$/g, "")
          .slice(0, 40);
        onPronto(sugerido || "modelo", r.path);
      }
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setChecando(false);
    }
  }

  return (
    <div className="space-y-3">
      <div className="space-y-2">
        <label htmlFor="gguf-path" className={LABEL}>
          Caminho do arquivo
        </label>
        <div className="flex flex-wrap gap-2">
          <input
            id="gguf-path"
            value={caminho}
            onChange={(e) => {
              setCaminho(e.target.value);
              setInsp(null);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") void checar();
            }}
            placeholder="/Users/voce/Downloads/modelo.Q4_K_M.gguf"
            autoComplete="off"
            spellCheck={false}
            className={`${CAMPO} min-w-0 flex-1 font-mono`}
          />
          <ActionButton
            variant="secondary"
            onClick={() => void checar()}
            loading={checando}
            disabled={!caminho.trim()}
          >
            Verificar
          </ActionButton>
        </div>
        {/* Não há navegador de arquivos, e é decisão: uma rota que lista
            diretórios arbitrários abre o disco inteiro para qualquer coisa que
            alcance o localhost. Arrastar do Finder cola o caminho. */}
        <p className="text-xs text-gray-500 dark:text-gray-400">
          Arraste o arquivo do Finder para cá, ou cole o caminho. Ele fica onde
          está — nada é copiado.
        </p>
      </div>

      {insp &&
        (insp.error ? (
          <p className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-900/20 dark:text-red-300">
            <AlertTriangleIcon size={15} className="mt-0.5 flex-none" />
            <span className="min-w-0">{insp.error}</span>
          </p>
        ) : (
          <p className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-gray-200 bg-gray-50 px-3 py-2 text-sm dark:border-dark-border dark:bg-dark-hover/40">
            <CheckCircleIcon
              size={15}
              className="flex-none text-gray-900 dark:text-gray-100"
            />
            <span className="font-mono text-xs text-gray-700 dark:text-gray-300">
              {insp.architecture} · {insp.quantization} ·{" "}
              {tamanho(insp.size_bytes)}
            </span>
          </p>
        ))}
    </div>
  );
}

/* ── um assento ─────────────────────────────────────────────────────────── */

function Assento({
  rascunho,
  onChange,
  onRemover,
  instalados,
  sugestoes,
  podeRemover,
}: {
  rascunho: Rascunho;
  onChange: (r: Rascunho) => void;
  onRemover: () => void;
  instalados: ModeloLocal[];
  sugestoes: Sugestao[];
  podeRemover: boolean;
}) {
  const pronto = Boolean(rascunho.gguf_path && rascunho.ollama_name);

  return (
    <DataCard padding="lg" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <span
            data-model={rascunho.key}
            className={`grid h-7 w-7 flex-none place-items-center rounded font-bold ${
              rascunho.key === "a"
                ? "bg-gray-900 text-white dark:bg-gray-100 dark:text-gray-900"
                : "border-2 border-gray-900 text-gray-900 dark:border-gray-100 dark:text-gray-100"
            }`}
          >
            {rascunho.key.toUpperCase()}
          </span>
          <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
            Modelo {rascunho.key.toUpperCase()}
          </h3>
          {pronto && <StatusBadge status="dado">pronto</StatusBadge>}
        </div>
        {podeRemover && (
          <ActionButton variant="ghost" size="sm" onClick={onRemover}>
            Remover
          </ActionButton>
        )}
      </div>

      <EscolhaDeOrigem
        valor={rascunho.origem}
        onChange={(origem) => onChange({ ...rascunho, origem })}
      />

      {rascunho.origem === "instalado" && (
        <ListaInstalados
          modelos={instalados}
          escolhido={rascunho.ollama_name}
          onEscolher={(m) =>
            onChange({
              ...rascunho,
              ollama_name: m.name,
              gguf_path: m.gguf_path ?? "",
              label: rascunho.label || m.name,
            })
          }
        />
      )}

      {rascunho.origem === "baixar" && (
        <Baixar
          sugestoes={sugestoes}
          onPronto={(nome, caminho) =>
            onChange({
              ...rascunho,
              ollama_name: nome,
              gguf_path: caminho,
              label: rascunho.label || nome,
            })
          }
        />
      )}

      {rascunho.origem === "arquivo" && (
        <ApontarArquivo
          onPronto={(sugerido, caminho) =>
            onChange({
              ...rascunho,
              // O nome no Ollama é derivado do arquivo, com prefixo para não
              // colidir com um modelo do registry que tenha o mesmo nome.
              ollama_name: rascunho.ollama_name || `delphi-${sugerido}`,
              gguf_path: caminho,
              label: rascunho.label || sugerido,
            })
          }
        />
      )}

      {rascunho.gguf_path && (
        <div className="grid grid-cols-1 gap-4 border-t border-gray-100 pt-4 sm:grid-cols-2 dark:border-dark-border/60">
          <div className="space-y-1.5">
            <label htmlFor={`label-${rascunho.key}`} className={LABEL}>
              Como chamar na interface
            </label>
            <input
              id={`label-${rascunho.key}`}
              value={rascunho.label}
              onChange={(e) => onChange({ ...rascunho, label: e.target.value })}
              placeholder="Sem augmentation"
              className={CAMPO}
            />
          </div>
          <div className="space-y-1.5">
            <label htmlFor={`ollama-${rascunho.key}`} className={LABEL}>
              Nome no Ollama
            </label>
            <input
              id={`ollama-${rascunho.key}`}
              value={rascunho.ollama_name}
              onChange={(e) =>
                onChange({ ...rascunho, ollama_name: e.target.value })
              }
              className={`${CAMPO} font-mono`}
            />
          </div>
          <p className="truncate font-mono text-xs text-gray-500 sm:col-span-2 dark:text-gray-400">
            {rascunho.gguf_path}
          </p>
        </div>
      )}
    </DataCard>
  );
}

/* ── a página ───────────────────────────────────────────────────────────── */

export function SetupPage() {
  const status = useResource(() => setupApi.status(), []);
  const [instalados, setInstalados] = useState<ModeloLocal[]>([]);
  const [sugestoes, setSugestoes] = useState<Sugestao[]>([]);
  const [slots, setSlots] = useState<Rascunho[]>([
    VAZIO("a", ""),
    VAZIO("b", ""),
  ]);
  const [salvando, setSalvando] = useState(false);
  const [salvo, setSalvo] = useState(false);

  const recarregarInstalados = useCallback(() => {
    setupApi
      .ollamaModels()
      .then(setInstalados)
      .catch((e) => toast.error((e as Error).message));
  }, []);

  useEffect(() => {
    if (status.status !== "ready" || !status.data.ollama.available) return;
    recarregarInstalados();
    setupApi
      .suggestions()
      .then(setSugestoes)
      .catch((e) => toast.error((e as Error).message));
  }, [status.status, recarregarInstalados]);

  // Semeia os assentos com o que já está em `models.yaml`, para reconfigurar
  // não significar recomeçar do zero.
  useEffect(() => {
    if (status.status !== "ready" || status.data.configured.length === 0)
      return;
    setSlots(
      status.data.configured.map((m) => ({
        key: m.key,
        label: m.label,
        ollama_name: m.ollama_name,
        gguf_path: m.gguf_path,
        origem: "instalado" as Origem,
      }))
    );
  }, [status.status]);

  if (status.status === "loading") {
    return (
      <PageContainer maxWidth="md">
        <Skeleton className="h-10 w-72 rounded-lg" />
        <Skeleton className="h-28 rounded-lg" />
        <Skeleton className="h-80 rounded-lg" />
      </PageContainer>
    );
  }
  if (status.status === "error") {
    return (
      <PageContainer maxWidth="md">
        <ErrorState error={status.error} retry={status.retry} />
      </PageContainer>
    );
  }

  const s = status.data;
  // Capturado aqui, depois das guardas: o TypeScript estreita `status` para o
  // ramo `ready` neste ponto, mas nao preserva o estreitamento dentro de uma
  // closure que pode ser chamada depois — que e exatamente o que `salvar` e.
  const recarregarStatus = status.refresh;
  const prontos = slots.filter((r) => r.gguf_path && r.ollama_name);
  const podeSalvar = prontos.length >= 1 && !salvando;

  async function salvar() {
    setSalvando(true);
    try {
      const r = await setupApi.save(
        prontos.map(({ key, label, ollama_name, gguf_path }) => ({
          key,
          label: label || key.toUpperCase(),
          ollama_name,
          gguf_path,
        }))
      );
      setSalvo(true);
      r.warnings.forEach((w) => toast.warning(w, { duration: 12000 }));
      toast.success(`Gravado em ${r.models_yaml}`);
      recarregarStatus();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setSalvando(false);
    }
  }

  return (
    <PageContainer maxWidth="md">
      <PageHeader
        title="Modelos"
        subtitle="Quais modelos entram na comparação — e como colocá-los para rodar"
      />

      <p className="max-w-[66ch] text-base leading-relaxed text-gray-600 dark:text-gray-300">
        O Delphi compara <strong>dois</strong> modelos e mede qual é melhor. Os
        dois precisam estar rodando localmente pelo Ollama, e cada um precisa de
        um arquivo <code className="font-mono text-sm">.gguf</code> no disco — é
        dele que sai a impressão digital que torna o resultado reproduzível.
      </p>

      <PassoOllama status={s} />

      {s.ollama.available && (
        <>
          <div className="flex items-start gap-3">
            <Numero n={2} feito={prontos.length >= 2} />
            <div className="min-w-0">
              <h2 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
                Escolha os modelos
              </h2>
              <p className="max-w-[66ch] text-sm text-gray-500 dark:text-gray-400">
                Um em cada assento. Se você está estudando o efeito de um
                fine-tune, o assento A costuma ser o modelo base e o B o
                treinado.
              </p>
            </div>
          </div>

          <div className="space-y-4">
            {slots.map((r, i) => (
              <Assento
                key={r.key}
                rascunho={r}
                instalados={instalados}
                sugestoes={sugestoes}
                podeRemover={slots.length > 1}
                onChange={(novo) =>
                  setSlots((atual) => atual.map((x, j) => (j === i ? novo : x)))
                }
                onRemover={() =>
                  setSlots((atual) => atual.filter((_, j) => j !== i))
                }
              />
            ))}
          </div>

          {s.warnings.length > 0 && (
            <div className="space-y-2">
              {s.warnings.map((w) => (
                <p
                  key={w}
                  className="flex items-start gap-2 rounded-lg border border-yellow-200 bg-yellow-50 px-3 py-2 text-sm text-yellow-800 dark:border-yellow-900 dark:bg-yellow-900/20 dark:text-yellow-300"
                >
                  <AlertTriangleIcon size={15} className="mt-0.5 flex-none" />
                  <span className="min-w-0 max-w-[66ch]">{w}</span>
                </p>
              ))}
            </div>
          )}

          <DataCard padding="lg" className="space-y-3">
            <div className="flex items-start gap-3">
              <Numero n={3} feito={salvo} />
              <div className="min-w-0 flex-1">
                <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
                  Salvar
                </h3>
                <p className="max-w-[66ch] text-sm text-gray-500 dark:text-gray-400">
                  Grava em{" "}
                  <code className="font-mono text-xs">{s.models_yaml}</code>. O
                  arquivo aponta para caminhos desta máquina e não é versionado.
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <ActionButton
                onClick={() => void salvar()}
                disabled={!podeSalvar}
                loading={salvando}
              >
                Salvar {prontos.length} modelo{prontos.length === 1 ? "" : "s"}
              </ActionButton>
              {prontos.length === 1 && (
                <span className="text-xs text-gray-500 dark:text-gray-400">
                  Com um modelo dá para conversar na Arena, mas não para
                  comparar.
                </span>
              )}
            </div>

            {salvo && (
              // Trocar de modelo em memória exigiria recarregar o runtime
              // inteiro. Mentir dizendo que já valeu seria pior que pedir o
              // restart — o próximo run rodaria com o modelo antigo.
              <div className="space-y-2 rounded-lg border border-gray-200 bg-gray-50 p-3 dark:border-dark-border dark:bg-dark-hover/40">
                <p className="text-sm font-medium text-gray-900 dark:text-gray-100">
                  Reinicie o servidor para valer
                </p>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Ele lê os modelos no boot. Pare com <kbd>Ctrl</kbd>
                  <kbd>C</kbd> e rode de novo:
                </p>
                <Comando>uv run delphi</Comando>
              </div>
            )}
          </DataCard>
        </>
      )}
    </PageContainer>
  );
}

export default SetupPage;
