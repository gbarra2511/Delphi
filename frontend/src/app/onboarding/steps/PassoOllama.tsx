import { useEffect, useState } from "react";
import type { Panorama } from "../../home/panorama";
import { Comando } from "../../../features/setup/SetupPage";
import { useT } from "../../../shared/i18n";
import {
  ActionButton,
  CheckCircleIcon,
  SpinnerIcon,
  StatusBadge,
  UndoIcon,
} from "../../../shared/ui";

/**
 * Passo 2. O motor.
 *
 * A tela reconsulta sozinha enquanto o Ollama estiver fora. Quem está seguindo
 * o fluxo vai abrir outro terminal, rodar `ollama serve` e voltar — e nesse
 * momento a página precisa já saber. Pedir para recarregar à mão transforma um
 * passo de dez segundos numa fricção que a pessoa lembra depois.
 */
export function PassoOllama({
  panorama,
  recarregar,
}: {
  panorama: Panorama;
  recarregar: () => void;
}) {
  const t = useT();
  const ok = panorama.setup.ollama.available;
  const [checando, setChecando] = useState(false);

  useEffect(() => {
    if (ok) return;
    const id = window.setInterval(recarregar, 3000);
    return () => window.clearInterval(id);
  }, [ok, recarregar]);

  return (
    <div className="space-y-6">
      <header className="space-y-3">
        <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
          Passo 2 de 5
        </p>
        <h1 className="flex flex-wrap items-center gap-3 text-2xl font-semibold tracking-tight text-primary sm:text-3xl">
          O motor
          {ok ? (
            <StatusBadge status="dado">up</StatusBadge>
          ) : (
            <StatusBadge status="invalido">
              {t.onboarding.naoRodando}
            </StatusBadge>
          )}
        </h1>
        <p className="max-w-[62ch] text-base leading-relaxed text-secondary">
          It is <strong className="font-semibold text-primary">Ollama</strong>{" "}
          that loads the models and generates the answers. The platform never
          talks to the GPU directly — it asks Ollama, which is why the same
          study runs the same on a Mac and on a machine with an NVIDIA card.
        </p>
      </header>

      {ok ? (
        <div className="flex items-start gap-3 rounded-lg border border-default bg-sunken p-4">
          <CheckCircleIcon
            size={17}
            className="mt-0.5 flex-none text-primary"
          />
          <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
            It is answering. Nothing to do here — move on to picking the models.
          </p>
        </div>
      ) : (
        <div className="space-y-5">
          <div className="space-y-3 rounded-lg border border-default bg-card p-5">
            <p className="text-sm font-semibold text-primary">
              1. Install it, if you have not already
            </p>
            <p className="text-sm text-secondary">
              <a
                href="https://ollama.com/download"
                target="_blank"
                rel="noreferrer"
                className="font-medium text-link hover:underline"
              >
                ollama.com/download
              </a>{" "}
              — or, on a Mac,
            </p>
            <Comando>brew install ollama</Comando>
          </div>

          <div className="space-y-3 rounded-lg border border-default bg-card p-5">
            <p className="text-sm font-semibold text-primary">
              2. Leave it running in a terminal
            </p>
            <Comando>ollama serve</Comando>
            <p className="text-xs text-tertiary">
              The terminal stays busy — that is expected. Leave that window
              open.
            </p>
          </div>

          {panorama.setup.ollama.error && (
            <p className="whitespace-pre-line rounded-lg border border-invalid-border bg-invalid-bg px-4 py-3 text-xs text-invalid-fg">
              {panorama.setup.ollama.error}
            </p>
          )}

          <div className="flex flex-wrap items-center gap-3">
            <ActionButton
              variant="secondary"
              icon={<UndoIcon size={14} />}
              loading={checando}
              onClick={() => {
                setChecando(true);
                recarregar();
                window.setTimeout(() => setChecando(false), 600);
              }}
            >
              Verificar agora
            </ActionButton>
            <span className="inline-flex items-center gap-2 text-xs text-tertiary">
              <SpinnerIcon size={12} className="animate-spin" />
              conferindo sozinho a cada 3 segundos
            </span>
          </div>
        </div>
      )}
    </div>
  );
}

export default PassoOllama;
