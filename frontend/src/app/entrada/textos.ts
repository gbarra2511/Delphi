/**
 * Os dois idiomas da tela de entrada.
 *
 * **Escopo: esta tela.** A plataforma é em inglês por decisão anterior — sem
 * camada de i18n, sem dicionário de chaves —, e construir uma aqui para o resto
 * seria refazer aquela decisão de lado. A entrada é a porta, e uma porta pode
 * falar as duas línguas sem que a casa inteira fale.
 *
 * A costura é real e vale dizer: quem escolhe português aqui entra num
 * aplicativo em inglês. A escolha persiste, então ela também não se perde — só
 * não se propaga.
 */

export type Idioma = "en" | "pt";

export const TEXTOS = {
  en: {
    entrar: "Enter",
    /** O rótulo é o idioma de DESTINO, não o atual. Ver `Controles`. */
    idioma: "PT",
    idiomaTitulo: "Mudar para português",
    tema: (escuro: boolean) => (escuro ? "Light" : "Dark"),
    /** Uma linha, e ela é a tese. Nada de manchete de marketing. */
    tese: "Which of these models is better — and how much you can believe it.",
    /**
     * A legenda do campo de pontos. Sem ela a cúpula é textura; com ela é a
     * distribuição — e a diferença entre as duas é o produto inteiro.
     */
    cupula: "2000 hierarchical bootstrap resamples of the win rate",
    jurados: "Jurors from four distinct families · local candidates",
    semAssento: "runs the candidates, so it cannot judge",
  },
  pt: {
    entrar: "Entrar",
    idioma: "EN",
    idiomaTitulo: "Switch to English",
    tema: (escuro: boolean) => (escuro ? "Claro" : "Escuro"),
    tese: "Qual destes modelos é melhor — e o quanto dá para acreditar nisso.",
    cupula: "2000 reamostragens da taxa de vitória, por bootstrap hierárquico",
    jurados: "Jurados de quatro famílias distintas · candidatos locais",
    semAssento: "roda os candidatos, então não pode julgar",
  },
} as const satisfies Record<Idioma, Record<string, unknown>>;
