import { json } from "../../shared/lib/http";
import type { ChatMessage } from "../../shared/lib/domain";

export type EvalCheck = {
  name: string;
  passed: boolean;
  expected: unknown;
  got: unknown;
};

export type EvalAnswer = {
  model_key: string;
  text: string;
  tool_calls: { tool: string; arguments: Record<string, unknown> }[];
  error: string | null;
  tokens_per_second: number | null;
  score: number | null;
  checks: EvalCheck[];
};

export type EvalCase = {
  id: string;
  title: string;
  message: string;
  axis: "objective" | "conversational";
  history: ChatMessage[];
  expect: {
    tool: string | null;
    fields: Record<string, unknown>;
    refuse: boolean;
    criteria: string[];
  };
};

export type Judgment = {
  scores: { criterion: string; a: number; b: number }[];
  winner: string;
  rationale: string;
};

export type EvalResult = {
  case: EvalCase;
  answers: Record<string, EvalAnswer>;
  judgment: Judgment | null;
  judged_from_cache: boolean;
  judge_error: string | null;
};

export type EvalSummary = {
  objective: { cases: number; mean_score: Record<string, number | null> };
  conversational: {
    cases: number;
    judged: number;
    /**
     * Quantos casos o juiz TENTOU e falhou.
     *
     * `judged === 0` acontece de dois modos — juiz desligado, ou ligado com
     * todas as chamadas falhando —, e a tela afirmava o primeiro nos dois. Este
     * campo é o que distingue: se houve erro, o juiz tentou.
     */
    judge_errors: number;
    wins: Record<string, number>;
    ties: number;
  };
};

export type EvalEvent =
  | {
      type: "start";
      total: number;
      seed: number;
      models: string[];
      judge: boolean;
    }
  | { type: "case"; index: number; total: number; result: EvalResult }
  | { type: "done"; summary: EvalSummary };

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

export type BatteryInfo = {
  cases: EvalCase[];
  seed: number;
  judge: JudgeInfo;
};

export type JudgePreview = {
  payload: { system: string; user: string } | null;
  case_id?: string;
  model?: string;
  provider_label?: string;
  note?: string;
};

export const evalApi = {
  battery: () => json<BatteryInfo>("/api/eval/battery"),
  previewJudge: () =>
    json<JudgePreview>("/api/eval/preview-judge", { method: "POST" }),
};

/** Roda a bateria e entrega cada evento de progresso ao callback. */
export async function runEval(
  body: { use_judge: boolean; seed?: number },
  onEvent: (event: EvalEvent) => void
): Promise<void> {
  const resp = await fetch("/api/eval/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!resp.ok || !resp.body) {
    const detail = await resp.json().catch(() => ({ detail: resp.statusText }));
    throw new Error(detail.detail ?? "Falha ao rodar a bateria.");
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      if (!frame.startsWith("data: ")) continue;
      try {
        onEvent(JSON.parse(frame.slice(6)) as EvalEvent);
      } catch {
        /* frame corrompido: ignora */
      }
    }
  }
}
