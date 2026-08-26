import { json } from "../../shared/lib/http";

/**
 * Contrato de `GET /api/runs/{id}/deferral` — a curva que `delphi route`
 * grava em `deferral.json`, na raiz do run.
 *
 * O roteamento é um eixo INDEPENDENTE do pipeline principal: uma rodada pode
 * ter relatório e não ter curva, e vice-versa. Por isso ele não entra no
 * `stage`, e por isso a curva tem rota própria em vez de um campo no detalhe —
 * são várias políticas com dezenas de pontos cada, e a lista de rodadas pediria
 * tudo isso para desenhar um cartão.
 */

export type PontoDaCurva = {
  threshold: number | null;
  escalation_rate: number;
  quality: number;
  money: number;
  n: number;
  n_decided: number;
  n_ambiguous: number;
  quality_ci_low: number | null;
  quality_ci_high: number | null;
  escalation_ci_low: number | null;
  escalation_ci_high: number | null;
};

export type Curva = {
  points: PontoDaCurva[];
  confidence: number;
  iterations: number;
  clusters: number;
  n: number;
  /** Área sob a curva. Exploratória de propósito — ver `NOTA_AUC`. */
  auc: number | null;
  at_budget?: {
    budget: number;
    quality: number;
    quality_ci_low: number | null;
    quality_ci_high: number | null;
    money: number;
    /** `true` = o valor foi interpolado entre dois pontos medidos. */
    interpolated: boolean;
  };
};

export type Deferral = {
  local: string;
  remote: string;
  policies: Record<string, Curva>;
};

export const routingApi = {
  curva: (runId: string) =>
    json<Deferral>(`/api/runs/${encodeURIComponent(runId)}/deferral`),
};

/**
 * A ordem em que as políticas aparecem, e o que cada uma é.
 *
 * `aleatorio` não é enchimento de lista: é o baseline que quase todo mundo
 * esquece e o mais importante de todos. Um roteador que não bate o sorteio na
 * MESMA taxa de escalação não aprendeu nada sobre dificuldade — só descobriu
 * que escalar ajuda.
 */
export const POLITICAS: {
  id: string;
  rotulo: string;
  papel: string;
  baseline: boolean;
}[] = [
  {
    id: "sempre-local",
    rotulo: "Sempre local",
    papel: "o piso: nada escala, custo zero",
    baseline: true,
  },
  {
    id: "sempre-remoto",
    rotulo: "Sempre remoto",
    papel: "the quality ceiling, and the maximum cost",
    baseline: true,
  },
  {
    id: "aleatorio",
    rotulo: "Random",
    papel:
      "flips a coin at the same rate — the baseline that separates merit from luck",
    baseline: true,
  },
  {
    id: "oraculo",
    rotulo: "Oracle",
    papel:
      "escalates only what the local model would get wrong; unreachable, and that is the point",
    baseline: true,
  },
  {
    id: "confianca-slm",
    rotulo: "SLM confidence",
    papel: "escala quando o modelo local se mostra inseguro",
    baseline: false,
  },
];

export const NOTA_AUC =
  "Area under the curve. Secondary and exploratory on purpose: it mixes " +
  "operationally irrelevant regions — nobody runs at 90% escalation — with " +
  "the band where the real decision happens.";
