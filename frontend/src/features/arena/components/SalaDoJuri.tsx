import {
  conclave,
  ENTRELINHA_DO_ROTULO,
  MAX_CARACTERES,
  RAIO_DO_ASSENTO,
} from "../../../shared/ui/conclave";
import { Orbe, StatusBadge } from "../../../shared/ui";
import { useT } from "../../../shared/i18n";
import {
  inconsistente,
  type Assento,
  type Painel,
  type Veredito,
} from "../useJuri";

/**
 * A sala: os jurados em arco, o par no centro, uma linha ligando cada um.
 *
 * É a marca em tamanho de tela — cinco assentos num arco e a conclusão embaixo.
 * A geometria vive em `shared/ui/conclave.ts`, fora do componente, porque uma
 * função pura pode ser olhada sem navegador; e foi olhando o SVG renderizado que
 * três defeitos de composição apareceram, nenhum deles pegável por asserção
 * antes de alguém ter visto o problema.
 *
 * ## TUDO SAI DE `currentColor`, e isso é requisito e não estilo
 *
 * As classes `fill-primary`, `stroke-strong` e afins **não existem**: o preset
 * do Tailwind estende `textColor`, `backgroundColor` e `borderColor`, e não
 * `fill`/`stroke`. Uma classe que nomeia um token inexistente não emite CSS
 * nenhum — e o SVG cai no padrão dele: preenchimento preto e traço nenhum.
 *
 * Foi exatamente o que aconteceu na primeira versão desta tela: no tema escuro o
 * nó central virou um retângulo preto sólido, sem texto e sem borda, e as linhas
 * de conexão simplesmente não apareceram. Nada errou, nada ficou vermelho — é o
 * mesmo modo de falha que `bg-surface-inverse` já tinha causado no compositor.
 * Só o navegador contou.
 *
 * Então a cor vem de `text-*` no elemento e `fill="currentColor"` na forma, que
 * é como `DelphiMark` sempre fez. Há teste que recusa `fill-`/`stroke-` com
 * token semântico.
 *
 * ## As duas leis de cor, aplicadas aqui
 *
 * **Acromático carrega dado.** O assento, a linha, o nó central, a identidade de
 * quem ganhou — tudo em tinta. Um assento não fica verde por ter respondido:
 * responder não é um resultado.
 *
 * **Cromático carrega estado epistêmico.** Só três coisas gastam matiz nesta
 * tela, e as três dizem algo sobre a confiabilidade da medida: o painel que não
 * se sustenta (degradado), o jurado inconsistente sob troca de posição
 * (degradado) e a abstenção (inválido — aquele assento não sustenta afirmação).
 *
 * ## Forma é identidade
 *
 * O selo cheio é o modelo A, o vazado é o B — a mesma convenção do resto da
 * aplicação. Quem ganhou aparece pela FORMA dentro do assento, não pela cor,
 * porque a cor aqui já está reservada para dizer se dá para confiar no assento.
 *
 * ## O assento só acende quando as DUAS ordens chegaram
 *
 * Acender no primeiro veredito mostraria uma conclusão antes de o swap ter sido
 * perguntado — e a inconsistência apareceria depois, contradizendo o que a tela
 * já tinha afirmado.
 */

const CAIXA = { largura: 520, altura: 340 };
const NO = { largura: 232, altura: 112 };

