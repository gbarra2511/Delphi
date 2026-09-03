import type { Panorama } from "../../home/panorama";
import { Comando } from "../../../shared/ui";
import { CheckCircleIcon, StatusBadge } from "../../../shared/ui";
import { useT } from "../../../shared/i18n";
import { runDeDemonstracao } from "../../../shared/lib/runs";

/**
 * Passo 5. A primeira rodada.
 *
 * Aqui a interface entrega o bastão para o terminal, e diz por quê. Um botão
 * "Gerar" produziria uma rodada cuja origem ninguém reconstrói seis meses
 * depois — a proveniência (SHA do git, árvore suja, plataforma, impressão
 * digital dos GGUF) só existe onde o comando roda.
 */

/*
  A sequência, e `texto` é nome de CHAVE.

  O comando fica aqui porque comando é identificador: `delphi generate` não roda
  traduzido, e ter comando e prosa no mesmo objeto é o convite para alguém
  traduzir os dois juntos na próxima passada.
*/
const SEQUENCIA = [
  {
    n: 1,
    comando:
      "delphi generate --profile profiles/morada-controle --allow-uncontaminated",
    texto: "rodadaGerar" as const,
  },
  {
    n: 2,
    comando: "delphi judge --run runs/<id> --profile profiles/morada-controle",
    texto: "rodadaJulgar" as const,
  },
  { n: 3, comando: null, texto: "rodadaRotular" as const },
  {
    n: 4,
    comando: "delphi analyze --run runs/<id> --exploratory",
    texto: "rodadaAnalisar" as const,
  },
] as const;

export function PassoRodada({ panorama }: { panorama: Panorama }) {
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
