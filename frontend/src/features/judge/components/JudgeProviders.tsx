import type { JudgeInfo } from "../api";
import { CheckCircleIcon, StatusBadge } from "../../../shared/ui";
import { useT } from "../../../shared/i18n";

/**
 * Quais provedores de juiz estão configurados, e o que falta para os outros.
 *
 * Existe porque "juiz indisponível" era a única informação que a tela dava, e
 * ela manda a pessoa procurar na documentação. Aqui cada linha diz o nome da
 * variável de ambiente que falta — e **nenhuma credencial atravessa a API**,
 * só o nome da variável e um booleano (afirmado em `test_api.py`).
 *
 * A família aparece porque não é detalhe de fornecedor: a regra do júri exige
 * assentos de famílias diferentes, e com um provedor só o "júri" é o mesmo
 * modelo respondendo N vezes — erros correlacionados, painel de fachada.
 *
 * **Mudou de casa junto com a rota.** Vivia em `features/eval/`, que era a
 * feature do Bench — e o Bench foi removido. Ele nunca teve nada a ver com
 * bateria: estava lá porque foi ali que a lista de provedores nasceu.
 */
export function JudgeProviders({ judge }: { judge: JudgeInfo }) {
  const t = useT();
  const configurados = judge.providers.filter((p) => p.configured).length;

  /*
   * O provedor em uso pode não estar na lista.
   *
   * Acontece com o Foundry e com um endpoint `chat/completions` arbitrário: os
   * dois julgam, mas nenhum é uma FAMÍLIA nova — Foundry é um deployment de
   * Claude, e tratá-lo como família própria faria a regra do júri aprovar um
   * painel correlacionado. Sem esta linha o painel dizia "0 de 3 com
   * credencial" com o juiz no ar, que é contraditório e derruba a confiança em
   * tudo o mais que ele afirma.
   */
  const foraDaLista =
    judge.available && !judge.providers.some((p) => p.name === judge.provider);

  return (
    <div className="space-y-3">
      {/*
        QUEM ESTÁ JULGANDO VEM PRIMEIRO, e como uma linha positiva.

        O bloco abria com "0 de 3 com credencial" e três linhas cinzas dizendo
        "exporte ..." — lia-se como "nada funciona", com o juiz no ar. O fato
        de que algo julga agora estava numa ressalva embaixo do contador que o
        contradizia. Invertido: o que está de pé é uma linha afirmativa no
        topo, e as famílias abaixo passam a ser o que se PODE somar, não o que
        falta.
      */}
      {foraDaLista && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-subtle pb-2.5">
          <CheckCircleIcon size={15} className="flex-none text-primary" />
          <span className="min-w-0 flex-1">
            <span className="block text-sm font-medium text-primary">
              {judge.provider_label}
            </span>
            <span className="mono block text-xs text-secondary">
              {judge.provider === "compat"
                ? "JUDGE_BASE_URL"
                : "ANTHROPIC_FOUNDRY_API_KEY"}
            </span>
          </span>
          <StatusBadge status="dado">{t.provedoresDeJuiz.emUso}</StatusBadge>
        </div>
      )}

      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <p className="text-xs font-semibold uppercase tracking-wide text-secondary">
          {foraDaLista
            ? t.provedoresDeJuiz.outrasFamilias
            : t.provedoresDeJuiz.provedoresJuiz}
        </p>
        {/*
          O contador diz o que CONTA. "0 de 3 com credencial" sozinho parecia
          medir a saúde do juiz; ele mede famílias distintas disponíveis, que é
          outra coisa — e é a que decide se dá para formar júri.
        */}
        <p className="text-xs tabular-nums text-secondary">
          {t.provedoresDeJuiz.familiasComChave(
            configurados,
            judge.providers.length
          )}
        </p>
      </div>

      {foraDaLista && (
        <p className="max-w-[62ch] text-xs leading-relaxed text-secondary">
          {t.provedoresDeJuiz.provedorNaoConta}
        </p>
      )}

      <ul className="divide-y divide-subtle">
        {judge.providers.map((p) => (
          <li
            key={p.name}
            className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2"
          >
            {p.configured ? (
              <CheckCircleIcon size={15} className="flex-none text-primary" />
            ) : (
              <span
                className="h-[15px] w-[15px] flex-none rounded-full border border-dashed border-strong"
                aria-hidden="true"
              />
            )}

            <span className="min-w-0 flex-1">
              <span
                className={`block text-sm font-medium ${
                  p.configured ? "text-primary" : "text-tertiary"
                }`}
              >
                {p.label}
                <span className="ml-2 text-xs font-normal text-tertiary">
                  {t.provedoresDeJuiz.familiaRotulo(p.family)}
                </span>
              </span>
              <span className="block font-mono text-xs text-secondary">
                {p.configured ? (
                  <>
                    {p.default_model}
                    <span className="text-tertiary">
                      {t.provedoresDeJuiz.trocaCom(p.model_env)}
                    </span>
                  </>
                ) : (
                  <>export {p.key_env}</>
                )}
              </span>
            </span>

            {p.selected && (
              <StatusBadge status="dado" title={t.provedoresDeJuiz.emUsoDica}>
                {t.provedoresDeJuiz.emUso}
              </StatusBadge>
            )}
          </li>
        ))}
      </ul>

      {configurados > 1 && (
        <p className="max-w-[66ch] text-xs leading-relaxed text-secondary">
          {t.provedoresDeJuiz.precedenciaPrefixo}{" "}
          <code className="font-mono">JUDGE_PROVIDER</code>{" "}
          {t.provedoresDeJuiz.precedenciaSufixo}
        </p>
      )}

      {configurados === 0 && !foraDaLista && (
        <p className="max-w-[66ch] text-xs leading-relaxed text-secondary">
          {t.provedoresDeJuiz.nenhumaFamilia}
        </p>
      )}

      {configurados === 1 && !foraDaLista && (
        <p className="max-w-[66ch] text-xs leading-relaxed text-degraded-fg">
          {t.provedoresDeJuiz.apenasUmaFamilia}
        </p>
      )}
    </div>
  );
}

export default JudgeProviders;