/** O selo de quem ganhou, dentro do assento. Forma, não cor. */
function SeloDoVoto({ voto, x, y }: { voto: string; x: number; y: number }) {
  if (voto === "empate") {
    // Empate é uma barra horizontal: nem cheio nem vazado, e legível a 15px.
    return (
      <line
        x1={x - 5}
        y1={y}
        x2={x + 5}
        y2={y}
        stroke="currentColor"
        strokeWidth={2.4}
        strokeLinecap="round"
        className="text-inverse"
      />
    );
  }
  const cheio = voto === "a";
  return (
    <circle
      cx={x}
      cy={y}
      r={5.2}
      className="text-inverse"
      fill={cheio ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth={cheio ? 0 : 2}
    />
  );
}

/** A COR do assento vem de `text-*`; a forma usa `fill="currentColor"`. */
function classeDoAssento(a: Assento): string {
  if (a.estado === "absteve") return "text-invalid-fg";
  if (inconsistente(a) === true) return "text-degraded-fg";
  if (a.estado === "aguardando") return "text-muted";
  return "text-primary";
}

export function SalaDoJuri({
  assentos,
  painel,
  veredito,
  rotuloA,
  rotuloB,
  deliberando,
}: {
  assentos: Assento[];
  painel: Painel | null;
  veredito: Veredito | null;
  rotuloA: string;
  rotuloB: string;
  deliberando: boolean;
}) {
  const t = useT();
  const g = conclave(Math.max(assentos.length, 1), {
    ...CAIXA,
    no: NO,
    margem: 34,
  });

  const vencedor = veredito?.winner ?? null;

  return (
    <div className="space-y-4">
      {/*
        O AVISO DO PAINEL VEM ANTES DO DESENHO.

        Se o painel não se sustenta, isso muda a leitura de tudo abaixo — a
        concordância entre jurados sai alta por construção, e um número alto num
        desenho bonito é pior que nenhum número. Pôr a ressalva embaixo faria a
        pessoa formar a conclusão antes de encontrá-la.
      */}
      {painel && !painel.holds && painel.reason && (
        <div className="rounded-xl border border-degraded-border bg-degraded-bg px-4 py-3">
          <p className="text-xs font-semibold uppercase tracking-wider text-degraded-fg">
            {t.juri.painelNaoSeSustenta}
          </p>
          <p className="mt-1 max-w-[70ch] text-sm leading-relaxed text-degraded-fg">
            {painel.reason}
          </p>
        </div>
      )}

      {/*
        O DESENHO NÃO ESCALA ALÉM DO TAMANHO NATURAL.

        Com `w-full` num contêiner de 768px o SVG virava 768x502 e empurrava o
        VEREDITO para fora da dobra — a conclusão, que é o objeto da tela,
        ficava invisível atrás de um scroll que ninguém sabe que existe.
        Ampliar também não ganha nada: a geometria foi composta para 520x340, e
        esticá-la só afasta os assentos.
      */}
      <svg
        viewBox={`0 0 ${CAIXA.largura} ${CAIXA.altura}`}
        className="mx-auto w-full max-w-[520px]"
        role="img"
        aria-label={t.juri.tituloDaSala}
      >
        {/* As linhas primeiro: elas passam POR BAIXO dos assentos e do nó. */}
        {assentos.map((a, i) => {
          const geo = g.assentos[i];
          if (!geo) return null;
          const respondeu = a.estado === "respondeu" || a.estado === "absteve";
          return (
            <line
              key={`l-${a.juror}`}
              x1={geo.linha.x1}
              y1={geo.linha.y1}
              x2={geo.linha.x2}
              y2={geo.linha.y2}
              className={respondeu ? "text-secondary" : "text-muted"}
              stroke="currentColor"
              strokeWidth={respondeu ? 1.8 : 1}
              // A linha tracejada enquanto delibera: movimento sem cor, e sem
              // animação para quem pediu `prefers-reduced-motion`.
              strokeDasharray={a.estado === "deliberando" ? "3 4" : undefined}
            />
          );
        })}

        {/* O nó central: o par sendo julgado, duas metades. */}
        <g>
          <rect
            x={g.centro.x - NO.largura / 2}
            y={g.centro.y - NO.altura / 2}
            width={NO.largura}
            height={NO.altura}
            rx={14}
            className="text-secondary"
            fill="none"
            stroke="currentColor"
            strokeWidth={1.5}
          />
          <line
            x1={g.centro.x}
            y1={g.centro.y - NO.altura / 2}
            x2={g.centro.x}
            y2={g.centro.y + NO.altura / 2}
            className="text-muted"
            stroke="currentColor"
            strokeWidth={1}
          />
          {/*
            O vencedor engrossa a borda do seu lado. Não pinta: a cor desta tela
            está reservada para estado epistêmico, e "A ganhou" é dado.
          */}
          {vencedor === "a" && (
            <rect
              x={g.centro.x - NO.largura / 2}
              y={g.centro.y - NO.altura / 2}
              width={NO.largura / 2}
              height={NO.altura}
              rx={14}
              className="text-primary"
              fill="none"
              stroke="currentColor"
              strokeWidth={3}
            />
          )}
          {vencedor === "b" && (
            <rect
              x={g.centro.x}
              y={g.centro.y - NO.altura / 2}
              width={NO.largura / 2}
              height={NO.altura}
              rx={14}
              className="text-primary"
              fill="none"
              stroke="currentColor"
              strokeWidth={3}
            />
          )}

          <text
            x={g.centro.x - NO.largura / 4}
            y={g.centro.y - 6}
            textAnchor="middle"
            className="text-2xs font-medium text-tertiary"
            fill="currentColor"
          >
            A
          </text>
          <text
            x={g.centro.x - NO.largura / 4}
            y={g.centro.y + 12}
            textAnchor="middle"
            className="mono text-2xs text-primary"
            fill="currentColor"
          >
            {recortar(rotuloA)}
          </text>
          <text
            x={g.centro.x + NO.largura / 4}
            y={g.centro.y - 6}
            textAnchor="middle"
            className="text-2xs font-medium text-tertiary"
            fill="currentColor"
          >
            B
          </text>
          <text
            x={g.centro.x + NO.largura / 4}
            y={g.centro.y + 12}
            textAnchor="middle"
            className="mono text-2xs text-primary"
            fill="currentColor"
          >
            {recortar(rotuloB)}
          </text>
        </g>

        {/* Os assentos, e o rótulo de cada um. */}
        {assentos.map((a, i) => {
          const geo = g.assentos[i];
          if (!geo) return null;
          const voto = a.votos.ab ?? null;
          const mostrarVoto = a.estado === "respondeu" && voto;
          return (
            <g key={a.juror}>
              {/*
                O ASSENTO QUE DELIBERA fica VAZADO, com o orbe dentro.

                Cheio, o assento teria a cor da tinta principal — clara no tema
                escuro —, e os pontos claros do orbe sumiriam sobre ela. Vazado,
                o orbe desenha sobre a página, que é o fundo para o qual ele
                escolhe a tinta. O anel volta a encher quando o voto chega.
              */}
              <circle
                cx={geo.centro.x}
                cy={geo.centro.y}
                r={RAIO_DO_ASSENTO}
                className={classeDoAssento(a)}
                fill={a.estado === "deliberando" ? "none" : "currentColor"}
                stroke={a.estado === "deliberando" ? "currentColor" : undefined}
                strokeWidth={a.estado === "deliberando" ? 1.5 : undefined}
              />
              {a.estado === "deliberando" && (
                <foreignObject
                  x={geo.centro.x - 10}
                  y={geo.centro.y - 10}
                  width={20}
                  height={20}
                >
                  <Orbe estado="weaving" className="block" />
                </foreignObject>
              )}
              {mostrarVoto && (
                <SeloDoVoto voto={voto} x={geo.centro.x} y={geo.centro.y} />
              )}

              <text
                x={geo.rotulo.x}
                y={geo.rotulo.y}
                textAnchor={geo.ancora}
                className="mono text-2xs text-primary"
                fill="currentColor"
              >
                {recortar(a.label, MAX_CARACTERES)}
              </text>
              <text
                x={geo.rotulo.x}
                y={geo.rotulo.y + ENTRELINHA_DO_ROTULO}
                textAnchor={geo.ancora}
                className="text-2xs text-tertiary"
                fill="currentColor"
              >
                {a.family ?? t.juri.familiaDesconhecida}
              </text>
            </g>
          );
        })}
      </svg>

      {/*
        A LEGENDA É OBRIGATÓRIA, não decorativa.

        O desenho distingue assentos por forma e por tom acromático, e nenhuma
        das duas se explica sozinha. Sem legenda, "círculo cheio" e "círculo
        vazado" são só dois círculos — e a regra do projeto é que nenhuma
        informação viaje por cor ou forma sem rótulo ao lado.
      */}
      <dl className="flex flex-wrap gap-x-5 gap-y-1.5 text-2xs text-tertiary">
        <Item forma="cheio" texto={`A — ${rotuloA}`} />
        <Item forma="vazado" texto={`B — ${rotuloB}`} />
        <Item forma="barra" texto={t.juri.empate} />
        {assentos.some((a) => inconsistente(a) === true) && (
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-degraded-fg" />
            {t.juri.inconsistente}
          </span>
        )}
        {assentos.some((a) => a.estado === "absteve") && (
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-invalid-fg" />
            {t.juri.absteve}
          </span>
        )}
      </dl>

      <dl className="flex flex-wrap gap-x-4 gap-y-1 text-2xs text-tertiary">
        {assentos.map((assento) => (
          <div key={assento.juror} className="inline-flex min-w-0 gap-1.5">
            <dt className="font-mono text-secondary">{assento.label}</dt>
            <dd>{assento.family ?? t.juri.familiaDesconhecida}</dd>
          </div>
        ))}
      </dl>

      {painel && deliberando && (
        <p className="text-xs text-secondary">
          {t.juri.chamadas(painel.requests)} · {t.juri.rubrica} {painel.rubric}
        </p>
      )}

      {veredito && (
        <VereditoDoPainel v={veredito} rotuloA={rotuloA} rotuloB={rotuloB} />
      )}
    </div>
  );
}

function Item({
  forma,
  texto,
}: {
  forma: "cheio" | "vazado" | "barra";
  texto: string;
}) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
        {forma === "cheio" && (
          <circle
            cx="6"
            cy="6"
            r="4.5"
            className="text-primary"
            fill="currentColor"
          />
        )}
        {forma === "vazado" && (
          <circle
            cx="6"
            cy="6"
            r="4"
            className="text-primary"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
          />
        )}
        {forma === "barra" && (
          <line
            x1="1.5"
            y1="6"
            x2="10.5"
            y2="6"
            className="text-primary"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
          />
        )}
      </svg>
      {texto}
    </span>
  );
}

