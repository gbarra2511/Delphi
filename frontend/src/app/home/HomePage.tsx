import { Link, useNavigate } from "react-router-dom";
import {
  carregarPanorama,
  contagemPorEstagio,
  proximoPasso,
  type Panorama,
  type Passo,
} from "./panorama";
import { runsApi, type RunListing } from "../../features/runs/api";
import { IntervalBar } from "../../features/runs/components/IntervalBar";
import { useResource } from "../../shared/lib/useResource";
import { contagem, dataHora } from "../../shared/lib/format";
import {
  ActionButton,
  AnnotateIcon,
  ChevronRightIcon,
  DataCard,
  ErrorState,
  JudgeIcon,
  PageContainer,
  RunsIcon,
  Skeleton,
  StatusBadge,
  TerminalIcon,
} from "../../shared/ui";

/**
 * A porta de entrada.
 *
 * Ela não existia, e a falta era o problema real: você abria a plataforma numa
 * lista ou num formulário de configuração, sem nada dizendo o que a ferramenta
 * faz, onde você está no método, ou o que fazer em seguida. As dicas na barra
 * lateral respondiam "o que é cada tela" — não respondiam "por onde eu começo".
 *
 * Três blocos, nesta ordem, e a ordem é a resposta:
 *
 * 1. **A tese**, com o número de verdade. O herói é o intervalo da rodada mais
 *    recente — não uma ilustração do que a plataforma faria.
 * 2. **O método**, com o seu estado real em cada passo.
 * 3. **O próximo passo**, um só.
 */

/* ── 1. a tese ────────────────────────────────────────────────────────── */

function Tese({ runs }: { runs: RunListing[] }) {
  // A mais recente COM relatório. Uma rodada sem análise não tem número, e o
  // herói desta tela é um número.
  const alvo = runs.find((r) => r.has_report);

  return (
    <DataCard padding="lg" className="anim-fade-in space-y-6">
      <div className="max-w-[62ch] space-y-3">
        <h1 className="text-2xl font-semibold tracking-tight text-primary sm:text-3xl">
          Qual dos dois modelos é melhor — e o quanto dá para acreditar nisso
        </h1>
        <p className="text-sm leading-relaxed text-secondary">
          Ferramentas de avaliação devolvem um número. O Delphi devolve um
          número{" "}
          <strong className="font-semibold text-primary">
            com barra de erro
          </strong>
          , e mede o quanto o próprio juiz erra antes de acreditar nele.
        </p>
      </div>

      {alvo ? (
        <TeseComNumero run={alvo} />
      ) : (
        <div className="rounded-lg border border-dashed border-strong bg-sunken p-5">
          <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
            Quando houver uma rodada analisada, o resultado dela aparece aqui: a
            taxa de vitória, o intervalo de confiança, e a mesma taxa corrigida
            pelo erro do juiz. Se o intervalo atravessar a linha do nulo, os
            dados não distinguem os dois modelos — e isso é informação, não
            fracasso.
          </p>
        </div>
      )}
    </DataCard>
  );
}

function TeseComNumero({ run }: { run: RunListing }) {
  const recurso = useResource(() => runsApi.get(run.run_id), [run.run_id]);

  if (recurso.status === "loading") {
    return (
      <div className="space-y-2" aria-hidden="true">
        <Skeleton className="h-3 w-40" />
        <Skeleton className="h-11 w-56" />
        <Skeleton className="h-8 w-full max-w-xl" />
      </div>
    );
  }
  if (recurso.status === "error") return null;

  const boot = recurso.data.report?.primary_endpoint.bootstrap ?? null;
  const positivo =
    recurso.data.report?.primary_endpoint.positive_model.toUpperCase() ?? "B";

  return (
    <div className="space-y-4">
      <div className="max-w-2xl">
        <IntervalBar
          label={`Taxa de vitória do modelo ${positivo}`}
          ponto={
            boot?.estimate ??
            recurso.data.report?.primary_endpoint.observed ??
            null
          }
          baixo={boot?.ci_low ?? null}
          alto={boot?.ci_high ?? null}
          n={boot?.decided}
          confianca={boot?.confidence}
          corrigido={
            boot?.corrected
              ? {
                  ponto: boot.corrected.estimate,
                  baixo: boot.corrected.ci_low,
                  alto: boot.corrected.ci_high,
                }
              : null
          }
        />
      </div>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-subtle pt-4 text-xs text-secondary">
        <span className="mono">{run.run_id}</span>
        <span>{dataHora(run.created_at)}</span>
        <Link
          to={`/runs/${encodeURIComponent(run.run_id)}`}
          className="inline-flex items-center gap-1 font-medium text-link hover:underline"
        >
          abrir relatório
          <ChevronRightIcon size={12} />
        </Link>
      </div>
    </div>
  );
}

