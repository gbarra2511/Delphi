import type { Idioma } from "../../shared/i18n";

/**
 * A prosa do passo a passo, nos dois idiomas.
 *
 * ## Por que um dicionário desta tela e não o compartilhado
 *
 * Mesma razão da tela de entrada: aqui há quarenta frases de prosa longa que
 * nenhuma outra tela usa. O dicionário de `shared/i18n` existe para rótulo,
 * estado e mensagem — coisas curtas que reaparecem. Enfiar a explicação de sete
 * comandos nele faria um arquivo onde chave morta se esconde, e faria o
 * dicionário da aplicação carregar texto de documentação.
 *
 * ## A costura que importa: comando NÃO é prosa
 *
 * `passos.ts` guarda a ESTRUTURA — o comando, o custo, o artefato, o link para a
 * tela — e este arquivo guarda o que se lê. A separação não é organização: o
 * comando é identificador, `uv run delphi generate` não roda traduzido, e ter os
 * dois no mesmo objeto é o convite para alguém traduzir o comando junto na
 * próxima passada.
 */

type Passo = {
  titulo: string;
  diz: string;
  /** O que sobra depois. Nome de arquivo fica fora — ver a nota do módulo. */
  deixa?: string;
  ressalva?: string;
  /** Rótulo do botão que leva à tela onde o passo acontece. */
  telaLabel?: string;
};

/**
 * Os sete passos, como TIPO.
 *
 * Nasce aqui e não em `passos.ts` porque é a prosa que define quais passos
 * existem: um passo sem texto não tem o que mostrar. `passos.ts` importa.
 */
export type IdDoPasso =
  "ambiente" | "perfil" | "plano" | "gerar" | "julgar" | "rotular" | "analisar";

/**
 * ANOTADO como `Record<IdDoPasso, Passo>`, e não inferido.
 *
 * Inferido, cada passo fica com o tipo exato do que escreveram nele — um tem
 * `ressalva`, outro não —, e a união resultante não tem `ressalva` em lugar
 * nenhum: `texto.ressalva` deixa de compilar mesmo nos passos que a têm. A
 * anotação dá a todos a forma completa, com os campos opcionais opcionais, e
 * continua exigindo os sete: faltar um é erro de compilação.
 */
type Passos = Record<IdDoPasso, Passo>;

const PASSOS_EN: Passos = {
  ambiente: {
    titulo: "Get a model answering",
    diz: "Ollama running, and at least two models pulled — one per seat. Without this, nothing on the other screens works.",
    deixa: "Settings shows both seats standing",
    telaLabel: "Open the guided setup",
  },
  perfil: {
    titulo: "Copy the profile",
    diz: "A profile describes the whole study: the battery, the rubric, the jurors, the two candidates. Start from the reference one instead of writing it from scratch.",
  },
  plano: {
    titulo: "Write the analysis plan — before any result",
    diz: "The pre-registration fixes what counts as the primary outcome and what the null is. Written after seeing the numbers, it is not a plan: it is a description of the numbers you liked.",
    ressalva:
      "The commit is the point: it is the timestamp that says the plan came first.",
  },
  gerar: {
    titulo: "Generate",
    diz: "Every candidate answers every case in the battery, n times each. The battery is copied into the run, not referenced — so the run stays readable when the source moves.",
    ressalva:
      "This is the publishable path. For a clearly exploratory rehearsal, use `--allow-uncontaminated`; a case the model already saw measures memorization, not generalization.",
  },
  julgar: {
    titulo: "Judge",
    diz: "A Judge votes on every pair, in both orders. One configured key is enough; if you use a panel, choose distinct model families so their errors are less correlated.",
    telaLabel: "Open API keys",
  },
  rotular: {
    titulo: "Label by hand",
    diz: "Label a sample yourself, blind, to measure how wrong the judge is. Without a gold set the judge's error rate is an assumption, and the correction cannot be applied.",
    telaLabel: "Open Label",
  },
  analisar: {
    titulo: "Analyze",
    diz: "The statistical cut: hierarchical bootstrap over conversation clusters, cases and generations, plus gold-set resampling when available. Reads the disk only — no GPU or API.",
    // "Open Study", e não "Open Runs": o rótulo tem de casar com o que a barra
    // lateral diz, senão o passo manda abrir uma tela que não existe com esse
    // nome. `/runs` continua sendo `/runs` — o que mudou foi o nome, não a URL.
    telaLabel: "Open Study",
  },
};

