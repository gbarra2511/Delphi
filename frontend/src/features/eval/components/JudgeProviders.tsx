import type { JudgeInfo } from "../api";
import { CheckCircleIcon, StatusBadge } from "../../../shared/ui";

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
 */
export function JudgeProviders({ judge }: { judge: JudgeInfo }) {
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
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <p className="text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">
          Provedores de juiz
        </p>
        <p className="text-xs tabular-nums text-gray-500 dark:text-gray-400">
          {configurados} de {judge.providers.length} com credencial
        </p>
      </div>

      {foraDaLista && (
        <p className="flex flex-wrap items-baseline gap-x-2 rounded-lg border border-default bg-sunken px-3 py-2 text-xs text-secondary">
          <span className="font-medium text-primary">
            {judge.provider_label}
          </span>
          <span>
            está julgando agora, e não aparece abaixo porque não é uma família
            nova — as credenciais vêm de{" "}
            {judge.provider === "compat"
              ? "JUDGE_BASE_URL"
              : "ANTHROPIC_FOUNDRY_API_KEY"}
            .
          </span>
        </p>
      )}

      <ul className="divide-y divide-gray-100 dark:divide-dark-border/60">
        {judge.providers.map((p) => (
          <li
            key={p.name}
            className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2"
          >
            {p.configured ? (
              <CheckCircleIcon
                size={15}
                className="flex-none text-gray-900 dark:text-gray-100"
              />
            ) : (
              <span
                className="h-[15px] w-[15px] flex-none rounded-full border border-dashed border-gray-300 dark:border-dark-border"
                aria-hidden="true"
              />
            )}

            <span className="min-w-0 flex-1">
              <span
                className={`block text-sm font-medium ${
                  p.configured
                    ? "text-gray-900 dark:text-gray-100"
                    : "text-gray-400 dark:text-gray-500"
                }`}
              >
                {p.label}
                <span className="ml-2 text-xs font-normal text-gray-400 dark:text-gray-500">
                  família {p.family}
                </span>
              </span>
              <span className="block font-mono text-xs text-gray-500 dark:text-gray-400">
                {p.configured ? (
                  <>
                    {p.default_model}
                    <span className="text-gray-400 dark:text-gray-500">
                      {" "}
                      · troque com {p.model_env}
                    </span>
                  </>
                ) : (
                  <>exporte {p.key_env}</>
                )}
              </span>
            </span>

            {p.selected && (
              <StatusBadge
                status="dado"
                title="É este que roda quando o juiz está ligado. JUDGE_PROVIDER troca."
              >
                em uso
              </StatusBadge>
            )}
          </li>
        ))}
      </ul>

      {configurados > 1 && (
        <p className="max-w-[66ch] text-xs leading-relaxed text-gray-500 dark:text-gray-400">
          Com mais de um configurado, a precedência escolhe — e{" "}
          <code className="font-mono">JUDGE_PROVIDER</code> tem a palavra final.
          Para o júri, o assento manda: cada jurado do perfil declara o próprio
          provedor, e falta de credencial num assento é erro, não substituição
          silenciosa.
        </p>
      )}

      {configurados <= 1 && !foraDaLista && (
        <p className="max-w-[66ch] text-xs leading-relaxed text-yellow-700 dark:text-yellow-400">
          Só uma família disponível. Dá para julgar, mas não dá para formar
          júri: três assentos do mesmo provedor têm erro correlacionado, e a
          concordância entre jurados sairia alta por construção em vez de por
          acordo genuíno.
        </p>
      )}
    </div>
  );
}

export default JudgeProviders;
