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
 * As telas que a página inicial anuncia, como TIPO e não como string.
 *
 * A união é o que faz `textos.ts` ter de falar das seis nos dois idiomas: um
 * `Record<Tela, …>` incompleto é erro de compilação. Antes disso a garantia era
 * um teste, e um teste só reclama depois — o compilador reclama na hora.
 */
export type Tela =
  | "Runs"
  | "Label"
  | "Routing"
  | "Arena"
  | "Relay"
  | "Bench"
  | "Conversations"
  | "Assets";

export type ItemDaNav = { label: Tela; active?: boolean };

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
 * **A linha de dica por item saiu.** Ela existia porque a miniatura era o único
 * lugar que explicava as telas; com os cards mais abaixo dizendo o que cada uma
 * garante, a dica aqui virou a mesma informação dita duas vezes — e a barra real
 * não tem dica nenhuma, então a miniatura estava também mentindo sobre ela.
 *
 * **Os rótulos são TRADUZIDOS, e antes não eram.** O comentário aqui dizia que
 * eles ficavam em inglês "porque a miniatura é o retrato do aplicativo, e o
 * aplicativo é em inglês". Essa razão expirou quando a plataforma passou a falar
 * os dois idiomas: com a página em português, a miniatura mostrava `STUDY` e
 * `Runs` enquanto a barra real, a dois cliques de distância, mostrava `ESTUDO` e
 * `Rodadas`. O retrato passou a mentir ao contrário.
 *
 * O `label` continua sendo a chave (`Tela`), e a tradução acontece na
 * renderização — ver `AppPreview`. A chave é identificador; o rótulo é texto.
 */
export const NAV_DO_APP: { grupo: string; itens: ItemDaNav[] }[] = [
  {
    grupo: "Study",
    itens: [
      { label: "Runs", active: true },
      { label: "Label" },
      { label: "Routing" },
    ],
  },
  {
    grupo: "Explore",
    itens: [
      { label: "Arena" },
      { label: "Relay" },
      { label: "Bench" },
      { label: "Conversations" },
      { label: "Assets" },
    ],
  },
];

/** A ordem em que os cards saem — a mesma da barra, achatada. Uma lista só, para
 *  que adicionar tela na barra a faça aparecer nos cards sem um segundo lugar. */
export const TELAS: Tela[] = NAV_DO_APP.flatMap((g) =>
  g.itens.map((i) => i.label)
);

/**
 * Configuração fica fora dos grupos, e em PRETO — igual à barra real.
 *
 * É o único destino que a plataforma exige antes de tudo: sem modelo
 * configurado, nada nas outras seis telas funciona. Desenhar isso na miniatura
 * conta a ordem de uso sem uma frase de instrução.
 */
export const CONFIGURACAO_DO_APP = { label: "Settings" };

/**
 * Os assentos do júri — e o Ollama ocupa um.
 *
 * ## A versão anterior AFIRMAVA algo falso
 *
 * O Ollama vinha com `seat: false`, e a legenda dizia "roda os candidatos, então
 * não pode julgar". Isso é verdade para o caso DESENHADO — candidatos Qwen,
 * jurado Qwen — e falso como REGRA: a lei do painel é sobre **família**, não
 * sobre local versus remoto. Um Llama local julgando candidatos Qwen a satisfaz
 * por inteiro.
 *
 * E deixou de ser simplificação e virou contradição: `delphi/familias.py`
 * codifica a lei pela família, `build_backend("ollama", model=…)` monta o assento
 * local, e a sala do júri já rodou com dois modelos locais. A plataforma faz o
 * que esta tela dizia ser impossível.
 *
 * ## O custo era na pior direção
 *
 * A legenda desencorajava o ÚNICO caminho que permite um estudo completo sem
 * cartão de crédito — o que importa mais numa ferramenta local e de código
 * aberto, onde a maioria de quem baixa não tem credencial de provedor nenhum.
 *
 * O que continua verdade, e é o que a legenda diz agora: um jurado da mesma
 * família dos candidatos tem erro correlacionado com quem ele avalia. Isso vale
 * para local e para remoto igualmente, e quem recusa o painel é
 * `familias.painel_se_sustenta` — não uma tabela desenhada.
 */
export const PROVEDORES = [
  { name: "Anthropic", seat: true },
  { name: "OpenAI", seat: true },
  { name: "Google", seat: true },
  { name: "Mistral", seat: true },
  { name: "Ollama", seat: true },
];
