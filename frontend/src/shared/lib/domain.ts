/**
 * O vocabulário que mais de uma feature fala.
 *
 * A regra do `ARCHITECTURE.md` é que tipo de API mora com a feature que o
 * produz. Estes quatro são a exceção justificada: `ChatMessage` aparece na
 * arena, no histórico de um caso da bateria e nos cenários; `Config` é exibida
 * pela arena e editada por `settings`. Duas features não podem importar uma da
 * outra, então o que ambas falam sobe para cá.
 *
 * A lista é curta de propósito. Se ela crescer, o sinal não é "precisamos de
 * mais tipos compartilhados" — é que o recorte das features está errado.
 */

export type ChatMessage = { role: "user" | "assistant"; content: string };

export type ModelInfo = {
  key: string;
  label: string;
  ollama_name: string;
};

export type Config = {
  temperature: number;
  top_p: number;
  top_k: number;
  num_ctx: number;
  system_prompt: string;
  /** `null` = aleatória a cada turno. Fixar é o que permite repetir um teste. */
  seed: number | null;
};

export type Timings = {
  ttft_ms: number;
  prompt_tokens: number;
  tokens_generated: number;
  generation_ms: number;
  total_ms: number;
  tokens_per_second: number;
};