/**
 * O veredito, com as ressalvas ANTES do número.
 *
 * `juror_agreement` é o número mais fácil de ler errado da tela: num painel que
 * não se sustenta ele sai alto por construção, e num painel de um jurado ele é
 * trivialmente 1. As duas condições aparecem colada nele, e não num rodapé.
 */
function VereditoDoPainel({
  v,
  rotuloA,
  rotuloB,
}: {
  v: Veredito;
  rotuloA: string;
  rotuloB: string;
}) {
  const t = useT();
  const nome =
    v.winner === "a"
      ? rotuloA
      : v.winner === "b"
        ? rotuloB
        : v.winner === "empate"
          ? t.juri.empate
          : t.juri.semVeredito;

  return (
    <div className="space-y-2 border-t border-default pt-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <span className="text-xs uppercase tracking-wider text-tertiary">
          {t.juri.veredito}
        </span>
        <span className="mono text-sm font-semibold text-primary">{nome}</span>

        {!v.position_consistent && (
          <StatusBadge status="degradado" size="sm" title={t.juri.swapDica}>
            {t.juri.swapDiscordou}
          </StatusBadge>
        )}
        {!v.panel_holds && (
          <StatusBadge status="degradado" size="sm">
            {t.juri.naoEPainel}
          </StatusBadge>
        )}
        {v.abstentions > 0 && (
          <StatusBadge status="invalido" size="sm">
            {t.juri.abstencoes(v.abstentions)}
          </StatusBadge>
        )}
      </div>

      {v.juror_agreement !== null && (
        <p className="max-w-[70ch] text-xs leading-relaxed text-secondary">
          {t.juri.concordancia(Math.round(v.juror_agreement * 100))}
          {!v.panel_holds && ` ${t.juri.concordanciaSemPainel}`}
        </p>
      )}

      {v.excluded_jurors.length > 0 && (
        <p className="max-w-[70ch] text-xs leading-relaxed text-degraded-fg">
          {t.juri.excluidos(v.excluded_jurors.join(", "))}
        </p>
      )}
    </div>
  );
}

/**
 * Rótulo cortado no orçamento que a GEOMETRIA reservou.
 *
 * O padrão de 16 é a metade do nó central (116px) a 11px monoespaçado; os
 * rótulos dos assentos usam `MAX_CARACTERES`, que é a faixa lateral reservada.
 * Cortar num número inventado aqui deixaria o texto passar da borda do SVG — e o
 * SVG não recorta, ele desenha por cima do que estiver ao lado.
 */
function recortar(texto: string, max = 16): string {
  return texto.length <= max ? texto : `${texto.slice(0, max - 1)}…`;
}

export default SalaDoJuri;
