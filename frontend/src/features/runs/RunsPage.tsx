import { useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { runsApi, ressalvas, type RunListing } from "./api";
import { IntervalBar } from "./components/IntervalBar";
import { StageRail } from "./components/StageRail";
import { useResource } from "../../shared/lib/useResource";
import { contagem, dataHora } from "../../shared/lib/format";
import { runDeDemonstracao } from "../../shared/lib/runs";
import {
  Comando,
  ActionButton,
  ChevronRightIcon,
  DataCard,
  EmptyState,
  ErrorState,
  PageContainer,
  PageHeader,
  RunsIcon,
  SegmentedControl,
  Skeleton,
  StatusBadge,
} from "../../shared/ui";
import { useT } from "../../shared/i18n";
import { LancarEstudo } from "./LancarEstudo";

/** Um comando copiável — o estado vazio desta plataforma quase sempre é um. */
/**
 * O identificador de run é `<carimbo>--<rótulo>`. O carimbo ordena e o rótulo
 * é o que se lembra, então o rótulo vem grande e o carimbo como metadado —
 * invertido, a lista vira uma coluna de timestamps quase idênticos.
 */
function partesDoId(runId: string): { rotulo: string; carimbo: string } {
  const corte = runId.indexOf("--");
  if (corte === -1) return { rotulo: runId, carimbo: "" };
  return { rotulo: runId.slice(corte + 2), carimbo: runId.slice(0, corte) };
}

/**
 * O intervalo da linha.
 *
 * A listagem não carrega relatório: `/api/runs` devolve só o resumo, e puxar
 * todos de uma vez faria a lista inteira esperar pelo run mais lento. Cada
 * linha busca o seu, e enquanto isso mostra o esqueleto na forma da barra.
 */
function RunIntervalo({ runId }: { runId: string }) {
  const t = useT();
  const recurso = useResource(() => runsApi.get(runId), [runId]);

  if (recurso.status === "loading") {
    return (
      <div className="space-y-2" aria-hidden="true">
        <Skeleton className="h-3 w-32" />
        <Skeleton className="h-9 w-40" />
        <Skeleton className="h-7 w-full" />
      </div>
    );
  }
  if (recurso.status === "error") {
    return <p className="text-xs text-secondary">{t.runs.erroRelatorio}</p>;
  }

  const boot = recurso.data.report?.primary_endpoint.bootstrap ?? null;
  const observado = recurso.data.report?.primary_endpoint.observed ?? null;
  const positivo =
    recurso.data.report?.primary_endpoint.positive_model.toUpperCase() ?? "B";

  return (
    <IntervalBar
      label={t.runs.taxaDeVitoria(positivo)}
      ponto={boot?.estimate ?? observado}
      baixo={boot?.ci_low ?? null}
      alto={boot?.ci_high ?? null}
      n={boot?.decided}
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
  );
}

/**
 * Uma linha responde três coisas ANTES do clique: até onde a rodada chegou, se
 * o desfecho é decisivo, e se o instrumento merece confiança.
 *
 * A barra de intervalo é o centro de gravidade da linha, não um apêndice.
 * Antes, a lista não mostrava intervalo nenhum e era preciso abrir cada rodada
 * para saber se tinha dado resultado — o trabalho de triagem ficava todo com
 * quem lia.
 */
function CartaoDeRun({ run }: { run: RunListing }) {
  const t = useT();
  const navegar = useNavigate();
  const { rotulo } = partesDoId(run.run_id);
  const avisos = ressalvas(run, t).filter(
    (r) => r.rotulo === t.runs.ressalvaRapida
  );

  return (
    <DataCard padding="sm" hoverable>
      <div className="grid grid-cols-1 items-center gap-4 lg:grid-cols-[minmax(0,1fr)_18rem_auto]">
        <div className="min-w-0 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="min-w-0 truncate text-base font-semibold text-primary">
              {rotulo || run.run_id}
            </h3>
            {avisos.map((r) => (
              <StatusBadge
                key={r.rotulo}
                status={r.status}
                size="sm"
                title={r.porque}
              >
                {r.rotulo}
              </StatusBadge>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-secondary">
            <span>{dataHora(run.created_at)}</span>
            <span className="tabular">
              {t.runs.casos(contagem(run.counts.cases))}
            </span>
            <span className="tabular">
              {t.runs.amostras(contagem(run.counts.samples))}
            </span>
            {run.jurors > 0 && (
              <span className="tabular">
                {t.runs.juri(contagem(run.jurors))}
              </span>
            )}
            <span className="truncate">
              {run.models.map((m) => m.label).join(" × ")}
            </span>
          </div>

          <StageRail stage={run.stage} />
        </div>

        <div className="min-w-0">
          {run.has_report ? (
            <RunIntervalo runId={run.run_id} />
          ) : (
            <p className="text-xs text-secondary">
              {run.stage === "generated"
                ? t.runs.proximoJulgar
                : t.runs.proximoAnalisar}
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2 lg:justify-end">
          {run.stage === "generated" && (
            <ActionButton
              variant="outline"
              size="sm"
              onClick={() =>
                navegar(`/annotate/${encodeURIComponent(run.run_id)}`)
              }
            >
              {t.runs.anotarAgora}
            </ActionButton>
          )}
          {/*
            O cartão inteiro não é link: dentro dele há `title` em cada selo e
            no hash, e um link envolvendo tudo engoliria esses rótulos no
            leitor de tela.
          */}
          <ActionButton
            variant="outline"
            size="sm"
            iconAfter={<ChevronRightIcon size={14} />}
            onClick={() => navegar(`/runs/${encodeURIComponent(run.run_id)}`)}
          >
            {run.has_report ? t.runs.abrirRelatorio : t.runs.abrirRun}
          </ActionButton>
        </div>
      </div>
    </DataCard>
  );
}

type Filtro = "todos" | "publicavel" | "pendente";
type Colecao = "estudo" | "exemplos";

export function RunsPage() {
  const t = useT();
  const [busca] = useSearchParams();
  const abrirEstudo = busca.get("launch") === "1";
  const recurso = useResource(() => runsApi.list(), []);
  const [filtro, setFiltro] = useState<Filtro>("todos");
  const [colecao, setColecao] = useState<Colecao>("estudo");

  const todas = recurso.status === "ready" ? recurso.data : [];
  const exemplos = todas.filter(runDeDemonstracao);
  const rodadasDoEstudo = todas.filter((r) => !runDeDemonstracao(r));
  const base = colecao === "exemplos" ? exemplos : rodadasDoEstudo;

  const runs = useMemo(() => {
    return base.filter((r) => {
      if (filtro === "todos") return true;
      // "Publicável" é a condição que a análise exige, não uma preferência:
      // modo rápido, CPU e contaminação não checada não sustentam publicação.
      if (filtro === "publicavel")
        return (
          r.stage === "analyzed" &&
          !r.quick &&
          r.using_gpu !== false &&
          r.contamination_checked &&
          ["decisive", "inconclusive", "control"].includes(
            r.decision_verdict ?? ""
          )
        );
      return r.stage !== "analyzed";
    });
  }, [base, filtro]);

  const total = base.length;
  return (
    <PageContainer maxWidth="wide">
      {/*
        SEM `eyebrow`, e a remoção é consequência direta do rótulo novo.

        Ele era `t.nav.grupoEstudo` — "Study" — e o título passou a ser
        `t.nav.runs`, que agora também diz "Study". O cabeçalho imprimiria a
        mesma palavra duas vezes, em dois pesos, uma em cima da outra. O
        `eyebrow` nomeia a seção de onde a página vem, e esta página não vem de
        seção nenhuma: ela É um dos cinco destinos da barra.
      */}
      <PageHeader
        title={t.nav.runs}
        description={t.runs.descricao}
        /*
          O LANÇADOR FICA AQUI, e não no painel de "próximo passo".

          É a tela dos runs: o objeto que o estudo produz. Pôr o botão onde o
          resultado aparece é o que fecha o laço — roda, e a lista abaixo ganha
          uma linha. `aoTerminar` recarrega a lista, senão o run recém-criado
          ficaria invisível até um F5.
        */
        actions={
          rodadasDoEstudo.length > 0 ? (
            <LancarEstudo
              aoTerminar={
                recurso.status === "ready" ? recurso.refresh : () => {}
              }
              perfilInicial={abrirEstudo ? "morada-poc" : undefined}
              abertoInicialmente={abrirEstudo}
            />
          ) : undefined
        }
        meta={
          recurso.status === "ready" ? (
            <div className="flex flex-wrap items-center gap-2">
              {exemplos.length > 0 && (
                <SegmentedControl
                  ariaLabel={t.runs.colecaoAria}
                  value={colecao}
                  onChange={(v) => {
                    setColecao(v as Colecao);
                    setFiltro("todos");
                  }}
                  options={[
                    {
                      value: "estudo",
                      label: t.runs.rodadasDoEstudo(
                        contagem(rodadasDoEstudo.length)
                      ),
                    },
                    {
                      value: "exemplos",
                      label: t.runs.exemplos(contagem(exemplos.length)),
                    },
                  ]}
                />
              )}
              {colecao === "estudo" && total > 0 && (
                <SegmentedControl
                  ariaLabel={t.runs.filtroAria}
                  value={filtro}
                  onChange={(v) => setFiltro(v as Filtro)}
                  options={[
                    { value: "todos", label: t.runs.filtroTodos },
                    {
                      value: "publicavel",
                      label: t.runs.filtroPublicavel,
                      hint: t.runs.filtroPublicavelDica,
                    },
                    { value: "pendente", label: t.runs.filtroPendente },
                  ]}
                />
              )}
            </div>
          ) : undefined
        }
      />

      {recurso.status === "loading" && (
        <div className="space-y-4">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-48 rounded-lg" />
          ))}
        </div>
      )}

      {recurso.status === "error" && (
        <ErrorState
          error={recurso.error}
          retry={recurso.retry}
          title={t.runs.erroListar}
        />
      )}

      {recurso.status === "ready" &&
        (total === 0 && colecao === "estudo" ? (
          <EmptyState
            icon={<RunsIcon size={24} strokeWidth={1.75} />}
            headingLevel={2}
            title={t.runs.primeiraRodadaTitulo}
            description={t.runs.primeiraRodadaDescricao}
          >
            <div className="flex flex-col items-center gap-3">
              <LancarEstudo
                aoTerminar={recurso.refresh}
                perfilInicial="morada-poc"
                abertoInicialmente={abrirEstudo}
              />
              <details className="w-full max-w-xl text-left">
                <summary className="mx-auto w-fit cursor-pointer text-xs font-medium text-secondary hover:text-primary">
                  {t.runs.prefereTerminal}
                </summary>
                <div className="mt-2">
                  <Comando>
                    delphi generate --profile profiles/morada-poc
                    --allow-uncontaminated
                  </Comando>
                </div>
              </details>
            </div>
          </EmptyState>
        ) : total === 0 ? (
          <EmptyState
            icon={<RunsIcon size={24} strokeWidth={1.75} />}
            headingLevel={2}
            title={t.runs.semExemplosTitulo}
            description={t.runs.semExemplosDescricao}
          />
        ) : runs.length === 0 ? (
          <EmptyState
            headingLevel={2}
            title={t.runs.semFiltroTitulo}
            description={
              filtro === "publicavel"
                ? t.runs.semFiltroPublicavel
                : t.runs.todasAnalisadas
            }
          />
        ) : (
          <div className="space-y-4">
            {colecao === "exemplos" && (
              <p className="max-w-[70ch] rounded-lg border border-default bg-sunken px-4 py-3 text-sm leading-relaxed text-secondary">
                {t.runs.exemplosAviso}
              </p>
            )}
            <div className="anim-stagger space-y-4">
              {runs.map((run) => (
                <CartaoDeRun key={run.run_id} run={run} />
              ))}
            </div>
          </div>
        ))}
    </PageContainer>
  );
}

export default RunsPage;
