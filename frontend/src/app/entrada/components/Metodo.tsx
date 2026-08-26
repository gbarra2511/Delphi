import { DataCard, KeyValue, Metric, StatusBadge } from "../../../shared/ui";
import { PROVENIENCIA, SAUDE } from "../dados";

/**
 * A seção que responde "por que acreditar nisto".
 *
 * Dois cartões, e eles não são simétricos por acidente: o primeiro mostra o
 * **juiz sendo medido**, o segundo mostra a **rodada sendo reconstruível**. São
 * as duas metades de "duvidar" — o instrumento e a origem — e a plataforma não
 * sustenta afirmação sem as duas.
 */
export function Metodo() {
  return (
    <section
      id="metodo"
      className="rounded-lg border border-default px-fluid-md py-fluid-xl"
    >
      <div className="mx-auto grid max-w-[62ch] justify-items-center gap-4 text-center">
        <h2 className="balance max-w-[20ch] font-heading text-display font-semibold text-primary">
          Construído para ser duvidado, começando por si mesmo
        </h2>
        <p className="text-[0.97rem] leading-relaxed text-secondary">
          Toda ferramenta de avaliação confia no seu juiz. O Delphi mede o juiz
          primeiro e depois corrige o ranking pelo erro que encontrou — um
          número sem barra de erro é uma opinião.
        </p>
      </div>

      <div className="mt-fluid-lg grid gap-5 [grid-template-columns:repeat(auto-fit,minmax(18rem,1fr))]">
        <Coluna
          etiqueta="saúde do juiz"
          selo={
            <StatusBadge status="dado" size="sm">
              medido
            </StatusBadge>
          }
          titulo="O juiz é medido antes de ser usado."
          nota="A concordância com os seus rótulos autoriza a correção; o viés de posição sai de julgar cada par nas duas ordens."
        >
          {SAUDE.map((m) => (
            <Metric
              key={m.label}
              label={m.label}
              value={m.value}
              hint={m.hint}
            />
          ))}
        </Coluna>

        <Coluna
          etiqueta="proveniência"
          selo={
            <span className="mono text-[0.72rem] text-secondary">
              lida do disco
            </span>
          }
          titulo="Toda rodada é reconstruível."
          nota="Gerar, julgar e analisar acontecem na CLI, porque é lá que a proveniência existe — a interface lê artefatos, não dispara corridas."
        >
          {PROVENIENCIA.map((k) => (
            <KeyValue key={k.label} label={k.label}>
              {k.value}
            </KeyValue>
          ))}
        </Coluna>
      </div>
    </section>
  );
}

/**
 * Cartão mais legenda.
 *
 * A legenda fica FORA do cartão de propósito: dentro, ela competiria com os
 * números; fora, ela é o que explica o que os números querem dizer. Cartão é
 * objeto, prosa é comentário sobre o objeto.
 */
function Coluna({
  etiqueta,
  selo,
  titulo,
  nota,
  children,
}: {
  etiqueta: string;
  selo: React.ReactNode;
  titulo: string;
  nota: string;
  children: React.ReactNode;
}) {
  return (
    <div className="grid min-w-0 content-start gap-4">
      <DataCard padding="lg">
        <div className="grid min-w-0 gap-4">
          <div className="flex flex-wrap items-baseline justify-between gap-3">
            <span className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
              {etiqueta}
            </span>
            {selo}
          </div>
          {children}
        </div>
      </DataCard>
      <div className="grid gap-1.5">
        <span className="font-heading text-[0.94rem] font-semibold text-primary">
          {titulo}
        </span>
        <span className="max-w-[46ch] text-[0.84rem] leading-relaxed text-secondary">
          {nota}
        </span>
      </div>
    </div>
  );
}

export default Metodo;
