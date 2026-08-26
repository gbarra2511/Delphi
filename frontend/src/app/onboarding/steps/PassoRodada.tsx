import type { Panorama } from "../../home/panorama";
import { Comando } from "../../../features/setup/SetupPage";
import { CheckCircleIcon, StatusBadge } from "../../../shared/ui";

/**
 * Passo 5. A primeira rodada.
 *
 * Aqui a interface entrega o bastão para o terminal, e diz por quê. Um botão
 * "Gerar" produziria uma rodada cuja origem ninguém reconstrói seis meses
 * depois — a proveniência (SHA do git, árvore suja, plataforma, impressão
 * digital dos GGUF) só existe onde o comando roda.
 */

const SEQUENCIA = [
  {
    n: 1,
    comando: "delphi generate --profile profiles/delphi --quick",
    texto:
      "Both models answer the reference battery. `--quick` runs a fraction of the cost so you can see the whole path — and the run comes out marked non-publishable, on purpose.",
  },
  {
    n: 2,
    comando: "delphi judge --run runs/<id> --profile profiles/delphi",
    texto:
      "The jury compares the answers, in both presentation orders. Needs a judge key.",
  },
  {
    n: 3,
    comando: null,
    texto:
      "Come back here and open Label. You label a sample by hand, not knowing which model is which.",
  },
  {
    n: 4,
    comando:
      "delphi analyze --run runs/<id> --preregistration preregistro.yaml",
    texto:
      "Out comes the number, with an interval, corrected for judge error. Copy `preregistro.example.yaml` first — the primary endpoint gets fixed before you see the result.",
  },
];

export function PassoRodada({ panorama }: { panorama: Panorama }) {
  const temRodada = panorama.runs.length > 0;

  return (
    <div className="space-y-6">
      <header className="space-y-3">
        <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
          Step 5 of 5
        </p>
        <h1 className="flex flex-wrap items-center gap-3 text-2xl font-semibold tracking-tight text-primary sm:text-3xl">
          The first run
          {temRodada && (
            <StatusBadge status="dado">
              {panorama.runs.length} on disk
            </StatusBadge>
          )}
        </h1>
        <p className="max-w-[62ch] text-base leading-relaxed text-secondary">
          From here on the terminal does the heavy lifting, and that is not
          interface laziness: a &ldquo;Generate&rdquo; button would produce a
          run whose origin nobody can rebuild six months later. Provenance only
          exists where the command runs.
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
                {s.texto}
              </span>
              {s.comando && (
                <span className="block overflow-x-auto">
                  <Comando>{s.comando}</Comando>
                </span>
              )}
            </span>
          </li>
        ))}
      </ol>

      {temRodada ? (
        <p className="flex items-start gap-2.5 rounded-lg border border-default bg-sunken p-4 text-sm text-secondary">
          <CheckCircleIcon
            size={15}
            className="mt-0.5 flex-none text-primary"
          />
          <span className="min-w-0 max-w-[62ch]">
            You already have {panorama.runs.length} run
            {panorama.runs.length === 1 ? "" : "s"} on disk. Go into the
            platform — the Runs list shows each interval without opening
            anything.
          </span>
        </p>
      ) : (
        <p className="max-w-[62ch] rounded-lg border border-dashed border-strong bg-sunken p-4 text-sm leading-relaxed text-secondary">
          No run yet. You can go into the platform now and come back to the
          terminal whenever you like — the Runs screen repeats these commands
          with the identifier already filled in.
        </p>
      )}
    </div>
  );
}

export default PassoRodada;
