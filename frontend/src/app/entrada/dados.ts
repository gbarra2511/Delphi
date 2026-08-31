import type { Dicionario } from "../../shared/i18n";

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
 * A união é o que faz `textos.ts` ter de falar de todas nos dois idiomas: um
 * `Record<Tela, …>` incompleto é erro de compilação. Antes disso a garantia era
 * um teste, e um teste só reclama depois — o compilador reclama na hora.
 *
 * **As chaves não seguiram a renomeação da barra, e é de propósito.** `Runs`
 * passou a se chamar "Study" na navegação e `Relay` passou a se chamar
 * "Routing"; aqui os identificadores continuam `Runs` e `Relay` porque eles
 * casam com a ROTA — é assim que o teste de arquitetura une a barra à vitrine, e
 * rota não muda de nome nem de idioma. O rótulo visível vem do dicionário.
 */
export type Tela =
  | "Models"
  | "Runs"
  | "Label"
  | "Routing"
  | "Arena"
  | "Relay"
  | "Aptitude"
  | "Conversations"
  | "Assets";

export type ItemDaNav = { label: Tela; active?: boolean };

/**
 * Da chave da tela para o NOME que o aplicativo dá a ela.
 *
 * As duas coisas existem porque são diferentes: `Tela` é identificador — casa
 * com a rota e com o teste que une a barra à vitrine — e o nome é texto, que
 * muda de idioma. Um mapa explícito é mais barato que qualquer normalização
 * automática, e falha na compilação se uma tela nova aparecer sem rótulo.
 *
 * **Ele subiu de `AppPreview` para cá porque passou a ter dois consumidores.**
 * Os cards de `Features` imprimiam a CHAVE como título — `Runs`, `Relay` — e
 * isso era só uma inconsistência de idioma enquanto os nomes coincidiam. Parou
 * de ser: a barra passou a dizer "Study" e "Routing" onde as chaves dizem `Runs`
 * e `Relay`, e um card intitulado "Relay" anunciaria, para quem ainda não
 * entrou, uma tela que não se chama assim em lugar nenhum do produto.
 *
 * **O valor é uma FUNÇÃO e não uma chave de `nav`, por causa de uma colisão.**
 * `nav.relay` e `nav.routing` dizem os dois "Routing" desde que os dois itens de
 * navegação viraram um só — o que é certo na barra e seria absurdo aqui, onde
 * `Relay` e `Routing` são dois cards lado a lado. A curva de escalonamento tem nome
 * próprio no dicionário, e é ele que a nomeia.
 */
export const TITULO_DA_TELA: Record<Tela, (d: Dicionario) => string> = {
  Models: (d) => d.nav.models,
  Runs: (d) => d.nav.runs,
  Label: (d) => d.nav.label,
  Routing: (d) => d.routing.curvaDeEscalonamento,
  Arena: (d) => d.nav.arena,
  Relay: (d) => d.nav.relay,
  Aptitude: (d) => d.nav.aptidao,
  Conversations: (d) => d.nav.conversas,
  Assets: (d) => d.nav.ativos,
};

/**
 * A navegação da plataforma, como ela aparece na miniatura.
 *
 * **É uma LISTA PLANA de cinco, porque a barra real virou isso.** Eram dois
 * grupos de oito, e a razão de eles saírem está em `AppSidebar`: a divisão
 * anunciava o que o sistema TEM, e cinco dos oito itens não passavam no teste de
 * alguém entender o que são. As três telas que saíram da barra continuam
 * anunciadas nos cards abaixo — ver `TELAS` —, porque sumir da navegação não é
 * sumir do produto, e a vitrine existe para dizer o que há.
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
export const NAV_DO_APP: ItemDaNav[] = [
  { label: "Models" },
  { label: "Arena" },
  // `Relay` é a chave da rota `/routing`, que a barra rotula "Routing". A tela
  // `Routing` — a curva de escalonamento — não está na barra: ela desceu para
  // `/routing/curve` e continua nos cards.
  { label: "Relay" },
  { label: "Runs", active: true },
  { label: "Label" },
];

/**
 * A ordem em que os cards saem: os cinco da barra primeiro, depois as quatro
 * telas que se alcançam de dentro de uma delas.
 *
 * **A lista deixou de ser derivada de `NAV_DO_APP`, e a razão mudou junto com a
 * barra.** Ela era um `flatMap` sobre os grupos, com o argumento de que assim
 * adicionar tela na barra a faria aparecer nos cards sem um segundo lugar. Isso
 * valia enquanto barra e catálogo de telas eram a mesma lista. Agora não são:
 * `/probe`, `/conversations` e `/assets` existem e não estão na barra, e derivar
 * daqui as apagaria da vitrine — que é exatamente o erro que o teste
 * `test_the_landing_shows_every_screen_of_the_platform` foi escrito para pegar,
 * só que na direção contrária.
 *
 * A ordem é informação: ela conta que as quatro últimas são degraus dentro das
 * cinco primeiras.
 */
export const TELAS: Tela[] = [
  "Models",
  "Arena",
  "Relay",
  "Runs",
  "Label",
  "Routing",
  "Aptitude",
  "Conversations",
  "Assets",
];

/**
 * Configuração fica fora dos grupos, e em PRETO — igual à barra real.
 *
 * É o único destino que a plataforma exige antes de tudo: sem modelo
 * configurado, nada nas outras telas funciona. Desenhar isso na miniatura conta
 * a ordem de uso sem uma frase de instrução.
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
