import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { PainelDeAptidao } from "./aptidao/PainelDeAptidao";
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
import { useT } from "../../shared/i18n";
import {
  Comando,
  ActionButton,
  AlertTriangleIcon,
  CheckCircleIcon,
  DataCard,
  DownloadIcon,
  ErrorState,
  PageContainer,
  PageHeader,
  ProgressoDeDownload,
  Secao,
  SegmentedControl,
  Skeleton,
  StatusBadge,
  XIcon,
} from "../../shared/ui";
import { ProcedenciaHub } from "../../shared/models";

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

/** O Ollama considera `modelo` e `modelo:latest` o mesmo nome. */
function nomeCanonico(nome: string): string {
  return nome.replace(/:latest$/, "");
}

/**
 * O mapa responde a pergunta que a lista de controles não respondia: o que
 * está apenas instalado e o que realmente participa do estudo.
 */
export function MapaDosModelos({
  slots,
  instalados,
  configurados,
}: {
  slots: Rascunho[];
  instalados: ModeloLocal[];
  configurados: SetupStatus["configured"];
}) {
  const t = useT();
  const escolhidos = new Set(
    slots.filter((s) => s.ollama_name).map((s) => nomeCanonico(s.ollama_name))
  );
  const foraDosAssentos = instalados.filter(
    (m) => !escolhidos.has(nomeCanonico(m.name))
  );

  return (
    <DataCard padding="none">
      <ul className="divide-y divide-subtle">
        {slots.map((slot) => {
          const gravado = configurados.find((m) => m.key === slot.key);
          const alterado =
            nomeCanonico(gravado?.ollama_name ?? "") !==
              nomeCanonico(slot.ollama_name) ||
            (gravado?.gguf_path ?? "") !== slot.gguf_path ||
            (gravado?.label ?? "") !== slot.label;
          const preenchido = Boolean(slot.ollama_name);
          return (
            <li
              key={slot.key}
              className="flex flex-wrap items-center gap-3 px-4 py-3"
            >
              <span
                className={`grid h-7 w-7 flex-none place-items-center rounded font-bold ${
                  slot.key === "a"
                    ? "bg-action text-action-fg"
                    : "border-2 border-[color:var(--text-primary)] text-primary"
                }`}
              >
                {slot.key.toUpperCase()}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-xs font-medium text-secondary">
                  {t.modelos.assento(slot.key.toUpperCase())}
                </span>
                <code className="mono block truncate text-sm text-primary">
                  {slot.ollama_name || t.modelos.nenhumNoAssento}
                </code>
              </span>
              {preenchido && (
                <StatusBadge status={alterado ? "degradado" : "dado"} size="sm">
                  {alterado
                    ? t.modelos.alteracaoPendente
                    : t.modelos.configurado}
                </StatusBadge>
              )}
            </li>
          );
        })}
      </ul>

      {foraDosAssentos.length > 0 && (
        <div className="space-y-2 border-t border-default bg-sunken px-4 py-3">
          <p className="text-xs font-medium text-secondary">
            {t.modelos.foraDosAssentos}
          </p>
          <div className="flex flex-wrap gap-2">
            {foraDosAssentos.map((m) => (
              <code
                key={m.name}
                className="mono rounded-md border border-default bg-card px-2 py-1 text-xs text-primary"
              >
                {m.name}
              </code>
            ))}
          </div>
          <p className="text-xs leading-relaxed text-tertiary">
            {t.modelos.foraDosAssentosDica}
          </p>
        </div>
      )}
    </DataCard>
  );
}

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
  const t = useT();
  return (
    <p className="flex items-center gap-2 text-xs text-secondary">
      <span
        className="h-1.5 w-1.5 flex-none rounded-full bg-decisive-dot"
        aria-hidden="true"
      />
      {t.modelos.ollamaNoAr}
      <span className="mono text-tertiary">localhost:11434</span>
    </p>
  );
}

