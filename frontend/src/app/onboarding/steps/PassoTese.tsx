import {
  AnnotateIcon,
  JudgeIcon,
  RunsIcon,
  TerminalIcon,
} from "../../../shared/ui";

/**
 * Passo 1. A única tela do fluxo que não pede nada — ela explica.
 *
 * Vem antes de qualquer configuração de propósito: pedir para alguém escolher
 * dois modelos e uma chave de API antes de dizer para que serve é o que faz a
 * ferramenta parecer arbitrária. Primeiro o porquê, depois o quê.
 */

const CICLO = [
  {
    n: 1,
    nome: "Generate",
    texto: "both models answer the same battery of cases",
    custo: "custa GPU e tempo",
    onde: "command line",
    icon: TerminalIcon,
  },
  {
    n: 2,
    nome: "Judge",
    texto: "a jury of LLMs compares the answers, pair by pair",
    custo: "custa dinheiro de API",
    onde: "command line",
    icon: JudgeIcon,
  },
  {
    n: 3,
    nome: "Label",
    texto: "you label a sample by hand, not knowing which model is which",
    custo: "custa a sua hora",
    onde: "here in the app",
    icon: AnnotateIcon,
  },
  {
    n: 4,
    nome: "Analyze",
    texto: "out comes the number, with an interval, corrected for judge error",
    custo: "costs nothing",
    onde: "command line",
    icon: RunsIcon,
  },
];

export function PassoTese() {
  return (
    <div className="space-y-8">
      <header className="space-y-4">
        <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
          Step 1 of 5
        </p>
        <h1 className="balance max-w-[20ch] text-3xl font-semibold leading-tight tracking-tight text-primary sm:text-4xl">
          Which of two models is better — and how much you can believe it
        </h1>
        <p className="max-w-[62ch] text-base leading-relaxed text-secondary">
          Evaluation tools hand back a number. Delphi hands back a number{" "}
          <strong className="font-semibold text-primary">
            with an error bar
          </strong>{" "}
          — and measures how wrong the judge itself is before believing it.
        </p>
      </header>

      {/*
        O contraste é o argumento inteiro da plataforma, e ele cabe em duas
        linhas. Deixá-lo para o final do onboarding seria enterrar a razão de
        a ferramenta existir embaixo da configuração dela.
      */}
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="rounded-lg border border-default bg-sunken p-4">
          <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
            A typical tool says
          </p>
          <p className="mt-2 text-lg font-semibold tabular-nums text-tertiary">
            model B won 62%
          </p>
        </div>
        <div className="rounded-lg border border-default bg-card p-4">
          <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
            Delphi says
          </p>
          <p className="mt-2 text-lg font-semibold tabular-nums text-primary">
            62% [48–75]
          </p>
          <p className="mt-1 text-xs leading-snug text-secondary">
            corrected for a judge that agrees with humans on 87% of cases and
            favours the first position on 5% of them
          </p>
        </div>
      </div>

      <section className="space-y-4">
        <div className="space-y-1">
          <h2 className="text-lg font-semibold text-primary">
            How that happens
          </h2>
          <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
            Four steps. The first two produce data, the third measures the
            instrument, and the fourth puts it together. They are separate
            commands because their costs differ — a single command would force
            you to pay for all three just to redo the third.
          </p>
        </div>

        <ol className="space-y-2">
          {CICLO.map((c) => {
            const Icon = c.icon;
            return (
              <li
                key={c.n}
                className="flex items-start gap-3 rounded-lg border border-default bg-card p-3.5"
              >
                <span
                  className="mt-px grid h-6 w-6 flex-none place-items-center rounded-full bg-action text-2xs font-bold tabular-nums text-action-fg"
                  aria-hidden="true"
                >
                  {c.n}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-semibold text-primary">
                    {c.nome}
                  </span>
                  <span className="block text-sm leading-snug text-secondary">
                    {c.texto}
                  </span>
                  <span className="mt-1 block text-2xs text-tertiary">
                    {c.custo} · {c.onde}
                  </span>
                </span>
                <Icon size={16} className="mt-0.5 flex-none text-tertiary" />
              </li>
            );
          })}
        </ol>
      </section>

      {/*
        O passo 3 é o que mais confunde, porque parece trabalho manual
        opcional. Ele é o oposto, e explicar isso aqui — e não depois — é o
        que evita a pessoa pular a anotação e concluir que a plataforma é um
        chat com placar.
      */}
      <div className="rounded-lg border-l-[3px] border-l-accent border-default bg-accent-soft p-4">
        <p className="text-sm font-semibold text-accent-on">
          Why you will label by hand
        </p>
        <p className="mt-1.5 max-w-[62ch] text-sm leading-relaxed text-accent-on">
          What judges in step 2 is an LLM — and an LLM errs, prefers the longer
          answer, and prefers whoever comes first. Without step 3, the result of
          the study is one model&rsquo;s opinion about another model, with
          nobody having checked whether it is worth anything. Comparing your
          label against the judge&rsquo;s gives its error rate, and step 4
          corrects the result by it.
        </p>
      </div>
    </div>
  );
}

export default PassoTese;
