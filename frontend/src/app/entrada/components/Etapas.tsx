import { StageRail } from "../../../features/runs/components/StageRail";
import { ETAPAS } from "../dados";

/**
 * As quatro etapas, com a trilha real da rodada em cima.
 *
 * `StageRail` é o componente que a lista de rodadas usa, e o estágio `judged`
 * do exemplo não é escolha estética: ele deixa a etapa 3 — rotular — como a
 * PRÓXIMA. É a etapa que as pessoas pulam, e a página inicial mostra a rodada
 * parada exatamente ali.
 *
 * A numeração é justificada: a ordem é informação. `judge` sem `generate` não
 * tem o que julgar, e `analyze` sem rotular não tem por que corrigir.
 */
export function Etapas() {
  return (
    <section
      id="etapas"
      className="rounded-lg border border-default px-fluid-md pt-fluid-lg"
    >
      <div className="mx-auto max-w-[46rem]">
        <StageRail stage="judged" />
      </div>

      {/*
        Colunas divididas por filete, sem cartão. Elas são passos de um mesmo
        processo — quatro cartões fariam quatro objetos independentes, que é o
        contrário do que uma sequência é.
      */}
      <div className="mt-fluid-lg grid border-t border-subtle [grid-template-columns:repeat(auto-fit,minmax(10.5rem,1fr))]">
        {ETAPAS.map((e) => (
          <div
            key={e.num}
            className={`grid content-start gap-2 border-l border-subtle px-fluid-sm pb-7 pt-5 ${
              // Só a PRÓXIMA etapa ganha superfície. Destacar as feitas
              // celebraria o passado; destacar as futuras faria três destaques.
              e.state === "next" ? "bg-card" : "bg-transparent"
            }`}
          >
            <div className="flex items-center gap-2.5">
              <span className="mono text-xs tabular-nums text-secondary">
                {e.num}
              </span>
              <span
                className={`h-[7px] w-[7px] rounded-full border-[1.5px] ${
                  e.state === "done"
                    ? "border-strong bg-[color:var(--text-primary)]"
                    : e.state === "next"
                      ? "border-strong bg-transparent"
                      : "border-default bg-transparent"
                }`}
                aria-hidden="true"
              />
            </div>
            <span className="font-heading text-[0.97rem] font-semibold tracking-tight text-primary">
              {e.name}
            </span>
            <span className="max-w-[32ch] text-[0.78rem] leading-relaxed text-secondary">
              {e.hint}
            </span>
            <span className="mono pt-0.5 text-[0.69rem] text-secondary">
              {e.cmd}
            </span>
          </div>
        ))}
      </div>
    </section>
  );
}

export default Etapas;
