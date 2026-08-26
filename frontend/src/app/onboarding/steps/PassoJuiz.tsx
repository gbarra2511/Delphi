import type { Panorama } from "../../home/panorama";
import { Comando } from "../../../features/setup/SetupPage";
import { CheckCircleIcon, StatusBadge } from "../../../shared/ui";
import { useT } from "../../../shared/i18n";

/**
 * Passo 4. Quem compara as respostas.
 *
 * É opcional no fluxo de propósito: dá para gerar sem juiz e julgar depois.
 * Travar aqui obrigaria a ter cartão de crédito antes de ver a ferramenta
 * funcionar, e a primeira coisa que alguém quer é ver funcionar.
 */

const PROVEDORES = [
  { nome: "Claude", env: "ANTHROPIC_API_KEY", familia: "anthropic" },
  { nome: "OpenAI", env: "OPENAI_API_KEY", familia: "openai" },
  { nome: "Gemini", env: "GEMINI_API_KEY", familia: "google" },
];

export function PassoJuiz({ panorama }: { panorama: Panorama }) {
  const t = useT();
  const { juiz } = panorama;

  return (
    <div className="space-y-6">
      <header className="space-y-3">
        <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
          Step 4 of 5 · optional for now
        </p>
        <h1 className="flex flex-wrap items-center gap-3 text-2xl font-semibold tracking-tight text-primary sm:text-3xl">
          The judge
          {juiz.disponivel ? (
            <StatusBadge status="dado">{juiz.rotulo}</StatusBadge>
          ) : (
            <StatusBadge status="inconclusivo">
              {t.onboarding.naoConfigurado}
            </StatusBadge>
          )}
        </h1>
        <p className="max-w-[62ch] text-base leading-relaxed text-secondary">
          What compares the answers of the two models is an LLM in the cloud. It
          is the only point in the platform where anything leaves your machine —
          which is why it starts switched off and says exactly what it sends
          before sending it.
        </p>
      </header>

      <div className="space-y-3 rounded-lg border border-default bg-card p-5">
        <p className="text-sm font-semibold text-primary">
          Export a provider key
        </p>
        <ul className="space-y-2">
          {PROVEDORES.map((p) => (
            <li
              key={p.env}
              className="flex flex-wrap items-center gap-x-3 gap-y-1"
            >
              <span className="w-16 flex-none text-sm text-secondary">
                {p.nome}
              </span>
              <Comando>{`export ${p.env}=...`}</Comando>
            </li>
          ))}
        </ul>
        <p className="text-xs text-tertiary">
          In your shell, before starting the server. The platform never writes
          the key to a file, and it never crosses this interface.
        </p>
      </div>

      {/*
        A regra do júri não é detalhe de fornecedor, e explicá-la aqui é o que
        evita alguém configurar um provedor só e concluir depois que o painel
        de três jurados estava concordando por acaso.
      */}
      <div className="space-y-2 rounded-lg border-l-[3px] border-l-accent border-default bg-accent-soft p-4">
        <p className="text-sm font-semibold text-accent-on">
          Why more than one provider
        </p>
        <p className="max-w-[62ch] text-sm leading-relaxed text-accent-on">
          With a single provider, a &ldquo;jury&rdquo; is one model answering
          three times: perfectly correlated errors, and inter-juror agreement
          would come out high by construction rather than by genuine accord. The
          literature measures roughly two effectively independent votes in a
          panel of nine similar judges.
        </p>
      </div>

      {juiz.disponivel && (
        <p className="flex items-start gap-2.5 rounded-lg border border-default bg-sunken p-4 text-sm text-secondary">
          <CheckCircleIcon
            size={15}
            className="mt-0.5 flex-none text-primary"
          />
          <span className="min-w-0 max-w-[62ch]">
            <strong className="font-semibold text-primary">
              {juiz.rotulo}
            </strong>{" "}
            is answering.
            {juiz.familias < 2 && (
              <>
                {" "}
                Only one family available — enough to judge, but not yet enough
                to form a jury.
              </>
            )}
          </span>
        </p>
      )}

      {!juiz.disponivel && juiz.razao && (
        <p className="whitespace-pre-line rounded-lg border border-default bg-sunken px-4 py-3 text-xs leading-relaxed text-secondary">
          {juiz.razao}
        </p>
      )}
    </div>
  );
}

export default PassoJuiz;
