/**
 * O conteúdo da tela inicial, separado da composição.
 *
 * Números de EXEMPLO, e a tela diz isso: eles vêm da rodada de demonstração e
 * não de uma medição sua. Inventar números sem marcá-los como exemplo, numa
 * plataforma cujo argumento inteiro é "não acredite sem barra de erro", seria a
 * contradição mais barata possível.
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

/** O intervalo do desfecho primário, observado e corrigido. */
export const DESFECHO = {
  ponto: 0.642,
  baixo: 0.581,
  alto: 0.703,
  n: 240,
  confianca: 0.95,
  corrigido: { ponto: 0.617, baixo: 0.542, alto: 0.691 },
};

export type Etapa = {
  num: string;
  name: string;
  hint: string;
  cmd: string;
  state: "done" | "next" | "todo";
};

/**
 * As quatro etapas, com o estado da rodada de exemplo.
 *
 * A numeração é justificada: a ordem é informação — `judge` sem `generate` não
 * tem o que julgar, e `analyze` sem `annotate` não tem por que corrigir.
 */
export const ETAPAS: Etapa[] = [
  {
    num: "01",
    name: "Gerar",
    hint: "cada modelo responde à mesma bateria de casos, na sua máquina",
    cmd: "delphi generate",
    state: "done",
  },
  {
    num: "02",
    name: "Julgar",
    hint: "um júri de outras famílias vota em cada par, nas duas ordens",
    cmd: "delphi judge",
    state: "done",
  },
  {
    num: "03",
    name: "Rotular",
    hint: "você rotula uma amostra às cegas, para medir o quanto o juiz erra",
    cmd: "abra a aba Label",
    state: "next",
  },
  {
    num: "04",
    name: "Analisar",
    hint: "o ranking corrigido pelo erro do juiz, com intervalo por bootstrap",
    cmd: "delphi analyze",
    state: "todo",
  },
];

/** Seções da própria página. Âncoras, não rotas. */
export const SECOES = [
  { label: "Resultado", href: "#resultado" },
  { label: "Método", href: "#metodo" },
  { label: "Etapas", href: "#etapas" },
  { label: "Marca", href: "#marca" },
];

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
 * `seat: false` no Ollama é o ponto: ele roda os CANDIDATOS, e por isso não pode
 * julgar. Um jurado da mesma família dos candidatos teria erro correlacionado
 * com quem ele avalia — a regra do §6.2, desenhada como um ponto vazio.
 */
export const PROVEDORES = [
  { name: "Anthropic", seat: true },
  { name: "OpenAI", seat: true },
  { name: "Google", seat: true },
  { name: "Mistral", seat: true },
  { name: "Ollama", seat: false },
];

/** A saúde do juiz, do exemplo. É o que autoriza a correção. */
export const SAUDE = [
  {
    label: "Concordância com humanos",
    value: "87%",
    hint: "em 60 pares rotulados às cegas — a medida que autoriza a correção.",
  },
  {
    label: "Viés de posição",
    value: "5%",
    hint: "preferência pela primeira resposta, julgando cada par nas duas ordens.",
  },
  {
    label: "Pares julgados",
    value: "240",
    hint: "4 modelos, todos os pares, cada um nas duas ordens.",
  },
];

/** Proveniência: o que o manifesto guarda, lido do disco. */
export const PROVENIENCIA = [
  { label: "Rodada", value: "2026-08-25T09-14-02" },
  { label: "Bateria", value: "efeito-forte · 30 casos" },
  { label: "Assentos do júri", value: "4 famílias distintas" },
  { label: "Confiança", value: "95% · 2000 reamostragens" },
];

/** Tamanhos da folha de marca. O menor é o teste: 16px é o favicon. */
export const TAMANHOS_DA_MARCA = [88, 40, 24, 16];
