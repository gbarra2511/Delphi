import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import type { EscolhaDeModelo, Procedencia } from "./hub";
import { ProcedenciaHub } from "./ProcedenciaHub";
import {
  modelosApi,
  pullModel,
  tamanho,
  type Inspecao,
  type ModeloLocal,
  type PullEvent,
} from "../lib/modelos";
import { useResource } from "../lib/useResource";
import {
  ActionButton,
  CheckIcon,
  Dialogo,
  DiskIcon,
  EmptyState,
  ErrorState,
  HubIcon,
  KeyIcon,
  ProgressoDeDownload,
  SegmentedControl,
  Skeleton,
  StatusBadge,
  XIcon,
} from "../ui";
import { useT, type Dicionario } from "../i18n";

/**
 * De onde os pesos vêm, num diálogo só.
 *
 * ## Por que quatro abas e não cinco
 *
 * As quatro são as maneiras REAIS de um modelo chegar: já está no Ollama desta
 * máquina, está num `.gguf` no disco, está no catálogo público, ou não está aqui
 * de forma alguma porque roda num provedor remoto.
 *
 * Não há aba por marca de repackager. Aquelas organizações publicam dentro do
 * próprio Hugging Face e não têm registry; uma aba "Unsloth" seria esta mesma
 * busca com `author` diferente, mantida em dobro — e quem quer os pesos de um
 * autor específico digita o nome dele na busca.
 *
 * ## A aba `api` não escolhe nada, e é por isso que ela existe
 *
 * Ela é o único lugar da tela onde a resposta certa é "não há modelo para
 * escolher, há uma chave para configurar". Omiti-la faria a pessoa procurar
 * `gpt-5` na busca do Hugging Face — e encontrar repositórios de terceiros com
 * esse nome, que não são o modelo.
 */

