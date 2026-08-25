import { percentual } from "../../../shared/lib/format";
import type { Curva } from "../api";

/**
 * A curva de deferral: qualidade contra fração escalada.
 *
 * Desenhada à mão, como a `IntervalBar`, e pelo mesmo motivo — o **domínio é
 * fixo**. O eixo x vai de 0 a 100% de escalação e o y de 0 a 100% de
 * qualidade, sempre. Uma biblioteca de gráfico ajustaria a escala aos dados, e
 * uma curva medíocre num eixo comprimido parece excelente.
 *
 * Cada política é uma linha, e elas se distinguem por FORMA — contínua,
 * tracejada, pontilhada — nunca por matiz. Aqui a regra vale ainda mais forte
 * que nas colunas de modelo: são cinco séries, e cinco matizes fariam a tela
 * dizer que uma delas é a boa antes da leitura.
 */

const LARGURA = 640;
const ALTURA = 320;
const MARGEM = { topo: 12, direita: 16, baixo: 36, esquerda: 44 };

const AREA = {
  largura: LARGURA - MARGEM.esquerda - MARGEM.direita,
  altura: ALTURA - MARGEM.topo - MARGEM.baixo,
};

/** Forma por política. A ordem é a de `POLITICAS`. */
const TRACOS: Record<string, string> = {
  "sempre-local": "2 3",
  "sempre-remoto": "2 3",
  aleatorio: "6 4",
  oraculo: "1 4",
  "confianca-slm": "",
};

function x(taxa: number): number {
  return MARGEM.esquerda + Math.max(0, Math.min(1, taxa)) * AREA.largura;
}
function y(q: number): number {
  return MARGEM.topo + (1 - Math.max(0, Math.min(1, q))) * AREA.altura;
}

export function DeferralChart({
  curvas,
  destaque,
}: {
  curvas: { id: string; rotulo: string; curva: Curva }[];
  destaque?: string;
}) {
  const grade = [0, 0.25, 0.5, 0.75, 1];

  return (
    <div className="overflow-x-auto">
      <svg
        viewBox={`0 0 ${LARGURA} ${ALTURA}`}
        className="h-auto w-full min-w-[36rem]"
        role="img"
        aria-label="Curva de deferral: qualidade contra fração de mensagens escaladas ao modelo remoto."
      >
        {/* grade */}
        {grade.map((g) => (
          <g key={`h${g}`}>
            <line
              x1={MARGEM.esquerda}
              x2={MARGEM.esquerda + AREA.largura}
              y1={y(g)}
              y2={y(g)}
              stroke="var(--border-subtle)"
              strokeWidth={1}
            />
            <text
              x={MARGEM.esquerda - 8}
              y={y(g) + 4}
              textAnchor="end"
              className="tabular"
              fill="var(--text-tertiary)"
              fontSize={11}
            >
              {Math.round(g * 100)}%
            </text>
          </g>
        ))}
        {grade.map((g) => (
          <text
            key={`v${g}`}
            x={x(g)}
            y={ALTURA - 14}
            textAnchor="middle"
            className="tabular"
            fill="var(--text-tertiary)"
            fontSize={11}
          >
            {Math.round(g * 100)}%
          </text>
        ))}

        <text
          x={MARGEM.esquerda + AREA.largura / 2}
          y={ALTURA - 1}
          textAnchor="middle"
          fill="var(--text-secondary)"
          fontSize={11}
        >
          fração escalada ao remoto
        </text>

        {curvas.map(({ id, curva }) => {
          const pontos = [...curva.points].sort(
            (a, b) => a.escalation_rate - b.escalation_rate
          );
          if (pontos.length === 0) return null;

          const forte = !destaque || destaque === id;
          const d = pontos
            .map(
              (p, i) =>
                `${i === 0 ? "M" : "L"}${x(p.escalation_rate)},${y(p.quality)}`
            )
            .join(" ");

          // Banda de confiança, quando existe. Sem ela a curva parece exata.
          const banda =
            pontos.every((p) => p.quality_ci_low !== null) && pontos.length > 1
              ? [
                  ...pontos.map(
                    (p, i) =>
                      `${i === 0 ? "M" : "L"}${x(p.escalation_rate)},${y(p.quality_ci_high!)}`
                  ),
                  ...pontos
                    .slice()
                    .reverse()
                    .map(
                      (p) => `L${x(p.escalation_rate)},${y(p.quality_ci_low!)}`
                    ),
                  "Z",
                ].join(" ")
              : null;

          return (
            <g key={id} opacity={forte ? 1 : 0.25}>
              {banda && (
                <path d={banda} fill="var(--text-primary)" opacity={0.06} />
              )}
              <path
                d={d}
                fill="none"
                stroke="var(--text-primary)"
                strokeWidth={forte && id === "confianca-slm" ? 2.5 : 1.5}
                strokeDasharray={TRACOS[id] ?? ""}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              {pontos.length === 1 && (
                <circle
                  cx={x(pontos[0].escalation_rate)}
                  cy={y(pontos[0].quality)}
                  r={3.5}
                  fill="var(--text-primary)"
                />
              )}
            </g>
          );
        })}
      </svg>

      <p className="mt-2 text-2xs text-tertiary">
        eixo vertical: qualidade · domínio fixo em 0–100% nos dois eixos, para
        que uma curva medíocre não pareça boa num eixo comprimido
      </p>
    </div>
  );
}

/** Legenda em texto, porque forma sozinha não se anuncia. */
export function LegendaDaCurva({
  curvas,
}: {
  curvas: { id: string; rotulo: string; papel: string; curva: Curva }[];
}) {
  return (
    <ul className="space-y-2">
      {curvas.map((c) => (
        <li key={c.id} className="flex items-start gap-2.5">
          <svg
            width={22}
            height={12}
            className="mt-1 flex-none"
            aria-hidden="true"
          >
            <line
              x1={0}
              x2={22}
              y1={6}
              y2={6}
              stroke="var(--text-primary)"
              strokeWidth={c.id === "confianca-slm" ? 2.5 : 1.5}
              strokeDasharray={TRACOS[c.id] ?? ""}
            />
          </svg>
          <span className="min-w-0">
            <span className="block text-sm font-medium text-primary">
              {c.rotulo}
              {c.curva.auc !== null && (
                <span className="ml-2 font-normal tabular-nums text-tertiary">
                  AUC {percentual(c.curva.auc)}
                </span>
              )}
            </span>
            <span className="block text-xs leading-snug text-secondary">
              {c.papel}
            </span>
          </span>
        </li>
      ))}
    </ul>
  );
}

export default DeferralChart;
