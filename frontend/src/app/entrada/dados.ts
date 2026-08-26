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

/**
 * A navegação da plataforma, como ela aparece na miniatura.
 *
 * As dicas existem AQUI e não na barra real: na barra elas viraram um muro de
 * dezoito linhas de cinza claro competindo com o conteúdo. Numa miniatura de
 * apresentação elas são o que explica para que cada tela serve.
 */
export const NAV_DO_APP = [
  { label: "Runs", hint: "resultados com barra de erro", active: true },
  {
    label: "Label",
    hint: "rotular à mão para medir o erro do juiz",
    active: false,
  },
  { label: "Relay", hint: "o roteador decidindo turno a turno", active: false },
  { label: "Arena", hint: "conversar com os dois modelos", active: false },
  { label: "Settings", hint: "modelos, juiz, ferramentas", active: false },
];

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
