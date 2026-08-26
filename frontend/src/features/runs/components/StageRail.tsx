import type { RunStage } from "../api";
import { useT, type Dicionario } from "../../../shared/i18n";

/**
 * Até onde o run chegou no pipeline.
 *
 * O estágio é derivado do que existe em disco, e não de um campo de estado
 * gravado — um run interrompido no meio do julgamento não tem como registrar
 * que parou, e um campo mentiria justamente no caso em que a informação
 * importa. A barra herda essa honestidade: um run parado **parece** parado.
 *
 * Acromático de propósito. "Parou no julgamento" não é defeito nem risco: é o
 * estado normal de um run cuja análise ainda não rodou, e pintá-lo de âmbar
 * gastaria um significado reservado para instrumento degradado.
 */

function etapas(
  t: Dicionario
): { chave: RunStage; rotulo: string; comando: string }[] {
  return [
    {
      chave: "frozen",
      rotulo: t.runs.etapaFrozen,
      comando: t.runs.etapaFrozenDescricao,
    },
    {
      chave: "generated",
      rotulo: t.runs.etapaGenerated,
      comando: "delphi generate",
    },
    { chave: "judged", rotulo: t.runs.etapaJudged, comando: "delphi judge" },
    {
      chave: "analyzed",
      rotulo: t.runs.etapaAnalyzed,
      comando: "delphi analyze",
    },
  ];
}

export function StageRail({
  stage,
  className = "",
}: {
  stage: RunStage;
  className?: string;
}) {
  const t = useT();
  const ETAPAS = etapas(t);
  const atingido = ETAPAS.findIndex((e) => e.chave === stage);

  return (
    <ol
      className={`flex items-center gap-1.5 ${className}`.trim()}
      aria-label={t.runs.estagioDaRodada(ETAPAS[atingido]?.rotulo ?? stage)}
    >
      {ETAPAS.map((etapa, i) => {
        const feito = i <= atingido;
        return (
          <li key={etapa.chave} className="flex min-w-0 items-center gap-1.5">
            <span
              title={feito ? etapa.rotulo : t.runs.etapaFaltando(etapa.comando)}
              className={`h-1.5 w-6 flex-none rounded-full sm:w-8 ${
                feito ? "bg-action" : "bg-pressed"
              }`}
            />
            {/* Só o último degrau atingido leva nome: quatro rótulos numa
                linha de cartão viram ruído, e o que se quer saber é onde
                parou, não a lista de etapas. */}
            {i === atingido && (
              <span className="truncate text-xs font-medium text-secondary">
                {etapa.rotulo}
              </span>
            )}
          </li>
        );
      })}
    </ol>
  );
}

export default StageRail;
