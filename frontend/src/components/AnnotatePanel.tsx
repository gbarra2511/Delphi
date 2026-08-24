import { useEffect, useState } from "react";
import { api, type RunSummary } from "../api";
import { Annotate } from "./Annotate";
import {
  ActionButton,
  AlertTriangleIcon,
  DataCard,
  DataCardHeader,
  EmptyState,
  Skeleton,
} from "../shared/ui";

/**
 * Antessala da anotação: escolher o run e dizer quem está anotando.
 *
 * Separada da tela em si por um motivo de foco. Uma vez que a pessoa começa,
 * ela faz ~115 julgamentos seguidos, e todo controle que sobra na tela é
 * distração. Depois de entrar, só se sai voltando aqui de propósito.
 */

const LABEL =
  "block text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400";

const CAMPO =
  "mt-2 w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 transition-colors duration-200 focus:border-accent-500 focus:outline-none focus:ring-4 focus:ring-accent-500/15 dark:border-dark-border dark:bg-dark-elevated dark:text-gray-100";

export function AnnotatePanel({ rail = "" }: { rail?: string }) {
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [runId, setRunId] = useState("");
  const [annotator, setAnnotator] = useState("");
  const [ativo, setAtivo] = useState<{ runId: string; annotator: string } | null>(null);

  useEffect(() => {
    api
      .annotationRuns()
      .then((r) => {
        setRuns(r);
        if (r.length > 0) setRunId(r[0].run_id);
      })
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao listar runs."));
  }, []);

  if (ativo) {
    return (
      <div className="flex min-h-0 flex-1 flex-col">
        <Annotate runId={ativo.runId} annotator={ativo.annotator} rail={rail} />
        <div className={`flex-none border-t border-gray-200 py-3 dark:border-dark-border ${rail}`}>
          <div className="mx-auto w-full max-w-6xl">
            <ActionButton variant="ghost" size="sm" onClick={() => setAtivo(null)}>
              Sair da fila
            </ActionButton>
          </div>
        </div>
      </div>
    );
  }

  if (runs === null && !erro) {
    return (
      <div className={`mx-auto w-full min-w-0 max-w-2xl py-6 ${rail}`}>
        <Skeleton className="h-48 w-full" />
      </div>
    );
  }

  if (erro || (runs && runs.length === 0)) {
    return (
      <div className={`mx-auto w-full min-w-0 max-w-2xl py-12 ${rail}`}>
        <EmptyState
          icon={<AlertTriangleIcon size={24} />}
          title="Nenhum run para anotar"
          description={
            erro ??
            "Nenhum run tem pares completos gerados. Rode a bateria primeiro — a anotação lê as amostras do run para que humano e juiz julguem exatamente o mesmo texto."
          }
        />
      </div>
    );
  }

  const escolhido = runs?.find((r) => r.run_id === runId);

  return (
    <div className={`mx-auto w-full min-w-0 max-w-2xl py-6 ${rail}`}>
      <DataCard>
        <DataCardHeader
          title="Anotação cega"
          subtitle="Você vai julgar pares de respostas sem saber qual modelo produziu qual. É isso que torna o rótulo utilizável como referência."
        />

        <div className="space-y-5">
          <div>
            <label htmlFor="anot-run" className={LABEL}>
              Run
            </label>
            <select
              id="anot-run"
              value={runId}
              onChange={(e) => setRunId(e.target.value)}
              className={CAMPO}
            >
              {runs?.map((r) => (
                <option key={r.run_id} value={r.run_id}>
                  {r.run_id} — {r.pairs} {r.pairs === 1 ? "par" : "pares"}
                  {r.quick ? " (modo rápido)" : ""}
                </option>
              ))}
            </select>

            {escolhido?.quick && (
              <p className="mt-2 flex items-start gap-2 max-w-[66ch] text-xs text-yellow-700 dark:text-yellow-400">
                <AlertTriangleIcon size={14} className="mt-0.5 flex-none" />
                <span>
                  Este run foi gerado no modo rápido. Serve para você treinar a mão,
                  mas o relatório <strong>recusa</strong> produzir tabela de artigo a
                  partir dele — melhor saber antes de gastar três horas.
                </span>
              </p>
            )}
          </div>

          <div>
            <label htmlFor="anot-quem" className={LABEL}>
              Quem está anotando
            </label>
            <input
              id="anot-quem"
              value={annotator}
              onChange={(e) => setAnnotator(e.target.value)}
              placeholder="seu nome ou apelido"
              autoComplete="off"
              className={CAMPO}
            />
            <p className="mt-2 max-w-[66ch] text-xs text-gray-500 dark:text-gray-400">
              O nome define a sua fila e a ordem em que os pares aparecem. Use
              sempre o mesmo — trocar cria uma fila nova e perde o progresso.
            </p>
          </div>

          <div className="border-t border-gray-200 pt-4 dark:border-dark-border">
            <ActionButton
              fullWidth
              disabled={!runId || !annotator.trim()}
              onClick={() => setAtivo({ runId, annotator: annotator.trim() })}
            >
              Começar
            </ActionButton>
          </div>
        </div>
      </DataCard>
    </div>
  );
}

export default AnnotatePanel;
