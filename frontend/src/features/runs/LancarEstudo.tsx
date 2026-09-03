import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { json } from "../../shared/lib/http";
import { useResource } from "../../shared/lib/useResource";
import {
  ActionButton,
  Dialogo,
  PlayIcon,
  SpinnerIcon,
  StatusBadge,
} from "../../shared/ui";
import { useT } from "../../shared/i18n";
import { Prontidao, usarProntidao } from "./Prontidao";

/**
 * Rodar o estudo daqui, com o comando exato à vista antes de rodar.
 *
 * ## A premissa que caiu
 *
 * A plataforma compunha o comando e pedia para colar num terminal, porque "a
 * impressão digital dos GGUF só existe onde o comando roda". Metade disso caiu:
 * **o servidor é a máquina da pessoa**, então a impressão digital acontece no
 * mesmo lugar de qualquer forma, e copiar e colar era trabalho manual sem ganho.
 *
 * O que não mudou: o CLI é a única implementação do pipeline. Isto é um lançador.
 *
 * ## A CONFIRMAÇÃO MOSTRA O COMANDO, e discrimina o custo
 *
 * Antes da pausa humana são dois passos de naturezas diferentes — `generate`
 * gasta minutos de GPU e `judge` gasta dinheiro de provedor. Um botão "rodar"
 * com um "ok?" genérico pediria autorização para ambos de uma vez, e a pessoa
 * descobriria o segundo pela fatura. `analyze` só entra depois da rotulagem.
 *
 * O comando aparece por extenso porque ele é auditável: é a mesma linha que
 * roda, e quem quiser continuar rodando no terminal pode copiá-la.
 *
 * ## O log vem cru, com a credencial redigida no servidor
 *
 * `judge` recebe a chave pelo ambiente, e um passo que imprimisse a própria
 * configuração poria a chave num log que a tela mostra — e que alguém manda numa
 * captura de tela pedindo ajuda. A redação é feita no servidor, por valor.
 */

type Passo = { name: string; argv: string[]; cost: "gpu" | "money" | "none" };
type Plano = {
  /** `null` quando há vários perfis e nenhum foi escolhido, ou nenhum existe. */
  profile: string | null;
  path: string | null;
  available: string[];
  /** Vazio quando não há perfil resolvido: comando incompleto convida a colar. */
  steps: Passo[];
};

type Evento =
  | { type: "plan"; profile: string; steps: Passo[] }
  | { type: "step"; name: string; argv: string[]; cost: string }
  | { type: "line"; step: string; text: string }
  | {
      type: "done";
      ok: boolean;
      failed_step: string | null;
      run_id: string | null;
    };

const CUSTO: Record<string, "degradado" | "invalido" | "dado"> = {
  // Dinheiro é o único que a tela marca como "cuidado": GPU é tempo, e tempo
  // se recupera. Cor aqui carrega consequência, não severidade genérica.
  money: "degradado",
  gpu: "dado",
  none: "dado",
};

