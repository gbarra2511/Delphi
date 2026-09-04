/**
 * O idioma da plataforma inteira.
 *
 * ## Uma decisão revertida, e vale registrar por quê
 *
 * A plataforma foi para inglês por escolha explícita, e o seletor PT/EN da tela
 * de entrada tinha escopo declarado de UMA tela — a costura estava anotada:
 * "quem escolhe português aqui entra num aplicativo em inglês. A escolha
 * persiste, então ela também não se perde — só não se propaga".
 *
 * Isso era honesto na documentação e desonesto na tela. Um botão que diz PT e
 * não muda a língua do que vem depois é um controle que mente, e ninguém lê o
 * comentário antes de clicar. Ou o seletor sai, ou ele funciona. Funciona.
 *
 * ## Por que o dicionário e não uma biblioteca
 *
 * Duas línguas, sem plural complexo, sem formatação de data por locale (as
 * datas saem de `format.ts`, que usa `Intl`), sem carregamento sob demanda —
 * o bundle roda em localhost. Uma biblioteca de i18n traria um runtime, um
 * formato de arquivo e uma camada de chaves em string; o custo é maior que o
 * problema.
 *
 * O que uma biblioteca daria e que eu quero é a garantia de COBERTURA: chave
 * que existe num idioma e não no outro. Isso aqui vem do compilador — ver
 * `dicionario.ts`.
 */

export type Idioma = "en" | "pt";

export const CHAVE_DO_IDIOMA = "delphi:idioma";

/** Sem preferência salva, acompanha o idioma do navegador. Artefatos e comandos
 * continuam em inglês; a interface começa na língua da pessoa. */
export function lerIdioma(): Idioma {
  try {
    const salvo = window.localStorage.getItem(CHAVE_DO_IDIOMA);
    if (salvo === "pt" || salvo === "en") return salvo;
    return window.navigator.language.toLowerCase().startsWith("pt")
      ? "pt"
      : "en";
  } catch {
    return "en";
  }
}

/**
 * Persiste e escreve `lang` no documento.
 *
 * O `lang` não é detalhe: é o que faz leitor de tela trocar de voz, o navegador
 * oferecer a tradução certa e a hifenização acontecer com as regras da língua
 * certa. Um documento inteiro em português declarado como `en` é lido com
 * pronúncia inglesa, palavra por palavra.
 */
export function aplicarIdioma(idioma: Idioma): void {
  document.documentElement.lang = idioma === "pt" ? "pt-BR" : "en";
  try {
    window.localStorage.setItem(CHAVE_DO_IDIOMA, idioma);
  } catch {
    /* modo privado bloqueia a escrita: a tela funciona, só não lembra */
  }
}