/* ── 2. o método ──────────────────────────────────────────────────────── */

type PassoDoMetodo = {
  n: number;
  nome: string;
  oQue: string;
  custo: string;
  onde: "cli" | "web";
};

const METODO: PassoDoMetodo[] = [
  {
    n: 1,
    nome: "Gerar",
    oQue: "cada modelo responde a mesma bateria de casos",
    custo: "GPU e tempo",
    onde: "cli",
  },
  {
    n: 2,
    nome: "Julgar",
    oQue: "um júri de LLMs compara as respostas, aos pares",
    custo: "dinheiro de API",
    onde: "cli",
  },
  {
    n: 3,
    nome: "Anotar",
    oQue: "você rotula uma amostra à mão, às cegas",
    custo: "a sua hora",
    onde: "web",
  },
  {
    n: 4,
    nome: "Analisar",
    oQue: "sai o número, com intervalo e corrigido",
    custo: "nada, e é recomputável",
    onde: "cli",
  },
];

function Metodo({ panorama }: { panorama: Panorama }) {
  const c = contagemPorEstagio(panorama.runs);
  const feitos = [c.gerado, c.julgado, c.anotado, c.analisado];

  return (
    <section className="space-y-4">
      <div className="space-y-1">
        <h2 className="text-lg font-semibold text-primary">
          O método, e onde você está
        </h2>
        <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
          Quatro passos. Os dois primeiros produzem dado, o terceiro mede o
          instrumento, e o quarto junta tudo. São comandos separados porque os
          custos são diferentes — um comando único obrigaria a pagar os três
          para refazer o terceiro.
        </p>
      </div>

      <div className="anim-stagger grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {METODO.map((p, i) => {
          const n = feitos[i];
          return (
            <DataCard key={p.n} padding="md" className="space-y-2.5">
              <div className="flex items-center gap-2.5">
                <span
                  className={`grid h-6 w-6 flex-none place-items-center rounded-full text-2xs font-bold tabular-nums ${
                    n > 0
                      ? "bg-action text-action-fg"
                      : "border border-strong text-tertiary"
                  }`}
                  aria-hidden="true"
                >
                  {p.n}
                </span>
                <span className="text-sm font-semibold text-primary">
                  {p.nome}
                </span>
                <span className="ml-auto flex-none">
                  {p.onde === "web" ? (
                    <AnnotateIcon size={13} className="text-tertiary" />
                  ) : (
                    <TerminalIcon size={13} className="text-tertiary" />
                  )}
                </span>
              </div>

              <p className="text-xs leading-snug text-secondary">{p.oQue}</p>

              <p className="text-2xs text-tertiary">
                custa {p.custo} ·{" "}
                {p.onde === "web" ? "aqui" : "na linha de comando"}
              </p>

              <p className="border-t border-subtle pt-2 text-2xs tabular-nums text-secondary">
                {n > 0 ? (
                  <>
                    {contagem(n)} rodada{n === 1 ? "" : "s"}
                  </>
                ) : (
                  <span className="text-muted">nenhuma ainda</span>
                )}
              </p>
            </DataCard>
          );
        })}
      </div>

      {/*
        O passo 3 é o que mais confunde, porque parece trabalho manual
        opcional. Ele é o oposto: é o que separa um número de uma medição.
      */}
      <p className="max-w-[62ch] text-xs leading-relaxed text-secondary">
        <strong className="font-semibold text-primary">
          Por que anotar à mão:
        </strong>{" "}
        quem julgou no passo 2 foi um LLM — e LLM erra, prefere resposta longa e
        prefere quem aparece primeiro. No passo 3 você rotula os mesmos pares
        sem saber qual modelo é qual; comparando o seu rótulo com o do juiz sai
        a taxa de erro dele, e o passo 4 corrige o resultado por ela.
      </p>
    </section>
  );
}

/* ── 3. o próximo passo ───────────────────────────────────────────────── */

