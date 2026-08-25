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
  DownloadIcon,
  ErrorState,
  PageContainer,
  PageHeader,
  Secao,
  SegmentedControl,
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
  "w-full rounded-lg border border-strong bg-card px-3 py-2 text-sm text-primary transition-colors duration-200 focus:border-accent";

/**
 * Rótulo de campo, em caixa normal.
 *
 * Era versalete com `tracking-wide`. Numa tela com sete campos, sete rótulos
 * em caixa alta gritam todos no mesmo volume que os títulos de seção — e
 * "COMO CHAMAR NA INTERFACE" ocupa duas linhas para dizer o que "Como chamar"
 * diz numa. Versalete aqui fica reservado ao título de grupo, que é o único
 * que precisa se distinguir de texto corrido.
 */
const LABEL = "block text-xs font-medium text-secondary";

export type Origem = "instalado" | "baixar" | "arquivo";

/** Um assento em construção. `gguf_path` vazio significa "ainda não resolvido". */
export type Rascunho = SlotEscolhido & { origem: Origem };

export const VAZIO = (key: string, label: string): Rascunho => ({
  key,
  label,
  ollama_name: "",
  gguf_path: "",
  origem: "instalado",
});

/* ── pré-requisito: o Ollama ─────────────────────────────────────────────── */

/**
 * O Ollama de pé, ou como colocá-lo de pé.
 *
 * **Assimétrico de propósito.** No caso comum — o Ollama rodando — isto é uma
 * linha, não um cartão: era um bloco com número, título de 18px, selo e um
 * parágrafo explicando o que o Ollama é, ocupando o topo da tela para dizer
 * "está tudo certo". Quem lê esta tela não veio conferir o Ollama; veio
 * escolher modelos.
 *
 * Quando ele está parado, o bloco cresce e vira a tela inteira — porque então
 * não há mais nada a fazer aqui, e escolher modelo é impossível.
 */
function OllamaNoAr() {
  return (
    <p className="flex items-center gap-2 text-xs text-secondary">
      <span
        className="h-1.5 w-1.5 flex-none rounded-full bg-decisive-dot"
        aria-hidden="true"
      />
      Ollama no ar
      <span className="mono text-tertiary">localhost:11434</span>
    </p>
  );
}

function OllamaParado({ status }: { status: SetupStatus }) {
  return (
    <DataCard padding="lg" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold text-primary">O Ollama está</h2>
        <StatusBadge status="invalido">parado</StatusBadge>
      </div>
      <p className="max-w-[66ch] text-sm text-secondary">
        {status.ollama.error ??
          "Não consegui falar com o Ollama em localhost:11434."}{" "}
        É ele que carrega os modelos e gera as respostas — sem ele, não há o que
        configurar aqui.
      </p>
      <p className="text-sm text-secondary">
        Instale em{" "}
        <a
          href="https://ollama.com/download"
          target="_blank"
          rel="noreferrer"
          className="font-medium underline underline-offset-2"
        >
          ollama.com/download
        </a>{" "}
        e depois rode, num terminal que fique aberto:
      </p>
      <Comando>ollama serve</Comando>
      <p className="text-xs text-tertiary">Depois recarregue esta página.</p>
    </DataCard>
  );
}

export function Comando({ children }: { children: string }) {
  return (
    <code className="inline-block select-all rounded-md border border-default bg-sunken px-2.5 py-1.5 font-mono text-xs text-secondary">
      {children}
    </code>
  );
}

/* ── seletor de origem ──────────────────────────────────────────────────── */

/**
 * Três origens, e as três acabam no mesmo lugar: um `.gguf` no disco.
 *
 * A dica de cada uma sumiu do botão e virou UMA linha, a da origem escolhida.
 * Antes eram três dicas visíveis ao mesmo tempo — duas delas descrevendo
 * caminhos que a pessoa não tomou.
 */
