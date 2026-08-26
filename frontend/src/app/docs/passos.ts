/**
 * O passo a passo, e ele é uma SEQUÊNCIA de verdade.
 *
 * A numeração aqui não é enfeite: `judge` não roda sem `generate`, `analyze`
 * recusa sem `judge`, e `route` falha sem os dois anteriores. A ordem carrega
 * informação que quem chega precisa, e é o único motivo para numerar.
 *
 * O conteúdo sai do `README.md` — seção "A study, end to end" — e não de
 * invenção. Se os dois divergirem, o README é a fonte: ele é o que a pessoa lê
 * antes de instalar, e uma tela que promete um comando que não existe custa mais
 * do que uma tela que não existe.
 */

export type Passo = {
  /** O verbo, curto. É o que a pessoa procura quando volta. */
  titulo: string;
  /** Para que serve, em uma linha. */
  diz: string;
  /** O comando, exatamente como se digita. */
  comando?: string;
  /** O que sobra depois — arquivo, diretório, ou a tela que passa a mostrar. */
  deixa?: string;
  /** Custa dinheiro ou GPU? A pessoa decide hoje por causa disto. */
  custo?: "api" | "gpu";
  /** Rota interna para onde este passo acontece na interface. */
  tela?: { to: string; label: string };
  /** Ressalva que muda a leitura do resultado. */
  ressalva?: string;
};

export const PASSOS: Passo[] = [
  {
    titulo: "Get a model answering",
    diz: "Ollama running, and at least two models pulled — one per seat. Without this, nothing on the other screens works.",
    tela: { to: "/start", label: "Open the guided setup" },
    deixa: "Settings shows both seats standing",
  },
  {
    titulo: "Copy the profile",
    diz: "A profile describes the whole study: the battery, the rubric, the jurors, the two candidates. Start from the reference one instead of writing it from scratch.",
    comando: "cp -r profiles/delphi profiles/my-study",
    deixa: "profiles/my-study/profile.yaml",
  },
  {
    titulo: "Write the analysis plan — before any result",
    diz: "The pre-registration fixes what counts as the primary outcome and what the null is. Written after seeing the numbers, it is not a plan: it is a description of the numbers you liked.",
    comando:
      "cp preregistro.example.yaml preregistro.yaml\n$EDITOR preregistro.yaml && git add preregistro.yaml && git commit -m 'plan'",
    deixa: "preregistro.yaml, committed",
    ressalva:
      "The commit is the point: it is the timestamp that says the plan came first.",
  },
  {
    titulo: "Generate",
    diz: "Every candidate answers every case in the battery, n times each. The battery is copied into the run, not referenced — so the run stays readable when the source moves.",
    comando:
      "uv run delphi generate --profile profiles/my-study --allow-uncontaminated",
    custo: "gpu",
    deixa: "runs/<timestamp>--my-study/data/samples.jsonl",
    ressalva:
      "`--allow-uncontaminated` skips the contamination check and marks the run exploratory. In a real study pass `--training-ids treino.txt`: a case the model already saw measures memorization, not generalization.",
  },
  {
    titulo: "Judge",
    diz: "The jury votes on every pair, in both orders. Needs at least one judge key in the environment — and jurors from distinct families, or their errors correlate.",
    comando: "uv run delphi judge --run runs/<id> --profile profiles/my-study",
    custo: "api",
    deixa: "data/verdicts.jsonl, with the judge's raw answers",
  },
  {
    titulo: "Label by hand",
    diz: "Label a sample yourself, blind, to measure how wrong the judge is. Without a gold set the judge's error rate is an assumption, and the correction cannot be applied.",
    tela: { to: "/annotate", label: "Open Label" },
    deixa: "data/annotations.jsonl · κ, α, confusion matrix",
  },
  {
    titulo: "Analyze",
    diz: "The statistical cut: hierarchical bootstrap over cases and judges, the judge-error correction, and the decision. Reads the disk only — no GPU, no API, free, months later.",
    comando:
      "uv run delphi analyze --run runs/<id> --preregistration preregistro.yaml",
    deixa: "report.json · the Runs screen renders it",
    tela: { to: "/runs", label: "Open Runs" },
  },
];

/**
 * O ensaio, e ele vem depois da sequência de propósito.
 *
 * Antes dela, `--quick` lê como atalho para pular etapas. Depois, lê como o que
 * é: o mesmo caminho inteiro por uma fração do custo, e o resultado marcado de
 * forma que a análise **recusa** produzir tabela de artigo com ele.
 */
export const ENSAIO = {
  titulo: "Rehearse before it costs",
  diz: "Run the whole path at a fraction of the cost. The run comes out marked as quick mode, and the analysis refuses to produce a paper table from it — on purpose.",
  comando: "uv run delphi generate --profile profiles/my-study --quick",
};

export const DEMONSTRACAO = {
  titulo: "No judge key yet?",
  diz: "Four synthetic runs, covering the four states the screens know how to draw: a strong effect, an inconclusive one, one with no analysis, one in quick mode. The texts are made up; the report comes out of the real `analyze`, so the intervals and the confusion matrix are production arithmetic.",
  comando: "uv run python scripts/demo_run.py",
};

/**
 * O roteamento é um estudo SEPARADO sobre um run congelado, e por isso não
 * entra na sequência acima. Quem só quer ver o roteador decidindo tem o Relay;
 * quem vai publicar a curva precisa dos três comandos, nesta ordem.
 */
export const ROTEAMENTO = [
  {
    comando: "uv run delphi label  --run <id> --profile <p>",
    diz: "Sufficiency, message by message and model by model.",
    custo: "api" as const,
  },
  {
    comando: "uv run delphi remote --run <id> --profile <p>",
    diz: "Answers from the remote target, so there is something to compare against.",
    custo: "api" as const,
  },
  {
    comando: "uv run delphi route  --run <id> --profile <p>",
    diz: "Sweeps the escalation budget and writes the curve. Reads the disk only.",
  },
];

/**
 * O que fica no disco, e por que a divisão é ESTRUTURAL.
 *
 * Publicar é copiar a raiz. `data/` nunca sai, porque carrega texto derivado do
 * seu dataset — e a API de leitura respeita a mesma regra, servindo só contagens
 * de dentro de `data/`.
 */
export const DISCO = [
  {
    caminho: "manifest.json",
    diz: "GGUF hashes, rubric, jurors, git SHA, platform",
    publicavel: true,
  },
  {
    caminho: "report.json",
    diz: "the numbers, always recomputable",
    publicavel: true,
  },
  {
    caminho: "data/cases.jsonl",
    diz: "the battery, copied — not referenced",
    publicavel: false,
  },
  {
    caminho: "data/samples.jsonl",
    diz: "n generations per (case, model)",
    publicavel: false,
  },
  {
    caminho: "data/verdicts.jsonl",
    diz: "the verdicts, with the judge's raw answers",
    publicavel: false,
  },
  {
    caminho: "data/annotations.jsonl",
    diz: "your labels",
    publicavel: false,
  },
];