function AbaInstalado({
  aoEscolher,
  t,
}: {
  aoEscolher: (e: EscolhaDeModelo) => void;
  t: Dicionario;
}) {
  const recurso = useResource(() => modelosApi.instalados(), []);

  if (recurso.status === "loading") {
    return (
      <div className="space-y-2">
        {[0, 1, 2].map((i) => (
          <Skeleton key={i} className="h-12 rounded-xl" />
        ))}
      </div>
    );
  }
  if (recurso.status === "error") {
    return <ErrorState error={recurso.error} retry={recurso.retry} />;
  }
  if (recurso.data.length === 0) {
    return (
      <EmptyState
        icon={<DiskIcon size={28} />}
        title={t.procedencia.instaladoVazio}
        description={t.procedencia.instaladoVazioDica}
      />
    );
  }

  return (
    <ul className="space-y-1">
      {recurso.data.map((m: ModeloLocal) => (
        <li key={m.name}>
          <button
            type="button"
            onClick={() =>
              aoEscolher({ procedencia: "instalado", nome: m.name })
            }
            className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left transition-colors duration-200 hover:bg-raised"
          >
            <span className="mono min-w-0 flex-1 truncate text-sm text-primary">
              {m.name}
            </span>
            {/*
              `usable: false` é AVISO e não bloqueio: um modelo sem `.gguf`
              resolvido conversa na Arena, e só não entra em estudo — o
              relatório registra o hash do arquivo, e procedência sem arquivo
              é afirmação sem nada atrás.
            */}
            {!m.usable && (
              <StatusBadge
                status="degradado"
                size="sm"
                title={t.procedencia.semGgufDica}
              >
                {t.procedencia.semGguf}
              </StatusBadge>
            )}
            {m.quantization && (
              <span className="mono flex-none text-2xs text-tertiary">
                {m.quantization}
              </span>
            )}
            <span className="mono flex-none text-2xs text-tertiary">
              {tamanho(m.size_bytes)}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

function AbaArquivo({
  aoEscolher,
  t,
}: {
  aoEscolher: (e: EscolhaDeModelo) => void;
  t: Dicionario;
}) {
  const [caminho, setCaminho] = useState("");
  const [insp, setInsp] = useState<Inspecao | null>(null);
  const [conferindo, setConferindo] = useState(false);

  async function conferir() {
    if (!caminho.trim() || conferindo) return;
    setConferindo(true);
    setInsp(null);
    try {
      setInsp(await modelosApi.inspecionar(caminho.trim()));
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setConferindo(false);
    }
  }

  const ok = insp !== null && insp.exists && !insp.error;

  return (
    <div className="space-y-4">
      <div>
        <label
          htmlFor="caminho-do-gguf"
          className="mb-1.5 block text-xs font-medium text-secondary"
        >
          {t.procedencia.arquivoCampo}
        </label>
        <div className="flex items-center gap-2">
          <input
            id="caminho-do-gguf"
            value={caminho}
            onChange={(e) => setCaminho(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") void conferir();
            }}
            placeholder={t.procedencia.arquivoPlaceholder}
            spellCheck={false}
            className="mono min-w-0 flex-1 rounded-lg border border-default bg-page px-3 py-2 text-sm text-primary placeholder:text-tertiary"
          />
          <ActionButton
            variant="outline"
            size="md"
            loading={conferindo}
            disabled={!caminho.trim()}
            onClick={() => void conferir()}
          >
            {t.procedencia.arquivoConferir}
          </ActionButton>
        </div>
        <p className="mt-2 max-w-[62ch] text-2xs leading-relaxed text-tertiary">
          {t.procedencia.arquivoDica}
        </p>
      </div>

      {insp && (
        <div className="space-y-3 rounded-xl border border-default bg-sunken px-4 py-3">
          {insp.error ? (
            <p className="text-sm text-invalid-fg">{insp.error}</p>
          ) : (
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs">
              <dt className="text-tertiary">arch</dt>
              <dd className="mono text-primary">{insp.architecture ?? "—"}</dd>
              <dt className="text-tertiary">quant</dt>
              <dd className="mono text-primary">{insp.quantization ?? "—"}</dd>
              <dt className="text-tertiary">size</dt>
              <dd className="mono text-primary">{tamanho(insp.size_bytes)}</dd>
            </dl>
          )}
          {ok && (
            <ActionButton
              size="sm"
              icon={<CheckIcon size={14} />}
              onClick={() =>
                aoEscolher({
                  procedencia: "arquivo",
                  // O nome do assento é o arquivo sem diretório: o caminho
                  // inteiro não cabe num rótulo e não diz mais nada.
                  nome: insp.path.split("/").pop() ?? insp.path,
                  caminho: insp.path,
                })
              }
            >
              {t.procedencia.usar}
            </ActionButton>
          )}
        </div>
      )}
    </div>
  );
}

export function SeletorDeModelo({
  aberto,
  aoFechar,
  aoEscolher,
}: {
  aberto: boolean;
  aoFechar: () => void;
  aoEscolher: (escolha: EscolhaDeModelo) => void;
}) {
  const t = useT();
  const [aba, setAba] = useState<Procedencia>("instalado");
  const [baixando, setBaixando] = useState<string | null>(null);
  const [progresso, setProgresso] = useState<PullEvent | null>(null);
  const controlador = useRef<AbortController | null>(null);

  useEffect(
    () => () => {
      controlador.current?.abort();
    },
    []
  );

  function escolher(escolha: EscolhaDeModelo) {
    aoEscolher(escolha);
    aoFechar();
  }

  /**
   * Baixa e escolhe, numa ação só — é o que "puxar automaticamente" quer dizer.
   *
   * A alternativa seria devolver o nome e deixar a pessoa procurá-lo na aba
   * "nesta máquina" depois. Ela funcionaria, e seria pior: o download leva
   * minutos, e um fluxo que termina em "agora vá para outra aba" faz a pessoa
   * duvidar de que baixou.
   */
  async function baixarEEscolher(pull: string) {
    if (baixando) return;
    const controle = new AbortController();
    controlador.current = controle;
    setBaixando(pull);
    setProgresso({ status: "starting" });
    try {
      await pullModel(
        pull,
        (evento) => {
          setProgresso(evento);
          // O erro chega DENTRO do stream e não como status HTTP: a requisição já
          // respondeu 200 quando o Ollama descobre que o repositório é gated ou
          // que não há espaço em disco.
          if (evento.error || evento.status === "error") {
            throw new Error(evento.error ?? t.modelos.falhaNoDownload);
          }
        },
        controle.signal
      );
      toast.success(t.procedencia.baixadoOk(pull));
      escolher({ procedencia: "huggingface", nome: pull, pull });
    } catch (e) {
      if ((e as Error).name === "AbortError") {
        toast.info(t.modelos.downloadCancelado(pull));
      } else {
        toast.error((e as Error).message);
      }
    } finally {
      if (controlador.current === controle) controlador.current = null;
      setBaixando(null);
      setProgresso(null);
    }
  }

  const abas = [
    { value: "instalado", label: t.procedencia.abaInstalado },
    { value: "arquivo", label: t.procedencia.abaArquivo },
    { value: "huggingface", label: t.procedencia.abaHub },
    { value: "api", label: t.procedencia.abaApi },
  ];

  return (
    <Dialogo
      aberto={aberto}
      aoFechar={() => {
        controlador.current?.abort();
        aoFechar();
      }}
      titulo={t.procedencia.titulo}
      descricao={t.procedencia.descricao}
      largura="lg"
    >
      <div className="space-y-4">
        <SegmentedControl
          options={abas}
          value={aba}
          onChange={(v) => setAba(v as Procedencia)}
          ariaLabel={t.procedencia.titulo}
        />

        {aba === "instalado" && <AbaInstalado aoEscolher={escolher} t={t} />}
        {aba === "arquivo" && <AbaArquivo aoEscolher={escolher} t={t} />}
        {aba === "huggingface" && (
          <>
            {baixando && (
              <div className="space-y-2">
                <ProgressoDeDownload
                  evento={progresso}
                  nome={baixando}
                  dica={t.procedencia.baixarDica}
                />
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
            <ProcedenciaHub
              ocupado={baixando !== null}
              aoEscolher={(pull) => void baixarEEscolher(pull)}
            />
          </>
        )}
        {aba === "api" && (
          <EmptyState
            icon={<KeyIcon size={28} />}
            title={t.procedencia.abaApi}
            description={t.procedencia.apiTexto}
          >
            <Link to="/config/keys" onClick={aoFechar}>
              <ActionButton size="md" icon={<KeyIcon size={15} />}>
                {t.procedencia.apiBotao}
              </ActionButton>
            </Link>
          </EmptyState>
        )}
      </div>
    </Dialogo>
  );
}

/** O gatilho que abre o seletor — para o assento não repetir estado. */
export function BotaoDeProcedencia({
  aoEscolher,
  rotulo,
}: {
  aoEscolher: (escolha: EscolhaDeModelo) => void;
  rotulo?: string;
}) {
  const t = useT();
  const [aberto, setAberto] = useState(false);

  return (
    <>
      <ActionButton
        variant="outline"
        size="sm"
        icon={<HubIcon size={14} />}
        onClick={() => setAberto(true)}
      >
        {rotulo ?? t.procedencia.titulo}
      </ActionButton>
      <SeletorDeModelo
        aberto={aberto}
        aoFechar={() => setAberto(false)}
        aoEscolher={aoEscolher}
      />
    </>
  );
}

export default SeletorDeModelo;
