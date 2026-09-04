import type { Panorama } from "../../home/panorama";
import { useNavigate } from "react-router-dom";
import { ActionButton, CheckCircleIcon, StatusBadge } from "../../../shared/ui";
import { useT } from "../../../shared/i18n";

/**
 * Passo 4. Quem compara as respostas.
 *
 * É opcional no fluxo de propósito: dá para gerar sem juiz e julgar depois.
 * Travar aqui obrigaria a ter cartão de crédito antes de ver a ferramenta
 * funcionar, e a primeira coisa que alguém quer é ver funcionar.
 */

export function PassoJuiz({ panorama }: { panorama: Panorama }) {
  const t = useT();
  const navegar = useNavigate();
  const { juiz } = panorama;

  return (
    <div className="space-y-6">
      <header className="space-y-3">
        <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
          {t.onboarding.passoDe(4, 5)} · {t.onboarding.opcionalAgora}
        </p>
        <h1 className="flex flex-wrap items-center gap-3 text-2xl font-semibold tracking-tight text-primary sm:text-3xl">
          {t.onboarding.juizTitulo}
          {juiz.disponivel ? (
            <StatusBadge status="dado">{juiz.rotulo}</StatusBadge>
          ) : (
            <StatusBadge status="inconclusivo">
              {t.onboarding.naoConfigurado}
            </StatusBadge>
          )}
        </h1>
        <p className="max-w-[62ch] text-base leading-relaxed text-secondary">
          {t.onboarding.juizDescricao}
        </p>
      </header>

      <div className="space-y-3 rounded-lg border border-default bg-card p-5">
        <p className="text-sm font-semibold text-primary">
          {t.onboarding.configurarJuizes}
        </p>
        <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
          {t.onboarding.configurarJuizesDescricao}
        </p>
        <ActionButton
          onClick={() => navegar("/config/judge?returnTo=%2Fstart")}
        >
          {t.provedoresDeJuiz.configurarTitulo}
        </ActionButton>
      </div>

      {/*
        A regra do júri não é detalhe de fornecedor, e explicá-la aqui é o que
        evita alguém configurar um provedor só e concluir depois que o painel
        de três jurados estava concordando por acaso.
      */}
      <div className="space-y-2 rounded-lg border-l-[3px] border-l-accent border-default bg-accent-soft p-4">
        <p className="text-sm font-semibold text-accent-on">
          {t.onboarding.porQueDuasFamilias}
        </p>
        <p className="max-w-[62ch] text-sm leading-relaxed text-accent-on">
          {t.onboarding.porQueDuasFamiliasDescricao}
        </p>
      </div>

      {juiz.disponivel && (
        <p className="flex items-start gap-2.5 rounded-lg border border-default bg-sunken p-4 text-sm text-secondary">
          <CheckCircleIcon
            size={15}
            className="mt-0.5 flex-none text-primary"
          />
          <span className="min-w-0 max-w-[62ch]">
            {t.onboarding.juizRespondendo(juiz.rotulo)}
            {juiz.familias < 2 && <> {t.onboarding.umaFamilia}</>}
          </span>
        </p>
      )}
    </div>
  );
}

export default PassoJuiz;
