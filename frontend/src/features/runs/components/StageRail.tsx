import type { RunStage } from "../api";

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

const ETAPAS: { chave: RunStage; rotulo: string; comando: string }[] = [
  {
    chave: "frozen",
    rotulo: "Congelado",
    comando: "bateria copiada para dentro do run",
  },
  { chave: "generated", rotulo: "Gerado", comando: "delphi generate" },
  { chave: "judged", rotulo: "Julgado", comando: "delphi judge" },
  { chave: "analyzed", rotulo: "Analisado", comando: "delphi analyze" },
];

export function StageRail({
  stage,
  className = "",
}: {
  stage: RunStage;
  className?: string;
}) {
  const atingido = ETAPAS.findIndex((e) => e.chave === stage);

  return (
    <ol
      className={`flex items-center gap-1.5 ${className}`.trim()}
      aria-label={`Estágio do run: ${ETAPAS[atingido]?.rotulo ?? stage}`}
    >
      {ETAPAS.map((etapa, i) => {
        const feito = i <= atingido;
        return (
          <li key={etapa.chave} className="flex min-w-0 items-center gap-1.5">
            <span
              title={feito ? etapa.rotulo : `Falta: ${etapa.comando}`}
              className={`h-1.5 w-6 flex-none rounded-full sm:w-8 ${
                feito
                  ? "bg-gray-900 dark:bg-gray-100"
                  : "bg-gray-200 dark:bg-dark-border"
              }`}
            />
            {/* Só o último degrau atingido leva nome: quatro rótulos numa
                linha de cartão viram ruído, e o que se quer saber é onde
                parou, não a lista de etapas. */}
            {i === atingido && (
              <span className="truncate text-xs font-medium text-gray-700 dark:text-gray-300">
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
