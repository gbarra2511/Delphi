import type { Rota } from "../useRelay";
import { StatusBadge } from "../../../shared/ui";

/**
 * A decisão do roteador, com o limiar desenhado.
 *
 * **A gramática é a do `IntervalBar`, de propósito.** Domínio fixo em 0…1, uma
 * linha de referência marcada, e a pergunta vira relação espacial: *a
 * confiança caiu à esquerda do limiar?* É a mesma leitura que o relatório pede
 * para "o intervalo cruza o nulo?", e reusar a forma é o que faz as duas telas
 * parecerem o mesmo instrumento em vez de dois gráficos.
 *
 * O número é ACROMÁTICO. Confiança é dado, não veredito epistêmico — quem
 * carrega cor aqui é o selo de destino, e mesmo ele em âmbar: escalar não é
 * erro, é custo.
 */
export function RouteCard({
  rota,
  limiarAtual,
  remotoLabel,
}: {
  rota: Rota;
  /**
   * O limiar que está no controle AGORA, que pode não ser o que decidiu.
   * Quando divergem, o cartão diz o que aconteceria — sem fingir que
   * aconteceu.
   */
  limiarAtual: number;
  remotoLabel: string | null;
}) {
  const abstencao = rota.confidence === null;
  const pct = (v: number) => `${Math.round(v * 100)}%`;

  // O que ESTE limiar faria com a confiança registrada. Mesma regra de
  // `routing/live.py:redecidir` — aritmética, não chamada nova.
  const escalariaAgora = abstencao || (rota.confidence ?? 0) < limiarAtual;
  const mudou = escalariaAgora !== rota.escalate;

  // O rótulo diz "basta" e o limiar mandou embora, ou o contrário.
  const rotuloDizQueBasta = rota.label === "suficiente";
  const discordam =
    !abstencao && Boolean(rota.label) && rotuloDizQueBasta === rota.escalate;

  return (
    /*
      O RITMO VEM DAQUI, não de cinco `mt-3` empilhados.

      Cada bloco abaixo carregava a própria margem superior. São cinco
      lugares para o próximo ajuste esquecer um, e o esquecido não quebra
      nada: fica só com o espaço errado, e ninguém percebe porque os cinco
      nunca aparecem juntos na tela (dois deles são exclusivos entre si).
    */
    <div className="space-y-3 rounded-xl border border-default bg-sunken p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-2">
        <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
          Router
          {rota.predicted && (
            /*
              PREDIÇÃO E MEDIÇÃO NÃO PODEM LER IGUAL.
              
              No modo `antes` o juiz não viu resposta nenhuma — ele apostou. O
              número tem a mesma cara e não tem a mesma força, e sem esta marca
              alguém compara os dois no mesmo gráfico.
            */
            <span className="ml-2 rounded bg-accent-soft px-1.5 py-px font-medium normal-case tracking-normal text-accent-on">
              predicted
            </span>
          )}
        </p>
        {rota.escalate ? (
          <StatusBadge
            status="degradado"
            title="The remote model answered this turn. Escalating is not an error — it is cost."
          >
            escalated{remotoLabel ? ` → ${remotoLabel}` : ""}
          </StatusBadge>
        ) : (
          <StatusBadge status="dado">kept local</StatusBadge>
        )}
      </div>

      {/* ── a medida ─────────────────────────────────────────────────────── */}
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <span className="font-heading text-3xl font-bold tabular-nums tracking-tight text-primary">
          {abstencao ? "—" : pct(rota.confidence as number)}
        </span>
        <span className="text-sm text-secondary">
          confidence · threshold{" "}
          <span className="tabular-nums font-medium text-primary">
            {pct(rota.threshold)}
          </span>
        </span>
        {rota.label && (
          <span className="mono text-xs text-tertiary">{rota.label}</span>
        )}
      </div>

      {/* ── o trilho ─────────────────────────────────────────────────────── */}
      {abstencao ? (
        /*
          Sem confiança não há onde pôr o ponto, e desenhar o trilho vazio
          sugeriria uma leitura de zero. Zero é "a resposta é ruim"; ausência é
          "o juiz não disse" — e escalar por um ou por outro tem conserto
          diferente.
        */
        <p className="text-sm text-degraded-fg">
          The judge produced no usable label, so the turn escalated on
          precaution rather than on a low score.
        </p>
      ) : (
        <div>
          <div className="relative h-3 w-full rounded-full bg-pressed">
            {/* A parte abaixo do limiar: a região que escala. */}
            <div
              className="absolute inset-y-0 left-0 rounded-l-full bg-degraded-bg"
              style={{ width: `${rota.threshold * 100}%` }}
              aria-hidden="true"
            />
            {/* O limiar, como linha — o "nulo" desta tela. */}
            <div
              className="absolute -inset-y-1 w-px bg-primary"
              style={{ left: `${rota.threshold * 100}%` }}
              aria-hidden="true"
            />
            {/* A confiança medida. */}
            <div
              className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full bg-action ring-2 ring-card"
              style={{ left: `${(rota.confidence as number) * 100}%` }}
              aria-hidden="true"
            />
          </div>
          <div className="mono mt-1 flex justify-between text-2xs text-tertiary">
            <span>0</span>
            <span>escalates ← | → stays</span>
            <span>100%</span>
          </div>
        </div>
      )}

      {/*
        O RÓTULO E O LIMIAR PODEM DISCORDAR, e a tela precisa dizer isso.
        
        O juiz devolve dois sinais: a nota por critério (contínua, que é o que
        a curva de deferral varre) e o rótulo (categórico, a chamada dele). O
        limiar é SEU, e pode ser mais exigente ou mais frouxo que a régua do
        juiz. Quando divergem, "escalated" ao lado de "suficiente" lê como
        contradição — e não é: é você tendo pedido mais do que o juiz exige.
        
        Escondê-lo seria pior que mostrar. A divergência é informação sobre a
        calibração da rubrica, e é o que diz para onde mover o limiar.
      */}
      {discordam && (
        <p className="rounded-lg bg-card px-3 py-2 text-xs leading-relaxed text-secondary">
          The judge called this{" "}
          <strong className="font-semibold text-primary">{rota.label}</strong>,
          and the score {rota.escalate ? "fell below" : "cleared"} your
          threshold of {pct(limiarAtual)}. The two can disagree: the label is
          the judge&rsquo;s own bar, the threshold is yours —{" "}
          {rota.escalate ? "yours is stricter here." : "yours is looser here."}
        </p>
      )}

      {rota.rationale && (
        <p className="max-w-[62ch] border-t border-default pt-3 text-sm leading-relaxed text-secondary">
          “{rota.rationale}”
        </p>
      )}

      {/*
        O CONTRAFACTUAL, quando o controle já foi movido.
        
        A resposta entregue não muda — ela já foi dada. Dizer "agora ficaria
        local" sem essa distinção faria a tela parecer reescrever o passado.
      */}
      {mudou && (
        <p className="mono mt-2 text-2xs text-tertiary">
          at the current threshold of {pct(limiarAtual)} this turn would{" "}
          {escalariaAgora ? "have escalated" : "have stayed local"} — the answer
          above is what was actually delivered
        </p>
      )}
    </div>
  );
}

export default RouteCard;
