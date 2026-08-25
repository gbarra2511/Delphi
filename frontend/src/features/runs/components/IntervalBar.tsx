import { excluiONulo, percentual, AUSENTE } from "../../../shared/lib/format";
import { StatusBadge } from "../../../shared/ui";

/**
 * A barra de intervalo de confiança — o componente mais importante do produto.
 *
 * Ele torna imediata a pergunta que decide se existe resultado: **o intervalo
 * cruza a linha do nulo?** Numa tabela, isso é uma comparação mental entre
 * dois decimais e 0,5; aqui é uma relação espacial, e o olho responde antes de
 * a pessoa terminar de ler o número.
 *
 * Duas decisões que não são negociáveis:
 *
 * **Domínio fixo em 0…1.** Escala automática ajustada aos dados comprimiria o
 * eixo e faria um intervalo largo parecer estreito — o gráfico mentiria a
 * favor do resultado, que é o pior modo de falha possível num instrumento de
 * medida.
 *
 * **Forma acompanha o veredito.** Decisivo sai sólido; inconclusivo sai
 * hachurado. Cor sozinha não bastaria (`DESIGN.md` §2), e a hachura sobrevive
 * a impressão em preto e branco — que é como metade das figuras de artigo
 * acaba sendo lida.
 */

const NULO_PADRAO = 0.5;

function pct(valor: number): string {
  return `${Math.max(0, Math.min(1, valor)) * 100}%`;
}

/** Hachura de 45°, para o estado inconclusivo. */
const HACHURA =
  "repeating-linear-gradient(45deg, currentColor 0 2px, transparent 2px 6px)";

function Faixa({
  baixo,
  alto,
  ponto,
  decisivo,
  fina = false,
}: {
  baixo: number;
  alto: number;
  ponto: number;
  decisivo: boolean;
  fina?: boolean;
}) {
  const altura = fina ? "h-2" : "h-3";
  return (
    <>
      <div
        className={`absolute top-1/2 -translate-y-1/2 rounded-full ${altura} ${
          decisivo
            ? "bg-gray-900 dark:bg-gray-100"
            : "text-gray-400 ring-1 ring-inset ring-gray-300 dark:text-gray-500 dark:ring-dark-border"
        }`}
        style={{
          left: pct(baixo),
          width: pct(alto - baixo),
          ...(decisivo ? {} : { backgroundImage: HACHURA }),
        }}
      />
      {/* A estimativa pontual: um traço vertical que ultrapassa a faixa, para
          continuar visível quando o intervalo é estreito e a faixa some. */}
      <div
        className={`absolute top-1/2 h-5 w-[3px] -translate-x-1/2 -translate-y-1/2 rounded-full ${
          decisivo
            ? "bg-green-600 dark:bg-green-400"
            : "bg-gray-600 dark:bg-gray-300"
        }`}
        style={{ left: pct(ponto) }}
      />
    </>
  );
}

