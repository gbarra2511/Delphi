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
      "`--allow-uncontaminated` skips the contamination check and marks the run exploratory. In a real study pass `--training-ids treino.txt`: a case the model already saw measures memorization, not generalization.",
  },
  julgar: {
    titulo: "Judge",
    diz: "The jury votes on every pair, in both orders. Needs at least one key configured — and jurors from distinct families, or their errors correlate.",
    telaLabel: "Open API keys",
  },
  rotular: {
    titulo: "Label by hand",
    diz: "Label a sample yourself, blind, to measure how wrong the judge is. Without a gold set the judge's error rate is an assumption, and the correction cannot be applied.",
    telaLabel: "Open Label",
  },
  analisar: {
    titulo: "Analyze",
    diz: "The statistical cut: hierarchical bootstrap over cases and judges, the judge-error correction, and the decision. Reads the disk only — no GPU, no API, free, months later.",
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
      "`--allow-uncontaminated` pula a checagem de contaminação e marca a rodada como exploratória. Num estudo de verdade passe `--training-ids treino.txt`: um caso que o modelo já viu mede memorização, não generalização.",
  },
  julgar: {
    titulo: "Julgue",
    diz: "O júri vota em cada par, nas duas ordens. Precisa de pelo menos uma chave configurada — e de jurados de famílias distintas, senão os erros deles se correlacionam.",
    telaLabel: "Abrir as chaves de API",
  },
  rotular: {
    titulo: "Rotule à mão",
    diz: "Rotule uma amostra você mesmo, às cegas, para medir o quanto o juiz erra. Sem gold set, o erro do juiz é suposição, e a correção não pode ser aplicada.",
    telaLabel: "Abrir Rotular",
  },
  analisar: {
    titulo: "Analise",
    diz: "O corte estatístico: bootstrap hierárquico sobre casos e juízes, a correção do erro do juiz, e a decisão. Só lê o disco — sem GPU, sem API, de graça, meses depois.",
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
    "The split is structural, not conventional: publishing is copying the root. `data/` never leaves, because it carries text derived from your dataset — and the read API respects the same rule, serving only counts out of it.",
  colunaArquivo: "File",
  colunaConteudo: "What it holds",
  colunaSai: "Leaves the machine",
  sai: "yes",
  naoSai: "never",

  custaApi: "costs API",
  custaApiTitulo: "This step calls the judge API, and every call is paid.",
  seguraGpu: "holds the GPU",
  seguraGpuTitulo:
    "This step runs the local models and holds the GPU for as long as it takes.",

  passos: PASSOS_EN,

  ensaio: {
    titulo: "Mark rehearsals honestly",
    diz: "`--quick` marks the run as non-publishable, but it does not reduce cases, samples, swap or jury calls by itself. Use the synthetic demo below for a no-cost rehearsal, or create a separate small profile before calling real providers.",
  },
  demonstracao: {
    titulo: "No key yet?",
    diz: "Four synthetic runs, covering the four states the screens know how to draw: a strong effect, an inconclusive one, one with no analysis, one in quick mode. The texts are made up; the report comes out of the real `analyze`, so the intervals and the confusion matrix are production arithmetic.",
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
    "A divisão é estrutural, não convencional: publicar é copiar a raiz. `data/` nunca sai, porque carrega texto derivado do seu conjunto de dados — e a API de leitura respeita a mesma regra, servindo só contagens de dentro dele.",
  colunaArquivo: "Arquivo",
  colunaConteudo: "O que guarda",
  colunaSai: "Sai da máquina",
  sai: "sim",
  naoSai: "nunca",

  custaApi: "custa API",
  custaApiTitulo: "Este passo chama a API do juiz, e toda chamada é paga.",
  seguraGpu: "segura a GPU",
  seguraGpuTitulo:
    "Este passo roda os modelos locais e segura a GPU pelo tempo que levar.",

  passos: PASSOS_PT,

  ensaio: {
    titulo: "Marque ensaios com honestidade",
    diz: "`--quick` marca a rodada como não publicável, mas não reduz sozinho casos, amostras, swap ou chamadas do júri. Use a demonstração sintética abaixo para ensaiar sem custo ou crie um perfil pequeno antes de chamar providers reais.",
  },
  demonstracao: {
    titulo: "Ainda sem chave?",
    diz: "Quatro rodadas sintéticas, cobrindo os quatro estados que as telas sabem desenhar: um efeito forte, uma inconclusiva, uma sem análise, uma em modo rápido. Os textos são inventados; o relatório sai do `analyze` de verdade, então os intervalos e a matriz de confusão são aritmética de produção.",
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