const PASSOS_PT: Passos = {
  ambiente: {
    titulo: "Ponha um modelo respondendo",
    diz: "Ollama rodando, e pelo menos dois modelos baixados — um por assento. Sem isto, nada nas outras telas funciona.",
    deixa: "Configuração mostra os dois assentos de pé",
    telaLabel: "Abrir o preparo guiado",
  },
  perfil: {
    titulo: "Copie o perfil",
    diz: "O perfil descreve o estudo inteiro: a bateria, a rubrica, os jurados, os dois candidatos. Comece do de referência em vez de escrever um da estaca zero.",
  },
  plano: {
    titulo: "Escreva o plano de análise — antes de qualquer resultado",
    diz: "O pré-registro fixa o que conta como desfecho primário e qual é o nulo. Escrito depois de ver os números, não é plano: é a descrição dos números que você gostou.",
    ressalva:
      "O commit é o ponto: é o carimbo de tempo que diz que o plano veio primeiro.",
  },
  gerar: {
    titulo: "Gere",
    diz: "Cada candidato responde cada caso da bateria, n vezes. A bateria é copiada para dentro da rodada, não referenciada — assim a rodada continua legível quando a origem mudar de lugar.",
    ressalva:
      "Este é o caminho publicável. Para um ensaio explicitamente exploratório, use `--allow-uncontaminated`; um caso que o modelo já viu mede memorização, não generalização.",
  },
  julgar: {
    titulo: "Julgue",
    diz: "Um Judge vota em cada par, nas duas ordens. Uma chave configurada basta; se você usar um painel, escolha famílias de modelos distintas para reduzir erros correlacionados.",
    telaLabel: "Abrir as chaves de API",
  },
  rotular: {
    titulo: "Rotule à mão",
    diz: "Rotule uma amostra você mesmo, às cegas, para medir o quanto o juiz erra. Sem gold set, o erro do juiz é suposição, e a correção não pode ser aplicada.",
    telaLabel: "Abrir Rotular",
  },
  analisar: {
    titulo: "Analise",
    diz: "O corte estatístico: bootstrap hierárquico sobre clusters de conversa, casos e gerações, mais reamostragem do padrão-ouro quando disponível. Só lê o disco — sem GPU nem API.",
    telaLabel: "Abrir o Estudo",
  },
};

const EN = {
  eyebrow: "Step by step",
  titulo: "From nothing to a publishable table",
  descricao:
    "Seven steps, in this order — each one reads what the previous one wrote. Skipping one does not fail immediately: it produces a run the analysis refuses later.",

  secaoEstudo: "The study",
  secaoEstudoDiz: "The path that produces a number with an interval around it.",
  trilha:
    "Where runs actually stop: judged, with nobody having labelled them. Steps 6 and 7 are what turn a judged run into a number you can publish.",

  secaoEnsaio: "Before it costs",
  secaoEnsaioDiz: "Two ways to see the whole thing work without paying for it.",

  secaoRoteamento: "Routing — a separate study",
  secaoRoteamentoDiz:
    "Over a frozen run, and it does not belong in the sequence above. To simply watch the router decide, open Routing; to publish the curve, run these three, in this order.",

  secaoDisco: "What stays on disk",
  secaoDiscoDiz:
    "Publishing copies only the run root; the read API exposes only counts from `data/`. Judge and Remote operations still transmit the necessary prompt and responses to the provider you configured.",
  colunaArquivo: "File",
  colunaConteudo: "What it holds",
  colunaSai: "In published artifact",
  sai: "yes",
  naoSai: "no",

  custaApi: "costs API",
  custaApiTitulo: "This step calls the judge API, and every call is paid.",
  seguraGpu: "holds the GPU",
  seguraGpuTitulo:
    "This step runs the local models and holds the GPU for as long as it takes.",

  passos: PASSOS_EN,

  ensaio: {
    titulo: "See blockers and cost before running",
    diz: "`doctor` calls no model. It shows GPU generations, paid Judge requests, human labels and every blocker in one pass. Use the synthetic demo below for a no-cost rehearsal.",
  },
  demonstracao: {
    titulo: "No key yet?",
    diz: "Six synthetic runs cover decisive, inconclusive, biased-instrument, incomplete and quick-mode states. The texts are made up; the report comes out of the real `analyze`, so the intervals and confusion matrix are production arithmetic.",
  },

  roteamento: {
    rotular: "Sufficiency, message by message and model by model.",
    remoto:
      "Answers from the remote target, so there is something to compare against.",
    curva:
      "Sweeps the escalation budget and writes the curve. Reads the disk only.",
  },

  disco: {
    manifest: "GGUF hashes, rubric, jurors, git SHA, platform",
    report: "the numbers, always recomputable",
    cases: "the battery, copied — not referenced",
    samples: "n generations per (case, model)",
    verdicts: "the verdicts, with the judge's raw answers",
    annotations: "your labels",
  },
} satisfies Record<string, unknown>;

