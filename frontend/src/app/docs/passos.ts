import type { IdDoPasso } from "./textos";

/**
 * A ESTRUTURA do passo a passo. A prosa está em `textos.ts`.
 *
 * A separação não é organização: comando é identificador, `uv run delphi
 * generate` não roda traduzido, e ter comando e prosa no mesmo objeto é o
 * convite para alguém traduzir o comando junto na próxima passada. Aqui ficam
 * só as coisas que são as mesmas nos dois idiomas.
 *
 * A numeração é informação, e é o único motivo para numerar: `judge` não roda
 * sem `generate`, `analyze` recusa sem `judge`, `route` falha sem os dois
 * anteriores. Cada passo lê o que o anterior escreveu, e pular um não dá erro
 * imediato — dá um resultado que a análise recusa depois.
 */

export type Passo = {
  id: IdDoPasso;
  /** O comando, exatamente como se digita. Nunca traduzido. */
  comando?: string;
  /** O artefato que fica no disco. Nome de arquivo também não se traduz. */
  deixa?: string;
  /** Custa dinheiro ou GPU? É o que decide se a pessoa roda hoje. */
  custo?: "api" | "gpu";
  /** Rota interna onde este passo acontece. */
  tela?: string;
};

export const PASSOS: Passo[] = [
  { id: "ambiente", tela: "/start" },
  {
    id: "perfil",
    comando: "cp -r profiles/delphi profiles/my-study",
    deixa: "profiles/my-study/profile.yaml",
  },
  {
    id: "plano",
    comando:
      "cp preregistro.example.yaml preregistro.yaml\n$EDITOR preregistro.yaml && git add preregistro.yaml && git commit -m 'plan'",
    deixa: "preregistro.yaml",
  },
  {
    id: "gerar",
    comando:
      "uv run delphi generate --profile profiles/my-study --allow-uncontaminated",
    custo: "gpu",
    deixa: "runs/<timestamp>--my-study/data/samples.jsonl",
  },
  {
    id: "julgar",
    comando: "uv run delphi judge --run runs/<id> --profile profiles/my-study",
    custo: "api",
    deixa: "data/verdicts.jsonl",
    tela: "/config/judge",
  },
  {
    id: "rotular",
    deixa: "data/annotations.jsonl · κ",
    tela: "/annotate",
  },
  {
    id: "analisar",
    comando:
      "uv run delphi analyze --run runs/<id> --preregistration preregistro.yaml",
    deixa: "report.json",
    tela: "/runs",
  },
];

export const ENSAIO_COMANDO =
  "uv run delphi generate --profile profiles/my-study --quick";
export const DEMONSTRACAO_COMANDO = "uv run python scripts/demo_run.py";

/** Os três comandos do roteamento, na ordem. A prosa vem de
 *  `textos.roteamento`, keyed pelo `id`. */
export const ROTEAMENTO = [
  {
    id: "rotular" as const,
    comando: "uv run delphi label  --run <id> --profile <p>",
    custo: "api" as const,
  },
  {
    id: "remoto" as const,
    comando: "uv run delphi remote --run <id> --profile <p>",
    custo: "api" as const,
  },
  {
    id: "curva" as const,
    comando: "uv run delphi route  --run <id> --profile <p>",
  },
];

/** O que fica no disco. `caminho` é nome de arquivo: nunca traduzido. */
export const DISCO = [
  { id: "manifest" as const, caminho: "manifest.json", publicavel: true },
  { id: "report" as const, caminho: "report.json", publicavel: true },
  { id: "cases" as const, caminho: "data/cases.jsonl", publicavel: false },
  { id: "samples" as const, caminho: "data/samples.jsonl", publicavel: false },
  {
    id: "verdicts" as const,
    caminho: "data/verdicts.jsonl",
    publicavel: false,
  },
  {
    id: "annotations" as const,
    caminho: "data/annotations.jsonl",
    publicavel: false,
  },
];