const ORIGENS: { id: Origem; label: string; hint: string }[] = [
  {
    id: "instalado",
    label: "Já no Ollama",
    hint: "Escolha entre os modelos que este Ollama já tem.",
  },
  {
    id: "baixar",
    label: "Baixar",
    hint: "Puxa do registry do Ollama, com progresso.",
  },
  {
    id: "arquivo",
    label: "Arquivo .gguf",
    hint: "Aponta para um arquivo no disco. Ele fica onde está.",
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
    <div className="space-y-2">
      {/*
        Eram três retângulos de 44px de altura, o ativo preenchido de preto —
        o objeto mais pesado do cartão era o SELETOR, não o modelo escolhido.
        O grupo segmentado é o mesmo controle no peso certo, e é o que a Arena
        e o cabeçalho já usam para "um valor entre poucos".
      */}
      <SegmentedControl
        ariaLabel="Origem do modelo"
        value={valor}
        onChange={(v) => onChange(v as Origem)}
        options={ORIGENS.map((o) => ({ value: o.id, label: o.label }))}
      />
      <p className="text-xs text-secondary">
        {ORIGENS.find((o) => o.id === valor)?.hint}
      </p>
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
      <p className="text-sm text-secondary">
        O Ollama não tem nenhum modelo ainda. Use <strong>Baixar</strong> ou
        aponte para um arquivo.
      </p>
    );
  }

  /*
   * Lista dividida por filetes, não linhas soltas.
   *
   * Sem os filetes as linhas não pareciam escolháveis: eram dois blocos de
   * texto com uma borda transparente esperando hover, e no toque não existe
   * hover. A escolhida ganha fundo recuado e a marca à direita.
   */
  return (
    <ul className="max-h-72 divide-y divide-subtle overflow-y-auto scrollbar-thin rounded-lg border border-default">
      {modelos.map((m) => {
        const ativo = m.name === escolhido;
        return (
          <li key={m.name}>
            <button
              type="button"
              onClick={() => onEscolher(m)}
              disabled={!m.usable}
              className={`flex w-full items-center gap-3 px-3 py-2.5 text-left transition-colors duration-200 disabled:cursor-not-allowed disabled:opacity-50 ${
                ativo ? "bg-sunken" : "hover:bg-raised"
              }`}
            >
              <span className="min-w-0 flex-1">
                <span className="block truncate font-mono text-sm text-primary">
                  {m.name}
                </span>
                <span className="block text-xs text-secondary">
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
                <CheckCircleIcon size={16} className="flex-none text-primary" />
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
            className="rounded-lg border border-default p-3 text-left transition-colors duration-200 hover:border-strong hover:bg-sunken disabled:opacity-40"
          >
            <span className="flex items-baseline justify-between gap-2">
              <span className="text-sm font-medium text-primary">
                {s.label}
              </span>
              <span className="font-mono text-xs text-secondary">
                {s.size_hint}
              </span>
            </span>
            <span className="mt-0.5 block font-mono text-xs text-secondary">
              {s.name}
            </span>
            <span className="mt-1 block text-xs text-secondary">{s.note}</span>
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
        <p className="text-xs text-secondary">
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
        <div className="space-y-2 rounded-lg border border-default bg-sunken p-3">
          <div className="flex items-center justify-between gap-2 text-xs">
            <span className="inline-flex items-center gap-2 text-secondary">
              <SpinnerIcon size={13} className="animate-spin" />
              {progresso.status}
            </span>
            {pct !== null && (
              <span className="font-mono tabular-nums text-secondary">
                {pct}% · {tamanho(progresso.completed)} de{" "}
                {tamanho(progresso.total)}
              </span>
            )}
          </div>
          {/* `completed` chega ausente nos primeiros eventos de cada camada. A
              barra trata isso como 0 em vez de sumir — senão ela pisca a cada
              camada nova e parece que travou. */}
          <div className="h-1.5 overflow-hidden rounded-full bg-pressed">
            <div
              className="h-full bg-action transition-[width] duration-300"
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
        <p className="text-xs text-secondary">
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
          <p className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-default bg-sunken px-3 py-2 text-sm">
            <CheckCircleIcon size={15} className="flex-none text-primary" />
            <span className="font-mono text-xs text-secondary">
              {insp.architecture} · {insp.quantization} ·{" "}
              {tamanho(insp.size_bytes)}
            </span>
          </p>
        ))}
    </div>
  );
}

/* ── um assento ─────────────────────────────────────────────────────────── */

