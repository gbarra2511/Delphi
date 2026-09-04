import type { Panorama } from "../../home/panorama";
import { CheckCircleIcon, StatusBadge } from "../../../shared/ui";
import { useT } from "../../../shared/i18n";
import { runDeDemonstracao } from "../../../shared/lib/runs";
import { LancarEstudo } from "../../../features/runs/LancarEstudo";

/**
 * Passo 5. A primeira rodada.
 *
 * O launcher executa o mesmo CLI no servidor local e preserva a proveniência.
 * A pessoa vê custos e comando antes de iniciar, sem precisar trocar de tela.
 */

/*
  A sequência, e `texto` é nome de CHAVE.

  A sequência continua explícita, mas o comando não é duplicado aqui: o
  launcher é a única fonte do plano que efetivamente será executado.
*/
const SEQUENCIA = [
  {
    n: 1,
    texto: "rodadaGerar" as const,
  },
  {
    n: 2,
    texto: "rodadaJulgar" as const,
  },
  { n: 3, texto: "rodadaRotular" as const },
  {
    n: 4,
    texto: "rodadaAnalisar" as const,
  },
] as const;

export function PassoRodada({
  panorama,
  recarregar,
}: {
  panorama: Panorama;
  recarregar: () => void;
}) {
  const t = useT();
  const rodadas = panorama.runs.filter((run) => !runDeDemonstracao(run));
  const temRodada = rodadas.length > 0;

  return (
    <div className="space-y-6">
      <header className="space-y-3">
        <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
          {t.onboarding.passoDe(5, 5)}
        </p>
        <h1 className="flex flex-wrap items-center gap-3 text-2xl font-semibold tracking-tight text-primary sm:text-3xl">
          {t.onboarding.primeiraRodada}
          {temRodada && (
            <StatusBadge status="dado">
              {t.onboarding.rodadasNoDisco(rodadas.length)}
            </StatusBadge>
          )}
        </h1>
        <p className="max-w-[62ch] text-base leading-relaxed text-secondary">
          {t.onboarding.primeiraRodadaDescricao}
        </p>
      </header>

      <ol className="space-y-3">
        {SEQUENCIA.map((s) => (
          <li
            key={s.n}
            className="flex items-start gap-3 rounded-lg border border-default bg-card p-4"
          >
            <span
              className="mt-px grid h-6 w-6 flex-none place-items-center rounded-full bg-action text-2xs font-bold tabular-nums text-action-fg"
              aria-hidden="true"
            >
              {s.n}
            </span>
            <span className="min-w-0 flex-1 space-y-2">
              <span className="block max-w-[62ch] text-sm leading-relaxed text-secondary">
                {t.onboarding[s.texto]}
              </span>
            </span>
          </li>
        ))}
      </ol>

      <LancarEstudo aoTerminar={recarregar} perfilInicial="morada-poc" />

      {temRodada ? (
        <p className="flex items-start gap-2.5 rounded-lg border border-default bg-sunken p-4 text-sm text-secondary">
          <CheckCircleIcon
            size={15}
            className="mt-0.5 flex-none text-primary"
          />
          <span className="min-w-0 max-w-[62ch]">
            {t.onboarding.jaTemRodadas(rodadas.length)}
          </span>
        </p>
      ) : (
        <p className="max-w-[62ch] rounded-lg border border-dashed border-strong bg-sunken p-4 text-sm leading-relaxed text-secondary">
          {t.onboarding.semRodada}
        </p>
      )}
    </div>
  );
}

export default PassoRodada;