function OllamaParado({ status }: { status: SetupStatus }) {
  const t = useT();
  return (
    <DataCard padding="lg" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold text-primary">
          {t.modelos.ollamaEsta}
        </h2>
        <StatusBadge status="invalido">{t.modelos.naoRodando}</StatusBadge>
      </div>
      <p className="max-w-[66ch] text-sm text-secondary">
        {status.ollama.error ?? t.modelos.naoAlcancouOllama}{" "}
        {t.modelos.ollamaExplicacao}
      </p>
      <p className="text-sm text-secondary">
        {t.modelos.instaleEm}{" "}
        <a
          href="https://ollama.com/download"
          target="_blank"
          rel="noreferrer"
          className="font-medium underline underline-offset-2"
        >
          ollama.com/download
        </a>{" "}
        {t.modelos.rodeNoTerminal}
      </p>
      <Comando>ollama serve</Comando>
      <p className="text-xs text-tertiary">{t.modelos.depoisRecarregue}</p>
    </DataCard>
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
/*
  `label` e `hint` sao nomes de CHAVE do dicionario, resolvidos na renderizacao.

  A tabela e module-level: nao ha hook aqui, e nao deve haver. Guardar a chave em
  vez do texto e o que permite a tabela continuar sendo dado estatico.

  "Pull" e ".gguf file" nao tem chave porque nao se traduzem: o primeiro e o nome
  do comando do Ollama e o segundo e a extensao do arquivo.
*/
const ORIGENS: {
  id: Origem;
  label: "jaNoOllama" | "baixarRotulo" | "arquivoRotulo";
  hint: "jaNoOllamaDica" | "baixarDica" | "arquivoDica";
}[] = [
  { id: "instalado", label: "jaNoOllama", hint: "jaNoOllamaDica" },
  { id: "baixar", label: "baixarRotulo", hint: "baixarDica" },
  { id: "arquivo", label: "arquivoRotulo", hint: "arquivoDica" },
];

function EscolhaDeOrigem({
  valor,
  onChange,
}: {
  valor: Origem;
  onChange: (o: Origem) => void;
}) {
  const t = useT();
  return (
    <div className="space-y-2">
      {/*
        Eram três retângulos de 44px de altura, o ativo preenchido de preto —
        o objeto mais pesado do cartão era o SELETOR, não o modelo escolhido.
        O grupo segmentado é o mesmo controle no peso certo, e é o que a Arena
        e o cabeçalho já usam para "um valor entre poucos".
      */}
      <SegmentedControl
        ariaLabel={t.modelos.origem}
        value={valor}
        onChange={(v) => onChange(v as Origem)}
        options={ORIGENS.map((o) => ({
          value: o.id,
          label: t.modelos[o.label],
        }))}
      />
      <p className="text-xs text-secondary">
        {(() => {
          const chave = ORIGENS.find((o) => o.id === valor)?.hint;
          return chave ? t.modelos[chave] : null;
        })()}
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
  const t = useT();
  if (modelos.length === 0) {
    return (
      <p className="text-sm text-secondary">{t.modelos.semModelosOllama}</p>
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
        const ativo = nomeCanonico(m.name) === nomeCanonico(escolhido);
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
                <StatusBadge status="degradado" title={t.modelos.ggufNaoAchado}>
                  {t.modelos.semArquivo}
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
  assento,
  onPronto,
}: {
  sugestoes: Sugestao[];
  assento: string;
  onPronto: (nome: string, ggufPath: string) => void;
}) {
  const t = useT();
  const [nome, setNome] = useState("");
  const [baixando, setBaixando] = useState(false);
  const [progresso, setProgresso] = useState<PullEvent | null>(null);
  const controlador = useRef<AbortController | null>(null);

  useEffect(
    () => () => {
      controlador.current?.abort();
    },
    []
  );

  async function baixar(alvo: string) {
    if (!alvo.trim()) return;
    const controle = new AbortController();
    controlador.current = controle;
    setBaixando(true);
    setProgresso({ status: "iniciando" });
    try {
      let resolvido: string | null = null;
      await pullModel(
        alvo.trim(),
        (e) => {
          setProgresso(e);
          if (e.status === "resolved") resolvido = e.gguf_path ?? null;
          if (e.status === "error")
            throw new Error(e.error ?? t.modelos.falhaNoDownload);
        },
        controle.signal
      );

      if (!resolvido) {
        toast.error(
          `${t.modelos.baixouSemGguf} ${t.modelos.podeConversarNaoEstudar}`
        );
        return;
      }
      toast.success(t.modelos.baixadoNoAssento(alvo, assento));
      onPronto(alvo.trim(), resolvido);
    } catch (e) {
      if ((e as Error).name === "AbortError") {
        toast.info(t.modelos.downloadCancelado(alvo));
      } else {
        toast.error((e as Error).message);
      }
    } finally {
      if (controlador.current === controle) controlador.current = null;
      setBaixando(false);
    }
  }

  return (
    <div className="space-y-4">
      <p className="rounded-lg border border-default bg-sunken px-3 py-2 text-xs leading-relaxed text-secondary">
        {t.modelos.downloadParaAssento(assento)}
      </p>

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
            <span className="mt-1 block text-xs text-secondary">
              {t.modelos.notaSugestao(s.name, s.note)}
            </span>
          </button>
        ))}
      </div>

      {/*
        A BUSCA NO HUGGING FACE, e por que ela cabe aqui sem código de download.

        O Ollama aceita `hf.co/{repo}:{quant}` como nome de modelo — ele resolve
        o repositório, baixa, converte e registra. Então o catálogo público entra
        nesta tela como uma BUSCA que preenche o mesmo campo de nome que já
        existia, e o download continua sendo o de cima: um caminho só, com uma
        barra só, e o `.gguf` resolvido pelo mesmo evento `resolved`.

        As sugestões acima continuam existindo porque elas respondem a outra
        pergunta: "não sei o que escolher". A busca responde "sei exatamente".
      */}
      <div className="space-y-2">
        <p className={LABEL}>{t.procedencia.abaHub}</p>
        <ProcedenciaHub
          ocupado={baixando}
          aoEscolher={(pull) => {
            setNome(pull);
            void baixar(pull);
          }}
        />
      </div>

      <div className="space-y-2">
        <label htmlFor="pull-nome" className={LABEL}>
          {t.modelos.outroNomeRegistro}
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
            {t.modelos.baixar}
          </ActionButton>
        </div>
        <p className="text-xs text-secondary">
          {t.modelos.catalogoCompletoPrefixo}{" "}
          <a
            href="https://ollama.com/library"
            target="_blank"
            rel="noreferrer"
            className="underline underline-offset-2"
          >
            ollama.com/library
          </a>
          . {t.modelos.catalogoCompletoSufixo}
        </p>
      </div>

      {/* A barra mora em `shared/ui`: o seletor de procedência mostra a mesma,
          e duas barras parecidas divergem em silêncio. */}
      {baixando && progresso && (
        <div className="space-y-2">
          <ProgressoDeDownload evento={progresso} nome={nome || undefined} />
          <ActionButton
            variant="danger"
            size="sm"
            icon={<XIcon size={14} />}
            onClick={() => controlador.current?.abort()}
          >
            {t.modelos.cancelarDownload}
          </ActionButton>
        </div>
      )}
    </div>
  );
}

/* ── origem: arquivo ────────────────────────────────────────────────────── */

function ApontarArquivo({
  onPronto,
}: {
  onPronto: (nomeSugerido: string, ggufPath: string) => void;
}) {
  const t = useT();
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
        onPronto(sugerido || "model", r.path);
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
          {t.modelos.caminhoArquivo}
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
            placeholder={t.modelos.caminhoExemplo}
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
            {t.modelos.verificar}
          </ActionButton>
        </div>
        {/* Não há navegador de arquivos, e é decisão: uma rota que lista
            diretórios arbitrários abre o disco inteiro para qualquer coisa que
            alcance o localhost. Arrastar do Finder cola o caminho. */}
        <p className="text-xs text-secondary">{t.modelos.arrasteArquivo}</p>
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
  aoAtualizarInstalados,
}: {
  rascunho: Rascunho;
  onChange: (r: Rascunho) => void;
  onRemover: () => void;
  instalados: ModeloLocal[];
  sugestoes: Sugestao[];
  podeRemover: boolean;
  aoAtualizarInstalados: () => void;
}) {
  const t = useT();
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
              {t.modelos.assento(rascunho.key.toUpperCase())}
            </h3>
            {rascunho.ollama_name && (
              <p className="truncate text-xs text-secondary">
                {rascunho.label && `${rascunho.label} · `}
                <code className="mono text-tertiary">
                  {rascunho.ollama_name}
                </code>
              </p>
            )}
          </div>
          {pronto && (
            <StatusBadge status="dado">{t.modelos.pronto}</StatusBadge>
          )}
        </div>
        {podeRemover && (
          <ActionButton variant="ghost" size="sm" onClick={onRemover}>
            {t.modelos.remover}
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
          onEscolher={(m) => {
            const mesmoModelo =
              nomeCanonico(m.name) === nomeCanonico(rascunho.ollama_name);
            onChange({
              ...rascunho,
              ollama_name: m.name,
              gguf_path: m.gguf_path ?? "",
              label: mesmoModelo
                ? rascunho.label || nomeCanonico(m.name)
                : nomeCanonico(m.name),
            });
          }}
        />
      )}

      {rascunho.origem === "baixar" && (
        <Baixar
          sugestoes={sugestoes}
          assento={rascunho.key.toUpperCase()}
          onPronto={(nome, caminho) => {
            onChange({
              ...rascunho,
              ollama_name: nome,
              gguf_path: caminho,
              label: nome.replace(/:latest$/, ""),
              origem: "instalado",
            });
            aoAtualizarInstalados();
          }}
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
              label: sugerido,
            })
          }
        />
      )}

      {rascunho.gguf_path && (
        <details className="border-t border-subtle pt-4">
          <summary className="w-fit cursor-pointer text-xs font-medium text-secondary hover:text-primary">
            {t.modelos.detalhesAvancados}
          </summary>
          <div className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label htmlFor={`label-${rascunho.key}`} className={LABEL}>
                {t.modelos.nomeExibicao}
              </label>
              <input
                id={`label-${rascunho.key}`}
                value={rascunho.label}
                onChange={(e) =>
                  onChange({ ...rascunho, label: e.target.value })
                }
                placeholder="No augmentation"
                className={CAMPO}
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor={`ollama-${rascunho.key}`} className={LABEL}>
                {t.modelos.nomeOllama}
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
            <p className="flex min-w-0 items-baseline gap-2 sm:col-span-2">
              <span className="flex-none text-xs text-tertiary">
                {t.modelos.arquivo}
              </span>
              <code
                className="mono min-w-0 truncate text-xs text-secondary"
                title={rascunho.gguf_path}
              >
                {rascunho.gguf_path}
              </code>
            </p>
          </div>
        </details>
      )}
    </DataCard>
  );
}

