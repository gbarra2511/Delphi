/**
 * O conteúdo da tela de entrada, separado da composição.
 *
 * Números de EXEMPLO: eles vêm da rodada de demonstração e não de uma medição
 * sua. Inventar números sem que a tela deixe isso claro, numa plataforma cujo
 * argumento inteiro é "não acredite sem barra de erro", seria a contradição mais
 * barata possível.
 */

export type ModeloDoCampo = {
  seat: string;
  name: string;
  ponto: number;
  baixo: number;
  alto: number;
};

/** O campo do exemplo: quatro modelos, todos os pares, nas duas ordens. */
export const RANKING: ModeloDoCampo[] = [
  { seat: "a", name: "qwen3-4b-aug", ponto: 0.617, baixo: 0.542, alto: 0.691 },
  { seat: "b", name: "qwen3-4b-base", ponto: 0.524, baixo: 0.45, alto: 0.598 },
  { seat: "c", name: "llama-3.1-8b", ponto: 0.471, baixo: 0.398, alto: 0.545 },
  { seat: "d", name: "mistral-7b", ponto: 0.388, baixo: 0.316, alto: 0.461 },
];

/** O desfecho primário, observado e corrigido pelo erro do juiz. */
export const DESFECHO = {
  ponto: 0.642,
  baixo: 0.581,
  alto: 0.703,
  n: 240,
  confianca: 0.95,
  corrigido: { ponto: 0.617, baixo: 0.542, alto: 0.691 },
};

export type ItemDaNav = { label: string; hint: string; active?: boolean };

/**
 * A navegação da plataforma, como ela aparece na miniatura.
 *
 * **São as sete telas, e antes eram cinco.** Faltavam `Routing` e `Bench` — as
 * duas que ninguém adivinha que existem —, e uma vitrine que esconde duas das
 * sete features anuncia menos produto do que há.
 *
 * Os GRUPOS vêm da barra real e são informação, não enfeite: `Study` é o que
 * produz número publicável, `Explore` é o que se olha sem publicar. Quem chega
 * aprende a divisão do método antes de entrar.
 *
 * As dicas existem AQUI e não na barra real: na barra elas viraram um muro de
 * dezoito linhas de cinza claro competindo com o conteúdo. Numa miniatura de
 * apresentação elas são o que explica para que cada tela serve.
 *
 * E ficam em INGLÊS mesmo quando a entrada está em português. A miniatura é o
 * retrato do aplicativo, e o aplicativo é em inglês — traduzir aqui prometeria
 * uma tela que não existe do outro lado do botão.
 */
export const NAV_DO_APP: { grupo: string; itens: ItemDaNav[] }[] = [
  {
    grupo: "Study",
    itens: [
      { label: "Runs", hint: "results, with the error bar", active: true },
      { label: "Label", hint: "hand-label to measure judge error" },
      { label: "Routing", hint: "the deferral curve over a frozen run" },
    ],
  },
  {
    grupo: "Explore",
    itens: [
      { label: "Arena", hint: "talk to both models, blind" },
      { label: "Relay", hint: "the router deciding turn by turn" },
      { label: "Bench", hint: "a quick batch — no jury, no swap" },
    ],
  },
];

/**
 * Configuração fica fora dos grupos, e em PRETO — igual à barra real.
 *
 * É o único destino que a plataforma exige antes de tudo: sem modelo
 * configurado, nada nas outras seis telas funciona. Desenhar isso na miniatura
 * conta a ordem de uso sem uma frase de instrução.
 */
export const CONFIGURACAO_DO_APP: ItemDaNav = {
  label: "Settings",
  hint: "models, judge, tools",
};

/**
 * Os assentos do júri.
 *
 * `seat: false` no Ollama é o ponto inteiro: ele roda os CANDIDATOS, e por isso
 * não pode julgar. Um jurado da mesma família dos candidatos teria erro
 * correlacionado com quem avalia — a regra do §6.2, desenhada como um ponto que
 * não foi preenchido.
 */
export const PROVEDORES = [
  { name: "Anthropic", seat: true },
  { name: "OpenAI", seat: true },
  { name: "Google", seat: true },
  { name: "Mistral", seat: true },
  { name: "Ollama", seat: false },
];
