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
    papel: "o teto de qualidade, e o custo máximo",
    baseline: true,
  },
  {
    id: "aleatorio",
    rotulo: "Aleatório",
    papel: "sorteia na mesma taxa — o baseline que separa mérito de sorte",
    baseline: true,
  },
  {
    id: "oraculo",
    rotulo: "Oráculo",
    papel: "escala só o que o local erraria; inatingível, e é o ponto",
    baseline: true,
  },
  {
    id: "confianca-slm",
    rotulo: "Confiança do SLM",
    papel: "escala quando o modelo local se mostra inseguro",
    baseline: false,
  },
];

export const NOTA_AUC =
  "Área sob a curva. Secundária e exploratória de propósito: ela mistura " +
  "regiões operacionalmente irrelevantes — ninguém opera a 90% de escalação — " +
  "com a faixa onde a decisão de verdade acontece.";