export type TextosDoPasso = Passo;
export type TextosDosDocs = typeof EN;

const PT: TextosDosDocs = {
  eyebrow: "Passo a passo",
  titulo: "Do zero a uma tabela publicável",
  descricao:
    "Sete passos, nesta ordem — cada um lê o que o anterior escreveu. Pular um não falha na hora: produz uma rodada que a análise recusa depois.",

  secaoEstudo: "O estudo",
  secaoEstudoDiz: "O caminho que produz um número com um intervalo em volta.",
  trilha:
    "Onde as rodadas param de verdade: julgadas, sem ninguém ter rotulado. Os passos 6 e 7 são o que transforma uma rodada julgada num número que dá para publicar.",

  secaoEnsaio: "Antes de custar",
  secaoEnsaioDiz:
    "Duas formas de ver a coisa inteira funcionando sem pagar por ela.",

  secaoRoteamento: "Roteamento — um estudo separado",
  secaoRoteamentoDiz:
    "Sobre uma rodada congelada, e não pertence à sequência acima. Para só ver o roteador decidindo, abra o Roteamento; para publicar a curva, rode estes três, nesta ordem.",

  secaoDisco: "O que fica no disco",
  secaoDiscoDiz:
    "A publicação copia apenas a raiz do run; a API de leitura expõe somente contagens de `data/`. Operações Judge e Remote ainda enviam o prompt e as respostas necessários ao provedor que você configurou.",
  colunaArquivo: "Arquivo",
  colunaConteudo: "O que guarda",
  colunaSai: "No artefato publicado",
  sai: "sim",
  naoSai: "não",

  custaApi: "custa API",
  custaApiTitulo: "Este passo chama a API do juiz, e toda chamada é paga.",
  seguraGpu: "segura a GPU",
  seguraGpuTitulo:
    "Este passo roda os modelos locais e segura a GPU pelo tempo que levar.",

  passos: PASSOS_PT,

  ensaio: {
    titulo: "Cheque antes de gastar",
    diz: "`doctor` verifica bloqueios e mostra o orçamento antes de usar GPU ou API. Para um ensaio, use um perfil pequeno e `--quick`; esse marcador torna a rodada não publicável, mas não reduz sozinho casos, amostras, swap ou chamadas do júri.",
  },
  demonstracao: {
    titulo: "Ainda sem chave?",
    diz: "Seis rodadas sintéticas cobrem decisão, inconclusão honesta, instrumento enviesado, ausência de análise e modo rápido. Os textos são inventados; o relatório sai do `analyze` de verdade, então os intervalos e a matriz de confusão são aritmética de produção.",
  },

  roteamento: {
    rotular: "Suficiência, mensagem por mensagem e modelo por modelo.",
    remoto: "Respostas do alvo remoto, para haver com o que comparar.",
    curva: "Varre o orçamento de escalada e escreve a curva. Só lê o disco.",
  },

  disco: {
    manifest: "hashes dos GGUF, rubrica, jurados, SHA do git, plataforma",
    report: "os números, sempre recomputáveis",
    cases: "a bateria, copiada — não referenciada",
    samples: "n gerações por (caso, modelo)",
    verdicts: "os veredictos, com as respostas cruas do juiz",
    annotations: "os seus rótulos",
  },
};

export const TEXTOS_DOS_DOCS: Record<Idioma, TextosDosDocs> = {
  en: EN,
  pt: PT,
};
