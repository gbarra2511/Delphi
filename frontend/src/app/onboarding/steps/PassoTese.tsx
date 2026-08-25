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
    nome: "Gerar",
    texto: "os dois modelos respondem a mesma bateria de casos",
    custo: "custa GPU e tempo",
    onde: "linha de comando",
    icon: TerminalIcon,
  },
  {
    n: 2,
    nome: "Julgar",
    texto: "um júri de LLMs compara as respostas, aos pares",
    custo: "custa dinheiro de API",
    onde: "linha de comando",
    icon: JudgeIcon,
  },
  {
    n: 3,
    nome: "Anotar",
    texto: "você rotula uma amostra à mão, sem saber qual modelo é qual",
    custo: "custa a sua hora",
    onde: "aqui na tela",
    icon: AnnotateIcon,
  },
  {
    n: 4,
    nome: "Analisar",
    texto: "sai o número, com intervalo e corrigido pelo erro do juiz",
    custo: "não custa nada",
    onde: "linha de comando",
    icon: RunsIcon,
  },
];

export function PassoTese() {
  return (
    <div className="space-y-8">
      <header className="space-y-4">
        <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
          Passo 1 de 5
        </p>
        <h1 className="balance max-w-[20ch] text-3xl font-semibold leading-tight tracking-tight text-primary sm:text-4xl">
          Qual dos dois modelos é melhor — e o quanto dá para acreditar nisso
        </h1>
        <p className="max-w-[62ch] text-base leading-relaxed text-secondary">
          Ferramentas de avaliação devolvem um número. O Delphi devolve um
          número{" "}
          <strong className="font-semibold text-primary">
            com barra de erro
          </strong>{" "}
          — e mede o quanto o próprio juiz erra antes de acreditar nele.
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
            Uma ferramenta comum diz
          </p>
          <p className="mt-2 text-lg font-semibold tabular-nums text-tertiary">
            o modelo B ganhou 62%
          </p>
        </div>
        <div className="rounded-lg border border-default bg-card p-4">
          <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
            O Delphi diz
          </p>
          <p className="mt-2 text-lg font-semibold tabular-nums text-primary">
            62% [48–75]
          </p>
          <p className="mt-1 text-xs leading-snug text-secondary">
            corrigido por um juiz que concorda com humanos em 87% dos casos e
            prefere a primeira posição em 5% deles
          </p>
        </div>
      </div>

      <section className="space-y-4">
        <div className="space-y-1">
          <h2 className="text-lg font-semibold text-primary">
            Como isso acontece
          </h2>
          <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
            Quatro passos. Os dois primeiros produzem dado, o terceiro mede o
            instrumento, e o quarto junta tudo. São comandos separados porque os
            custos são diferentes — um comando único obrigaria a pagar os três
            para refazer o terceiro.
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
          Por que você vai rotular à mão
        </p>
        <p className="mt-1.5 max-w-[62ch] text-sm leading-relaxed text-accent-on">
          Quem julga no passo 2 é um LLM — e LLM erra, prefere resposta longa e
          prefere quem aparece primeiro. Sem o passo 3, o resultado do estudo é
          a opinião de um modelo sobre outro modelo, sem ninguém ter verificado
          se ela vale alguma coisa. Comparando o seu rótulo com o do juiz sai a
          taxa de erro dele, e o passo 4 corrige o resultado por ela.
        </p>
      </div>
    </div>
  );
}

export default PassoTese;