/* ── a página ───────────────────────────────────────────────────────────── */

export function SetupPage() {
  const t = useT();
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
  const controleIdentidade =
    prontos.length >= 2 &&
    new Set(prontos.map((r) => r.gguf_path || r.ollama_name)).size === 1;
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
      {/*
        O `eyebrow` DIZIA "Settings", e parou de ser verdade.

        Esta tela morava em `/config/models` e agora é `/models`, um dos cinco
        destinos da barra. Manter a etiqueta antiga a devolveria para dentro de
        Configuração no único lugar que a pessoa lê para saber onde está — e a
        mudança inteira existe porque escolher o modelo não é ajuste de
        preferência, é o primeiro trabalho da plataforma. Sem etiqueta, então:
        a tela é raiz, e raiz não tem sobrenome.

        O título e a descrição passaram a vir do dicionário. Estavam cravados em
        inglês, e o único motivo era a idade do arquivo.
      */}
      <PageHeader
        title={t.nav.models}
        description={
          controleIdentidade ? t.modelos.descricaoControle : t.modelos.descricao
        }
        meta={s.ollama.available ? <OllamaNoAr /> : undefined}
        /*
          A AÇÃO DO CABEÇALHO DEIXOU DE ABRIR OUTRA TELA.

          Havia um "Try it on the bench" aqui, levando a `/probe`. O Bench era um
          SEGUNDO pipeline — a bateria sem swap, sem júri, sem bootstrap e sem
          artefato — e foi removido; o que sobrou dele é a pergunta que valia:
          "este modelo serve para quê?". Ela é sobre o modelo, então virou seção
          DESTA tela em vez de destino de um botão.

          O atalho continua existindo para quem quer a seção com endereço próprio
          — `/probe` renderiza o mesmo componente —, mas ele não precisa ocupar o
          cabeçalho: a seção está logo abaixo, e um botão que rola a própria
          página é ruído.
        */
      />

      {s.ollama.available && (
        <>
          <Secao
            titulo={t.modelos.assentos}
            descricao={
              controleIdentidade
                ? t.modelos.assentosDescricaoControle
                : t.modelos.assentosDescricao
            }
            acao={
              prontos.length >= 2 ? (
                <StatusBadge status="dado">{t.modelos.ambosDePe}</StatusBadge>
              ) : undefined
            }
          >
            <div className="space-y-4">
              <MapaDosModelos
                slots={slots}
                instalados={instalados}
                configurados={s.configured}
              />

              {slots.map((r, i) => (
                <Assento
                  key={r.key}
                  rascunho={r}
                  instalados={instalados}
                  sugestoes={sugestoes}
                  podeRemover={slots.length > 1}
                  aoAtualizarInstalados={recarregarInstalados}
                  onChange={(novo) => {
                    setSalvo(false);
                    setSlots((atual) =>
                      atual.map((x, j) => (j === i ? novo : x))
                    );
                  }}
                  onRemover={() => {
                    setSalvo(false);
                    setSlots((atual) => atual.filter((_, j) => j !== i));
                  }}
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
                {t.modelos.salvarModelos(prontos.length)}
              </ActionButton>
              {prontos.length === 1 ? (
                <span className="text-xs text-secondary">
                  {t.modelos.umBastaParaConversar}
                </span>
              ) : (
                <span className="flex min-w-0 max-w-full items-baseline gap-1 text-xs text-secondary">
                  <span className="flex-none">{t.modelos.escreveEm}</span>
                  <code className="mono min-w-0 truncate" title={s.models_yaml}>
                    {s.models_yaml}
                  </code>
                </span>
              )}
            </div>

            {salvo && (
              <div className="flex items-start gap-2 rounded-lg border border-default bg-sunken p-3">
                <CheckCircleIcon
                  size={16}
                  className="mt-0.5 flex-none text-decisive-fg"
                />
                <div>
                  <p className="text-sm font-medium text-primary">
                    {t.modelos.aplicadosAgora}
                  </p>
                  <p className="mt-0.5 text-xs text-secondary">
                    {t.modelos.aplicadosAgoraDescricao}
                  </p>
                </div>
              </div>
            )}
          </div>

          {/*
            APTIDÃO, e ela vem DEPOIS de gravar de propósito.

            Escolher o assento é o trabalho desta tela; a aptidão é o que se
            confere sobre a escolha. Acima dos assentos, a seção pediria uma
            decisão sobre modelos que a pessoa ainda não escolheu.

            Ela lista TODO modelo instalado, não só os assentos: "serve de
            jurado" é a pergunta que se faz sobre um modelo que NÃO é candidato —
            um júri local exige assentos de famílias distintas das dos
            candidatos, e é aí que a resposta muda a decisão.
          */}
          <PainelDeAptidao
            modelos={instalados.map((m) => m.name)}
            assentos={s.configured.reduce<Record<string, string>>(
              (mapa, modelo) => {
                const chave = nomeCanonico(modelo.ollama_name);
                const anterior = mapa[chave];
                mapa[chave] = anterior
                  ? `${anterior} + ${modelo.key}`
                  : modelo.key;
                return mapa;
              },
              {}
            )}
          />
        </>
      )}

      {!s.ollama.available && <OllamaParado status={s} />}
    </PageContainer>
  );
}

export default SetupPage;
