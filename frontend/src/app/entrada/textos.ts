import type { Tela } from "./dados";
import type { Idioma } from "../../shared/i18n";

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

/*
  `Idioma` vem de `shared/i18n` e não é declarado aqui.

  Eram dois tipos com o mesmo nome e o mesmo conteúdo, um por árvore — e dois
  tipos idênticos em lugares diferentes é o começo de dois tipos diferentes.
*/

/** O que cada card de feature diz. `saida` é o artefato — o que fica no disco
 *  depois, ou o que a tela promete e o que ela não promete. */
type Feature = { diz: string; saida: string };

export const TEXTOS = {
  en: {
    entrar: "Enter",
    /** "Step by step" e não "Docs": o que está do outro lado é uma sequência
     *  que se lê do início ao fim, e "Docs" prometeria uma referência. */
    docs: "Step by step",
    /** O rótulo é o idioma ATUAL. Ver a nota em `Controles`. */
    idioma: "EN",
    idiomaTitulo: "Mudar para português",
    tema: (escuro: boolean) => (escuro ? "Dark" : "Light"),
    temaTitulo: (escuro: boolean): string =>
      escuro ? "Switch to the light theme" : "Switch to the dark theme",
    /**
     * Uma linha, e ela é a tese. Nada de manchete de marketing.
     *
     * Era "Which of these models is better — and how much you can believe it."
     * Boa frase, e descrevia um INSTRUMENTO: você aponta, ele mede, acabou.
     *
     * A tese é um CICLO. As três orações são as três voltas dele — qual ganha,
     * onde perde, e o que fazer com isso —, e é a terceira que separa o Delphi
     * de uma ferramenta de teste: a medida VOLTA para o modelo.
     *
     * A honestidade não se perde no corte: ela desceu para a legenda da cúpula,
     * que é onde o intervalo é desenhado em vez de prometido.
     */
    tese: "Which model is better, where it fails, and what to do about it.",
    /**
     * A legenda do campo de pontos. Sem ela a cúpula é textura; com ela é a
     * distribuição — e a diferença entre as duas é o produto inteiro.
     */
    cupula: "2000 hierarchical bootstrap resamples of the win rate",
    jurados: "Jurors from four distinct families · local candidates",
    regraDoAssento:
      "any of them can hold a seat — what a jury refuses is two jurors of the same family, or a juror from the family of a candidate",
    /**
     * O MOCK espelha o relatório de verdade, e ele mudou.
     *
     * Ele mostrava a taxa de vitória como manchete, com o intervalo ao lado e um
     * selo "decisive". Era o layout anterior — e uma vitrine que anuncia uma tela
     * que a plataforma não tem mais promete errado logo na porta.
     *
     * O relatório abre com a DECISÃO em uma frase, e as trinta medições ficam
     * recolhidas. O mock passa a abrir igual.
     *
     * E estava tudo cravado em inglês dentro de uma página que fala os dois
     * idiomas — "WIN RATE", "decisive", "publishable" apareciam assim no modo
     * português.
     */
    mock: {
      estudo: "Study",
      decisao: "qwen3-4b-aug is better.",
      fracao: "Wins in 3 out of every 5 conversations.",
      selo: "decisive",
      ondeGanha: "Where it wins",
      ondePerde: "Where it loses",
      comoFoiMedido: "How this was measured",
      categorias: {
        agendamento: "scheduling",
        objecoes: "objections",
        recusa: "out-of-scope refusal",
        preco: "price",
      },
    },
    telas: "What each screen is for",
    /**
     * O texto dos cards, e ele é o MÉTODO — não o rótulo outra vez.
     *
     * Cada card diz o que a tela garante que um script caseiro não garante, e
     * termina no artefato. A barra lateral da miniatura carregava uma linha de
     * dica por item e ela saiu: com os cards aqui, a dica lá era a mesma
     * informação dita duas vezes, e a barra real não tem dica nenhuma.
     */
    features: {
      /*
       * Models ganhou card porque ganhou lugar na barra: ela morava em
       * `/config/models`, onde o endereço afirmava que escolher o modelo é
       * ajuste de preferência. É o primeiro trabalho da plataforma, e a vitrine
       * que não o anuncia deixa a primeira visita começar procurando.
       */
      Models: {
        diz: "The two seats of the comparison. Each model needs a .gguf on disk, because the fingerprint of that file is what lets someone else re-run the same study and get the same numbers.",
        saida: "models.yaml · sha256 per seat",
      },
      Runs: {
        diz: "Every number ships with its interval. The bootstrap resamples cases and judges, so the bar counts both sources of error instead of one.",
        saida: "report.md · decision.json",
      },
      Label: {
        diz: "Label a sample by hand and the judge's own error rate stops being an assumption: it gets measured, and then corrected for.",
        saida: "κ · confusion matrix",
      },
      Routing: {
        diz: "How much traffic the local model can keep before quality moves — read against the baseline of escalating at the same rate, at random.",
        saida: "deferral.json",
      },
      Arena: {
        diz: "Both models on one prompt, blind, with the order swapped. A preference for whichever answer came first cannot become the result.",
        saida: "A/B · position swap",
      },
      Relay: {
        diz: "The router deciding turn by turn, in the open: score, threshold, escalate or not — with the context carried across the handoff.",
        saida: "local ⇄ remote",
      },
      Aptitude: {
        diz: "Three questions about a local model: does it answer, does it make a tool call, and does it produce the verdict schema. Strict on the last one — a model that almost produces it abstains in bulk in the batch.",
        saida: "candidate · juror",
      },
      Conversations: {
        diz: "Every Arena and Routing conversation, kept. Reopen one, read the turns, and see the score that decided each handoff — which is what makes moving the threshold cost nothing.",
        saida: "survives a refresh",
      },
      Assets: {
        diz: "The images the tools show, addressed by content. The digest is the identity, so run N can prove it showed the same photo as run M.",
        saida: "sha256 = identity",
      },
    },
    autoria: "Gustavo Felizardo · 2026",
    /*
      "A measurement instrument, not a leaderboard."

      A segunda metade continua verdadeira e a primeira era o enquadramento que
      a plataforma deixou para trás — instrumento tem fim natural na medida, e
      aqui a medida alimenta a volta seguinte.

      "Oráculo" não é enfeite: é o nome do produto, e o que um oráculo faz é
      RESPONDER. Um ranking ordena e não responde nada.
    */
    rodape: "An oracle answers. It does not rank.",
  },
  pt: {
    entrar: "Entrar",
    docs: "Passo a passo",
    idioma: "PT",
    idiomaTitulo: "Switch to English",
    tema: (escuro: boolean) => (escuro ? "Escuro" : "Claro"),
    temaTitulo: (escuro: boolean): string =>
      escuro ? "Mudar para o tema claro" : "Mudar para o tema escuro",
    tese: "Qual modelo é melhor, onde ele falha, e o que fazer com isso.",
    cupula: "2000 reamostragens da taxa de vitória, por bootstrap hierárquico",
    jurados: "Jurados de quatro famílias distintas · candidatos locais",
    regraDoAssento:
      "qualquer um deles pode ocupar assento — o que o júri recusa é dois jurados da mesma família, ou um jurado da família de um candidato",
    mock: {
      estudo: "Estudo",
      decisao: "qwen3-4b-aug é melhor.",
      fracao: "Vence em 3 de cada 5 conversas.",
      selo: "decisivo",
      ondeGanha: "Onde ganha",
      ondePerde: "Onde perde",
      comoFoiMedido: "Como isso foi medido",
      categorias: {
        agendamento: "agendamento",
        objecoes: "objeções",
        recusa: "recusa fora do escopo",
        preco: "preço",
      },
    },
    telas: "Para que serve cada tela",
    features: {
      Models: {
        diz: "Os dois assentos da comparação. Cada modelo precisa de um .gguf no disco, porque é a impressão digital desse arquivo que permite a outra pessoa refazer o mesmo estudo e chegar aos mesmos números.",
        saida: "models.yaml · sha256 por assento",
      },
      Runs: {
        diz: "Todo número sai com o intervalo dele. O bootstrap reamostra casos e juízes, então a barra conta as duas fontes de erro em vez de uma.",
        saida: "report.md · decision.json",
      },
      Label: {
        diz: "Rotule uma amostra à mão e o erro do próprio juiz deixa de ser suposição: passa a ser medido, e depois descontado.",
        saida: "κ · matriz de confusão",
      },
      Routing: {
        diz: "Quanto do tráfego o modelo local aguenta antes de a qualidade mexer — lido contra a linha de base de escalar na mesma taxa, ao acaso.",
        saida: "deferral.json",
      },
      Arena: {
        diz: "Os dois modelos num prompt, às cegas, com a ordem trocada. Preferir a resposta que veio primeiro não pode virar o resultado.",
        saida: "A/B · troca de posição",
      },
      Relay: {
        diz: "O roteador decidindo turno a turno, à vista: nota, limiar, escalar ou não — com o contexto atravessando a passagem de bastão.",
        saida: "local ⇄ remoto",
      },
      Aptitude: {
        diz: "Três perguntas sobre um modelo local: ele responde, ele faz tool call, e ele produz o schema de veredito. Estrita na última — um modelo que quase produz se abstém em massa no lote.",
        saida: "candidato · jurado",
      },
      Conversations: {
        diz: "Toda conversa de Arena e de Roteamento, guardada. Reabra uma, leia os turnos, e veja a nota que decidiu cada passagem — é ela que faz mover o limiar não custar nada.",
        saida: "sobrevive ao F5",
      },
      Assets: {
        diz: "As imagens que as ferramentas mostram, endereçadas por conteúdo. O digest é a identidade, então a rodada N pode provar que mostrou a mesma foto que a M.",
        saida: "sha256 = identidade",
      },
    },
    autoria: "Gustavo Felizardo · 2026",
    rodape: "Um oráculo responde. Não classifica.",
  },
} as const satisfies Record<
  Idioma,
  { features: Record<Tela, Feature> } & Record<string, unknown>
>;