function ProximoPasso({ passo }: { passo: Passo }) {
  const navegar = useNavigate();

  return (
    <DataCard
      padding="lg"
      className={`space-y-4 ${
        passo.bloqueio ? "border-l-[3px] border-l-invalid-dot" : ""
      }`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
          Próximo passo
        </p>
        {passo.bloqueio && (
          <StatusBadge
            status="invalido"
            size="sm"
            title="Sem resolver isto, o resto da plataforma não funciona."
          >
            bloqueia o resto
          </StatusBadge>
        )}
      </div>

      <div className="space-y-2">
        <h2 className="text-xl font-semibold text-primary">{passo.titulo}</h2>
        <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
          {passo.porque}
        </p>
      </div>

      {passo.para && (
        // O único botão de acento da tela. O design system permite um por
        // tela, para o passo agêntico — e este é literalmente ele.
        <ActionButton
          variant="accent"
          iconAfter={<ChevronRightIcon size={15} />}
          onClick={() => navegar(passo.para!)}
        >
          {passo.titulo}
        </ActionButton>
      )}

      {passo.comando && (
        <div className="space-y-2">
          <code className="block select-all overflow-x-auto rounded-lg border border-default bg-sunken px-3 py-2.5 font-mono text-xs text-primary">
            {passo.comando}
          </code>
          {/*
            Comando, não botão. Gerar, julgar e analisar vivem na CLI porque é
            lá que a proveniência existe — um botão "Rodar" produziria uma
            rodada cuja origem ninguém reconstrói seis meses depois. A
            interface não oferece um controle que não pode honrar.
          */}
          <p className="text-2xs text-tertiary">
            rode num terminal — a interface não dispara isto de propósito
          </p>
        </div>
      )}
    </DataCard>
  );
}

/* ── estado do ambiente, em uma linha ─────────────────────────────────── */

function Ambiente({ panorama }: { panorama: Panorama }) {
  const { setup, juiz, runs } = panorama;

  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-secondary">
      <span className="inline-flex items-center gap-1.5">
        <RunsIcon size={13} className="flex-none text-tertiary" />
        <span className="tabular">
          {contagem(runs.length)} rodada{runs.length === 1 ? "" : "s"}
        </span>
      </span>

      <span className="inline-flex items-center gap-1.5">
        <span className="text-tertiary">modelos</span>
        {setup.configured.length > 0 ? (
          <span className="tabular font-medium text-primary">
            {setup.configured.map((m) => m.key.toUpperCase()).join(" · ")}
          </span>
        ) : (
          <span className="text-muted">—</span>
        )}
      </span>

      <span className="inline-flex items-center gap-1.5">
        <JudgeIcon size={13} className="flex-none text-tertiary" />
        {juiz.disponivel ? (
          <span className="font-medium text-primary">{juiz.rotulo}</span>
        ) : (
          <span className="text-muted">juiz não configurado</span>
        )}
      </span>

      {/*
        Duas famílias é o mínimo para haver júri. Com uma só, "júri" é o mesmo
        modelo respondendo N vezes: erros correlacionados, e a concordância
        entre jurados sairia alta por construção em vez de por acordo genuíno.
      */}
      {juiz.disponivel && juiz.familias < 2 && (
        <StatusBadge
          status="degradado"
          size="sm"
          title="Júri exige jurados de famílias diferentes. Exporte a chave de um segundo provedor."
        >
          {juiz.foraDaLista
            ? "só um provedor"
            : `${juiz.familias} família${juiz.familias === 1 ? "" : "s"}`}
        </StatusBadge>
      )}
    </div>
  );
}

/* ── a página ─────────────────────────────────────────────────────────── */

export function HomePage() {
  const recurso = useResource(() => carregarPanorama(), []);

  if (recurso.status === "loading") {
    return (
      <PageContainer maxWidth="wide">
        <Skeleton className="h-64 rounded-lg" />
        <Skeleton className="h-40 rounded-lg" />
      </PageContainer>
    );
  }
  if (recurso.status === "error") {
    return (
      <PageContainer maxWidth="wide">
        <ErrorState
          error={recurso.error}
          retry={recurso.retry}
          title="Não consegui ler o estado da plataforma"
        />
      </PageContainer>
    );
  }

  const panorama = recurso.data;

  return (
    <PageContainer maxWidth="wide">
      <Ambiente panorama={panorama} />
      <Tese runs={panorama.runs} />
      <ProximoPasso passo={proximoPasso(panorama)} />
      <Metodo panorama={panorama} />
    </PageContainer>
  );
}

export default HomePage;
