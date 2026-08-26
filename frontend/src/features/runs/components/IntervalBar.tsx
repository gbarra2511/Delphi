import {
  contagem,
  excluiONulo,
  intervalo,
  percentual,
  AUSENTE,
} from "../../../shared/lib/format";
import { StatusBadge } from "../../../shared/ui";
import { useT } from "../../../shared/i18n";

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
            ? "bg-action"
            : "text-inconclusive-dot ring-1 ring-inset ring-inconclusive-border"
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
          decisivo ? "bg-decisive-dot" : "bg-inconclusive-fg"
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
  const t = useT();
  const temIntervalo = ponto !== null && baixo !== null && alto !== null;
  const decisivo = excluiONulo(baixo, alto, nulo);

  /*
    `intervalo()` de `format.ts`, e não a string montada à mão.

    A função existia exatamente para isto — o comentário dela diz "separá-los
    na tela convida a citar o ponto sem o intervalo" — e tinha ZERO
    consumidores em toda a base, enquanto o componente que o `DESIGN.md` chama
    de mais importante do produto reconstruía a mesma string aqui.

    O risco não é estético: o travessão entre os limites é `–` (en dash) nos
    dois lugares hoje, e nada impediria a próxima edição de trocar por `-` em
    um só. Duas grafias do mesmo intervalo na mesma tela, e nenhum teste
    reclamando.
  */
  const leitura = temIntervalo ? intervalo(ponto, baixo, alto, n) : AUSENTE;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
        <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
          {label}
        </p>
        {temIntervalo ? (
          decisivo ? (
            <StatusBadge
              status="decisivo"
              title={t.runs.decisivoDica(percentual(nulo))}
            >
              {t.runs.decisivo}
            </StatusBadge>
          ) : (
            <StatusBadge
              status="inconclusivo"
              title={t.runs.cruzaONuloDica(percentual(nulo))}
            >
              {t.runs.cruzaONulo}
            </StatusBadge>
          )
        ) : (
          <StatusBadge status="inconclusivo">{t.runs.naoEstimavel}</StatusBadge>
        )}
      </div>

      {/*
        A LEITURA DE MEDIÇÃO — a assinatura tipográfica do produto.

        O ponto vai na face de título, grande e romano; o intervalo vai em
        MONO, no mesmo baseline. A mistura não é enfeite: ela diz duas coisas
        diferentes com dois tipos diferentes. O número é a afirmação; o
        colchete é o instrumento reportando sua própria imprecisão, e mono é a
        face que este produto já usa para tudo que é medido — hash, seed,
        parâmetro.

        Os dois juntos são UM objeto (`DESIGN.md` §4) e nunca se citam
        separados: `62%` sozinho é exatamente o hábito que a plataforma existe
        para combater.
      */}
      <p className="flex flex-wrap items-baseline gap-x-2.5 text-primary">
        <span className="font-heading text-4xl font-bold tabular-nums tracking-tight sm:text-5xl">
          {percentual(ponto, n)}
        </span>
        {temIntervalo && (
          <span className="mono text-base font-medium text-secondary sm:text-lg">
            [{percentual(baixo, n)}–{percentual(alto, n)}]
          </span>
        )}
      </p>

      {temIntervalo && (
        <div
          role="img"
          aria-label={`${label}: ${leitura}. ${decisivo ? t.runs.excluiONuloFrase : t.runs.cruzaONuloFrase}`}
          className="space-y-2"
        >
          <div className="relative h-7">
            {/* trilho */}
            <div className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-[color:var(--border-default)]" />
            {/* linha do nulo — pontilhada, e ela atravessa tudo */}
            <div
              className="absolute inset-y-0 w-0 border-l border-dashed border-strong"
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
                <div className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-[color:var(--border-default)]" />
                <div
                  className="absolute inset-y-0 w-0 border-l border-dashed border-strong"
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
              <p className="text-xs text-secondary">
                {t.runs.corrigidoPeloErro}{" "}
                <span className="tabular-nums">
                  {percentual(corrigido.ponto, n)} [
                  {percentual(corrigido.baixo, n)}–
                  {percentual(corrigido.alto, n)}]
                </span>
              </p>
            </div>
          )}

          {/* eixo */}
          <div className="relative h-4 text-2xs tabular-nums text-tertiary">
            <span className="absolute left-0">0%</span>
            <span
              className="absolute -translate-x-1/2"
              style={{ left: pct(nulo) }}
            >
              {t.runs.nulo} {percentual(nulo)}
            </span>
            <span className="absolute right-0">100%</span>
          </div>
        </div>
      )}

      {confianca !== undefined && temIntervalo && (
        <p className="text-xs text-secondary">
          {t.runs.intervaloBootstrap(percentual(confianca))}
          {n !== undefined && ` · ${t.runs.paresDecididos(contagem(n))}`}
        </p>
      )}
    </div>
  );
}

export default IntervalBar;
