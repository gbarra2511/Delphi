import { json } from "../../shared/lib/http";

/**
 * Um provedor de juiz.
 *
 * `key_env` e `model_env` são NOMES de variável de ambiente, nunca valores —
 * credencial não atravessa a API (afirmado em `tests/test_api.py`).
 */
export type JudgeProvider = {
  name: string;
  label: string;
  /** Família do modelo. A regra do júri exige assentos de famílias distintas. */
  family: string;
  configured: boolean;
  key_env: string;
  model_env: string;
  default_model: string;
  selected: boolean;
};

export type JudgeInfo = {
  model: string | null;
  available: boolean;
  provider: string | null;
  provider_label: string;
  reason: string | null;
  providers: JudgeProvider[];
};

/**
 * O estado do juiz REMOTO — quem julga aqui, e o que falta para os outros.
 *
 * O endereço era `/api/eval/battery`, que devolvia isto dentro de um campo
 * `judge` ao lado da lista de casos do Bench. As duas coisas não tinham
 * relação: o Bench foi removido, e o estado do juiz tem três consumidores que
 * nada têm a ver com bateria.
 *
 * Mora sob `/api/aptitude` porque responde à mesma pergunta que a sonda de
 * modelo local — "isto pode ocupar um assento?" —, só que para provedor remoto
 * a resposta sai do AMBIENTE e não custa chamada nenhuma.
 */
export const judgeApi = {
  status: () => json<JudgeInfo>("/api/aptitude/judge"),
};
