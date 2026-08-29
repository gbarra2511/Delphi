import { useState } from "react";
import {
  hubApi,
  contagem,
  type QuantizacaoDoHub,
  type RepositorioDoHub,
} from "./hub";
import {
  ActionButton,
  DownloadIcon,
  EmptyState,
  ExternalLinkIcon,
  HubIcon,
  SearchIcon,
  SpinnerIcon,
  StatusBadge,
} from "../ui";
import { useT } from "../i18n";

/**
 * O catálogo do Hugging Face: descobrir o nome, e só isso.
 *
 * ## Por que este componente não baixa
 *
 * Porque o download já existe em dois lugares que sabem o que fazer com o
 * resultado: a tela de configuração precisa do `.gguf` resolvido para montar um
 * assento de estudo, e o seletor de procedência só precisa do nome registrado.
 * Baixar aqui obrigaria a devolver as duas coisas, e o componente passaria a
 * carregar uma barra de progresso que o chamador já tem.
 *
 * O que ele faz é o que faltava: descobrir QUAL nome pedir.
 *
 * ## A tela NÃO monta o nome do download
 *
 * Cada quantização chega da rota com o campo `pull` pronto. Interpolar
 * `hf.co/{repo}:{quant}` aqui pareceria mais simples — é uma template string —
 * mas poria a regra em duas linguagens, e a cópia duplicada seria justamente a
 * que nenhum teste cobre: no dia em que o prefixo mudar, o Python continua verde
 * e a tela passa a pedir um repositório que não existe.
 *
 * ## `gated` aparece ANTES do clique
 *
 * Repositório com licença a aceitar precisa de token do Hugging Face. Sem o
 * aviso, o download morre com a mensagem crua do Ollama — três telas adiante do
 * lugar onde daria para entender o que aconteceu.
 */
export function ProcedenciaHub({
  autor,
  aoEscolher,
  ocupado = false,
}: {
  /** Filtra por organização, quando já se sabe de quem se quer os pesos. */
  autor?: string;
  /** Recebe o nome pronto para o download — `hf.co/{repo}:{quant}`. */
  aoEscolher: (pull: string) => void;
  /** Um download em andamento no chamador. Desabilita os botões. */
  ocupado?: boolean;
}) {
  const t = useT();
  const [consulta, setConsulta] = useState("");
  const [buscando, setBuscando] = useState(false);
  const [repos, setRepos] = useState<RepositorioDoHub[] | null>(null);
  const [aberto, setAberto] = useState<string | null>(null);
  const [quants, setQuants] = useState<QuantizacaoDoHub[]>([]);
  const [erro, setErro] = useState<string | null>(null);

  async function procurar() {
    if (buscando) return;
    setErro(null);
    setBuscando(true);
    setAberto(null);
    try {
      setRepos(await hubApi.buscar(consulta, autor));
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setBuscando(false);
    }
  }

  async function abrir(repo: string) {
    if (aberto === repo) {
      setAberto(null);
      return;
    }
    setAberto(repo);
    setQuants([]);
    setErro(null);
    try {
      setQuants((await hubApi.arquivos(repo)).quants);
    } catch (e) {
      setErro((e as Error).message);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <input
          value={consulta}
          onChange={(e) => setConsulta(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") void procurar();
          }}
          placeholder={t.procedencia.placeholderBusca}
          aria-label={t.procedencia.placeholderBusca}
          spellCheck={false}
          className="min-w-0 flex-1 rounded-lg border border-default bg-page px-3 py-2 text-sm text-primary placeholder:text-tertiary"
        />
        <ActionButton
          size="md"
          icon={<SearchIcon size={15} />}
          loading={buscando}
          onClick={() => void procurar()}
        >
          {t.procedencia.procurar}
        </ActionButton>
      </div>

      {erro && (
        <p className="text-sm leading-relaxed text-invalid-fg">{erro}</p>
      )}

      {repos === null && !buscando && (
        <EmptyState
          icon={<HubIcon size={28} />}
          title={t.procedencia.buscarPrimeiro}
          description={t.procedencia.buscarPrimeiroDica}
        />
      )}

      {repos !== null && repos.length === 0 && (
        <EmptyState
          title={t.procedencia.nenhumResultado}
          description={t.procedencia.nenhumResultadoDica}
        />
      )}

      <ul className="space-y-1">
        {(repos ?? []).map((r) => (
          <li key={r.id} className="rounded-xl">
            <button
              type="button"
              onClick={() => void abrir(r.id)}
              aria-expanded={aberto === r.id}
              className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left transition-colors duration-200 hover:bg-raised"
            >
              <span className="mono min-w-0 flex-1 truncate text-sm text-primary">
                {r.id}
              </span>
              {r.gated && (
                <StatusBadge
                  status="degradado"
                  size="sm"
                  title={t.procedencia.precisaAceitarDica}
                >
                  {t.procedencia.precisaAceitar}
                </StatusBadge>
              )}
              <span className="mono flex-none text-2xs text-tertiary">
                {contagem(r.downloads)}
              </span>
            </button>

            {aberto === r.id && (
              <div className="space-y-3 px-3 pb-3 pt-1">
                <div className="flex items-baseline justify-between gap-3">
                  <p className="text-2xs uppercase tracking-wider text-tertiary">
                    {t.procedencia.quantizacoes}
                  </p>
                  <a
                    href={`https://huggingface.co/${r.id}`}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="inline-flex flex-none items-center gap-1 text-2xs text-accent hover:underline"
                  >
                    {t.procedencia.abrirNoHub}
                    <ExternalLinkIcon size={11} />
                  </a>
                </div>

                {quants.length === 0 ? (
                  <p className="inline-flex items-center gap-2 text-xs text-tertiary">
                    <SpinnerIcon size={12} className="animate-spin" />
                    {t.procedencia.procurar}
                  </p>
                ) : (
                  <>
                    <div className="flex flex-wrap gap-2">
                      {quants.map((q) => (
                        <ActionButton
                          key={q.arquivo}
                          variant="outline"
                          size="sm"
                          icon={<DownloadIcon size={13} />}
                          disabled={ocupado}
                          onClick={() => aoEscolher(q.pull)}
                          title={q.arquivo}
                        >
                          {q.rotulo}
                        </ActionButton>
                      ))}
                    </div>
                    <p className="max-w-[62ch] text-2xs leading-relaxed text-tertiary">
                      {t.procedencia.quantizacoesDica}
                    </p>
                  </>
                )}
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

export default ProcedenciaHub;
