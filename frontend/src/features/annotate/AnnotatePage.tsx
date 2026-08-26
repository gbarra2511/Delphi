import { useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { annotateApi } from "./api";
import { Annotate } from "./components/Annotate";
import { useResource } from "../../shared/lib/useResource";
import { contagem, dataHora } from "../../shared/lib/format";
import {
  ActionButton,
  AlertTriangleIcon,
  AnnotateIcon,
  DataCard,
  DataCardHeader,
  EmptyState,
  ErrorState,
  PageContainer,
  PageHeader,
  Skeleton,
  StatusBadge,
} from "../../shared/ui";

/**
 * Antessala da anotação: escolher o run e dizer quem está anotando.
 *
 * Separada da tela em si por um motivo de foco. Uma vez que a pessoa começa,
 * ela faz mais de cem julgamentos seguidos, e todo controle que sobra na tela é
 * distração. Depois de entrar, só se sai voltando aqui de propósito.
 *
 * Run e anotador vivem na URL (`/annotate/:runId?quem=...`). Uma sessão de
 * anotação dura horas e sobrevive a fechar o navegador; guardar isso em
 * `useState` significava recomeçar a escolha a cada F5, e — pior — não havia
 * como mandar a alguém o link da fila dela.
 */

/** Caixa normal, não versalete — ver a nota em `setup/SetupPage.tsx`. */
const LABEL = "block text-xs font-medium text-secondary";

const CAMPO =
  "mt-2 w-full rounded-lg border border-strong bg-card px-3 py-2 text-sm text-primary transition-colors duration-200 focus:border-accent";

export function AnnotatePage() {
  const { runId } = useParams();
  const [busca] = useSearchParams();
  const quem = busca.get("quem") ?? "";

  // Fila ativa: run e anotador definidos na URL.
  if (runId && quem) {
    return <FilaAtiva runId={runId} annotator={quem} />;
  }
  return <Antessala runIdInicial={runId ?? ""} />;
}

function FilaAtiva({ runId, annotator }: { runId: string; annotator: string }) {
  const navegar = useNavigate();
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <Annotate runId={runId} annotator={annotator} />
      <div className="flex-none border-t border-default px-4 py-3 sm:px-6 lg:px-8">
        <div className="mx-auto w-full max-w-6xl">
          <ActionButton
            variant="ghost"
            size="sm"
            onClick={() => navegar("/annotate")}
          >
            Leave the queue
          </ActionButton>
        </div>
      </div>
    </div>
  );
}

function Antessala({ runIdInicial }: { runIdInicial: string }) {
  const navegar = useNavigate();
  const recurso = useResource(() => annotateApi.runs(), []);
  const [runId, setRunId] = useState(runIdInicial);
  const [annotator, setAnnotator] = useState("");

  const cabecalho = (
    <PageHeader
      eyebrow="Study"
      title="Label pairs"
      description="You judge pairs of answers without knowing which model wrote which. The blinding is the point: it is what makes the label usable as ground truth."
    />
  );

  if (recurso.status === "loading") {
    return (
      <PageContainer maxWidth="narrow">
        {cabecalho}
        <Skeleton className="h-64 rounded-lg" />
      </PageContainer>
    );
  }

  if (recurso.status === "error") {
    return (
      <PageContainer maxWidth="narrow">
        {cabecalho}
        <ErrorState error={recurso.error} retry={recurso.retry} />
      </PageContainer>
    );
  }

  const runs = recurso.data;
  if (runs.length === 0) {
    return (
      <PageContainer maxWidth="narrow">
        {cabecalho}
        {/* Sem cartão em volta do vazio: moldura de objeto para o que não é
            objeto. O `EmptyState` já se centra sozinho. */}
        <EmptyState
          icon={<AnnotateIcon size={24} strokeWidth={1.75} />}
          title="No run to label"
          description="No run has complete pairs generated. Labelling reads the run's samples so that human and judge see exactly the same text — with no generation, there is nothing to judge."
        />
      </PageContainer>
    );
  }

  const selecionado = runId || runs[0].run_id;
  const escolhido = runs.find((r) => r.run_id === selecionado);

  return (
    <PageContainer maxWidth="narrow">
      {cabecalho}

      <DataCard padding="lg" className="space-y-5">
        {/*
          "4 run(s)" saiu. O plural entre parênteses é o autor pedindo que o
          leitor resolva a gramática, e "run" é o nome interno: a navegação, a
          lista e o relatório dizem RODADA.
        */}
        <DataCardHeader
          title="Join a queue"
          subtitle={`${contagem(runs.length)} ${
            runs.length === 1 ? "run" : "runs"
          } with complete pairs`}
        />

        <div>
          <label htmlFor="anot-run" className={LABEL}>
            Run
          </label>
          <select
            id="anot-run"
            value={selecionado}
            onChange={(e) => setRunId(e.target.value)}
            className={CAMPO}
          >
            {runs.map((r) => (
              <option key={r.run_id} value={r.run_id}>
                {r.run_id} — {r.pairs} {r.pairs === 1 ? "pair" : "pairs"}
                {r.quick ? " (quick mode)" : ""}
              </option>
            ))}
          </select>

          {escolhido && (
            <p className="mt-2 flex flex-wrap items-center gap-2 text-xs text-secondary">
              <span>{dataHora(escolhido.created_at)}</span>
              {escolhido.quick && (
                <StatusBadge
                  status="invalido"
                  title="Single order and no jury: analysis refuses to produce a paper table from it."
                >
                  quick mode
                </StatusBadge>
              )}
            </p>
          )}

          {escolhido?.quick && (
            <p className="mt-2 flex max-w-[66ch] items-start gap-2 text-xs text-degraded-fg">
              <AlertTriangleIcon size={14} className="mt-0.5 flex-none" />
              <span>
                Fine for practising, but the report <strong>refuses</strong> to
                produce a paper table from it — better to know before spending
                three hours.
              </span>
            </p>
          )}
        </div>

        <div>
          <label htmlFor="anot-quem" className={LABEL}>
            Who is labelling
          </label>
          <input
            id="anot-quem"
            value={annotator}
            onChange={(e) => setAnnotator(e.target.value)}
            placeholder="your name or handle"
            autoComplete="off"
            className={CAMPO}
          />
          <p className="mt-2 max-w-[66ch] text-xs text-secondary">
            The name defines your queue and the order the pairs appear in. Use
            the same one every time — changing it creates a new queue and loses
            your progress.
          </p>
        </div>

        {/*
          Não é de largura inteira, e ele DIZ por que está desligado.

          Um primário preto em `opacity-40` esticado por 700px é uma laje
          cinza — o objeto mais pesado do cartão é o botão que não funciona. E
          nada explicava: quem chega vê "Começar" apagado e não sabe se falta
          preencher algo ou se a plataforma está quebrada. A razão ao lado
          custa uma linha de 11px e resolve as duas coisas.
        */}
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-default pt-4">
          <ActionButton
            size="lg"
            disabled={!selecionado || !annotator.trim()}
            onClick={() =>
              navegar(
                `/annotate/${encodeURIComponent(selecionado)}?quem=${encodeURIComponent(annotator.trim())}`
              )
            }
          >
            Start
          </ActionButton>
          {!annotator.trim() && (
            <span className="text-xs text-secondary">
              Write a name above to open your queue.
            </span>
          )}
        </div>
      </DataCard>
    </PageContainer>
  );
}

export default AnnotatePage;