export function IntervalBar({
  label,
  ponto,
  baixo,
  alto,
  n,
  nulo = NULO_PADRAO,
  corrigido,
  confianca,
}: {
  label: string;
  ponto: number | null;
  baixo: number | null;
  alto: number | null;
  /** Denominador — governa as casas decimais (`DESIGN.md` §4). */
  n?: number;
  nulo?: number;
  /** Mesmo intervalo, corrigido pelo erro do juiz. Desenhado abaixo. */
  corrigido?: {
    ponto: number | null;
    baixo: number | null;
    alto: number | null;
  } | null;
  confianca?: number;
}) {
  const temIntervalo = ponto !== null && baixo !== null && alto !== null;
  const decisivo = excluiONulo(baixo, alto, nulo);

  const leitura = temIntervalo
    ? `${percentual(ponto, n)} [${percentual(baixo, n)}–${percentual(alto, n)}]`
    : AUSENTE;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
        <p className="text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">
          {label}
        </p>
        {temIntervalo ? (
          decisivo ? (
            <StatusBadge
              status="decisivo"
              title={`O intervalo não contém ${percentual(nulo)}.`}
            >
              decisivo
            </StatusBadge>
          ) : (
            <StatusBadge
              status="inconclusivo"
              title={`O intervalo contém ${percentual(nulo)}: os dados não distinguem os dois modelos.`}
            >
              atravessa o nulo
            </StatusBadge>
          )
        ) : (
          <StatusBadge status="inconclusivo">não estimável</StatusBadge>
        )}
      </div>

      {/* O ponto e os limites são UM objeto (`DESIGN.md` §4). O `baseline`
          alinhado e o gap curto os mantêm lidos como uma coisa só. */}
      <p className="flex flex-wrap items-baseline gap-x-2 text-gray-900 dark:text-gray-100">
        <span className="text-3xl font-bold tabular-nums sm:text-4xl">
          {percentual(ponto, n)}
        </span>
        {temIntervalo && (
          <span className="text-base font-medium tabular-nums text-gray-500 dark:text-gray-400">
            [{percentual(baixo, n)}–{percentual(alto, n)}]
          </span>
        )}
      </p>

      {temIntervalo && (
        <div
          role="img"
          aria-label={`${label}: ${leitura}. ${decisivo ? "O intervalo exclui o nulo." : "O intervalo atravessa o nulo."}`}
          className="space-y-2"
        >
          <div className="relative h-7">
            {/* trilho */}
            <div className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-gray-200 dark:bg-dark-border" />
            {/* linha do nulo — pontilhada, e ela atravessa tudo */}
            <div
              className="absolute inset-y-0 w-0 border-l border-dashed border-gray-400 dark:border-gray-500"
              style={{ left: pct(nulo) }}
              aria-hidden="true"
            />
            <Faixa
              baixo={baixo!}
              alto={alto!}
              ponto={ponto!}
              decisivo={decisivo}
            />
          </div>

          {corrigido && corrigido.baixo !== null && corrigido.alto !== null && (
            <div className="space-y-1">
              <div className="relative h-6">
                <div className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-gray-200 dark:bg-dark-border" />
                <div
                  className="absolute inset-y-0 w-0 border-l border-dashed border-gray-400 dark:border-gray-500"
                  style={{ left: pct(nulo) }}
                  aria-hidden="true"
                />
                <Faixa
                  baixo={corrigido.baixo}
                  alto={corrigido.alto}
                  ponto={
                    corrigido.ponto ?? (corrigido.baixo + corrigido.alto) / 2
                  }
                  decisivo={excluiONulo(corrigido.baixo, corrigido.alto, nulo)}
                  fina
                />
              </div>
              {/* O deslocamento entre as duas faixas É o argumento da
                  plataforma: o instrumento errava, e o quanto ele errava
                  entrou na conta. */}
              <p className="text-xs text-gray-500 dark:text-gray-400">
                corrigido pelo erro do juiz ·{" "}
                <span className="tabular-nums">
                  {percentual(corrigido.ponto, n)} [
                  {percentual(corrigido.baixo, n)}–
                  {percentual(corrigido.alto, n)}]
                </span>
              </p>
            </div>
          )}

          {/* eixo */}
          <div className="relative h-4 text-xs tabular-nums text-gray-400 dark:text-gray-500">
            <span className="absolute left-0">0%</span>
            <span
              className="absolute -translate-x-1/2"
              style={{ left: pct(nulo) }}
            >
              nulo {percentual(nulo)}
            </span>
            <span className="absolute right-0">100%</span>
          </div>
        </div>
      )}

      {confianca !== undefined && temIntervalo && (
        <p className="text-xs text-gray-500 dark:text-gray-400">
          intervalo de {percentual(confianca)} por bootstrap hierárquico
          {n !== undefined && ` · ${n} pares decididos`}
        </p>
      )}
    </div>
  );
}

export default IntervalBar;