export function Assento({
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
      {/*
        O cabeçalho diz O QUE ESTÁ NO ASSENTO, não "Modelo A".

        O selo já imprime a letra; escrever "Modelo A" ao lado dele era a
        mesma informação duas vezes, e num cartão onde tudo é modelo a palavra
        "modelo" não distingue nada. No lugar dela entra o nome do que foi
        escolhido — que antes só aparecia se você rolasse até os campos.
      */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2.5">
          <span
            data-model={rascunho.key}
            className={`grid h-7 w-7 flex-none place-items-center rounded font-bold ${
              rascunho.key === "a"
                ? "bg-action text-action-fg"
                : "border-2 border-[color:var(--text-primary)] text-primary"
            }`}
          >
            {rascunho.key.toUpperCase()}
          </span>
          <div className="min-w-0">
            <h3 className="truncate text-base font-semibold text-primary">
              {rascunho.label || `Assento ${rascunho.key.toUpperCase()}`}
            </h3>
            {rascunho.ollama_name && (
              <code className="mono block truncate text-xs text-tertiary">
                {rascunho.ollama_name}
              </code>
            )}
          </div>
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
        <div className="grid grid-cols-1 gap-4 border-t border-subtle pt-4 sm:grid-cols-2">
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
          {/* O caminho aparecia como uma linha de mono sem rótulo — dado sem
              dizer de quê. Duas palavras resolvem. */}
          <p className="flex min-w-0 items-baseline gap-2 sm:col-span-2">
            <span className="flex-none text-xs text-tertiary">arquivo</span>
            <code
              className="mono min-w-0 truncate text-xs text-secondary"
              title={rascunho.gguf_path}
            >
              {rascunho.gguf_path}
            </code>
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
      <PageContainer maxWidth="prose">
        <Skeleton className="h-10 w-72 rounded-lg" />
        <Skeleton className="h-28 rounded-lg" />
        <Skeleton className="h-80 rounded-lg" />
      </PageContainer>
    );
  }
  if (status.status === "error") {
    return (
      <PageContainer maxWidth="prose">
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
    <PageContainer maxWidth="prose">
      {/*
        UM título, e a explicação dentro dele.

        Havia título, subtítulo E um parágrafo de 66ch abaixo, os três dizendo
        a mesma coisa em três pesos — e nenhum deles é o que a pessoa veio
        fazer. O que sobra do parágrafo é o único fato não óbvio: o `.gguf` não
        é capricho, é de onde sai a impressão digital.
      */}
      <PageHeader
        eyebrow="Configuração"
        title="Modelos"
        description={
          <>
            Os dois modelos que entram na comparação. Cada um precisa de um
            arquivo <code className="mono text-primary">.gguf</code> no disco —
            é dele que sai a impressão digital que torna o resultado
            reproduzível.
          </>
        }
        meta={s.ollama.available ? <OllamaNoAr /> : undefined}
      />

      {s.ollama.available && (
        <>
          <Secao
            titulo="Assentos"
            descricao="Um modelo em cada. Se você está estudando o efeito de um fine-tune, o assento A costuma ser o base e o B o treinado — mas a plataforma não presume: compara o que você puser."
            acao={
              prontos.length >= 2 ? (
                <StatusBadge status="dado">os dois de pé</StatusBadge>
              ) : undefined
            }
          >
            <div className="space-y-4">
              {slots.map((r, i) => (
                <Assento
                  key={r.key}
                  rascunho={r}
                  instalados={instalados}
                  sugestoes={sugestoes}
                  podeRemover={slots.length > 1}
                  onChange={(novo) =>
                    setSlots((atual) =>
                      atual.map((x, j) => (j === i ? novo : x))
                    )
                  }
                  onRemover={() =>
                    setSlots((atual) => atual.filter((_, j) => j !== i))
                  }
                />
              ))}
            </div>

            {s.warnings.map((w) => (
              <p
                key={w}
                className="flex items-start gap-2 rounded-lg border border-degraded-border bg-degraded-bg px-3 py-2 text-sm text-degraded-fg"
              >
                <AlertTriangleIcon size={15} className="mt-0.5 flex-none" />
                <span className="min-w-0 max-w-[62ch]">{w}</span>
              </p>
            ))}
          </Secao>

          {/*
            Gravar não é um passo numerado nem um cartão: é a saída da tela.
            Um filete e a ação bastam — o cartão em volta punha borda e sombra
            para anunciar um botão que já é o único preto da página.
          */}
          <div className="space-y-3 border-t border-default pt-5">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
              <ActionButton
                onClick={() => void salvar()}
                disabled={!podeSalvar}
                loading={salvando}
              >
                Salvar {prontos.length} modelo{prontos.length === 1 ? "" : "s"}
              </ActionButton>
              <span className="text-xs text-secondary">
                {prontos.length === 1
                  ? "Com um modelo dá para conversar na Arena, mas não para comparar."
                  : "Grava em "}
                {prontos.length !== 1 && (
                  <code className="mono">{s.models_yaml}</code>
                )}
              </span>
            </div>

            {salvo && (
              // Trocar de modelo em memória exigiria recarregar o runtime
              // inteiro. Mentir dizendo que já valeu seria pior que pedir o
              // restart — o próximo run rodaria com o modelo antigo.
              <div className="space-y-2 rounded-lg bg-sunken p-3">
                <p className="text-sm font-medium text-primary">
                  Reinicie o servidor para valer
                </p>
                <p className="text-xs text-secondary">
                  Ele lê os modelos no boot. Pare com <kbd>Ctrl</kbd>
                  <kbd>C</kbd> e rode de novo:
                </p>
                <Comando>uv run delphi</Comando>
              </div>
            )}
          </div>
        </>
      )}

      {!s.ollama.available && <OllamaParado status={s} />}
    </PageContainer>
  );
}

export default SetupPage;
