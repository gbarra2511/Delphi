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
          <StatusBadge status="dado">em uso</StatusBadge>
        </div>
      )}

      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <p className="text-xs font-semibold uppercase tracking-wide text-secondary">
          {foraDaLista ? "Outras famílias" : "Provedores de juiz"}
        </p>
        {/*
          O contador diz o que CONTA. "0 de 3 com credencial" sozinho parecia
          medir a saúde do juiz; ele mede famílias distintas disponíveis, que é
          outra coisa — e é a que decide se dá para formar júri.
        */}
        <p className="text-xs tabular-nums text-secondary">
          {configurados} de {judge.providers.length} famílias com chave
        </p>
      </div>

      {foraDaLista && (
        <p className="max-w-[62ch] text-xs leading-relaxed text-secondary">
          O provedor acima não entra nesta contagem: ele é um deployment de
          Claude, não uma família nova. Tratá-lo como uma faria a regra do júri
          aprovar um painel de erros correlacionados.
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
                  família {p.family}
                </span>
              </span>
              <span className="block font-mono text-xs text-secondary">
                {p.configured ? (
                  <>
                    {p.default_model}
                    <span className="text-tertiary">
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
        <p className="max-w-[66ch] text-xs leading-relaxed text-secondary">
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