export function LancarEstudo({
  aoTerminar,
  perfilInicial,
}: {
  aoTerminar: () => void;
  perfilInicial?: string;
}) {
  const t = useT();
  const navegar = useNavigate();
  // O lançador visual é o caminho de ensaio: deixa a decisão explícita na
  // tela e passa os dois flags correspondentes ao CLI. Estudos publicáveis,
  // com training IDs e pré-registro, continuam no fluxo auditável do terminal.
  const exploratorio = true;
  const [escolhido, setEscolhido] = useState<string | null>(
    perfilInicial ?? null
  );
  const plano = useResource(
    () =>
      json<Plano>(
        "/api/study/plan" +
          `?exploratory=${exploratorio}` +
          (escolhido ? `&profile=${encodeURIComponent(escolhido)}` : "")
      ),
    [escolhido]
  );
  /*
    A PRONTIDÃO É LIDA AQUI, e não só desenhada.

    O botão dizia "Rodar os três" mesmo com o `judge` BLOQUEADO — sem credencial
    de jurado, a sequência gerava por horas e falhava no segundo passo. Horas de
    GPU por um impedimento que a plataforma conhecia antes de começar, e que o
    painel logo acima já estava exibindo.

    Uma busca só, compartilhada com o painel: duas para a mesma pergunta
    divergiriam, e a tela passaria a discordar de si mesma.
  */
  const prontidao = usarProntidao(
    escolhido ?? (plano.status === "ready" ? plano.data.profile : null),
    exploratorio
  );
  const [aberto, setAberto] = useState(false);
  const [rodando, setRodando] = useState(false);
  const [linhas, setLinhas] = useState<string[]>([]);
  const [passoAtual, setPassoAtual] = useState<string | null>(null);
  const [ateRodado, setAteRodado] = useState<"generate" | "judge">("judge");
  const [fim, setFim] = useState<Extract<Evento, { type: "done" }> | null>(
    null
  );
  const [erro, setErro] = useState<string | null>(null);
  const abortar = useRef<AbortController | null>(null);

  async function rodar() {
    if (plano.status !== "ready" || !plano.data.profile || rodando) return;
    const ate =
      prontidao.status === "ready" && prontidao.data.stages.judge.ready
        ? "judge"
        : "generate";
    setRodando(true);
    setAteRodado(ate);
    setLinhas([]);
    setFim(null);
    setErro(null);
    const controle = new AbortController();
    abortar.current = controle;

    try {
      const resp = await fetch("/api/study/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          profile: dados?.profile,
          // Sem credencial, ainda vale gerar: os pares ja ficam disponiveis
          // para rotulagem cega e o juiz pode ser ligado depois.
          until: ate,
          exploratory: exploratorio,
        }),
        signal: controle.signal,
      });
      if (!resp.ok || !resp.body) {
        const detalhe = await resp.json().catch(() => ({}));
        throw new Error(detalhe.detail ?? t.estudo.falhouAoIniciar);
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const frames = buffer.split("\n\n");
        buffer = frames.pop() ?? "";
        for (const frame of frames) {
          if (!frame.startsWith("data: ")) continue;
          let e: Evento;
          try {
            e = JSON.parse(frame.slice(6)) as Evento;
          } catch {
            continue;
          }
          if (e.type === "step") {
            setPassoAtual(e.name);
            setLinhas((atual) => [...atual, `$ ${e.argv.join(" ")}`]);
          } else if (e.type === "line") {
            // Só as últimas 400 linhas ficam na memória: `generate` sobre uma
            // bateria grande imprime milhares, e o DOM inteiro num scroller
            // trava a aba justo quando ela precisa mostrar progresso.
            setLinhas((atual) => [...atual, e.text].slice(-400));
          } else if (e.type === "done") {
            setFim(e);
            setPassoAtual(null);
          }
        }
      }
    } catch (e) {
      if ((e as Error).name !== "AbortError") setErro((e as Error).message);
    } finally {
      setRodando(false);
      abortar.current = null;
      aoTerminar();
    }
  }

  /*
    O BOTÃO NÃO DESAPARECE. Isto era `if (status !== "ready") return null`.

    Com qualquer falha no plano — nenhum perfil, vários, um perfil quebrado, o
    servidor tossindo — o botão "Rodar o estudo" saía da tela sem explicação, e a
    pessoa concluía que a plataforma não tem a feature. É o modo de falha que
    este projeto persegue: nada erra, a tela só fica um pouco errada.

    Agora o botão fica, e o diálogo diz o que falta.
  */
  if (plano.status === "loading") return null;

  const dados: Plano | null = plano.status === "ready" ? plano.data : null;
  const semPerfil = dados !== null && dados.profile === null;

  /*
    O LANÇADOR PREPARA A FILA, não pula o trabalho humano.

    Generate basta para criar pares cegos. Se o juiz estiver pronto, ele roda na
    mesma sequencia; se nao estiver, a demonstracao ainda pode gerar e ir para a
    rotulagem humana, sem esconder a parte mais interessante atras de uma chave.
  */
  const prontas =
    prontidao.status === "ready" ? prontidao.data.stages : undefined;
  const podePreparar = Boolean(dados?.profile && prontas?.generate?.ready);
  const juizPronto = Boolean(prontas?.judge?.ready);

  return (
    <>
      <ActionButton
        size="md"
        icon={<PlayIcon size={15} />}
        onClick={() => setAberto(true)}
      >
        {t.estudo.rodar}
      </ActionButton>

      <Dialogo
        aberto={aberto}
        aoFechar={() => {
          // Fechar com um estudo em andamento NÃO o cancela: são minutos de GPU
          // já gastos, e abortar por engano ao clicar fora seria caro. O
          // cancelamento é explícito, no botão.
          setAberto(false);
        }}
        titulo={t.estudo.titulo}
        descricao={
          dados?.profile
            ? t.estudo.descricao(dados.profile)
            : t.estudo.semPerfilResolvido
        }
        largura="lg"
        rodape={
          <>
            {plano.status === "error" || semPerfil ? null : rodando ? (
              <ActionButton
                variant="danger"
                size="md"
                onClick={() => abortar.current?.abort()}
              >
                {t.estudo.cancelar}
              </ActionButton>
            ) : fim?.ok && fim.run_id ? (
              <ActionButton
                size="md"
                onClick={() =>
                  navegar(`/annotate/${encodeURIComponent(fim.run_id ?? "")}`)
                }
              >
                {t.estudo.irParaRotulagem}
              </ActionButton>
            ) : (
              <ActionButton
                size="md"
                icon={<PlayIcon size={15} />}
                disabled={!podePreparar}
                onClick={() => void rodar()}
              >
                {fim
                  ? t.estudo.rodarDeNovo
                  : podePreparar
                    ? juizPronto
                      ? t.estudo.gerarEJulgar
                      : t.estudo.gerarParaRotular
                    : t.estudo.corrijaBloqueios}
              </ActionButton>
            )}
          </>
        }
      >
        <div className="space-y-4">
          {plano.status === "error" && (
            <p className="text-sm leading-relaxed text-invalid-fg">
              {plano.error.message}
            </p>
          )}

          {/*
            A ESCOLHA DE PERFIL SÓ APARECE QUANDO HÁ ESCOLHA A FAZER.

            Ela não é uma feature que eu quis: ela cai de graça, porque o plano já
            devolve `available`. Um seletor permanente com um item só seria
            mobília perguntando algo óbvio.
          */}
          {dados && dados.available.length > 1 && (
            <label className="block">
              <span className="mb-1.5 block text-xs font-medium text-secondary">
                {t.estudo.qualPerfil}
              </span>
              <select
                id="study-profile"
                name="study-profile"
                value={escolhido ?? ""}
                onChange={(e) => setEscolhido(e.target.value || null)}
                className="w-full rounded-lg border border-default bg-page px-3 py-2 text-sm text-primary"
              >
                <option value="">{t.estudo.escolhaPerfil}</option>
                {dados.available.map((nome) => (
                  <option key={nome} value={nome}>
                    {nome}
                  </option>
                ))}
              </select>
            </label>
          )}

          {dados && dados.available.length === 0 && (
            <p className="max-w-[70ch] text-sm leading-relaxed text-secondary">
              {t.estudo.nenhumPerfil}
            </p>
          )}

          {dados?.profile && (
            <div className="rounded-lg border border-default bg-sunken px-4 py-3">
              <p className="text-sm font-semibold text-primary">
                {t.estudo.modoExploratorio}
              </p>
              <p className="mt-1 max-w-[70ch] text-xs leading-relaxed text-secondary">
                {t.estudo.modoExploratorioDescricao}
              </p>
            </div>
          )}

          {/*
            O QUE ACONTECE SE EU RODAR AGORA — antes dos passos, não depois.

            Fica acima da lista de comandos de propósito: a ordem da leitura é a
            ordem da decisão, e saber que `judge` está sem credencial muda se
            vale a pena começar. Embaixo, seria a nota de rodapé de algo que a
            pessoa já decidiu fazer.
          */}
          {!rodando && (
            <Prontidao dados={prontidao} etapas={["generate", "judge"]} />
          )}

          <ol className="space-y-2">
            {(dados?.steps ?? [])
              .filter((p) => p.name !== "analyze")
              .map((p) => (
                <li
                  key={p.name}
                  className={`rounded-xl border px-3.5 py-2.5 ${
                    passoAtual === p.name
                      ? "border-strong bg-sunken"
                      : "border-default"
                  }`}
                >
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <span className="text-sm font-semibold text-primary">
                      {p.name}
                    </span>
                    <StatusBadge status={CUSTO[p.cost] ?? "dado"} size="sm">
                      {t.estudo.custo[p.cost]}
                    </StatusBadge>
                    {passoAtual === p.name && (
                      <SpinnerIcon
                        size={13}
                        className="animate-spin text-tertiary"
                      />
                    )}
                    {fim?.failed_step === p.name && (
                      <StatusBadge status="invalido" size="sm">
                        {t.estudo.falhou}
                      </StatusBadge>
                    )}
                  </div>
                  {/* O comando por extenso: é a mesma linha que roda, e quem
                    preferir o terminal pode copiá-la. */}
                  <code className="mono mt-1 block select-all break-all text-2xs text-secondary">
                    {p.argv.join(" ")}
                  </code>
                </li>
              ))}
          </ol>

          <div className="rounded-xl border border-default bg-sunken px-3.5 py-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-semibold text-primary">
                {t.estudo.rotulagemCegaTitulo}
              </span>
              <StatusBadge status="dado" size="sm">
                {t.estudo.umParNaDemo}
              </StatusBadge>
            </div>
            <p className="mt-1 max-w-[70ch] text-xs leading-relaxed text-secondary">
              {t.estudo.rotulagemCegaDescricao}
            </p>
          </div>

          {erro && <p className="text-sm text-invalid-fg">{erro}</p>}

          {linhas.length > 0 && (
            <pre className="mono max-h-64 overflow-auto rounded-xl bg-inverse px-3.5 py-3 text-2xs leading-relaxed text-inverse">
              {linhas.join("\n")}
            </pre>
          )}

          {fim && (
            <div className="space-y-1.5 border-t border-default pt-3">
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge
                  status={fim.ok ? "decisivo" : "invalido"}
                  size="sm"
                >
                  {fim.ok ? t.estudo.pronto : t.estudo.falhou}
                </StatusBadge>
                {fim.run_id && (
                  <code className="mono text-xs text-secondary">
                    {fim.run_id}
                  </code>
                )}
              </div>
              {/*
                O AVISO DO `--quick` NÃO ENTRA AQUI, e o motivo é que ele não se
                aplica: o plano não passa `--quick`. O ensaio ainda é marcado
                como exploratório porque pulou a checagem de contaminação.
              */}
              <p className="max-w-[70ch] text-xs leading-relaxed text-secondary">
                {fim.ok
                  ? ateRodado === "generate"
                    ? t.estudo.prontoParaRotular
                    : t.estudo.prontoTexto
                  : t.estudo.falhouTexto}
              </p>
            </div>
          )}
        </div>
      </Dialogo>
    </>
  );
}

export default LancarEstudo;
