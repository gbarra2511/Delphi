import type { Idioma } from "./idioma";

/**
 * O dicionário, e a cobertura é garantida pelo COMPILADOR.
 *
 * `EN` é declarado sem `as const`, então `typeof EN` tem `string` em cada folha
 * em vez do literal. `PT: Dicionario` passa a exigir todas as chaves e aceitar
 * qualquer valor — chave que falta no português é erro de compilação, não um
 * `undefined` que vira "undefined" na tela três telas adiante.
 *
 * É a mesma ideia do `Record<Tela, …>` da entrada: a garantia que valeria um
 * teste, cobrada antes de o teste existir.
 *
 * ## Como isto está organizado
 *
 * Um espaço de nomes por tela, mais `comum` para o que aparece em mais de uma.
 * Interpolação é FUNÇÃO e não string com `{0}`: uma função tem tipos nos
 * argumentos, e o compilador recusa `t.runs.paresDecididos()` sem o número.
 *
 * **Função que devolve literal precisa anotar `: string` no retorno.** Sem isso
 * `typeof EN` infere o literal — `(n: number) => "turn" | "turns"` — e o
 * português fica impossível de escrever, porque `"turno"` não é assinável a
 * `"turn" | "turns"`. O erro aparece na chave do PT e a causa está na do EN, que
 * é o pior lugar para procurar.
 *
 * ## O que NÃO entra aqui
 *
 * Nome de comando (`delphi analyze`), nome de arquivo (`report.json`), chave de
 * variável de ambiente, rótulo de modelo e identificador de rodada. Não é
 * preguiça: são identificadores, e traduzir identificador quebra a única coisa
 * que a pessoa vai copiar e colar. O README documenta `/runs/<id>` como a URL
 * que se compartilha, e um comando traduzido não roda.
 */

const EN = {
  comum: {
    voltar: "Back",
    voltarAosPrimeirosPassos: "Back to guided setup",
    cancelar: "Cancel",
    salvar: "Save",
    descartar: "Discard",
    apagar: "Delete",
    fechar: "Close",
    carregando: "Loading…",
    tentarDeNovo: "Try again",
    naoCarregou: "Could not load",
    semCredencial: "no credential",
    naoMedido: "not measured",
    custaApi: "Calls the API.",
    seguraGpu: "Holds the GPU.",
  },

  /*
   * A barra ficou PLANA e com cinco destinos, e três chaves aqui mudaram de
   * VALOR sem mudar de nome.
   *
   * `runs` diz "Study" e `relay` diz "Routing" porque a barra passou a nomear o
   * que a pessoa QUER FAZER, e não o artefato que o sistema guarda. A chave
   * continua sendo `runs`/`relay` de propósito: ela é referenciada em sete
   * lugares, e trocar o valor propaga o nome novo para todos de graça enquanto
   * trocar a chave exigiria mexer em sete arquivos sem ganho nenhum.
   *
   * `routing` e `relay` passam a dizer a MESMA palavra, e isso é o resultado
   * pretendido, não um descuido: havia dois itens de navegação que pareciam o
   * mesmo lugar, e agora há um. `relay` rotula o DESTINO (o roteador ao vivo,
   * que é o que `/routing` abre) e `routing` rotula a SEÇÃO (o sobrenome que a
   * curva de escalonamento carrega no `eyebrow`). Duas funções, uma palavra.
   *
   * `grupoEstudo` e `grupoExplorar` sobrevivem à barra plana porque nunca foram
   * só dela: várias telas os usam como `eyebrow`.
   */
  nav: {
    grupoEstudo: "Study",
    grupoExplorar: "Explore",
    models: "Models",
    runs: "Study",
    label: "Blind review",
    routing: "Routing",
    arena: "Arena",
    relay: "Routing",
    aptidao: "Aptitude",
    conversas: "Conversations",
    ativos: "Assets",
    docs: "Step by step",
    settings: "Settings",
    secoes: "Sections",
    pularParaConteudo: "Skip to content",
    abrirMenu: "Open menu",
    fecharMenu: "Close menu",
    recolher: "Collapse navigation",
    expandir: "Expand navigation",
    procurarRodada: "Find a run",
    ambienteNaoVerificado: "Environment not checked",
    ollamaParado: "Ollama is not running",
    semModelo: "No model configured",
    verificando: "checking…",
    subtitulo: "LLM Oracle",
  },

  naoEncontrado: {
    titulo: "This page does not exist",
    // A frase estava cravada em inglês dentro do componente, e o caminho é o
    // único dado dela — por isso é função, e não string com interpolação feita
    // na tela.
    descricao: (caminho: string) => `Nothing answers at ${caminho}.`,
    acao: "Go to runs",
  },

  aparencia: {
    titulo: "Appearance and language",
    descricao:
      "Both persist on this machine and apply to every screen — including the entry screen.",
    tema: "Theme",
    temaEscuro: "Dark",
    temaClaro: "Light",
    temaNota:
      "Dark is the default: this is a screen you read numbers on for hours.",
    idioma: "Language",
    idiomaNota:
      "Command names, file names and run identifiers are never translated — they are what you copy and paste.",
  },

  runs: {
    titulo: "Runs",
    descricao:
      "The results: which model won, with an error bar, judge health and provenance. Each run is an immutable directory — and a URL you can paste into a chat.",
    noDisco: (n: string) => `${n} on disk`,
    naoAnalisadas: (n: string) => `${n} not analyzed`,
    naoAnalisadasDica:
      "Judged, but with no report. Analyzing costs neither GPU nor API.",
    filtroAria: "Filter",
    filtroTodos: "All",
    filtroPublicavel: "Publishable",
    filtroPublicavelDica: "analyzed, not quick mode, not CPU-only",
    filtroPendente: "Not analyzed",
    erroListar: "Could not list the runs",
    erroRelatorio: "Could not read this run’s report.",
    semRunsTitulo: "No run yet",
    semRunsDescricao:
      "A run is born on the command line, not here: that is where provenance exists — the git SHA, the platform, the fingerprint of each GGUF.",
    colecaoAria: "Run collection",
    rodadasDoEstudo: (n: string) => `Study runs · ${n}`,
    exemplos: (n: string) => `Examples · ${n}`,
    primeiraRodadaTitulo: "Ready for the first run",
    primeiraRodadaDescricao:
      "The examples stay in a separate view. Start the one-pair PoC now; the new run will appear here as soon as it is created.",
    prefereTerminal: "Prefer the terminal?",
    semExemplosTitulo: "No example runs",
    semExemplosDescricao:
      "Generate the optional synthetic examples only when you want to inspect every report state without using GPU or APIs.",
    exemplosAviso:
      "Synthetic interface examples. They exercise report states, but they are not study evidence and stay separate from your real runs.",
    semFiltroTitulo: "No run matches this filter",
    semFiltroPublicavel:
      "Publishable requires a finished analysis, a valid verdict, checked contamination, GPU execution and no quick mode. None of your runs meets every requirement.",
    todasAnalisadas: "Every run has already been analyzed.",
    taxaDeVitoria: (modelo: string) => `Win rate of ${modelo}`,
    faltaAnaliseDica: "Still needs `delphi analyze`.",
    semRelatorio: "no report",
    casos: (n: string) => `${n} cases`,
    amostras: (n: string) => `${n} samples`,
    juri: (n: string) => (n === "1" ? "1 judge" : `jury of ${n}`),
    julgadaSemAnalise: "Judged, not analyzed. The report shows up after",
    geradaSemJulgamento: "Generated, not judged. Next run",
    eDepois: ", then",
    proximoJulgar: "Ready for blind review or automated judging.",
    proximoAnalisar: "Judged. Analyze to generate the report.",
    anotarAgora: "Review blindly",
    abrirRelatorio: "Open report",
    abrirRun: "Open run",
    ressalvaRapida: "quick mode",
    ressalvaRapidaDica:
      "This run is non-publishable. Quick mode does not reduce cases, samples or jury calls by itself; it only marks the run as a rehearsal.",
    ressalvaCpuDica:
      "CPU throughput is orders of magnitude lower. Latency results are suppressed because they would be misleading.",
    ressalvaAceleracao: "acceleration not measured",
    ressalvaAceleracaoDica:
      "It is unknown whether a GPU was used. Without that information, latency cannot be compared.",
    ressalvaArvoreSuja: "dirty tree",
    ressalvaArvoreSujaDica:
      "There were uncommitted changes when the run was generated. The manifest SHA cannot reconstruct that exact code.",

    /*
     * IntervalBar — a barra de intervalo, compartilhada com a página do run.
     *
     * `decisivo` dizia "decisive", e a palavra teve de sair. O relatório passou
     * a ter um veredito PRÓPRIO (`report.decision`), e ele pode dizer "este
     * resultado não vale" num run cujo intervalo exclui o nulo — é o caso de um
     * run com viés de posição significativo. Dois lugares dizendo "decisivo" e
     * "não vale" sobre a mesma rodada é pior que o problema original.
     *
     * O selo aqui volta a afirmar o que ele de fato sabe: uma propriedade do
     * INTERVALO. "Exclui o nulo" é verdade mesmo quando o instrumento está
     * degradado, e a palavra "decisivo" fica reservada para quem lê o
     * instrumento junto — o bloco da decisão.
     */
    decisivo: "excludes the null",
    decisivoDica: (nulo: string) => `The interval does not contain ${nulo}.`,
    cruzaONulo: "crosses the null",
    cruzaONuloDica: (nulo: string) =>
      `The interval contains ${nulo}: the data does not tell the two models apart.`,
    naoEstimavel: "not estimable",
    excluiONuloFrase: "The interval excludes the null.",
    cruzaONuloFrase: "The interval crosses the null.",
    nulo: "null",
    corrigidoPeloErro: "corrected for judge error ·",
    intervaloBootstrap: (confianca: string) =>
      `${confianca} interval, hierarchical bootstrap`,
    paresDecididos: (n: string) => `${n} decided pairs`,

    // OrderTable — auditoria do swap.
    semAuditoria:
      "No pair was judged in both orders — with no swap there is nothing to audit.",
    resumoAuditoria: (
      total: string,
      acordo: string,
      contradicao: string,
      misto: string
    ) =>
      `Of ${total} pairs: ${acordo} in agreement, ${contradicao} contradictory, ${misto} mixed.`,
    categoria: "Category",
    pares: "Pairs",
    proporcao: "Share",
    categorias: {
      aa: { rotulo: "Agreement on A", leitura: "both orders chose A" },
      bb: { rotulo: "Agreement on B", leitura: "both orders chose B" },
      ee: { rotulo: "Agreement on tie", leitura: "both orders tied" },
      ab: {
        rotulo: "Contradiction A→B",
        leitura: "order AB chose A, order BA chose B",
      },
      ba: {
        rotulo: "Contradiction B→A",
        leitura: "order AB chose B, order BA chose A",
      },
      mixed: {
        rotulo: "Mixed",
        leitura: "one order tied, the other decided",
      },
    },

    // StageRail — até onde o run chegou.
    etapaFrozen: "Frozen",
    etapaFrozenDescricao: "battery copied into the run",
    etapaGenerated: "Generated",
    etapaJudged: "Judged",
    etapaAnalyzed: "Analyzed",
    etapaFaltando: (comando: string) => `Missing: ${comando}`,
    estagioDaRodada: (rotulo: string) => `Run stage: ${rotulo}`,
  },

  run: {
    titulo: "Run",
    voltarTodas: "All runs",
    exemploSintetico: "synthetic example",
    contaminacaoLabel: "Contamination check",
    contaminacaoNaoChecada: "not checked · exploratory only",
    contaminacaoResumo: (checados: string, excluidos: string) =>
      `${checados} training IDs checked · ${excluidos} cases excluded`,

    /* ── A DECISÃO ───────────────────────────────────────────────────────────
     * O único bloco que quem abriu a tela para DECIDIR precisa ler.
     *
     * As três frases são montadas aqui, a partir de `report.decision`, que traz
     * `verdict`, `fraction`, `winner` e uma lista de CÓDIGOS em `reasons`.
     * Prosa vinda do servidor não traduz — é a mesma lição que o painel de
     * prontidão aprendeu aparecendo inteiro em inglês no meio de uma tela em
     * português.
     *
     * Nenhuma delas carrega porcentagem ou colchete: `77,7% [65,1–89,0]` é
     * informação para quem sabe lê-lo e ruído para quem não sabe, e quem não
     * sabe é a maioria de quem abre a tela. O número exato continua no
     * relatório, um clique abaixo.
     */
    decisaoMelhor: (modelo: string): string => `${modelo} is better.`,
    decisaoVenceEm: (n: string, d: string): string =>
      `Wins in ${n} out of every ${d} decided pairs.`,
    decisaoIndecisaTitulo: "Not enough to say yet.",
    decisaoIndecisaFrase: "The interval crosses the tie.",
    decisaoSemCalibracaoTitulo: "Promising, but not calibrated yet.",
    decisaoSemCalibracaoFrase:
      "The raw interval excludes the tie, but there is no independent human consensus to measure the Judge error. Do not claim a winner yet.",
    comparacaoDescritivaTitulo: "Descriptive response comparison",
    comparacaoDescritivaFrase:
      "These models differ in architecture, quantization or chat template. This result compares their responses under this protocol; it does not isolate the effect of data augmentation.",
    decisaoControleTitulo: "Identity control — no model winner.",
    decisaoControleFrase:
      "Inspect ties, swap consistency and position bias. This run tests the instrument; it does not compare training treatments.",
    decisaoNaoValeTitulo: "This result does not count.",
    decisaoSelo: {
      decisive: "decisive",
      inconclusive: "inconclusive",
      uncalibrated: "not calibrated",
      untrustworthy: "does not count",
      control: "identity control",
    },
    decisaoMotivo: {
      "quick-mode":
        "the run was marked as quick mode and does not support a claim",
      "position-bias":
        "the judge changes its mind when the answers swap places",
      "judge-at-chance": "the judge agrees with the human barely above chance",
      "human-disagreement":
        "human annotators do not agree enough for the rubric to support a winner",
      "no-human-calibration": "there is no independent human consensus yet",
    },

    /* ── ONDE ganha e onde perde ─────────────────────────────────────────────
     * "B vence 77,7% das vezes" não diz nada sobre o que consertar: pode ser um
     * modelo uniformemente melhor, ou um que ficou excelente numa categoria e
     * regrediu noutra. As duas leituras levam a próximos passos opostos.
     *
     * `recorteNota` diz em português o que o `note` do servidor diz em inglês.
     * Não é duplicação por descuido: o campo existe para o terminal, e exibi-lo
     * cru poria prosa não traduzível na tela.
     */
    recorteTitulo: "Where it wins and where it loses",
    recorteDescricao: (modelo: string): string =>
      `The same outcome, sliced by the categories the battery declares — read for ${modelo}, in points away from the tie.`,
    recorteGanha: "Where it wins",
    recortePerde: "Where it loses",
    recorteDecididos: (n: string): string => `${n} decided`,
    recorteNada: "No category has enough decided pairs to report a rate.",
    recorteSuprimidas: "Too few pairs to say",
    recorteSuprimida: (categoria: string, n: string, minimo: string): string =>
      `${categoria} · ${n} decided pairs, ${minimo} required`,
    recorteNota:
      "Exploratory cut, and it carries no significance mark per row on purpose: nine 95% intervals side by side are not nine tests — under the null, at least one of them excludes the tie in about one run out of three. Read it to decide where to look next; what decides whether the model is better is the single primary endpoint.",
    recorteMisto: "mixed cut",
    recorteMistoDica:
      "Part of the battery declares a category and part falls back to the axis. The rows overlap and do not add up to the total.",

    /* ── O recolhido ─────────────────────────────────────────────────────── */
    comoFoiMedido: "How this was measured",
    intervaloAindaAssim:
      "The interval below excludes the tie even so — and that is exactly why it is not enough on its own: the reading above weighs the instrument too.",

    semAnaliseTitulo: "Analysis has not run yet",
    semAnaliseDescricao: (n: string) =>
      `This run has ${n} verdicts on disk and no report. Analysis costs neither GPU nor API and can run here without opening a terminal.`,
    rodarAnalise: "Run analysis",
    rodandoAnalise: "Running analysis…",
    preparandoAnalise: "Preparing the run…",
    falhaAnalise: "Analysis failed. Review the last message and try again.",
    desfechoPrimario: "Primary endpoint",
    taxaDeVitoriaModelo: (modelo: string) => `Win rate of model ${modelo}`,
    reamostragem: (clusters: string, decididos: string, total: string) =>
      `Hierarchical resampling from the outside in — ${clusters} conversation clusters, ${decididos} decided pairs out of ${total}. The correction for judge error happens`,
    dentroDoLoop: "inside the loop",
    reamostragemFim:
      ": every iteration resamples the gold set too, so the interval carries the uncertainty of the instrument alongside that of the experiment.",
    semIntervalo:
      "No interval: the bootstrap requires a minimum number of distinct conversation clusters. The observed rate was",
    semIntervaloFim: "— a point with no interval supports no claim.",
    latenciaSuprimida: "Latency suppressed",

    saudeDoJuiz: "Judge health",
    saudeDoJuizDescricao:
      "The instrument gets measured too — these three say how much to trust the number above",
    inconsistencia: "Inconsistency",
    inconsistenciaAlta: "high",
    inconsistenciaAltaDica: (limiar: string) =>
      `Above ${limiar}: the judge changes its mind with the order on a large fraction of pairs.`,
    inconsistenciaDica: (convencao: string, n: string) =>
      `fraction of pairs where the two orders disagree · ${convencao} convention · ${n} pairs`,
    semParesNasDuasOrdens: "no pairs judged in both orders",
    viesDePosicao: "Position bias",
    significativo: "significant",
    viesSignificativoDica: "The preference for a position is not noise.",
    viesDica: (favours: string, p: string, n: string) =>
      `lift over 1/2 — favours the ${favours} position · ${p} · ${n} decisive pairs`,
    naoEstimavelVies: "not estimable without decisive pairs in both orders",
    verbosidade: "Verbosity",
    forte: "strong",
    verbosidadeForteDica: "Answer length explains a good part of the vote.",
    verbosidadeDica: (delta: string, n: string) =>
      `τ_b between length difference and verdict · Cliff’s δ ${delta} · ${n} pairs`,
    poucasObservacoes: "not enough observations",
    auditoriaDoSwap: "Swap audit",

    independenciaDoJuri: "Jury independence",
    independenciaDoJuriDescricao: (n: string) =>
      `${n} jurors compared across the battery — high agreement is useful only when the seats are genuinely independent`,
    kappaEntreJurados: "Mean inter-juror κ",
    kappaEntreJuradosDica:
      "Pairwise agreement corrected for chance; inspect the family of each seat before reading it as independent evidence.",
    unanimidadeDoJuri: "Panel unanimity",
    unanimidadeDoJuriDica: (n: string) => `${n} pairs with at least two votes`,
    descartesDoJuri: "Discarded jurors",
    descartesDoJuriDica:
      "Per-seat rate excluded for abstention or inconsistency across presentation orders.",

    calibracaoHumana: "Human calibration",
    semGoldSetDescricao:
      "Without a gold set there is no way to know how wrong the judge is",
    semAnotadoresTitulo: "Nobody has labelled this run",
    semAnotadoresDescricao:
      "α says whether the rubric is operationalisable, the retest gives the ceiling of the task, and the confusion matrix is what corrects the observed rate. With no labels, the headline number stays uncorrected.",
    abraRotular: "open Blind review and pick this run",
    anotadores: (n: number, formatado: string) =>
      n === 1 ? `${formatado} annotator` : `${formatado} annotators`,
    paresAdjudicados: (n: string) => `${n} unanimous-consensus pairs`,
    baixo: "low",
    alphaBaixoDica: (limiar: string) =>
      `Below ${limiar}: the annotators are not applying the same yardstick.`,
    alphaDica:
      "between annotators, over independent labels — measures whether the rubric is operationalisable",
    tetoDaTarefa: "Task ceiling",
    tetoDica:
      "intra-annotator reliability, from the retest — no judge can beat this",
    retestes: (n: number, formatado: string) =>
      n === 1 ? `(${formatado} retest)` : `(${formatado} retests)`,
    kappaDoJuiz: "Judge κ",
    kappaBaixoDica: "The judge agrees poorly with the human consensus.",
    kappaDica: (n: string) =>
      `against unanimous human consensus · ${n} shared pairs`,
    matrizConfusao: (modelo: string) =>
      `Judge confusion matrix · positive = model ${modelo}`,
    sensibilidade: "Sensitivity",
    especificidade: "Specificity",
    informednessDica: "sens + spec − 1; zero means a judge with no information",
    padraoOuro: "Gold set",
    padraoOuroDica: "pairs with both judge and consensus",

    proveniencia: "Provenance",
    codigo: "Code",
    arvoreSuja: "dirty tree",
    arvoreSujaDica:
      "There were uncommitted changes. The SHA does not rebuild this run.",
    iniciado: "Started",
    duracao: "Duration",
    geracao: "Generation",
    bateria: "Battery",
    perfil: "Profile",
    desenhoDoEstudo: "Study design",
    comparacao: "model comparison",
    controleIdentidade: "identity control",
    rubrica: (id: string | null) => (id ? `Rubric · ${id}` : "Rubric"),
    plataforma: "Platform",
    modelos: "Models",
    proximoPasso: "Use the result",
    exportarPares: "Export human preferences",
    exportarDescricao:
      "Export training-ready preference pairs. The command also reports the measured Judge weight and every exclusion; provenance remains in the run manifest.",
    exportarDescricaoExploratoria:
      "The study does not support a winner claim, but unanimous human preferences can still be exported. Review the exclusions and keep the run manifest with the dataset.",
  },

  label: {
    titulo: "Blind review",
    descricao:
      "Compare two answers and choose the better one without seeing which model wrote it. This manual step does not need a Judge credential.",
    semRunTitulo: "No answer pair yet",
    semRunDescricao:
      "Generate one pair of answers first. You can then compare them here without configuring an automated Judge.",
    criarPrimeiraRodada: "Generate an answer pair",
    importarPerguntas: "Import a question batch",
    importarPerguntasDescricao:
      "Import questions; both local models answer; Delphi shuffles the sides and creates a blind-review queue. No paid Judge call is made.",
    perfilDoLote: "Study settings",
    arquivoDePerguntas: "Question file",
    formatosImportacao:
      "TXT: one question per line. CSV: a message or pergunta column. JSON/JSONL: message plus optional id, title and category.",
    validandoArquivo: "Validating the file…",
    previewImportacao: (perguntas: number, geracoes: number) =>
      `${perguntas} valid questions · ${geracoes} local generations`,
    importacaoExploratoria:
      "This creates a quick exploratory run. Questions only become reviewable after both answers have been generated.",
    gerarPares: (n: number) =>
      n === 1 ? "Generate 1 blind pair" : `Generate ${n} blind pairs`,
    gerandoPares: "Generating both answers…",
    entrarNaFila: "Start a blind review",
    rodadasComPares: (n: number, formatado: string) =>
      n === 1
        ? `${formatado} run with complete pairs`
        : `${formatado} runs with complete pairs`,
    campoRun: "Run",
    paresContagem: (n: number, formatado: string) =>
      n === 1 ? `${formatado} pair` : `${formatado} pairs`,
    modoRapidoSufixo: " (quick mode)",
    modoRapido: "quick mode",
    modoRapidoDica:
      "Marked as non-publishable; this flag does not reduce cases, samples or jury calls by itself.",
    avisoModoRapido: "Marked as a rehearsal, so the report",
    recusa: "refuses",
    avisoModoRapidoFim:
      "to produce a paper table from it — better to know before spending three hours.",
    quemEstaRotulando: "Who is reviewing",
    placeholderNome: "your name or handle",
    notaNome:
      "The name defines your queue and the order the pairs appear in. Use the same one every time — changing it creates a new queue and loses your progress.",
    comecar: "Start blind review",
    escrevaNome: "Write a name above to open your queue.",
    sairDaFila: "Leave the queue",
    cegamentoAtivo:
      "Blind review: model names, original sides and the automated Judge vote stay hidden while you decide.",
    cegamentoCurto:
      "Blind review active · model identity and Judge vote are hidden",
    criteriosDaRubrica: "Look for",
    detalharCriterios: "Detail by criterion (optional)",

    confiancaBaixa: "Low",
    confiancaMedia: "Medium",
    confiancaAlta: "High",
    primeiraResposta: "First answer",
    segundaResposta: "Second answer",
    notaAriaLabel: (criterio: string, n: string) => `${criterio}: score ${n}`,
    anotandoComo: "Labelling as",
    filaTerminada: "Queue finished",
    filaTerminadaDescricao: (n: string) =>
      `${n} pairs reviewed. Delphi uses unanimous human consensus as ground truth and reports disagreements as exclusions; there is no joint adjudication screen yet.`,
    abrirRodada: "Open run status",
    nadaParaRotular: "Nothing to review",
    nadaParaRotularDescricao: "This run has no complete pairs generated.",
    semParesCompletos: "This run has no complete pairs generated.",
    qualRespondeuMelhor: "Which one answered better?",
    primeira: "First",
    empate: "Tie",
    segunda: "Second",
    confiancaPergunta: "How confident are you in that choice?",
    marcarBaixaPrefixo: "Marking",
    baixaAdj: "low",
    marcarBaixaSufixo:
      "is not weakness: it records uncertainty for later review. The current analysis still includes every submitted label.",
    nota: "Note",
    opcionalParen: "(optional)",
    notaPlaceholder: "Only if something in the rubric did not cover this pair.",
    tecladoEscolhe: "picks",
    tecladoConfianca: "confidence",
    tecladoEnvia: "sends",
    salvando: "Saving",
    proximoPar: "Next pair",
    concluir: "Finish review",
    falhaCarregar: "Failed to load the next pair.",
    falhaSalvar: "Could not save the review. Nothing was lost.",
  },

  routing: {
    descricao:
      "Is it worth sending only the messages that need it to the remote model? And — more interesting for a study — does data augmentation change how routable the model is? A better model escalates less, and that turns into money.",
    semCurvaTitulo: "No curve yet",
    /*
     * A frase NÃO recebe mais o nome da tela vizinha, e a mudança é obrigatória.
     *
     * Ela era `(relay) => "…that happens in ${relay}, turn by turn"` e recebia
     * `t.nav.relay`. Com a barra renomeada isso passaria a ler "that happens in
     * Routing" — dito de dentro do próprio Routing, apontando para a tela ao
     * lado. Uma frase que manda a pessoa ir para onde ela já está não é
     * ambígua: é errada. O que distingue as duas telas não é o nome, é o
     * recorte, então a frase passou a nomear o recorte.
     */
    semCurvaDescricao:
      "The curve is a measurement over a frozen run, and it comes out of three commands — each reads what the previous one wrote. If what you want is to SEE the router decide, that happens in the live router, turn by turn.",
    abrirAoVivo: "Open the live router",
    passoLabel:
      "Labels, message by message, whether the local model already handles it alone.",
    passoRemote:
      "Generates the answers from the remote target, so there is something to compare against.",
    passoRoute:
      "Sweeps the escalation budget and writes the curve. Reads the disk only.",
    semCurvaContagem: (n: number, formatado: string) =>
      n === 1
        ? `${formatado} run with no curve.`
        : `${formatado} runs with no curve.`,
    abrirCurva: "Open curve",

    todasAsCurvas: "All curves",
    semCurvaErro: "This run has no curve",
    decisoesEmDisco: (n: string) => `${n} decisions on disk`,
    local: "local",
    remoto: "remote",
    conversasEMensagens: (conversas: string, mensagens: string) =>
      `${conversas} conversations · ${mensagens} messages`,
    /*
     * "Escalation curve", e NÃO "deferral curve".
     *
     * `deferral_curve` é o nome da coisa na literatura, e ele continua no
     * código e nos arquivos — `deferral.json`, `analysis/deferral.py`. Na
     * INTERFACE ele é jargão puro: quem abre esta tela quer saber quanto isso
     * economiza e quanto custa em qualidade, e uma palavra que exige tradução
     * mental antes da primeira leitura cobra esse pedágio de todo mundo.
     *
     * "Escalar" já é o verbo que o resto da tela usa — o eixo, o limiar, o selo
     * do turno —, então nomear a curva pelo mesmo verbo faz as peças lerem como
     * uma coisa só.
     */
    curvaDeEscalonamento: "Escalation curve",
    curvaSubtitulo:
      "Quality against the fraction of messages sent to the remote model",
    destacarPolitica: "Highlight a policy",
    todas: "All",
    bateOSorteio: "Does the policy beat the coin flip?",
    bateOSorteioDescricao: "The one comparison that separates merit from luck",
    confiancaSLM: "SLM confidence",
    areaSobACurva: "area under the curve",
    aleatorio: "Random",
    sorteioMesmaTaxa: "flipping a coin at the same rate",
    diferenca: "Difference",
    naoSupera: "does not beat",
    naoSuperaDica:
      "The policy does not beat random at the same rate: it learned nothing about difficulty.",
    diferencaDica:
      "if this is not positive, the policy only discovered that escalating helps",

    graficoAriaLabel:
      "Escalation curve: quality against the fraction of messages escalated to the remote model.",
    eixoEscalacao: "fraction escalated to the remote model",
    legendaEixos:
      "vertical axis: quality · both axes fixed to 0–100%, so a mediocre curve cannot look good on a squeezed scale",
  },

  arena: {
    alvoModelos: "Target models",
    ambos: "Both",
    dicaAmbos:
      "The columns can diverge on the same seed: two models contending for the GPU change the floating-point reduction order. To claim one is better, run one column at a time.",
    parametrosAtivos:
      "Active parameters, identical for both models. Click to edit.",
    politicaFerramentas: "Lead updates",
    modoDeEscrita: "When a model proposes a lead update",
    modoSimulacaoCurto: "simulate",
    modoConfirmacaoCurto: "confirm",
    modoAutomaticoCurto: "automatic",
    modoSimulacao: "Simulate",
    modoSimulacaoDica:
      "Validate and show the proposal without changing the database.",
    modoConfirmacao: "Ask before saving",
    modoConfirmacaoDica:
      "The writing model prepares one proposal; you decide whether to apply it.",
    modoAutomatico: "Save automatically",
    modoAutomaticoDica:
      "The writing model's first valid proposal is saved without another prompt.",
    modeloGravador: "Writing model",
    modeloGravadorDica:
      "Both answers remain visible. Only this model can change lead data.",
    bancoIndisponivelParaEscrita:
      "PostgreSQL is unavailable. Proposals remain visible, but cannot be saved.",
    leadTitulo: "Lead",
    toolArgumentos: "Arguments",
    toolResultado: "Result",
    toolEmExecucao: "Calling…",
    toolConcluido: "Completed",
    toolSimulado: "Simulated · nothing saved",
    toolPendente: "Ready for your confirmation",
    toolGravado: "Saved",
    toolOutroGravador: "Simulated · the other model is the writer",
    toolJaGravado: "Not saved · this turn already wrote once",
    toolJaPendente: "Not queued · a proposal is already pending",
    toolRejeitado: "Rejected",
    toolIgnorado: "Skipped",
    toolFalhou: "Failed",
    toolConfirmarEscrita: "Confirm",
    toolConfirmando: "Saving…",
    alterado: "changed",
    limparConversa: "Clear the conversation",
    tituloAbertura: "One question, two models",
    descricaoAbertura:
      "Both columns use the same generation settings. Check model architecture, quantization and template compatibility in Models before attributing a difference to training.",
    descricaoControle:
      "Both columns use the same model. In this identity control, ties are expected; a consistent preference for one side would reveal evaluation bias.",
    comecarDeCenario: "Run a scenario now",
    mensagem: "Message",
    perguntarAmbos: "Ask both models…",
    perguntarUm: "Ask the model…",
    gerandoResposta: "Generating an answer",
    enviarPergunta: "Send question",
    enterEnvia: "sends",
    turnoMaisRapido: "Fastest this turn",
    ateOPrimeiroToken: "to first token",
    naoParticipouTurno: "Did not take part in this turn.",
    gerando: "generating…",
    conversandoCom: (nome: string) => `Chatting with ${nome}`,
    oModelo: "the model",
    escolhaCenarioOuEscreva: "Pick a scenario above, or write below and press",
    parametrosIguaisNasColunas: "The parameters are identical in both columns.",
  },

  relay: {
    aberturaTitulo: "One conversation, two models, a decision per turn",
    aberturaTexto:
      "In before mode, the Judge predicts from the message and only the chosen model runs. In after mode, the local model answers first and the Judge measures whether that answer is enough. Below the threshold, the turn escalates without losing conversation context.",
    quandoDecideAriaLabel: "When the routing decision is taken",
    rotuloDepois: "after",
    dicaDepois:
      "The local model answers, and the judge scores that answer. This is a MEASUREMENT, and it is the rule the escalation curve sweeps. Costs one local generation plus one judge call, every turn.",
    rotuloAntes: "before",
    dicaAntes:
      "The router reads the message and predicts whether the local model can handle it, before generating. Only the chosen model runs — this is the mode where escalating saves the local generation. In exchange it is a PREDICTION: it can be wrong in a way the other mode cannot.",
    limiarRotulo: "Threshold",
    limiarTooltip:
      "The threshold compares against the judge's SCORE, not its label. They can disagree: the label is the judge's own bar, the threshold is yours. Above it the turn stays local; below it, it escalates. The score is what the escalation curve sweeps, which is why the threshold — and not the label — is the knob.",
    limiarAriaLabel: "Escalation threshold",

    /*
     * CAMADA 1: a conta da conversa, em UMA frase.
     *
     * `: string` no retorno, e nao inferido. Sem a anotacao, `typeof EN` infere
     * o literal — `(n: number) => "turn" | "turns"` — e o portugues fica
     * impossivel de escrever: `"turno"` nao e assinavel a `"turn" | "turns"`.
     * Toda funcao daqui que devolve literal precisa disto.
     */
    resumoDoQueAconteceu: (
      local: number,
      total: number,
      remoto: number,
      alvo: string
    ): string => {
      const msgs = `${total} ${total === 1 ? "message" : "messages"}`;
      if (remoto === 0)
        return `the local model handled ${msgs} unaided — none needed ${alvo}`;
      return `${local} of ${msgs} the local model handled · ${remoto} went to ${alvo}`;
    },
    /*
     * CAMADA 2: a MESMA frase no condicional, porque nada disto aconteceu.
     *
     * O tempo verbal e o primeiro sinal de que a tela esta recontando em vez de
     * relatando, e ele chega antes do selo e antes da dica — quem le "would
     * handle" ja sabe que esta olhando uma hipotese. O limiar entra por escrito
     * para que a frase continue verdadeira depois de copiada para fora da tela.
     */
    resumoDoQueAconteceria: (
      local: number,
      total: number,
      remoto: number,
      alvo: string,
      pct: string
    ): string => {
      const msgs = `${total} ${total === 1 ? "message" : "messages"}`;
      if (remoto === 0)
        return `threshold ${pct}: ${msgs} would stay local — none would go to ${alvo}`;
      return `threshold ${pct}: ${local} of ${msgs} would stay local · ${remoto} would go to ${alvo}`;
    },
    simulacao: "simulation",
    simulacaoTooltip:
      "Nothing ran again. Each turn already has the judge's score recorded, so moving the threshold only recounts those scores with the same rule that decided live — no model was called and nothing was charged. The answers above are still the ones that were delivered.",
    /*
     * CAMADA 3: o link para a curva, e o rotulo foi escolhido.
     *
     * Nao e "escalation curve" nem "deferral curve": nomear o instrumento pede
     * que a pessoa ja saiba para que ele serve. "See the accounting" nomeia a
     * PERGUNTA que a linha ao lado acabou de levantar — tres mensagens foram
     * para o remoto, isso compensa? — e a curva e a resposta dela sobre uma
     * rodada inteira em vez de uma conversa.
     */
    verAConta: "see the accounting",
    verAContaDica:
      "How much routing saves over a whole run, and what it costs in quality.",

    juizCustaTooltip:
      "The judge runs once per turn, and every run is a paid API call.",
    juizCustaVisivel: (model: string | null): string =>
      `Judge ${model ?? "configured"} · 1 paid request per message`,
    perfilAtivo: (profile: string): string => `Active profile: ${profile}`,
    destinoSubstituido: (
      requested: string,
      label: string,
      model: string
    ): string =>
      `The profile requested ${requested}, but ${label} (${model}) will answer on this machine.`,
    precoNaoComparavel:
      "The saved price belongs to a different provider. Delphi will not treat it as the cost of this answer.",
    limparConversa: "Clear the conversation",
    faltaModeloLocal: "no local model is configured",
    faltaCredencialJuiz: "no judge credential is configured",
    faltaRubricaSuficiencia: "the profile has no sufficiency rubric",
    perfilSemDestinoRemoto: "the profile does not declare a remote target",
    faltaCredencialRemota: "no credential is configured for the remote target",
    motivoDesconhecido: "the required configuration is incomplete",
    roteadorNaoRoda: (motivo: string) => `The router cannot run: ${motivo}`,
    configurarJuiz: "Configure Judge",
    semDestinoRemoto: (motivo: string) =>
      `No remote target available — ${motivo}. The router still measures sufficiency, and a turn that escalates will say it had nowhere to go.`,
    mensagem: "Message",
    perguntarPronto: "Ask, and watch the router decide…",
    roteadorIndisponivel: "The router is not available",
    rodandoTurno: "Running the turn",
    enviar: "Send",
    rodapeAntes:
      "The judge reads the message and decides first — then only the chosen model generates.",
    rodapeDepois:
      "The local model answers every turn — the judge then scores that answer and decides whether to escalate.",
    modoAntes: "before",
    modoAntesDica:
      "The router reads the message and predicts whether the local model can handle it, BEFORE generating. Only the chosen model runs — this is the mode where escalating also saves the local generation, and it is what the word “routing” describes. In exchange it is a prediction: it can be wrong in a way the other mode cannot.",
    modoDepois: "after",
    modoDepoisDica:
      "The local model answers, and the judge scores THAT answer. It is a measurement rather than a prediction, and it is the rule the escalation curve sweeps — so this is the mode that matches the study's chart. Costs one local generation plus one judge call every turn, and escalating adds the remote one.",
    tituloAbertura: "One conversation, two models, a decision per turn",
    descricaoAbertura:
      "The local model answers. A pointwise judge scores whether that answer is enough. Below the threshold, the turn escalates to the remote model — which receives the same conversation, so nothing is lost in the handoff.",
    papelLocal: "local",
    papelJuiz: "judge",
    papelRemoto: "remote",
    indisponivel: "unavailable",
    notaLocal: "answers every turn, on your machine",
    notaLocalAntes: "answers only when the Judge keeps the turn local",
    notaJuiz: "scores sufficiency · one API call per turn",
    notaJuizAntes: "predicts from the message · one API call per turn",
    notaRemoto: "answers only when the score is below the threshold",
    passouParaRemoto: "handed up to remote",
    voltouParaLocal: "handed back to local",
    entregue: "delivered",
    roteador: "Router",
    previsto: "predicted",
    escaladoPara: (remotoLabel: string | null) =>
      `escalated${remotoLabel ? ` → ${remotoLabel}` : ""}`,
    escaladoTooltip:
      "The remote model answered this turn. Escalating is not an error — it is cost.",
    ficouLocal: "kept local",
    confianca: "confidence",
    limiarInline: "threshold",
    abstencaoTexto:
      "The judge produced no usable label, so the turn escalated on precaution rather than on a low score.",
    trilhoLegenda: "escalates ← | → stays",
    discordanciaPrefixo: "The judge called this",
    discordanciaSufixo: (escalou: boolean, pct: string) =>
      `, and the score ${escalou ? "fell below" : "cleared"} your threshold of ${pct}. The two can disagree: the label is the judge's own bar, the threshold is yours — ${escalou ? "yours is stricter here." : "yours is looser here."}`,
    contrafactual: (pct: string, escalariaAgora: boolean) =>
      `at the current threshold of ${pct} this turn would ${escalariaAgora ? "have escalated" : "have stayed local"} — the answer above is what was actually delivered`,
    turnoNumero: (n: number) => `Turn ${n}`,
    emExecucao: "running",
    juizSeAbsteve: "judge abstained",
    confiancaPct: (pct: number) => `confidence ${pct}%`,
    escalouMasLocalEntregou: "escalated, but the local answer was delivered",
    /*
     * A célula da fita mudou de lado por causa do CONTROLE, não por causa de um
     * turno novo. Só aparece na dica: a fita marca a divergência pela forma —
     * um traço tracejado embaixo —, e uma legenda para cada estado transformaria
     * o índice da conversa num manual.
     */
    celulaSimulada: (escalariaAgora: boolean): string =>
      escalariaAgora
        ? "at the current threshold this one would have escalated — it did not"
        : "at the current threshold this one would have stayed local — it did not",
    recuou: "fell back",
    recuouTooltip:
      "These turns escalated, but no remote answer arrived — the local answer was delivered instead. The tape shows the decision; the half-filled cell shows the fallback.",
    passagemDeBastao: (n: number): string => (n === 1 ? "handoff" : "handoffs"),
    passagemDeBastaoTooltip:
      "How many times the destination changed from one turn to the next. A high rate with few handoffs means the difficulty came in a block; many handoffs mean the router is tracking the conversation.",
    estagioNaoCorreu: "This stage did not run in this turn.",
    estagioRodandoAgora: "Running now.",
  },

  /**
   * A sonda de aptidao: "este modelo serve para que?".
   *
   * Substitui o namespace `bench`, que tinha cinquenta e uma chaves escritas nos
   * dois idiomas e um componente que cravava os literais ingleses no JSX — com o
   * idioma em portugues a tela continuava em ingles inteira.
   *
   * Metade daquelas chaves nao era do Bench: descreviam os provedores de juiz, e
   * foram para `provedoresDeJuiz`. A outra metade descrevia um lote que nao
   * existe mais.
   *
   * As chaves `motivo*` casam com o campo `reason` da resposta da sonda, que e um
   * CODIGO. A frase e montada aqui e nao vem do servidor: prosa que chega pela
   * rede nao tem como ser traduzida.
   */
  aptidao: {
    titulo: "What is this model good for?",
    descricao:
      "Installed says nothing about what a model can do. These three questions decide which seats it can take — and the third one is the expensive one to discover late.",
    sondar: "Check",
    sondarDeNovo: "Check again",
    assento: (letra: string) => `seat ${letra}`,
    semModelo: "No model installed",
    semModeloDescricao:
      "Ollama has nothing registered yet. Pull one above, or point at a .gguf file.",

    responde: "answers",
    naoResponde: "does not answer",
    fazToolCall: "makes a tool call",
    naoFazToolCall: "does not make a tool call",
    podeSerCandidato: "can be a candidate",
    naoPodeSerCandidato: "cannot be a candidate",
    serveDeJurado: "can be a juror",
    naoServeDeJurado: "cannot be a juror",

    oQueEleRespondeu: "What it answered",
    oQueRespondeuEmVezDeChamar: "What it wrote instead of calling the tool",
    gratisLocal:
      "Probing a local model costs GPU time and no money — nothing leaves the machine.",
    mesmaValidacaoDoLote:
      "The juror check is the same validation the batch runs, with no leniency: a model that almost produces the verdict schema abstains in bulk, and the result comes out as a win rate over a third of the pairs with no warning.",

    motivoNaoRespondeu:
      "The probe did not complete — this says nothing about the model. Check that Ollama is up.",
    motivoVazio: "It answered with empty text.",
    motivoNaoChamou:
      "The tool schema was sent and no tool call came back. The objective axis of the battery is out of reach for this model.",
    motivoSemSuporte:
      "The runtime refused the request: this model has no tool support at all. Not a probe failure — it is the most definitive answer this question can get.",
    motivoOutraFerramenta:
      "It called a tool that was not offered. It imitated the shape instead of using the schema, and in the batch this becomes an unregistered tool.",
    motivoNaoEJson:
      "It explained itself in prose instead of returning the object. No prompt tweak fixes this reliably.",
    motivoCamposErrados:
      "Valid JSON of something else. The verdict needs scores, winner and rationale.",
    motivoSchemaRecusou:
      "The field names are right and the shape is not — the almost-valid case, and the most treacherous of the three. It is also the only one a provider with json_schema support sometimes fixes.",
    motivoTruncado:
      "The verdict was cut at the probe's token ceiling, so the JSON never closed. This is a limit of the probe, not a failure of the model — the fix is a shorter rubric or a higher ceiling.",
  },

  /**
   * Os provedores de juiz. Estas chaves vinham de `bench` e nunca foram do
   * Bench: estavam la porque foi ali que a lista de provedores nasceu.
   */
  provedoresDeJuiz: {
    juizDescricao:
      "Who compares the answers of the two models. It is the only point in the platform where anything leaves your machine — which is why it says what it sends before sending it.",
    configurarTitulo: "Configure a Judge",
    configurarDescricao:
      "One Foundry deployment is enough for the live PoC. Configure GPT or Claude here; add another independent family only when you need a panel.",
    gptFamilia: "OpenAI family · deployment name required",
    claudeFamilia: "Anthropic family · uses the claude-sonnet-5 judge",
    chaveNaoVolta:
      "Saved on this machine and applied immediately. The key is never returned by the API.",
    gptAplicado: "GPT Judge settings saved — connection not tested yet.",
    claudeAplicado: "Claude Judge settings saved — connection not tested yet.",
    porqueMaisDeUmaFamilia: "When to use more than one Judge",
    regraJuriTexto:
      "One Judge produces a valid individual assessment and is enough for the short PoC. A panel is a stronger instrument: its jurors must come from independent families so correlated errors are not mistaken for agreement. A single-Judge run therefore has no inter-juror agreement metric.",
    assentoNaoSubstitui:
      "Every seat in the profile declares its own provider, and a missing credential in a seat is an error, not a silent substitution: a juror that asked for Gemini and got Claude would judge anyway, and lie in the manifest.",
    emUso: "in use",
    emUsoDica:
      "This is the one that runs when the judge is on. JUDGE_PROVIDER switches it.",
    outrasFamilias: "Other families",
    provedoresJuiz: "Judge providers",
    familiasComChave: (configurados: number, total: number) =>
      `${configurados} of ${total} families with a key`,
    provedorNaoConta:
      "The provider above does not count here: it is a deployment of Claude, not a new family. Treating it as one would let the jury rule approve a panel of correlated errors.",
    familiaRotulo: (familia: string) => `${familia} family`,
    trocaCom: (env: string) => ` · switch with ${env}`,
    precedenciaPrefixo:
      "With more than one configured, precedence decides — and",
    precedenciaSufixo:
      "has the final word. For the jury the seat rules: every juror in the profile declares its own provider, and a missing credential in a seat is an error, not a silent substitution.",
    apenasUmaFamilia:
      "Only one family available. Enough to judge, but not to form a jury: three seats from the same provider have correlated error, and inter-juror agreement would come out high by construction rather than by genuine accord.",
    nenhumaFamilia:
      "No Judge is configured yet. Add GPT or Claude above to automate the assessment. Blind review remains available without a Judge.",
  },

  config: {
    titulo: "Settings",
    descricao:
      "What has to be standing before you can study anything. It happens once and is rarely revisited — which is why it does not share menu space with the day-to-day work.",
    chaves: "API keys",
    chavesTexto:
      "Claude, OpenAI, Gemini and Microsoft Foundry. Judges and the remote routing target need credentials — and keys never come back out of the API.",
    semChave: "no key",
    modelos: "Models",
    modelosTexto:
      "Which models occupy the study seats, where each .gguf comes from, and whether they form a comparison or an identity control.",
    naoConfigurado: "not configured",
    juiz: "Judge",
    juizTexto:
      "Who compares the answers. The only point where anything leaves your machine.",
    ferramentas: "Tools",
    ferramentasTexto:
      "What the models are allowed to call. The executors are mocked and deterministic by requirement.",
    parametros: "Parameters",
    parametrosTexto:
      "Temperature, context and seed, applied equally to both seats so the run can be reproduced.",
  },

  chaves: {
    titulo: "API keys",
    descricao:
      "Judges and the remote routing target need credentials. Analysis uses the answers and labels already produced; it does not make another model call.",
    provedores: "Other providers",
    provedoresDescricao:
      "Configure only the services this study uses. Family labels prevent the same model family from being counted twice in a jury.",
    sombreada: "shell export ignored",
    sombreadaDica:
      "There is a different value exported in your shell for this provider, and it is NOT in use: what you saved here wins. The platform is local and single-user, so a key you pasted on screen should not be silenced by an export you forgot about — but the override is stated rather than silent. Remove the key here to go back to using the shell one.",
    doShell: "from the shell",
    doShellDica:
      "Exported in the shell before the server started. This screen cannot remove it.",
    salva: "saved",
    salvaDica:
      "Saved on this machine, in ~/.delphi/credentials.json. Mode 0600 on macOS and Linux; on Windows the mode is not enforced.",
    naoConfigurada: "not configured",
    substituir: "Replace the key…",
    colar: "Paste the key…",
    campoAriaLabel: (label: string) => `${label} API key`,
    aplicar: "Apply",
    remover: "Remove",
    guardar: "Keep it on this machine for the next boot",
    aplicada: (label: string) => `${label} key applied.`,
    oQueAcontece: "What happens to the key",
    aplicadaAgora:
      "It is applied to the running server immediately — no restart. Every code path reads the environment, so judging and routing see it at once.",
    nuncaVolta: "It never comes back out.",
    nuncaVoltaFim:
      "No route returns the value: this screen only ever learns whether a key is present and where it came from.",
    ondeFicaInicio: "With the checkbox on, it is written to",
    ondeFicaMeio: "with permission",
    ondeFicaFim:
      "— outside the repository, so no `git add` can ever publish it. On Windows that permission is not enforced: `chmod` there only toggles the read-only bit, so the file stays readable by other users of the machine. Being outside the repository holds everywhere; the mode does not.",
    shellGanha:
      "For the provider cards above, a key saved here wins and any different shell value is shown as ignored. The compatible endpoint slot is different: values exported before boot keep precedence until the server restarts.",

    // ── onde a chave nasce ──
    console: "Get a key",
    consoleDica: (label: string): string =>
      `Opens ${label}'s console in a new tab. This is where the key is created — not in the provider's billing page.`,
    conferido: (data: string): string =>
      `Console addresses checked on ${data}. Providers move them; if a link breaks, the fix is in one file.`,
    camadaGratis: "free tier",
    camadaGratisDica:
      "There is a way to try it without a card. The platform does not state limits: they change in weeks, and being wrong about money is the worst kind of wrong.",
    podeSerJurado: "juror",
    naoPodeSerJurado: "not for the jury",
    naoPodeSerJuradoDica:
      "The jury needs distinct families. Here the answering provider is not knowable, so two “different jurors” may be the same weights — and the agreement the report measures would come out high by construction.",

    // ── o slot compatível ──
    compatTitulo: "GPT/OpenAI via Microsoft Foundry or compatible endpoint",
    compatDescricao:
      "One address, many models, and a free tier to try the whole thing. Serves as a remote routing target and, for direct Foundry deployments, as a Judge. Arena candidates are the two local model seats.",
    compatFoundryDescricao:
      "Connect an OpenAI-family deployment from Microsoft Foundry. For the live PoC, enter its base endpoint, deployment name and key here.",
    compatProvedor: "Provider",
    compatEscolha: "Choose a provider…",
    compatModelo: "Model",
    compatModeloPlaceholder: "e.g. meta-llama/llama-3.3-70b-instruct:free",
    compatModeloDica:
      "Exactly as the provider names it — the id is copied from their catalogue. There is no default: a wrong name fails on the first call of the batch, and here it fails in the form.",
    compatDeployment: "Deployment",
    compatDeploymentPlaceholder: "e.g. gpt-5.6-sol",
    compatDeploymentDica:
      "Use the deployment name shown in Microsoft Foundry. This is not the display name of the underlying model.",
    compatBase: "Base URL",
    compatBaseDica:
      "Filled from the platform's table. Asking you to type it would be asking you to copy something Delphi already has.",
    compatBasePersonalizada: "Base endpoint",
    compatBasePlaceholder: "https://your-resource.services.ai.azure.com/models",
    compatBasePersonalizadaDica:
      "Copy the OpenAI-compatible base endpoint from your Foundry deployment. Delphi appends /chat/completions.",
    compatLigar: "Connect",
    compatDesligar: "Disconnect",
    compatLigado: (label: string): string =>
      `${label} settings saved — connection not tested yet.`,
    compatDesligadoAviso: "Slot disconnected.",
    compatUmSo:
      "One slot only. The three variables the compatible backend reads are process-wide, so there is no “OpenRouter and Groq at the same time”.",
    compatNaoJurado:
      "An aggregator cannot hold a jury seat: you cannot know which provider answered.",
    compatDiretoJurado:
      "This is a direct OpenAI-family deployment and can occupy an OpenAI jury seat.",
    compatGratisAviso:
      "A free tier often trains on what you send it. The platform promises your run data never leaves this machine — sending study cases to a free endpoint breaks that promise from the outside.",
    // ── o Foundry ──
    familia: "family",
    foundryTitulo: "Claude via Microsoft Foundry",
    foundryDescricao:
      "The same Claude models through an Azure AI deployment. Needs two things: the key and the resource — the key alone connects nothing.",
    foundryRecurso: "Resource",
    foundryRecursoPlaceholder:
      "my-resource  ·  or  https://my.services.ai.azure.com",
    foundryRecursoDica:
      "The name of the Azure AI resource, or the endpoint's full URL. Whichever you have — asking for the name from someone holding the URL would make you take an address apart for the platform to put it back together.",
    foundryFamiliaDica:
      "Foundry is a DEPLOYMENT of Claude, not a new family. Seated next to the Claude API in a jury it would be the same model counted twice, and the agreement between the two would come out near perfect — a high figure by construction, which is worse than no figure because it convinces.",
  },

  prontidao: {
    titulo: "If you run it now",
    tudoCerto: "Nothing in the way. Every check passed.",
    gravidade: {
      impede: "blocks",
      decida: "decide",
      avisa: "careful",
      ok: "confirmed",
    },
    medida: {
      geracoes: "generations",
      geracoesNota: "GPU time",
      juiz: "judge calls",
      juizNota: "usually paid",
      rotular: "pairs to label",
      rotularNota: "your own work",
    },
    etapa: {
      nome: { generate: "Generate", judge: "Judge", analyze: "Analyze" },
      pronta: "ready",
      bloqueada: "blocked",
      escolha: "needs a choice",
    },
    ollamaParado: "Ollama did not answer",
    ollamaParadoAcao: "Run `ollama serve` in another terminal.",
    modeloAusente: (nomes: string) => `Not registered in Ollama: ${nomes}`,
    modeloAusenteAcao:
      "Register the GGUF, or fix `ollama_name` in models.yaml.",
    modelosIguais: (a: string, b: string, prova: string) =>
      `'${a}' and '${b}' are the same model (${prova}).`,
    provaDigest: "same digest in Ollama",
    provaGguf: "same GGUF file",
    modelosIguaisAcao:
      "This is an identity control, not a model comparison. With the same weights and seed, expect identical or near-identical answers, ties, and no systematic side preference. Point one seat at other weights before claiming an augmentation effect.",
    modelosIncompativeis:
      "The two model seats differ in architecture, quantization or chat template.",
    modelosIncompativeisAcao:
      "You can compare their responses, but do not attribute the difference to data augmentation. For that claim, use distinct checkpoints with the same architecture, quantization and chat template.",
    modelosIlegiveis: "One or more model files could not be read.",
    modelosIlegiveisAcao:
      "Open Models and select an existing, valid GGUF file before generating.",
    controleIdentidadeConfirmado: (a: string, b: string, prova: string) =>
      `Identity control confirmed: '${a}' and '${b}' are the same model (${prova}).`,
    controleIdentidadeConfirmadoAcao:
      "Expected result: identical or near-identical answers, ties, and no systematic side or position preference. This does not measure augmentation.",
    controleIdentidadeInvalido:
      "Identity control declared, but the two seats use different weights.",
    controleIdentidadeInvalidoAcao:
      "Point both seats at the same GGUF and Ollama model, or change the profile design to `comparison`.",
    semCredencial: (faltando: string, total: string) =>
      `No credential for ${faltando} of ${total} jurors`,
    semCredencialAcao:
      "Open Settings > Judge to configure the Foundry deployments, or export the environment variables.",
    contaminacao: "Contamination will not be checked",
    contaminacaoAcao:
      "--training-ids <file> for a publishable run, or --allow-uncontaminated for an exploratory one.",
    semPreregistro: "Without pre-registration, analyze produces no report",
    semPreregistroAcao:
      "--preregistration <file> for a publishable run, or --exploratory for a cut that will NOT go into the paper.",
    perfilIlegivel: (erro: string) => `The profile did not load: ${erro}`,
    perfilIlegivelAcao: "Check profile.yaml, rubrica.yaml and bateria.json.",
  },

  estudo: {
    rodar: "Run the study",
    titulo: "Run the study",
    descricao: (perfil: string): string =>
      `The launcher generates the answer pair for "${perfil}". If a Judge is configured, it evaluates the pair too; either way, you can continue to blind review.`,
    confirmar: "Run all three",
    //: Quando uma etapa POSTERIOR esta bloqueada. Entregar o que da para
    //: entregar em vez de barrar: gerar nao precisa de credencial, leva horas, e
    //: a pessoa resolve a chave enquanto a GPU trabalha.
    rodarSoAte: (etapa: string): string => `Run ${etapa} only`,
    rodarDeNovo: "Run again",
    gerarEJulgar: "Generate and judge",
    gerarParaRotular: "Generate for blind review",
    corrijaBloqueios: "Resolve the blockers above",
    irParaRotulagem: "Open blind review",
    cancelar: "Hide progress (study continues)",
    custo: {
      gpu: "minutes of GPU",
      money: "costs money",
      none: "reads only",
    },
    falhou: "failed",
    falhouTexto:
      "The sequence stopped at the step above. The remaining steps were not run: judging a run that was never generated produces confusion, not an artefact.",
    pronto: "done",
    prontoTexto:
      "The run is on disk with its manifest — GGUF hashes, rubric, jurors, git SHA and platform. It is the artefact, and it is what a claim rests on.",
    prontoParaRotular:
      "The answer pairs are ready. Judge is still pending, but blind review can start now.",
    rotulagemCegaTitulo: "Blind review",
    paresNaDemo: (n: number): string =>
      `${n.toLocaleString()} ${n === 1 ? "pair" : "pairs"} in this run`,
    rotulagemCegaDescricao:
      "After generation, the button below opens one pair as First response and Second response. Model identity and the automated Judge vote stay hidden while you decide.",
    falhouAoIniciar: "The study could not be started.",
    qualPerfil: "Which study",
    escolhaPerfil: "Choose a profile…",
    semPerfilResolvido:
      "Pick which study to run. There is more than one profile on disk, and choosing for you would be guessing which one you meant — the next step spends GPU minutes.",
    nenhumPerfil:
      "There is no study profile on disk yet. A profile is the directory with profile.yaml, the case battery and the rubric — it is what says which models are compared, by which criteria, and by which jurors.",
    modoExploratorio: "Exploratory run for this demonstration",
    modoExploratorioDescricao:
      "The launcher skips the contamination check and generates one pair. Automated judging is optional; the blind human review is always available afterward. This demonstration is not publishable evidence.",
  },

  juri: {
    tituloDaSala: "The jury room",
    convocar: "Convene the jury",
    convocarDica:
      "Starts the number of requests shown beside the button immediately, using the same protocol as the batch — including the position swap.",
    deliberando: "Deliberating",
    desistir: "Hide deliberation (requests continue)",
    voltar: "Back to the transcript",
    avaliarRespostas: "Evaluate with jurors",
    avaliarRespostasDescricao:
      "Optional. Choose independent jurors only when you want a formal assessment of the latest pair; ordinary conversation does not need this step.",
    assentos: "Seats",
    escolherJurados: "Choose the jurors",
    semJurados: "No juror seated",
    semJuradosDica:
      "A jury needs at least two distinct families. Local models count — the law is about family, not about local versus remote.",
    familiaDesconhecida: "family unknown",
    painelNaoSeSustenta: "This is not a decorrelated panel",
    empate: "tie",
    semVeredito: "no valid verdict",
    inconsistente: "inconsistent under swap",
    absteve: "abstained",
    veredito: "Verdict",
    swapDiscordou: "the orders disagreed",
    swapDica:
      "The same juror gave opposite verdicts seeing the same content in the other order. That is a failure of the judge on this pair, not a tie.",
    naoEPainel: "not a panel",
    abstencoes: (n: number): string =>
      n === 1 ? "1 abstention" : `${n} abstentions`,
    concordancia: (pct: number): string =>
      `${pct}% of the consistent jurors voted for the winner.`,
    concordanciaSemPainel:
      "With jurors from the same family this figure comes out high by construction, and says nothing about agreement.",
    excluidos: (nomes: string): string =>
      `Excluded from the tally for inconsistency: ${nomes}. Recorded, never silent.`,
    chamadas: (n: number): string => `${n} judge calls`,
    rubrica: "rubric",
    precisaDePar:
      "Ask something first: the jury judges a pair of answers, and there is none yet.",
    candidatoSemFamilia:
      "One of the models being judged is not in the local list, so its family is unknown — the rule that a juror must not share a family with a candidate cannot be checked for it.",
    juradoDaFamiliaDoCandidato: (familia: string) =>
      `Unavailable: ${familia} is already one of the candidate families.`,
    familiasDosCandidatosDesabilitadas:
      "Candidate families are disabled here: a model cannot judge its own family. Configure GPT and Claude in Settings › Judge for the PoC panel.",
  },

  procedencia: {
    titulo: "Add a model",
    descricao:
      "Four ways in, and only one of them downloads anything. What the seat needs is a name it can call.",
    abaInstalado: "On this machine",
    abaArquivo: "Local file",
    abaHub: "Hugging Face",
    abaApi: "Remote API",

    // ── o hub ──
    placeholderBusca: "Search GGUF — model, family or author…",
    procurar: "Search",
    buscarPrimeiro: "Type a name and search",
    buscarPrimeiroDica:
      "The catalogue is large and the list is ordered by downloads, which is the cheap proxy for “this repository works”.",
    nenhumResultado: "Nothing found",
    nenhumResultadoDica:
      "Only repositories that publish GGUF appear here — that is the format Ollama runs. A repository with weights in another format will not show up.",
    precisaAceitar: "license",
    precisaAceitarDica:
      "This repository asks you to accept its license on the site first. Without a Hugging Face token the download fails, and the message would come from Ollama three screens away from where it could be understood.",
    quantizacoes: "Quantization, smallest first",
    quantizacoesDica:
      "Choosing a quantization is choosing how much VRAM to spend. Smaller runs on less and answers worse — and how much worse is exactly what the Arena is for.",
    abrirNoHub: "Open on Hugging Face",
    baixar: "Download",
    baixando: "Downloading",
    baixadoOk: (nome: string): string => `${nome} is ready to use.`,
    baixarDica:
      "Delphi hands the name to Ollama, which resolves the repository, downloads, converts and registers it. Gigabytes: leave the screen open.",

    // ── o que já está aqui ──
    instaladoVazio: "No model installed",
    instaladoVazioDica:
      "Nothing has been pulled on this machine yet. The Hugging Face tab downloads the first one.",
    semGguf: "no .gguf resolved",
    semGgufDica:
      "It answers in conversation, but it cannot enter a study: the report records the file's hash, and provenance without a file is a claim with nothing behind it.",
    usar: "Use",

    // ── arquivo ──
    arquivoCampo: "Full path to the .gguf",
    arquivoPlaceholder: "/Users/you/models/model-Q4_K_M.gguf",
    arquivoConferir: "Check",
    arquivoDica:
      "Read before accepting, not after: architecture and quantization that differ between seats invalidate the comparison, and finding that out at configuration time costs one click.",

    // ── api ──
    apiTexto:
      "There is nothing to download here — a remote provider runs the weights. What is missing is a key, and the keys screen has the link to each provider's console.",
    apiBotao: "Open the keys screen",
  },

  ferramentas: {
    titulo: "Tools",
    descricao:
      "With no active tool, the models answer from what they know — and the comparison stops measuring what you wanted to measure.",
    // O parágrafo do topo. Estava CRAVADO em inglês dentro do componente, e
    // aparecia assim no meio de uma tela em português — o mesmo defeito que a
    // `Prontidao` levou pela rede, aqui pela via mais simples de todas.
    intro:
      "The active set is always identical between the models being compared. The executors are mocked and deterministic — a varying result would invalidate the comparison. What is observed here is which tool each model chose to call, and with which arguments.",
    abrirAtivos: "Image assets",
    ativosDica: "Upload and catalog the images returned by the media tools.",
    semParametro: "no parameters",
    contrato: "Contract",
    deNome: "Give it a name.",
    adicionada: "Tool added.",
    nenhumaTitulo: "No tool registered",
    nenhumaDescricao:
      "With no tools, the models answer from what they know. Register the first one below.",
    nova: "New tool",
    novaSubtitulo: "It goes in active and visible to both models.",
    campoNome: "Name",
    placeholderNome: "myTool",
    campoOQueFaz: "What it does",
    ativasDeTotal: (ativas: number, total: number) =>
      `${ativas} of ${total} active`,
    nenhumaAtiva: "none active",
    semAtivaDica:
      "With no active tool, the models answer from what they know — and the comparison stops measuring tool choice.",
    apagar: "Delete",
    confirmarApagar: (nome: string) =>
      `Delete “${nome}”? Both models stop being able to call it.`,
  },

  parametros: {
    titulo: "Parameters",
    naoAplicado: "not applied",
    naoAplicadoDica:
      "There are unapplied edits. The server is still running the previous values.",
    identicos: "identical for both models",
    aplicados: "Applied to both models.",
    prefacio: "These parameters are applied",
    prefacioForte: "to both models",
    prefacioFim:
      ". It is what makes any difference between the columns come from training rather than from configuration.",
    instrucao: "Instruction",
    instrucaoDescricao:
      "The system prompt that opens every conversation, identical in both columns.",
    amostragem: "Sampling",
    amostragemDescricao: "How the model picks the next token.",
    reprodutibilidade: "Reproducibility",
    reprodutibilidadeDescricao: "The seed that feeds sampling for both models.",
    aleatoria: "random",
    vazioAleatorio: "Empty = random per turn",
    contexto: "Context",
    contextoDescricao:
      "How many tokens the model keeps in memory — and what that costs in VRAM.",
    aleatoriedade: "Randomness",
    massaAcumulada: "Cumulative mass",
    candidatos: "Candidates",
  },

  onboarding: {
    primeirosPassos: "first steps",
    voltarAosPrimeirosPassos: "Back to guided setup",
    naoLeuEstado: "Could not read the platform state",
    entrarNaPlataforma: "Enter the platform",
    continuar: "Continue",
    voltar: "Back",
    pular: "Skip and enter the platform",
    resolvidos: (feitos: number, total: number) =>
      `${feitos} of ${total} complete`,
    resolvaParaSeguir: "Complete this step to continue",
    voltarDepois:
      "You can return to this guide at any time from the bottom of the sidebar.",
    passoDe: (n: number, total: number) => `Step ${n} of ${total}`,
    opcionalAgora: "optional for now",
    passos: {
      tese: {
        titulo: "What Delphi is",
        resumo: "two models, measured judgment",
      },
      ollama: { titulo: "The engine", resumo: "start Ollama" },
      modelos: {
        titulo: "The two seats",
        resumo: "choose the local model or models",
      },
      juiz: { titulo: "The judges", resumo: "connect GPT and Sonnet" },
      rodada: {
        titulo: "The first run",
        resumo: "generate, judge, label, analyze",
      },
    },
    naoConfigurado: "not configured",
    naoRodando: "not running",
    // TRES exemplos, um por sistema. Um caminho de macOS na unica tela que pede
    // caminho digitado a mao deixa quem esta no Windows sem referencia — e ele e
    // exatamente quem mais precisa, porque a forma do caminho la e outra.
    caminhoExemplo:
      "/Users/you/models/m.Q4_K_M.gguf · /home/you/models/… · C:\\models\\…",
    modelosSalvos: "Models saved.",
    teseTitulo:
      "Which of two models is better — and how much can you trust the answer?",
    teseDescricao:
      "Most evaluation tools return a score. Delphi returns a score with uncertainty and measures the judge before trusting it.",
    ferramentaComumDiz: "A typical tool says",
    delphiDiz: "Delphi says",
    ferramentaComumResultado: "model B won 62%",
    delphiResultadoNota:
      "corrected for a judge that agrees with humans on 87% of cases and favors the first position in 5%",
    comoFunciona: "The four-step path",
    comoFuncionaDescricao:
      "Generate and judge produce data, manual labels measure the judge, and analysis combines everything. Each step stays separate because its cost is different.",
    porQueRotular: "Why label by hand",
    porQueRotularDescricao:
      "The judge is also an LLM: it can prefer longer answers or the first position. A small blind human sample measures that error so the final result is not merely one model's opinion about another.",
    motorTitulo: "The engine",
    noAr: "running",
    motorDescricao:
      "Ollama loads the local models and generates their answers. Delphi never talks to the GPU directly.",
    motorOk:
      "Ollama is answering. Nothing to do here; continue to the model seats.",
    instalarOllama: "1. Install Ollama, if needed",
    ouNoMac: "or, on a Mac,",
    manterOllama: "2. Leave it running",
    terminalOcupado:
      "The terminal stays busy while Ollama runs. Leave that window open.",
    verificarAgora: "Check now",
    verificandoAutomaticamente: "checking automatically every 3 seconds",
    modelosTitulo: "The two seats",
    configurado: "configured",
    modelosDescricao:
      "Choose what occupies A and B. For a training comparison, use different checkpoints with the same architecture, quantization and chat template.",
    modelosProveniencia:
      "Each seat needs the .gguf file on disk so Delphi can record its fingerprint and make the run reproducible.",
    escritoEm: "written to",
    juizTitulo: "The judges",
    juizDescricao:
      "The judges compare the two answers in the cloud. This is the only stage where study content leaves your machine.",
    configurarJuizes: "Configure one Foundry Judge",
    configurarJuizesDescricao:
      "For the short PoC, connect either GPT Sol or Sonnet 5. A second independent family is optional and turns the individual assessment into a panel.",
    abrirChaves: "Open API keys",
    porQueDuasFamilias: "When a second family matters",
    porQueDuasFamiliasDescricao:
      "One Judge is valid but has no inter-juror agreement. Add another independent family when you need a panel; repeating the same model is not independent evidence.",
    juizRespondendo: (rotulo: string) => `${rotulo} is responding.`,
    umaFamilia:
      "One family is ready: enough for this PoC, but not an independent panel.",
    primeiraRodada: "The first run",
    rodadasNoDisco: (n: number) =>
      n === 1 ? "1 study run" : `${n} study runs`,
    primeiraRodadaDescricao:
      "Use the one-pair PoC profile. It makes 2 local generations, up to 2 Judge calls and exactly 1 blind human choice.",
    jaTemRodadas: (n: number) =>
      n === 1
        ? "You already have 1 study run. Open the platform to follow its current stage."
        : `You already have ${n} study runs. Open the platform to follow their current stage.`,
    semRodada:
      "No study run yet. The synthetic examples are kept separate, so the Study screen will open clean and show this first step.",

    // Os quatro passos da tese, e o que cada um CUSTA — é o que decide se a
    // pessoa começa hoje.
    teseGerar: "both models answer the same battery of cases",
    teseGerarCusto: "costs GPU and time",
    teseJulgar: "a jury of LLMs compares the answers, pair by pair",
    teseJulgarCusto: "costs API money",
    teseRotular: "you label a sample by hand, not knowing which model is which",
    teseRotularCusto: "costs your hour",
    teseAnalisar:
      "out comes the number, with an interval, corrected for judge error",
    teseAnalisarCusto: "costs nothing",
    ondeLinhaDeComando: "command line",
    ondeInterfaceOuCli: "in the app or command line",
    ondeAqui: "here in the app",

    rodadaGerar:
      "Both seats answer the single case in the short profile. The exploratory option skips the contamination check and records that choice in the artefact.",
    rodadaJulgar:
      "The jury compares the answers, in both presentation orders. Needs a judge key.",
    rodadaRotular:
      "Open Blind review. Compare the two answers and choose the better one without knowing which model is which; no Judge key is required.",
    rodadaAnalisar:
      "The exploratory report demonstrates the output shape. One pair is intentionally too little evidence to compare the models.",
  },

  modelos: {
    naoRodando: "not running",
    ollamaNoAr: "Ollama is running",
    ollamaEsta: "Ollama is",
    naoAlcancouOllama: "Could not reach Ollama at localhost:11434.",
    ollamaExplicacao:
      "Ollama loads the models and generates the answers. Without it, there is nothing to configure here.",
    instaleEm: "Install it from",
    rodeNoTerminal: "and run this in a terminal you leave open:",
    // TRES exemplos, um por sistema. Um caminho de macOS na unica tela que pede
    // caminho digitado a mao deixa quem esta no Windows sem referencia — e ele e
    // exatamente quem mais precisa, porque a forma do caminho la e outra.
    caminhoExemplo:
      "/Users/you/models/m.Q4_K_M.gguf · /home/you/models/… · C:\\models\\…",
    depoisRecarregue: "Then reload this page.",
    jaNoOllama: "Already in Ollama",
    baixarRotulo: "Download",
    arquivoRotulo: ".gguf file",
    jaNoOllamaDica: "Pick from the models this Ollama already has.",
    baixarDica: "Pulls from the Ollama registry, with progress.",
    arquivoDica: "Points at a file on disk. It stays where it is.",
    origem: "Model source",
    ggufNaoAchado:
      "I could not find this model's .gguf file in Ollama's store. It can chat, but it cannot enter the study.",
    falhaNoDownload: "Download failed.",
    baixouSemGguf:
      "The model downloaded, but I could not find its .gguf file on disk.",
    podeConversarNaoEstudar: "It can chat, but it cannot enter the study.",
    downloadParaAssento: (assento: string) =>
      `When the download finishes, this model will be selected for seat ${assento}. Nothing changes in the study until you save below.`,
    cancelarDownload: "Stop download",
    downloadCancelado: (nome: string) => `Download of ${nome} stopped.`,
    baixadoNoAssento: (nome: string, assento: string) =>
      `${nome} downloaded and selected for seat ${assento}. Save the seats to apply it.`,
    notaSugestao: (_nome: string, notaOriginal: string) => notaOriginal,
    semModelosOllama:
      "Ollama has no models yet. Download one or point to a file.",
    modeloNoAssento: "Model that answers in this seat",
    selecioneModelo: "Select a model…",
    semArquivo: "no file",
    baixado: (nome: string) => `${nome} downloaded.`,
    outroNomeRegistro: "Or enter a name from the registry",
    baixar: "Download",
    catalogoCompletoPrefixo: "The full catalogue is at",
    catalogoCompletoSufixo: "The list above is a suggestion, not a limit.",
    caminhoArquivo: "File path",
    verificar: "Check",
    arrasteArquivo:
      "Drag the file from Finder or paste its path. The file stays where it is; nothing is copied.",
    semAugmentation: "No augmentation",
    assento: (key: string) => `Seat ${key}`,
    nenhumNoAssento: "No model selected",
    configurado: "currently configured",
    alteracaoPendente: "not saved yet",
    foraDosAssentos: "Installed in Ollama, but not selected for the study",
    foraDosAssentosDica:
      "Downloading puts a model in Ollama's local library. To use one of these, select it inside seat A or B and then save the seats.",
    pronto: "ready",
    remover: "Remove",
    nomeExibicao: "Display name",
    nomeOllama: "Name in Ollama",
    arquivo: "file",
    detalhesAvancados: "Display name and technical details",
    avisoComparacaoDescritiva:
      "The seats have structural differences. You can compare their answers, but this run alone cannot attribute the difference to data augmentation.",
    detalhesTecnicos: "Technical details",
    salvarModelos: (n: number) =>
      n === 1 ? "Save 1 model" : `Save ${n} models`,
    reinicieTitulo: "Restart the server to apply the change",
    reinicieDescricao:
      "Models are loaded at startup. Stop the server with Ctrl+C and run it again:",
    aplicadosAgora: "Applied now",
    aplicadosAgoraDescricao:
      "Arena and new conversations already use the seats above. No restart needed.",
    assentos: "Seats",
    assentosDescricao:
      "Choose the two models that answer as A and B. The automated Judge is configured separately and never occupies either seat.",
    ambosDePe: "both standing",
    umBastaParaConversar:
      "One model is enough to chat in the Arena, but not to compare.",
    escreveEm: "Writes to",
    descricao:
      "Choose which models answer as A and B. Downloading adds a model to Ollama; it enters the study only after you select it for a seat and save.",
    descricaoControle:
      "In this PoC, A and B intentionally use the same model. Downloaded models stay in Ollama's local library until you select one for a seat and save.",
    assentosDescricaoControle:
      "Keep the exact same model in A and B. The expected outcome is mostly ties and no consistent preference for either position.",
  },

  /**
   * As três telas do armazenamento: o banco, as conversas e os ativos.
   *
   * **Um espaço de nomes, e não três**, porque as três nascem da mesma spec e
   * dividem vocabulário — "sai de vista", "continua em disco", "digest". Separá-las
   * faria a mesma frase ser escrita duas vezes, e a segunda cópia é sempre a que
   * envelhece sozinha.
   */
  armazenamento: {
    comum: {
      indisponivelDica:
        "The most likely cause is the configured database not answering. The Storage screen says which mode is on and how to fix it.",
      irParaArmazenamento: "Open Storage",
      carregarMais: "Load more",
    },

    /**
     * O convite para RETOMAR, dentro da Arena e do Roteamento.
     *
     * Mora neste espaço de nomes, e não em `arena`/`relay`, porque é a mesma
     * frase nas duas telas — e porque a coisa que ela oferece é uma conversa
     * GRAVADA, que é vocabulário de armazenamento. Escrita duas vezes, a segunda
     * cópia seria a que envelhece sozinha.
     */
    retomada: {
      titulo: "Continue the last conversation",
      retomar: "Resume",
      retomarDica:
        "The recorded turns come back — the router's notes included, so the threshold still reclassifies them — and the next turn goes into this conversation. Typing without resuming starts a new one.",
      indisponivel:
        "The recorded conversations could not be read, so there is nothing to offer here:",
    },

    banco: {
      secao: "Setup",
      titulo: "Storage",
      descricao:
        "Where conversations and assets are kept. The on-disk backend is a supported mode — PostgreSQL is what you connect for massive testing and concurrent annotation.",
      modo: "Current mode",
      atende: "serving",
      naoAtende: "not serving",
      disco: "On-disk backend",
      discoDica:
        "Nothing to install and nothing to configure: `uv run delphi` is enough, and everything is written under the data directory.",
      postgres: "PostgreSQL",
      conectando: "Connecting",
      migrando: "Migrating",
      indisponivel: "Unavailable",
      migracaoFalhou: "Migration failed",
      schemaIncompativel: "Incompatible schema",
      desligado: "Disabled in this process",
      conectadoA: "Connected to",
      senhaMascarada:
        "The server masks the password, and it never travels back — not even masked into a form field.",
      origem: "Where the URL came from",
      origemShell: "shell export",
      origemShellDica:
        "It was exported before the server started. Disconnecting drops it for this session, and it comes back on the next boot.",
      origemArquivo: "saved here",
      origemArquivoDica:
        "Kept in `~/.delphi/credentials.json`, mode 0600, outside the repository.",
      versao: "Schema version",
      versaoDica: "Applied over available.",
      migracaoPendente: "Migration pending",
      migrar: "Apply migrations",
      migrou: "The schema is up to date.",
      erroMigrar: "The migration did not go through.",
      conectarTitulo: "Connect PostgreSQL",
      conectarDescricao:
        "Optional. Delphi opens the connection and reads the schema before switching anything — if the database does not answer, the backend that is serving keeps serving.",
      campoUrl: "Database URL",
      campoUrlAria: "PostgreSQL connection URL",
      campoUrlPlaceholder: "postgresql://user:password@host:port/database",
      campoOculto:
        "The field is masked because the URL carries the password. Use the example below if you started the bundled database.",
      usarExemplo: "Use the bundled example",
      usarExemploDica:
        "Fills the field with the URL that matches compose.yaml. The credential there is local and fictitious.",
      guardar: "Keep it for the next boot",
      conectar: "Connect",
      conectou: "Connected. Delphi now reads from PostgreSQL.",
      erroConectar: "The database did not accept the connection.",
      desconectar: "Disconnect",
      desconectou: "Back to the on-disk backend.",
      desconectarDica:
        "Conversations written to PostgreSQL go out of view, the same way the on-disk ones do when you connect. Nothing is deleted on either side.",
      dockerTitulo: "No database yet?",
      dockerDescricao:
        "compose.yaml brings a PostgreSQL on port 5433 — chosen so it does not collide with one you may already have installed.",
      dockerNaoExecuta:
        "This screen does not run Docker. Copy the command and run it in your terminal: a server that runs shell commands on the browser's request is a different class of problem.",
      avisoTitulo: "Before you connect",
      avisoConversas: (quantas: string, aoMenos: boolean): string =>
        `${quantas}${aoMenos ? "+" : ""} conversation(s) stored on disk will go out of view.`,
      avisoIntactas:
        "They stay on disk, untouched. What changes is where Delphi reads from — there is no import yet.",
      sombraTitulo: "There is an export that is not in use",
      sombraTexto:
        "DELPHI_DATABASE_URL is set in the environment, and the URL saved here replaced it. Changing that variable will not change anything until you disconnect.",
      erroLer: "Could not read the storage state",
      desligadoDica:
        "Storage is disabled in this process. Set DELPHI_DATABASE_URL and restart the server, or start it without disabling storage.",
    },

    conversas: {
      secao: "Explore",
      titulo: "Conversations",
      descricao:
        "Every Arena and Routing session that was recorded, most recently touched first.",
      /*
       * O ATALHO QUE TRAZ PARA CÁ, escrito uma vez e usado em duas telas.
       *
       * Conversations saiu da barra lateral: quem quer o histórico do que
       * acabou de fazer o procura DENTRO da Arena e do Routing, que é de onde
       * essas conversas saem. O rótulo é "History" e não "Conversations" de
       * propósito — o nome da tela responde "o que é isto?", e quem está no meio
       * de uma conversa pergunta outra coisa: "onde estão as anteriores?".
       */
      historico: "History",
      historicoDica:
        "The Arena and Routing conversations recorded so far. Reopen one and read the turns.",
      /*
       * E o caminho para os ativos sai daqui, porque as imagens do acervo são
       * exatamente as que apareceram nestas conversas. Fora deste contexto,
       * "Assets" é uma palavra que não diz de que acervo se trata.
       */
      ativosDica: "The images that showed up in these conversations.",
      filtroAria: "Filter by kind",
      todas: "All",
      arena: "Arena",
      /*
       * O rótulo do filtro seguiu o nome da tela; o VALOR não pode seguir. O
       * `kind` gravado no banco é `relay`, e traduzir identificador quebraria o
       * filtro em silêncio — ele deixaria de casar com o que está em disco.
       */
      relay: "Routing",
      arquivadasAria: "Archived conversations",
      soAtivas: "Active",
      comArquivadas: "With archived",
      arquivada: "archived",
      turnos: (n: number): string => `${n} ${n === 1 ? "turn" : "turns"}`,
      semNome: (tipo: string, n: number): string =>
        `${tipo} · ${n} ${n === 1 ? "turn" : "turns"}`,
      semNomeDica:
        "Nobody has named this one. The turn count is what identifies it until someone does.",
      renomear: "Rename",
      campoTitulo: "Conversation title",
      salvarTitulo: "Save the title",
      limparTitulo: "Leaving it empty clears the title.",
      renomeou: "Title saved.",
      arquivar: "Archive",
      desarquivar: "Unarchive",
      apagar: "Delete this conversation",
      apagarTitulo: "Delete this conversation?",
      apagarDescricao: "This one does not come back.",
      apagarAlternativa:
        "Archiving hides it and keeps it. Deleting removes the turns too, and a conversation that became a battery case cannot be recovered from anywhere.",
      apagarConfirmar: "Delete for good",
      apagou: "Conversation deleted.",
      verTurnos: "View turns",
      turnosTitulo: "Turns",
      turnosVazio: "No turn was recorded in this conversation yet.",
      turnoOrdinal: (n: number): string => `Turn ${n}`,
      entreguePor: "delivered by",
      erroNaResposta: "generation stopped midway",
      erroTurnos: "Could not read the turns",
      vazioTitulo: "No conversation recorded",
      vazioDescricao:
        "The Arena and Routing write here as you talk. Open one of them and ask something.",
      vazioFiltroTitulo: "Nothing under this filter",
      vazioFiltroDescricao:
        "No conversation of this kind was recorded. Try all of them, including the archived ones.",
      erroListar: "Could not list the conversations",
    },

    ativos: {
      secao: "Explore",
      titulo: "Assets",
      descricao:
        "The images the platform can show, addressed by digest — the same bytes get the same name on any machine, which is what lets a run claim it showed the same image as another.",
      soltar: "Drop the images here",
      soltarDica:
        "JPEG and PNG. The type is decided by the content, not by the file name or by what the browser declares.",
      escolher: "Choose files",
      escolherAria: "Choose image files to upload",
      enviando: "Uploading…",
      enviado: (nome: string): string => `${nome} added.`,
      jaExistia: (nome: string): string =>
        `${nome} was already in the collection — same bytes, same digest.`,
      erroGrande: (nome: string): string => `${nome} is too large.`,
      erroConteudo: (nome: string): string =>
        `${nome} is not something we can store: only JPEG and PNG, decided by the content.`,
      erroEnvio: (nome: string): string => `${nome} was not stored.`,
      dimensoes: (largura: number, altura: number): string =>
        `${largura} × ${altura}`,
      digest: "SHA-256",
      copiar: "Copy the full digest",
      copiou: "Digest copied.",
      //: Digest sem bytes. Estado legitimo — o vinculo e digest e nao chave
      //: estrangeira —, e o padrao do navegador para ele (imagem quebrada) le
      //: como defeito da TELA em vez de fato sobre o acervo.
      semBytes: "not in the store",
      naoCopiou: "The browser refused access to the clipboard.",
      miniaturaAlt: (nome: string): string => `Asset ${nome}`,
      noAcervo: (quantos: string): string => `${quantos} in the collection`,
      vazioTitulo: "No asset yet",
      vazioDescricao:
        "Drop a JPEG or a PNG above, or pick the files from disk. Nothing else on the platform needs to change.",
      erroListar: "Could not list the assets",

      // Catalogar: dizer que ESTE ativo é a ordem N de um imóvel. É o único
      // caminho pelo qual uma foto chega a uma conversa, e por isso mora ao
      // lado da imagem em vez de numa tela nova.
      catalogar: "Catalogue",
      catalogarDica:
        "Say which media this image is. The model asks for an order number, and the catalogue is what turns that number into these bytes.",
      catalogarImovel: "Property",
      catalogarOrdem: "Order",
      catalogarTipo: "Type",
      catalogarCategoria: "Category",
      catalogarSalvar: "Link",
      catalogarPronto: (imovel: string, ordem: number): string =>
        `Linked as order ${ordem} of ${imovel}.`,
      catalogarFalhou: "Could not catalogue this asset.",
      catalogarIncompleto: "Fill in property, order, type and category.",
      // O caminho para a visão por imóvel, que é onde a entrada digitada aqui
      // pode ser conferida ao lado das irmãs.
      verCatalogo: (imovel: string): string => `See ${imovel}'s catalogue →`,
    },
  },

  // O catálogo visto POR IMÓVEL, que é a forma da busca agêntica: o modelo pede
  // o catálogo do imóvel, lê as CATEGORIAS, e escolhe as ordens. Namespace
  // próprio e não dentro de `ferramentas` porque a seção é sobre o dado que a
  // ferramenta devolve, e o acervo também aponta para ela.
  catalogo: {
    titulo: "Catalogue by property",
    descricao:
      "The model asks for a property's catalogue, reads the categories, and picks the orders that answer the question. The category is the search index — it is the only part of the line that describes the content.",
    imovel: "Property",
    imovelNaLista: (imovel: string, quantas: number): string =>
      `${imovel} — ${quantas} ${quantas === 1 ? "media" : "medias"}`,

    ordem: "Order",
    tipo: "Type",
    categoria: "Category",

    linhaDoModelo: "Line the model reads",
    // Diz que a linha é a GRAVADA, e não a digitada. Sem isso alguém edita a
    // categoria, vê a linha antiga logo abaixo e conclui que a tela travou.
    linhaDesatualizada: "Unsaved — this line still shows what is stored.",

    // O aviso mais valioso da tela, e o mais silencioso sem ela: uma categoria
    // que não descreve não quebra nada, só faz a rodada medir sorte.
    categoriaFraca:
      "This category does not describe the content, so it cannot be searched for. The model picks orders by category alone.",
    ordemOcupada: (ordem: number): string =>
      `Order ${ordem} already belongs to another media of this property. Saving replaces it.`,
    buracoNaSequencia: (faltando: string): string =>
      `Gaps in the sequence: ${faltando}. The model reads the orders it is given, and never asks for one that is missing.`,

    miniaturaAlt: (ordem: number, categoria: string): string =>
      `Order ${ordem}: ${categoria}`,

    incompleto: "Fill in order, type and category.",
    salvo: (imovel: string, ordem: number): string =>
      `Saved as order ${ordem} of ${imovel}.`,
    falhouAoSalvar: "Could not save this media.",

    vazioTitulo: "No property has a catalogue yet",
    vazioDescricao:
      "Catalogue an image in Tools › Image assets to say which property and which order it is. It shows up here right after.",
    imovelVazioTitulo: "This property has no media",
    imovelVazioDescricao:
      "Every media of this property was uncatalogued. The bytes are still in the store.",

    erroListar: "Could not list the catalogued properties",
    erroImovel: "Could not load this property's catalogue",
  },

  // As imagens que uma resposta mostrou. Namespace próprio porque quatro telas
  // o usam — Arena, Roteamento, Conversas e o acervo —, e pendurá-lo em uma
  // delas faria as outras três importarem a vizinha.
  midias: {
    mostradas: (quantas: number): string =>
      quantas === 1
        ? "Shown in this answer"
        : `Shown in this answer (${quantas})`,
    resultadosDeImoveis: "Property results",
    dadosDoCatalogo: "Catalogue data",
    encontrados: (quantos: number): string =>
      quantos === 1 ? "1 property found" : `${quantos} properties found`,
    resultadosOcultos: (visiveis: number, ocultos: number): string =>
      `Showing the first ${visiveis}. ${ocultos} more remain in the technical trace; refine the search to narrow the list.`,
    nenhumImovel: "No property matched this search.",
    imagensApresentadas: "Media shown in the answer",
    nenhumaMidia: "No media was returned for this property.",
    imovel: "Property",
    midia: "Media",
    arquivo: "File",
    disponivel: "available",
    indisponivel: "unavailable",
    quartos: (n: string): string => `${n} bd`,
    banheiros: (n: string): string => `${n} ba`,
    area: (n: string): string => `${n} m²`,
    semArquivoCatalogado: "Media not catalogued",
    semDigest: "no content digest",
    abrirArquivo: "Open file",
    fotoAnterior: "Previous photo",
    proximaFoto: "Next photo",
    galeriaRolavel: "Property photos; scroll horizontally",
    miniaturaDoImovel: (categoria: string, imovel: string): string =>
      `${categoria} of property ${imovel}`,
    rastroTecnico: "Technical tool trace",
    miniaturaAlt: (digest: string): string => `Image ${digest}`,
    semBytes: "not in the store",
  },
} satisfies Record<string, Record<string, unknown>>;

/** A forma exigida dos dois idiomas. Ver a nota do módulo. */
export type Dicionario = typeof EN;

const PT: Dicionario = {
  comum: {
    voltar: "Voltar",
    voltarAosPrimeirosPassos: "Voltar aos primeiros passos",
    cancelar: "Cancelar",
    salvar: "Salvar",
    descartar: "Descartar",
    apagar: "Apagar",
    fechar: "Fechar",
    carregando: "Carregando…",
    tentarDeNovo: "Tentar de novo",
    naoCarregou: "Não foi possível carregar",
    semCredencial: "sem credencial",
    naoMedido: "não medido",
    custaApi: "Chama a API.",
    seguraGpu: "Segura a GPU.",
  },

  nav: {
    grupoEstudo: "Estudo",
    grupoExplorar: "Explorar",
    models: "Modelos",
    runs: "Estudo",
    label: "Anotação cega",
    routing: "Roteamento",
    arena: "Arena",
    relay: "Roteamento",
    aptidao: "Aptidão",
    conversas: "Conversas",
    ativos: "Ativos",
    docs: "Passo a passo",
    settings: "Configuração",
    secoes: "Seções",
    pularParaConteudo: "Pular para o conteúdo",
    abrirMenu: "Abrir menu",
    fecharMenu: "Fechar menu",
    recolher: "Recolher a navegação",
    expandir: "Expandir a navegação",
    procurarRodada: "Procurar uma rodada",
    ambienteNaoVerificado: "Ambiente não verificado",
    ollamaParado: "O Ollama não está rodando",
    semModelo: "Nenhum modelo configurado",
    verificando: "verificando…",
    subtitulo: "Oráculo de LLM",
  },

  naoEncontrado: {
    titulo: "Esta página não existe",
    descricao: (caminho: string) => `Nada responde em ${caminho}.`,
    acao: "Ir para as rodadas",
  },

  aparencia: {
    titulo: "Aparência e idioma",
    descricao:
      "As duas escolhas ficam guardadas nesta máquina e valem em todas as telas — inclusive na de entrada.",
    tema: "Tema",
    temaEscuro: "Escuro",
    temaClaro: "Claro",
    temaNota:
      "Escuro é o padrão: esta é uma tela em que se lê número por horas seguidas.",
    idioma: "Idioma",
    idiomaNota:
      "Nome de comando, nome de arquivo e identificador de rodada nunca são traduzidos — são o que você copia e cola.",
  },

  runs: {
    titulo: "Rodadas",
    descricao:
      "O resultado: qual modelo venceu, com margem de erro, saúde do juiz e proveniência. Cada rodada é um diretório imutável — e uma URL que se cola num chat.",
    noDisco: (n: string) => `${n} no disco`,
    naoAnalisadas: (n: string) => `${n} sem análise`,
    naoAnalisadasDica:
      "Julgada, mas sem relatório. Analisar não custa GPU nem API.",
    filtroAria: "Filtro",
    filtroTodos: "Todas",
    filtroPublicavel: "Publicável",
    filtroPublicavelDica: "analisada, fora do modo rápido, com GPU",
    filtroPendente: "Não analisadas",
    erroListar: "Não foi possível listar as rodadas",
    erroRelatorio: "Não foi possível ler o relatório desta rodada.",
    semRunsTitulo: "Ainda não há rodada",
    semRunsDescricao:
      "Uma rodada nasce na linha de comando, não aqui: é lá que a proveniência existe — o SHA do git, a plataforma, a impressão digital de cada GGUF.",
    colecaoAria: "Coleção de rodadas",
    rodadasDoEstudo: (n: string) => `Rodadas do estudo · ${n}`,
    exemplos: (n: string) => `Exemplos · ${n}`,
    primeiraRodadaTitulo: "Tudo pronto para a primeira rodada",
    primeiraRodadaDescricao:
      "Os exemplos ficam numa visão separada. Inicie agora a PoC de um par; a nova rodada aparecerá aqui assim que for criada.",
    prefereTerminal: "Prefere usar o terminal?",
    semExemplosTitulo: "Nenhuma rodada de exemplo",
    semExemplosDescricao:
      "Gere os exemplos sintéticos apenas quando quiser inspecionar todos os estados do relatório sem usar GPU ou APIs.",
    exemplosAviso:
      "Exemplos sintéticos da interface. Eles exercitam os estados do relatório, mas não são evidência do estudo e ficam separados das rodadas reais.",
    semFiltroTitulo: "Nenhuma rodada corresponde a este filtro",
    semFiltroPublicavel:
      "Publicável exige análise concluída, veredito válido, contaminação checada, execução em GPU e ausência de modo rápido. Nenhuma rodada cumpre todos os requisitos.",
    todasAnalisadas: "Todas as rodadas já foram analisadas.",
    taxaDeVitoria: (modelo: string) => `Taxa de vitória de ${modelo}`,
    faltaAnaliseDica: "Falta rodar `delphi analyze`.",
    semRelatorio: "sem relatório",
    casos: (n: string) => `${n} casos`,
    amostras: (n: string) => `${n} amostras`,
    juri: (n: string) => (n === "1" ? "1 juiz" : `júri de ${n}`),
    julgadaSemAnalise: "Julgada, não analisada. O relatório aparece depois de",
    geradaSemJulgamento: "Gerada, ainda não julgada. Agora rode",
    eDepois: ", e depois",
    proximoJulgar: "Pronta para anotação cega ou julgamento automático.",
    proximoAnalisar: "Julgada. Analise para gerar o relatório.",
    anotarAgora: "Anotar às cegas",
    abrirRelatorio: "Abrir relatório",
    abrirRun: "Abrir rodada",
    ressalvaRapida: "modo rápido",
    ressalvaRapidaDica:
      "Esta rodada não é publicável. O modo rápido não reduz sozinho casos, amostras ou chamadas do júri; ele apenas marca a rodada como ensaio.",
    ressalvaCpuDica:
      "Na CPU, a vazão cai por ordens de grandeza. Os resultados de latência são suprimidos porque seriam enganosos.",
    ressalvaAceleracao: "aceleração não medida",
    ressalvaAceleracaoDica:
      "Não se sabe se uma GPU foi usada. Sem essa informação, a latência não pode ser comparada.",
    ressalvaArvoreSuja: "árvore suja",
    ressalvaArvoreSujaDica:
      "Havia alterações sem commit quando a rodada foi gerada. O SHA do manifesto não reconstrói exatamente aquele código.",

    // IntervalBar — a barra de intervalo, compartilhada com a página do run.
    // Ver a nota no lado EN: a palavra "decisivo" saiu daqui e foi para o selo
    // da DECISÃO, que é quem lê o instrumento junto com o intervalo.
    decisivo: "exclui o nulo",
    decisivoDica: (nulo: string) => `O intervalo não contém ${nulo}.`,
    cruzaONulo: "cruza o nulo",
    cruzaONuloDica: (nulo: string) =>
      `O intervalo contém ${nulo}: os dados não distinguem os dois modelos.`,
    naoEstimavel: "não estimável",
    excluiONuloFrase: "O intervalo exclui o nulo.",
    cruzaONuloFrase: "O intervalo cruza o nulo.",
    nulo: "nulo",
    corrigidoPeloErro: "corrigido pelo erro do juiz ·",
    intervaloBootstrap: (confianca: string) =>
      `intervalo de ${confianca}, bootstrap hierárquico`,
    paresDecididos: (n: string) => `${n} pares decididos`,

    // OrderTable — auditoria do swap.
    semAuditoria:
      "Nenhum par foi julgado nas duas ordens — sem troca, não há o que auditar.",
    resumoAuditoria: (
      total: string,
      acordo: string,
      contradicao: string,
      misto: string
    ) =>
      `De ${total} pares: ${acordo} em concordância, ${contradicao} contraditórios, ${misto} mistos.`,
    categoria: "Categoria",
    pares: "Pares",
    proporcao: "Proporção",
    categorias: {
      aa: {
        rotulo: "Concordância em A",
        leitura: "as duas ordens escolheram A",
      },
      bb: {
        rotulo: "Concordância em B",
        leitura: "as duas ordens escolheram B",
      },
      ee: {
        rotulo: "Concordância no empate",
        leitura: "as duas ordens empataram",
      },
      ab: {
        rotulo: "Contradição A→B",
        leitura: "a ordem AB escolheu A, a ordem BA escolheu B",
      },
      ba: {
        rotulo: "Contradição B→A",
        leitura: "a ordem AB escolheu B, a ordem BA escolheu A",
      },
      mixed: {
        rotulo: "Mista",
        leitura: "uma ordem empatou, a outra decidiu",
      },
    },

    // StageRail — até onde o run chegou.
    etapaFrozen: "Congelada",
    etapaFrozenDescricao: "bateria copiada para dentro da rodada",
    etapaGenerated: "Gerada",
    etapaJudged: "Julgada",
    etapaAnalyzed: "Analisada",
    etapaFaltando: (comando: string) => `Falta: ${comando}`,
    estagioDaRodada: (rotulo: string) => `Estágio da rodada: ${rotulo}`,
  },

  run: {
    titulo: "Rodada",
    voltarTodas: "Todas as rodadas",
    exemploSintetico: "exemplo sintético",
    contaminacaoLabel: "Checagem de contaminação",
    contaminacaoNaoChecada: "não checada · apenas exploratório",
    contaminacaoResumo: (checados: string, excluidos: string) =>
      `${checados} IDs de treino checados · ${excluidos} casos excluídos`,

    // ── A DECISÃO ─────────────────────────────────────────────────────────
    decisaoMelhor: (modelo: string): string => `${modelo} é melhor.`,
    decisaoVenceEm: (n: string, d: string): string =>
      `Vence em ${n} de cada ${d} pares decididos.`,
    decisaoIndecisaTitulo: "Não dá para dizer ainda.",
    decisaoIndecisaFrase: "O intervalo atravessa o empate.",
    decisaoSemCalibracaoTitulo: "Promissor, mas ainda sem calibração.",
    decisaoSemCalibracaoFrase:
      "O intervalo bruto exclui o empate, mas ainda não há consenso humano independente para medir o erro do Judge. Não anuncie um vencedor.",
    comparacaoDescritivaTitulo: "Comparação descritiva de respostas",
    comparacaoDescritivaFrase:
      "Estes modelos diferem em arquitetura, quantização ou chat template. O resultado compara suas respostas neste protocolo; ele não isola o efeito do data augmentation.",
    decisaoControleTitulo: "Controle de identidade — sem modelo vencedor.",
    decisaoControleFrase:
      "Leia os empates, a consistência do swap e o viés de posição. Esta rodada testa o instrumento; não compara tratamentos de treino.",
    decisaoNaoValeTitulo: "Este resultado não vale.",
    decisaoSelo: {
      decisive: "decisivo",
      inconclusive: "inconclusivo",
      uncalibrated: "sem calibração",
      untrustworthy: "não vale",
      control: "controle de identidade",
    },
    decisaoMotivo: {
      "quick-mode":
        "a rodada foi marcada como modo rápido e não sustenta afirmação",
      "position-bias":
        "o juiz muda de opinião quando as respostas trocam de lugar",
      "judge-at-chance": "o juiz concorda com o humano pouco acima do acaso",
      "human-disagreement":
        "os anotadores humanos não concordam o bastante para a rubrica sustentar um vencedor",
      "no-human-calibration": "ainda não há consenso humano independente",
    },

    // ── ONDE ganha e onde perde ───────────────────────────────────────────
    recorteTitulo: "Onde ganha e onde perde",
    recorteDescricao: (modelo: string): string =>
      `O mesmo desfecho, fatiado pelas categorias que a bateria declara — lido para ${modelo}, em pontos de distância do empate.`,
    recorteGanha: "Onde ganha",
    recortePerde: "Onde perde",
    recorteDecididos: (n: string): string => `${n} decididos`,
    recorteNada:
      "Nenhuma categoria tem pares decididos suficientes para reportar taxa.",
    recorteSuprimidas: "Poucos pares para dizer",
    recorteSuprimida: (categoria: string, n: string, minimo: string): string =>
      `${categoria} · ${n} pares decididos, ${minimo} exigidos`,
    recorteNota:
      "Recorte exploratório, e ele não traz marca de significância por linha de propósito: nove intervalos de 95% lado a lado não são nove testes — sob o nulo, ao menos um deles exclui o empate em cerca de uma rodada em três. Sirva-se dele para decidir onde olhar em seguida; quem decide se o modelo é melhor é o desfecho primário único.",
    recorteMisto: "recorte misto",
    recorteMistoDica:
      "Parte da bateria declara categoria e parte cai no eixo. As linhas se sobrepõem e não somam o total.",

    // ── O recolhido ───────────────────────────────────────────────────────
    comoFoiMedido: "Como isso foi medido",
    intervaloAindaAssim:
      "O intervalo abaixo exclui o empate mesmo assim — e é exatamente por isso que ele não basta sozinho: a leitura acima pesa também o instrumento.",

    semAnaliseTitulo: "A análise ainda não rodou",
    semAnaliseDescricao: (n: string) =>
      `Esta rodada tem ${n} veredictos no disco e nenhum relatório. Analisar não custa GPU nem API e pode ser feito aqui, sem abrir o terminal.`,
    rodarAnalise: "Rodar análise",
    rodandoAnalise: "Analisando…",
    preparandoAnalise: "Preparando a rodada…",
    falhaAnalise: "A análise falhou. Revise a última mensagem e tente de novo.",
    desfechoPrimario: "Desfecho primário",
    taxaDeVitoriaModelo: (modelo: string) =>
      `Taxa de vitória do modelo ${modelo}`,
    reamostragem: (clusters: string, decididos: string, total: string) =>
      `Reamostragem hierárquica de fora para dentro — ${clusters} clusters de conversa, ${decididos} pares decididos de um total de ${total}. A correção do erro do juiz acontece`,
    dentroDoLoop: "dentro do laço",
    reamostragemFim:
      ": cada iteração reamostra também o padrão-ouro, e assim o intervalo carrega a incerteza do instrumento junto com a do experimento.",
    semIntervalo:
      "Sem intervalo: o bootstrap exige um número mínimo de clusters de conversa distintos. A taxa observada foi",
    semIntervaloFim: "— um ponto sem intervalo não sustenta afirmação.",
    latenciaSuprimida: "Latência suprimida",

    saudeDoJuiz: "Saúde do juiz",
    saudeDoJuizDescricao:
      "O instrumento também é medido — estes três dizem o quanto confiar no número acima",
    inconsistencia: "Inconsistência",
    inconsistenciaAlta: "alta",
    inconsistenciaAltaDica: (limiar: string) =>
      `Acima de ${limiar}: o juiz muda de opinião com a ordem numa fração grande dos pares.`,
    inconsistenciaDica: (convencao: string, n: string) =>
      `fração de pares em que as duas ordens discordam · convenção ${convencao} · ${n} pares`,
    semParesNasDuasOrdens: "nenhum par julgado nas duas ordens",
    viesDePosicao: "Viés de posição",
    significativo: "significativo",
    viesSignificativoDica: "A preferência por uma posição não é ruído.",
    viesDica: (favours: string, p: string, n: string) =>
      `lift sobre 1/2 — favorece a posição ${favours} · ${p} · ${n} pares decisivos`,
    naoEstimavelVies: "não estimável sem pares decisivos nas duas ordens",
    verbosidade: "Verbosidade",
    forte: "forte",
    verbosidadeForteDica: "O tamanho da resposta explica boa parte do voto.",
    verbosidadeDica: (delta: string, n: string) =>
      `τ_b entre a diferença de tamanho e o veredicto · δ de Cliff ${delta} · ${n} pares`,
    poucasObservacoes: "poucas observações",
    auditoriaDoSwap: "Auditoria do swap",

    independenciaDoJuri: "Independência do júri",
    independenciaDoJuriDescricao: (n: string) =>
      `${n} jurados comparados ao longo da bateria — concordância alta só é evidência útil quando os assentos são realmente independentes`,
    kappaEntreJurados: "κ médio entre jurados",
    kappaEntreJuradosDica:
      "Concordância par a par corrigida pelo acaso; confira a família de cada assento antes de ler o número como evidência independente.",
    unanimidadeDoJuri: "Unanimidade do painel",
    unanimidadeDoJuriDica: (n: string) =>
      `${n} pares com pelo menos dois votos`,
    descartesDoJuri: "Jurados descartados",
    descartesDoJuriDica:
      "Taxa por assento excluído por abstenção ou inconsistência entre as ordens de apresentação.",

    calibracaoHumana: "Calibração humana",
    semGoldSetDescricao:
      "Sem padrão-ouro não há como saber o quanto o juiz erra",
    semAnotadoresTitulo: "Ninguém anotou esta rodada",
    semAnotadoresDescricao:
      "α diz se a rubrica é operacionalizável, o reteste dá o teto da tarefa, e a matriz de confusão é o que corrige a taxa observada. Sem anotação, o número principal fica sem correção.",
    abraRotular: "abra Anotação cega e escolha esta rodada",
    anotadores: (n: number, formatado: string) =>
      n === 1 ? `${formatado} anotador` : `${formatado} anotadores`,
    paresAdjudicados: (n: string) => `${n} pares com consenso unânime`,
    baixo: "baixo",
    alphaBaixoDica: (limiar: string) =>
      `Abaixo de ${limiar}: os anotadores não estão aplicando a mesma régua.`,
    alphaDica:
      "entre anotadores, sobre rótulos independentes — mede se a rubrica é operacionalizável",
    tetoDaTarefa: "Teto da tarefa",
    tetoDica:
      "confiabilidade intra-anotador, a partir do reteste — nenhum juiz supera isto",
    retestes: (n: number, formatado: string) =>
      n === 1 ? `(${formatado} reteste)` : `(${formatado} retestes)`,
    kappaDoJuiz: "κ do juiz",
    kappaBaixoDica: "O juiz concorda pouco com o consenso humano.",
    kappaDica: (n: string) =>
      `contra o consenso humano unânime · ${n} pares em comum`,
    matrizConfusao: (modelo: string) =>
      `Matriz de confusão do juiz · positivo = modelo ${modelo}`,
    sensibilidade: "Sensibilidade",
    especificidade: "Especificidade",
    informednessDica: "sens + espec − 1; zero significa um juiz sem informação",
    padraoOuro: "Padrão-ouro",
    padraoOuroDica: "pares com juiz e consenso",

    proveniencia: "Proveniência",
    codigo: "Código",
    arvoreSuja: "árvore suja",
    arvoreSujaDica:
      "Havia alterações sem commit. O SHA não reconstrói esta rodada.",
    iniciado: "Início",
    duracao: "Duração",
    geracao: "Geração",
    bateria: "Bateria",
    perfil: "Perfil",
    desenhoDoEstudo: "Desenho do estudo",
    comparacao: "comparação de modelos",
    controleIdentidade: "controle de identidade",
    rubrica: (id: string | null) => (id ? `Rubrica · ${id}` : "Rubrica"),
    plataforma: "Plataforma",
    modelos: "Modelos",
    proximoPasso: "Usar o resultado",
    exportarPares: "Exportar preferências humanas",
    exportarDescricao:
      "Exporte pares de preferência prontos para treino. O comando também relata o peso medido do Judge e cada exclusão; a proveniência permanece no manifesto da rodada.",
    exportarDescricaoExploratoria:
      "O estudo não sustenta uma alegação de vencedor, mas as preferências humanas unânimes ainda podem ser exportadas. Revise as exclusões e mantenha o manifesto da rodada junto ao dataset.",
  },

  label: {
    titulo: "Anotação cega",
    descricao:
      "Compare duas respostas e escolha a melhor sem ver qual modelo escreveu cada uma. Esta etapa manual não precisa de credencial de Judge.",
    semRunTitulo: "Nenhum par para anotar",
    semRunDescricao:
      "Primeiro gere um par de respostas. Depois você poderá compará-las aqui sem configurar um Judge automático.",
    criarPrimeiraRodada: "Gerar um par de respostas",
    importarPerguntas: "Importar lote de perguntas",
    importarPerguntasDescricao:
      "Importe perguntas; os dois modelos locais respondem; o Delphi embaralha os lados e cria a fila cega. Nenhum Judge pago é chamado.",
    perfilDoLote: "Configuração do estudo",
    arquivoDePerguntas: "Arquivo de perguntas",
    formatosImportacao:
      "TXT: uma pergunta por linha. CSV: coluna message ou pergunta. JSON/JSONL: message e, opcionalmente, id, title e category.",
    validandoArquivo: "Validando o arquivo…",
    previewImportacao: (perguntas: number, geracoes: number) =>
      `${perguntas} perguntas válidas · ${geracoes} gerações locais`,
    importacaoExploratoria:
      "Isto cria uma rodada rápida e exploratória. As perguntas só entram na revisão depois que as duas respostas forem geradas.",
    gerarPares: (n: number) =>
      n === 1 ? "Gerar 1 par cego" : `Gerar ${n} pares cegos`,
    gerandoPares: "Gerando as duas respostas…",
    entrarNaFila: "Começar uma anotação cega",
    rodadasComPares: (n: number, formatado: string) =>
      n === 1
        ? `${formatado} rodada com pares completos`
        : `${formatado} rodadas com pares completos`,
    campoRun: "Rodada",
    paresContagem: (n: number, formatado: string) =>
      n === 1 ? `${formatado} par` : `${formatado} pares`,
    modoRapidoSufixo: " (modo rápido)",
    modoRapido: "modo rápido",
    modoRapidoDica:
      "Marcada como não publicável; esta opção não reduz sozinha casos, amostras ou chamadas do júri.",
    avisoModoRapido: "Marcada como ensaio, então o relatório",
    recusa: "se recusa",
    avisoModoRapidoFim:
      "a produzir uma tabela de artigo a partir disto — melhor saber antes de gastar três horas.",
    quemEstaRotulando: "Quem está anotando",
    placeholderNome: "seu nome ou apelido",
    notaNome:
      "O nome define sua fila e a ordem em que os pares aparecem. Use sempre o mesmo — trocá-lo cria uma fila nova e perde o progresso.",
    comecar: "Começar anotação cega",
    escrevaNome: "Escreva um nome acima para abrir sua fila.",
    sairDaFila: "Sair da fila",
    cegamentoAtivo:
      "Anotação cega: nomes dos modelos, lados originais e voto do Judge automático ficam ocultos enquanto você decide.",
    cegamentoCurto: "Anotação cega ativa · identidade e voto do Judge ocultos",
    criteriosDaRubrica: "Observe",
    detalharCriterios: "Detalhar por critério (opcional)",

    confiancaBaixa: "Baixa",
    confiancaMedia: "Média",
    confiancaAlta: "Alta",
    primeiraResposta: "Primeira resposta",
    segundaResposta: "Segunda resposta",
    notaAriaLabel: (criterio: string, n: string) => `${criterio}: nota ${n}`,
    anotandoComo: "Anotando como",
    filaTerminada: "Fila terminada",
    filaTerminadaDescricao: (n: string) =>
      `${n} pares anotados. O Delphi usa o consenso humano unânime como referência e relata divergências como exclusões; ainda não existe uma tela de adjudicação conjunta.`,
    abrirRodada: "Abrir estado da rodada",
    nadaParaRotular: "Nada para anotar",
    nadaParaRotularDescricao: "Esta rodada não tem nenhum par completo gerado.",
    semParesCompletos: "Esta rodada não tem pares completos gerados.",
    qualRespondeuMelhor: "Qual respondeu melhor?",
    primeira: "Primeira",
    empate: "Empate",
    segunda: "Segunda",
    confiancaPergunta: "O quanto você confia nessa escolha?",
    marcarBaixaPrefixo: "Marcar",
    baixaAdj: "baixa",
    marcarBaixaSufixo:
      "não é fraqueza: registra a incerteza para revisão posterior. A análise atual ainda inclui todos os rótulos enviados.",
    nota: "Nota",
    opcionalParen: "(opcional)",
    notaPlaceholder: "Só se algo na rubrica não cobriu este par.",
    tecladoEscolhe: "escolhe",
    tecladoConfianca: "confiança",
    tecladoEnvia: "envia",
    salvando: "Salvando",
    proximoPar: "Próximo par",
    concluir: "Concluir anotação",
    falhaCarregar: "Falha ao carregar o próximo par.",
    falhaSalvar: "Falha ao gravar a anotação. Nada foi perdido.",
  },

  routing: {
    descricao:
      "Vale enviar ao modelo remoto só as mensagens que precisam dele? E — mais interessante para um estudo — a aumentação de dados muda o quanto o modelo é roteável? Um modelo melhor escala menos, e isso vira dinheiro.",
    semCurvaTitulo: "Ainda não há curva",
    semCurvaDescricao:
      "A curva é uma medição sobre uma rodada congelada, e ela sai de três comandos — cada um lê o que o anterior escreveu. Se o que você quer é VER o roteador decidir, isso acontece no roteador ao vivo, turno por turno.",
    abrirAoVivo: "Abrir o roteador ao vivo",
    passoLabel:
      "Rotula, mensagem por mensagem, se o modelo local já resolve sozinho.",
    passoRemote:
      "Gera as respostas do alvo remoto, para ter algo com que comparar.",
    passoRoute:
      "Varre o orçamento de escalação e grava a curva. Só lê o disco.",
    semCurvaContagem: (n: number, formatado: string) =>
      n === 1
        ? `${formatado} rodada sem curva.`
        : `${formatado} rodadas sem curva.`,
    abrirCurva: "Abrir curva",

    todasAsCurvas: "Todas as curvas",
    semCurvaErro: "Esta rodada não tem curva",
    decisoesEmDisco: (n: string) => `${n} decisões em disco`,
    local: "local",
    remoto: "remoto",
    conversasEMensagens: (conversas: string, mensagens: string) =>
      `${conversas} conversas · ${mensagens} mensagens`,
    curvaDeEscalonamento: "Curva de escalonamento",
    curvaSubtitulo:
      "Qualidade contra a fração de mensagens enviadas ao modelo remoto",
    destacarPolitica: "Destacar uma política",
    todas: "Todas",
    bateOSorteio: "A política bate o sorteio?",
    bateOSorteioDescricao: "A única comparação que separa mérito de sorte",
    confiancaSLM: "Confiança do SLM",
    areaSobACurva: "área sob a curva",
    aleatorio: "Aleatório",
    sorteioMesmaTaxa: "sorteando na mesma taxa",
    diferenca: "Diferença",
    naoSupera: "não supera",
    naoSuperaDica:
      "A política não bate o sorteio na mesma taxa: não aprendeu nada sobre dificuldade.",
    diferencaDica:
      "se isto não for positivo, a política só descobriu que escalar ajuda",

    graficoAriaLabel:
      "Curva de escalonamento: qualidade contra a fração de mensagens escaladas ao modelo remoto.",
    eixoEscalacao: "fração escalada ao modelo remoto",
    legendaEixos:
      "eixo vertical: qualidade · os dois eixos fixos em 0–100%, para que uma curva mediana não pareça boa numa escala espremida",
  },

  arena: {
    alvoModelos: "Modelos alvo",
    ambos: "Os dois",
    dicaAmbos:
      "As colunas podem divergir na mesma seed: dois modelos disputando a GPU mudam a ordem de redução de ponto flutuante. Para afirmar que um é melhor, rode uma coluna por vez.",
    parametrosAtivos:
      "Parâmetros ativos, idênticos para os dois modelos. Clique para editar.",
    politicaFerramentas: "Dados do lead",
    modoDeEscrita: "Quando um modelo propuser atualizar o lead",
    modoSimulacaoCurto: "simular",
    modoConfirmacaoCurto: "confirmar",
    modoAutomaticoCurto: "automático",
    modoSimulacao: "Simular",
    modoSimulacaoDica:
      "Valida e mostra a proposta sem alterar o banco de dados.",
    modoConfirmacao: "Perguntar antes de salvar",
    modoConfirmacaoDica:
      "O modelo gravador prepara uma proposta; você decide se quer aplicá-la.",
    modoAutomatico: "Salvar automaticamente",
    modoAutomaticoDica:
      "A primeira proposta válida do modelo gravador é salva sem nova pergunta.",
    modeloGravador: "Modelo gravador",
    modeloGravadorDica:
      "As duas respostas continuam visíveis. Só este modelo pode alterar dados do lead.",
    bancoIndisponivelParaEscrita:
      "O PostgreSQL está indisponível. As propostas continuam visíveis, mas não podem ser salvas.",
    leadTitulo: "Lead",
    toolArgumentos: "Argumentos",
    toolResultado: "Resultado",
    toolEmExecucao: "Chamando…",
    toolConcluido: "Concluída",
    toolSimulado: "Simulado · nada foi salvo",
    toolPendente: "Pronto para sua confirmação",
    toolGravado: "Salvo",
    toolOutroGravador: "Simulado · o outro modelo é o gravador",
    toolJaGravado: "Não salvo · este turno já fez uma gravação",
    toolJaPendente: "Não enfileirado · já existe uma proposta pendente",
    toolRejeitado: "Rejeitada",
    toolIgnorado: "Ignorada",
    toolFalhou: "Falhou",
    toolConfirmarEscrita: "Confirmar",
    toolConfirmando: "Salvando…",
    alterado: "alterado",
    limparConversa: "Limpar a conversa",
    tituloAbertura: "Uma pergunta, dois modelos",
    descricaoAbertura:
      "As duas colunas usam os mesmos parâmetros de geração. Confira em Modelos se arquitetura, quantização e template são comparáveis antes de atribuir uma diferença ao treino.",
    descricaoControle:
      "As duas colunas usam o mesmo modelo. Neste controle de identidade, empates são esperados; preferência consistente por um lado revelaria viés da avaliação.",
    comecarDeCenario: "Executar um cenário agora",
    mensagem: "Mensagem",
    perguntarAmbos: "Pergunte aos dois modelos…",
    perguntarUm: "Pergunte ao modelo…",
    gerandoResposta: "Gerando uma resposta",
    enviarPergunta: "Enviar pergunta",
    enterEnvia: "envia",
    turnoMaisRapido: "O mais rápido deste turno",
    ateOPrimeiroToken: "até o primeiro token",
    naoParticipouTurno: "Não participou deste turno.",
    gerando: "gerando…",
    conversandoCom: (nome: string) => `Conversando com ${nome}`,
    oModelo: "o modelo",
    escolhaCenarioOuEscreva:
      "Escolha um cenário acima, ou escreva abaixo e pressione",
    parametrosIguaisNasColunas: "Os parâmetros são idênticos nas duas colunas.",
  },

  relay: {
    aberturaTitulo: "Uma conversa, dois modelos, uma decisão por turno",
    aberturaTexto:
      "No modo antes, o Judge prevê pela mensagem e só o modelo escolhido roda. No modo depois, o local responde primeiro e o Judge mede se a resposta basta. Abaixo do limiar, o turno escala sem perder o contexto da conversa.",
    quandoDecideAriaLabel: "Quando a decisão de roteamento é tomada",
    rotuloDepois: "depois",
    dicaDepois:
      "O modelo local responde, e o juiz avalia essa resposta. Isto é uma MEDIÇÃO, e é a regra que a curva de escalonamento varre. Custa uma geração local mais uma chamada de juiz, todo turno.",
    rotuloAntes: "antes",
    dicaAntes:
      "O roteador lê a mensagem e prevê se o modelo local dá conta, antes de gerar. Só o modelo escolhido roda — este é o modo em que escalar economiza a geração local. Em troca é uma PREDIÇÃO: pode errar de um jeito que o outro modo não erra.",
    limiarRotulo: "Limiar",
    limiarTooltip:
      "O limiar compara com a NOTA do juiz, não com o rótulo. Os dois podem discordar: o rótulo é a régua do próprio juiz, o limiar é seu. Acima dele o turno fica local; abaixo, escala. A nota é o que a curva de escalonamento varre, e por isso o limiar — não o rótulo — é o controle.",
    limiarAriaLabel: "Limiar de escalação",

    resumoDoQueAconteceu: (
      local: number,
      total: number,
      remoto: number,
      alvo: string
    ): string => {
      const msgs = `${total} ${total === 1 ? "mensagem" : "mensagens"}`;
      if (remoto === 0)
        return `o local resolveu ${msgs} sem ajuda — nenhuma precisou do ${alvo}`;
      return `${local} de ${msgs} o local resolveu · ${remoto} ${remoto === 1 ? "foi" : "foram"} para o ${alvo}`;
    },
    resumoDoQueAconteceria: (
      local: number,
      total: number,
      remoto: number,
      alvo: string,
      pct: string
    ): string => {
      const msgs = `${total} ${total === 1 ? "mensagem" : "mensagens"}`;
      const ficar = total === 1 ? "ficaria" : "ficariam";
      if (remoto === 0)
        return `limiar ${pct}: ${msgs} ${ficar} no local — nenhuma iria para o ${alvo}`;
      return `limiar ${pct}: ${local} de ${msgs} ${local === 1 ? "ficaria" : "ficariam"} no local · ${remoto} ${remoto === 1 ? "iria" : "iriam"} para o ${alvo}`;
    },
    simulacao: "simulação",
    simulacaoTooltip:
      "Nada rodou de novo. Cada turno já tem a nota do juiz gravada, então mover o limiar apenas reconta essas notas com a mesma regra que decidiu ao vivo — nenhum modelo foi chamado e nada foi cobrado. As respostas acima continuam sendo as que foram entregues.",
    verAConta: "ver a conta",
    verAContaDica:
      "Quanto o roteamento economiza numa rodada inteira, e quanto isso custa em qualidade.",

    juizCustaTooltip:
      "O juiz roda uma vez por turno, e toda execução é uma chamada de API paga.",
    juizCustaVisivel: (model: string | null): string =>
      `Judge ${model ?? "configurado"} · 1 chamada paga por mensagem`,
    perfilAtivo: (profile: string): string => `Perfil ativo: ${profile}`,
    destinoSubstituido: (
      requested: string,
      label: string,
      model: string
    ): string =>
      `O perfil pediu ${requested}, mas ${label} (${model}) responderá nesta máquina.`,
    precoNaoComparavel:
      "O preço salvo pertence a outro provedor. O Delphi não vai tratá-lo como custo desta resposta.",
    limparConversa: "Limpar a conversa",
    faltaModeloLocal: "nenhum modelo local está configurado",
    faltaCredencialJuiz: "nenhuma credencial de jurado está configurada",
    faltaRubricaSuficiencia: "o perfil não tem rubrica de suficiência",
    perfilSemDestinoRemoto: "o perfil não declara um destino remoto",
    faltaCredencialRemota:
      "nenhuma credencial está configurada para o destino remoto",
    motivoDesconhecido: "a configuração necessária está incompleta",
    roteadorNaoRoda: (motivo: string) =>
      `O roteador não consegue rodar: ${motivo}`,
    configurarJuiz: "Configurar Judge",
    semDestinoRemoto: (motivo: string) =>
      `Nenhum destino remoto disponível — ${motivo}. O roteador continua medindo a suficiência, e um turno que escala vai dizer que não tinha para onde ir.`,
    mensagem: "Mensagem",
    perguntarPronto: "Pergunte, e veja o roteador decidir…",
    roteadorIndisponivel: "O roteador não está disponível",
    rodandoTurno: "Rodando o turno",
    enviar: "Enviar",
    rodapeAntes:
      "O juiz lê a mensagem e decide primeiro — só então o modelo escolhido gera.",
    rodapeDepois:
      "O modelo local responde todo turno — o juiz então pontua essa resposta e decide se escala.",
    modoAntes: "antes",
    modoAntesDica:
      "O roteador lê a mensagem e prevê se o local dá conta, ANTES de gerar. Só o modelo escolhido roda — é o modo em que escalar economiza também a geração local, e é o que a palavra “roteamento” descreve. Em troca é previsão: pode errar de um jeito que o outro modo não pode.",
    modoDepois: "depois",
    modoDepoisDica:
      "O local responde, e o juiz pontua ESSA resposta. É medição em vez de previsão, e é a regra que a curva de escalonamento varre — então é este o modo que corresponde ao gráfico do estudo. Custa uma geração local mais uma chamada de juiz todo turno, e escalar acrescenta a remota.",
    tituloAbertura: "Uma conversa, dois modelos, uma decisão por turno",
    descricaoAbertura:
      "O modelo local responde. Um juiz pontual avalia se essa resposta basta. Abaixo do limiar, o turno escala para o modelo remoto — que recebe a mesma conversa, então nada se perde na passagem.",
    papelLocal: "local",
    papelJuiz: "juiz",
    papelRemoto: "remoto",
    indisponivel: "indisponível",
    notaLocal: "responde todo turno, na sua máquina",
    notaLocalAntes: "responde apenas quando o Judge mantém o turno local",
    notaJuiz: "avalia a suficiência · uma chamada de API por turno",
    notaJuizAntes: "prevê pela mensagem · uma chamada de API por turno",
    notaRemoto: "responde só quando a nota fica abaixo do limiar",
    passouParaRemoto: "passou para o remoto",
    voltouParaLocal: "voltou para o local",
    entregue: "entregue",
    roteador: "Roteador",
    previsto: "previsto",
    escaladoPara: (remotoLabel: string | null) =>
      `escalado${remotoLabel ? ` → ${remotoLabel}` : ""}`,
    escaladoTooltip:
      "O modelo remoto respondeu este turno. Escalar não é erro — é custo.",
    ficouLocal: "ficou local",
    confianca: "confiança",
    limiarInline: "limiar",
    abstencaoTexto:
      "O juiz não produziu um rótulo utilizável, e o turno escalou por precaução, não por nota baixa.",
    trilhoLegenda: "escala ← | → fica",
    discordanciaPrefixo: "O juiz chamou isto de",
    discordanciaSufixo: (escalou: boolean, pct: string) =>
      `, e a nota ${escalou ? "ficou abaixo do" : "superou o"} seu limiar de ${pct}. Os dois podem discordar: o rótulo é a régua do próprio juiz, o limiar é seu — ${escalou ? "o seu é mais exigente aqui." : "o seu é mais frouxo aqui."}`,
    contrafactual: (pct: string, escalariaAgora: boolean) =>
      `no limiar atual de ${pct} este turno ${escalariaAgora ? "teria escalado" : "teria ficado local"} — a resposta acima é o que foi realmente entregue`,
    turnoNumero: (n: number) => `Turno ${n}`,
    emExecucao: "rodando",
    juizSeAbsteve: "o juiz se absteve",
    confiancaPct: (pct: number) => `confiança ${pct}%`,
    escalouMasLocalEntregou: "escalou, mas a resposta local foi entregue",
    celulaSimulada: (escalariaAgora: boolean): string =>
      escalariaAgora
        ? "no limiar atual esta teria escalado — não foi o que aconteceu"
        : "no limiar atual esta teria ficado local — não foi o que aconteceu",
    recuou: "recuou",
    recuouTooltip:
      "Estes turnos escalaram, mas nenhuma resposta remota chegou — a resposta local foi entregue no lugar. A fita mostra a decisão; a célula meio preenchida mostra o recuo.",
    passagemDeBastao: (n: number) =>
      n === 1 ? "passagem de bastão" : "passagens de bastão",
    passagemDeBastaoTooltip:
      "Quantas vezes o destino mudou de um turno para o seguinte. Uma taxa alta com poucas passagens de bastão significa que a dificuldade veio em bloco; muitas passagens de bastão significam que o roteador está acompanhando a conversa.",
    estagioNaoCorreu: "Esta etapa não rodou neste turno.",
    estagioRodandoAgora: "Rodando agora.",
  },

  aptidao: {
    titulo: "Este modelo serve para quê?",
    descricao:
      "Instalado não diz nada sobre o que um modelo consegue fazer. Estas três perguntas decidem quais assentos ele pode ocupar — e a terceira é a caríssima de descobrir tarde.",
    sondar: "Sondar",
    sondarDeNovo: "Sondar de novo",
    assento: (letra: string) => `assento ${letra}`,
    semModelo: "Nenhum modelo instalado",
    semModeloDescricao:
      "O Ollama ainda não tem nada registrado. Baixe um acima, ou aponte para um arquivo .gguf.",

    responde: "responde",
    naoResponde: "não responde",
    fazToolCall: "faz tool call",
    naoFazToolCall: "não faz tool call",
    podeSerCandidato: "pode ser candidato",
    naoPodeSerCandidato: "não pode ser candidato",
    serveDeJurado: "serve de jurado",
    naoServeDeJurado: "não serve de jurado",

    oQueEleRespondeu: "O que ele respondeu",
    oQueRespondeuEmVezDeChamar:
      "O que ele escreveu em vez de chamar a ferramenta",
    gratisLocal:
      "Sondar um modelo local custa tempo de GPU e dinheiro nenhum — nada sai da máquina.",
    mesmaValidacaoDoLote:
      "A checagem do jurado é a mesma validação que o lote faz, sem nenhuma tolerância: um modelo que quase produz o schema de veredito se abstém em massa, e o resultado sai como uma taxa de vitória sobre um terço dos pares, sem nenhum aviso.",

    motivoNaoRespondeu:
      "A sonda não chegou a rodar — isto não diz nada sobre o modelo. Confira se o Ollama está de pé.",
    motivoVazio: "Ele respondeu com texto em branco.",
    motivoNaoChamou:
      "O schema da ferramenta foi enviado e nenhuma chamada voltou. O eixo objetivo da bateria está fora do alcance deste modelo.",
    motivoSemSuporte:
      "O runtime recusou a requisição: este modelo não tem suporte a ferramentas. Não é falha da sonda — é a resposta mais definitiva que esta pergunta pode receber.",
    motivoOutraFerramenta:
      "Ele chamou uma ferramenta que não foi oferecida. Imitou a forma em vez de usar o schema, e no lote isso vira ferramenta não registrada.",
    motivoNaoEJson:
      "Ele explicou em prosa em vez de devolver o objeto. Não há ajuste de prompt que resolva isso com confiabilidade.",
    motivoCamposErrados:
      "JSON válido de outra coisa. O veredito precisa de scores, winner e rationale.",
    motivoSchemaRecusou:
      "Os nomes dos campos estão certos e a forma não — o caso quase válido, e o mais traiçoeiro dos três. É também o único que um provedor com suporte a json_schema às vezes resolve.",
    motivoTruncado:
      "O veredito foi cortado no teto de tokens da sonda, e o JSON nunca fechou. É limite da sonda, não falha do modelo — o conserto é uma rubrica mais curta ou um teto maior.",
  },

  provedoresDeJuiz: {
    juizDescricao:
      "Quem compara as respostas dos dois modelos. É o único ponto da plataforma em que algo sai da sua máquina — por isso ele diz o que envia antes de enviar.",
    configurarTitulo: "Configurar um Judge",
    configurarDescricao:
      "Um deployment do Foundry basta para a PoC ao vivo. Configure GPT ou Claude aqui; adicione outra família independente apenas quando precisar de um painel.",
    gptFamilia: "família OpenAI · nome do deployment obrigatório",
    claudeFamilia: "família Anthropic · usa o juiz claude-sonnet-5",
    chaveNaoVolta:
      "Fica salva nesta máquina e vale imediatamente. A chave nunca volta pela API.",
    gptAplicado: "Configuração do Judge GPT salva — conexão ainda não testada.",
    claudeAplicado:
      "Configuração do Judge Claude salva — conexão ainda não testada.",
    porqueMaisDeUmaFamilia: "Quando usar mais de um Judge",
    regraJuriTexto:
      "Um Judge produz uma avaliação individual válida e basta para a PoC curta. Um painel é um instrumento mais forte: seus jurados precisam vir de famílias independentes para que erros correlacionados não pareçam concordância. Por isso uma rodada com um Judge não tem métrica de concordância entre jurados.",
    assentoNaoSubstitui:
      "Cada assento do perfil declara o próprio provedor, e uma credencial faltando num assento é um erro, não uma substituição silenciosa: um jurado que pediu Gemini e recebeu Claude julgaria de todo jeito, e mentiria no manifesto.",
    emUso: "em uso",
    emUsoDica:
      "É este que roda quando o juiz está ligado. JUDGE_PROVIDER troca qual é.",
    outrasFamilias: "Outras famílias",
    provedoresJuiz: "Provedores de juiz",
    familiasComChave: (configurados: number, total: number) =>
      `${configurados} de ${total} famílias com credencial`,
    provedorNaoConta:
      "O provedor acima não conta aqui: é um deployment de Claude, não uma família nova. Tratá-lo como uma faria a regra do júri aprovar um painel de erros correlacionados.",
    familiaRotulo: (familia: string) => `família ${familia}`,
    trocaCom: (env: string) => ` · troque com ${env}`,
    precedenciaPrefixo: "Com mais de um configurado, a precedência decide — e",
    precedenciaSufixo:
      "tem a palavra final. Para o júri valem as regras de assento: cada jurado do perfil declara o próprio provedor, e uma credencial faltando num assento é um erro, não uma substituição silenciosa.",
    apenasUmaFamilia:
      "Só uma família disponível. Basta para julgar, mas não para formar júri: três assentos do mesmo provedor têm erro correlacionado, e a concordância entre jurados sairia alta por construção, não por acordo genuíno.",
    nenhumaFamilia:
      "Nenhum Judge configurado ainda. Adicione GPT ou Claude acima para automatizar a avaliação. A anotação cega continua disponível sem Judge.",
  },

  config: {
    titulo: "Configuração",
    descricao:
      "O que precisa estar de pé antes de você poder estudar qualquer coisa. Acontece uma vez e raramente se revisita — e é por isso que não divide espaço de menu com o trabalho do dia a dia.",
    chaves: "Chaves de API",
    chavesTexto:
      "Claude, OpenAI, Gemini e Microsoft Foundry. Jurados e o alvo remoto do roteamento precisam de credenciais — e as chaves nunca voltam pela API.",
    semChave: "sem chave",
    modelos: "Modelos",
    modelosTexto:
      "Quais modelos ocupam os assentos do estudo, de onde vem cada .gguf e se formam comparação ou controle de identidade.",
    naoConfigurado: "não configurado",
    juiz: "Juiz",
    juizTexto:
      "Quem compara as respostas. O único ponto onde algo sai da sua máquina.",
    ferramentas: "Ferramentas",
    ferramentasTexto:
      "O que os modelos podem chamar. Os executores são simulados e determinísticos por requisito.",
    parametros: "Parâmetros",
    parametrosTexto:
      "Temperatura, contexto e semente, aplicados igualmente aos dois assentos para tornar a rodada reproduzível.",
  },

  chaves: {
    titulo: "Chaves de API",
    descricao:
      "Jurados e o alvo remoto do roteamento precisam de credenciais. A análise usa as respostas e os rótulos já produzidos; ela não faz outra chamada de modelo.",
    provedores: "Outros provedores",
    provedoresDescricao:
      "Configure apenas os serviços usados neste estudo. Os selos de família impedem que a mesma família de modelo seja contada duas vezes no júri.",
    sombreada: "export do shell ignorado",
    sombreadaDica:
      "Há um valor diferente exportado no seu shell para este provedor, e ele NÃO está em uso: o que você salvou aqui ganha. A plataforma é local e de um usuário só, então uma chave que você colou na tela não deve ser calada por um export que você esqueceu — mas a troca é dita, e não silenciosa. Remova a chave daqui para voltar a usar a do shell.",
    doShell: "do shell",
    doShellDica:
      "Exportada no shell antes de o servidor subir. Esta tela não consegue removê-la.",
    salva: "salva",
    salvaDica:
      "Salva nesta máquina, em ~/.delphi/credentials.json. Modo 0600 no macOS e no Linux; no Windows o modo não vale.",
    naoConfigurada: "não configurada",
    substituir: "Trocar a chave…",
    colar: "Cole a chave…",
    campoAriaLabel: (label: string) => `Chave de API do ${label}`,
    aplicar: "Aplicar",
    remover: "Remover",
    guardar: "Guardar nesta máquina para o próximo boot",
    aplicada: (label: string) => `Chave do ${label} aplicada.`,
    oQueAcontece: "O que acontece com a chave",
    aplicadaAgora:
      "É aplicada ao servidor em execução na hora — sem reiniciar. Todo o código lê o ambiente, então julgamento e roteamento veem de imediato.",
    nuncaVolta: "Ela nunca volta.",
    nuncaVoltaFim:
      "Nenhuma rota devolve o valor: esta tela só sabe se existe chave e de onde ela veio.",
    ondeFicaInicio: "Com a caixa marcada, ela é gravada em",
    ondeFicaMeio: "com permissão",
    ondeFicaFim:
      "— fora do repositório, então nenhum `git add` consegue publicá-la. No Windows essa permissão não vale: `chmod` lá só mexe no bit de somente-leitura, e o arquivo continua legível por outros usuários da máquina. Estar fora do repositório vale em toda plataforma; o modo não.",
    shellGanha:
      "Nos cartões de provedores acima, a chave salva aqui ganha e qualquer valor diferente do shell aparece como ignorado. O slot de endpoint compatível é diferente: valores exportados antes do boot mantêm precedência até reiniciar o servidor.",

    // ── onde a chave nasce ──
    console: "Pegar uma chave",
    consoleDica: (label: string): string =>
      `Abre o console do ${label} em outra aba. É lá que a chave é criada — e não na página de faturamento do provedor.`,
    conferido: (data: string): string =>
      `Endereços de console conferidos em ${data}. Provedor muda de endereço; quando um quebrar, o conserto é num arquivo só.`,
    camadaGratis: "camada gratuita",
    camadaGratisDica:
      "Há como testar sem cartão. A plataforma não afirma limites: eles mudam em semanas, e estar errado sobre dinheiro é o pior tipo de errado.",
    podeSerJurado: "jurado",
    naoPodeSerJurado: "não serve para o júri",
    naoPodeSerJuradoDica:
      "O júri precisa de famílias distintas. Aqui não se sabe qual provedor atendeu, então dois “jurados diferentes” podem ser o mesmo peso — e a concordância que o relatório mede sairia alta por construção.",

    // ── o slot compatível ──
    compatTitulo: "GPT/OpenAI via Microsoft Foundry ou endpoint compatível",
    compatDescricao:
      "Um endereço, muitos modelos, e camada gratuita para testar tudo. Serve como alvo remoto do roteamento e, em deployments diretos do Foundry, como Judge. Os candidatos da Arena são os dois assentos de modelos locais.",
    compatFoundryDescricao:
      "Conecte um deployment da família OpenAI no Microsoft Foundry. Para a PoC ao vivo, informe aqui o endpoint base, o nome do deployment e a chave.",
    compatProvedor: "Provedor",
    compatEscolha: "Escolha um provedor…",
    compatModelo: "Modelo",
    compatModeloPlaceholder: "ex.: meta-llama/llama-3.3-70b-instruct:free",
    compatModeloDica:
      "Exatamente como o provedor o nomeia — o id se copia do catálogo dele. Não há padrão: nome errado falha na primeira chamada do lote, e aqui falha no formulário.",
    compatDeployment: "Deployment",
    compatDeploymentPlaceholder: "ex.: gpt-5.6-sol",
    compatDeploymentDica:
      "Use o nome do deployment exibido no Microsoft Foundry. Ele não é necessariamente o nome comercial do modelo base.",
    compatBase: "Base URL",
    compatBaseDica:
      "Preenchida pela tabela da plataforma. Pedir para digitar seria pedir para copiar um dado que o Delphi já possui.",
    compatBasePersonalizada: "Endpoint base",
    compatBasePlaceholder: "https://seu-recurso.services.ai.azure.com/models",
    compatBasePersonalizadaDica:
      "Copie o endpoint base compatível com OpenAI do seu deployment no Foundry. O Delphi acrescenta /chat/completions.",
    compatLigar: "Conectar",
    compatDesligar: "Desconectar",
    compatLigado: (label: string): string =>
      `Configuração de ${label} salva — conexão ainda não testada.`,
    compatDesligadoAviso: "Slot desconectado.",
    compatUmSo:
      "Um slot só. As três variáveis que o backend compatível lê valem para o processo inteiro, então não existe “OpenRouter e Groq ao mesmo tempo”.",
    compatNaoJurado:
      "Agregador não pode ocupar assento no júri: não se sabe qual provedor atendeu a chamada.",
    compatDiretoJurado:
      "Este é um deployment direto da família OpenAI e pode ocupar um assento OpenAI no júri.",
    compatGratisAviso:
      "Camada gratuita costuma treinar com o que você manda. A plataforma promete que os dados da rodada nunca saem desta máquina — mandar caso de estudo para um endpoint gratuito quebra essa promessa por fora.",
    // ── o Foundry ──
    familia: "família",
    foundryTitulo: "Claude via Microsoft Foundry",
    foundryDescricao:
      "Os mesmos modelos Claude através de um deployment da Azure AI. Precisa de duas coisas: a chave e o recurso — só a chave não liga nada.",
    foundryRecurso: "Recurso",
    foundryRecursoPlaceholder:
      "meu-recurso  ·  ou  https://meu.services.ai.azure.com",
    foundryRecursoDica:
      "O nome do recurso da Azure AI, ou a URL completa do endpoint. O que você tiver — exigir o nome de quem tem a URL faria você desmontar um endereço para a plataforma remontar.",
    foundryFamiliaDica:
      "O Foundry é um DEPLOYMENT de Claude, e não uma família nova. Sentado ao lado da Claude API num júri seria o mesmo modelo contado duas vezes, e a concordância entre os dois sairia quase perfeita — um número alto por construção, que é pior que número nenhum porque convence.",
  },

  prontidao: {
    titulo: "Se você rodar agora",
    tudoCerto: "Nada no caminho. Todas as checagens passaram.",
    gravidade: {
      impede: "trava",
      decida: "decida",
      avisa: "atenção",
      ok: "confirmado",
    },
    medida: {
      geracoes: "gerações",
      geracoesNota: "tempo de GPU",
      juiz: "chamadas de juiz",
      juizNota: "costuma ser pago",
      rotular: "pares para rotular",
      rotularNota: "trabalho seu",
    },
    etapa: {
      nome: { generate: "Gerar", judge: "Julgar", analyze: "Analisar" },
      pronta: "pronto",
      bloqueada: "bloqueado",
      escolha: "falta decidir",
    },
    ollamaParado: "O Ollama não respondeu",
    ollamaParadoAcao: "Rode `ollama serve` em outro terminal.",
    modeloAusente: (nomes: string) => `Não está no Ollama: ${nomes}`,
    modeloAusenteAcao:
      "Registre o GGUF, ou corrija `ollama_name` no models.yaml.",
    modelosIguais: (a: string, b: string, prova: string) =>
      `'${a}' e '${b}' são o mesmo modelo (${prova}).`,
    provaDigest: "mesmo digest no Ollama",
    provaGguf: "mesmo arquivo GGUF",
    modelosIguaisAcao:
      "Este é um controle de identidade, não uma comparação de modelos. Com o mesmo peso e a mesma seed, espere respostas idênticas ou quase, empates e nenhuma preferência sistemática por lado. Aponte um assento para outro peso antes de afirmar efeito de augmentation.",
    modelosIncompativeis:
      "Os dois assentos diferem em arquitetura, quantização ou chat template.",
    modelosIncompativeisAcao:
      "Você pode comparar as respostas, mas não atribua a diferença ao data augmentation. Para essa afirmação, use checkpoints distintos com a mesma arquitetura, quantização e chat template.",
    modelosIlegiveis: "Um ou mais arquivos de modelo não puderam ser lidos.",
    modelosIlegiveisAcao:
      "Abra Modelos e selecione um arquivo GGUF existente e válido antes de gerar.",
    controleIdentidadeConfirmado: (a: string, b: string, prova: string) =>
      `Controle de identidade confirmado: '${a}' e '${b}' são o mesmo modelo (${prova}).`,
    controleIdentidadeConfirmadoAcao:
      "Resultado esperado: respostas idênticas ou quase, empates e nenhuma preferência sistemática por lado ou posição. Isto não mede augmentation.",
    controleIdentidadeInvalido:
      "Controle de identidade declarado, mas os dois assentos usam pesos diferentes.",
    controleIdentidadeInvalidoAcao:
      "Aponte os dois assentos para o mesmo GGUF e modelo do Ollama, ou mude o design do perfil para `comparison`.",
    semCredencial: (faltando: string, total: string) =>
      `Sem credencial para ${faltando} de ${total} jurados`,
    semCredencialAcao:
      "Abra Configuração > Juiz para configurar os deployments do Foundry, ou exporte as variáveis de ambiente.",
    contaminacao: "A contaminação não será checada",
    contaminacaoAcao:
      "--training-ids <arquivo> para um run publicável, ou --allow-uncontaminated para um exploratório.",
    semPreregistro: "Sem pré-registro, o analyze não emite relatório",
    semPreregistroAcao:
      "--preregistration <arquivo> para um run publicável, ou --exploratory para um corte que NÃO vai para o artigo.",
    perfilIlegivel: (erro: string) => `O perfil não carregou: ${erro}`,
    perfilIlegivelAcao: "Confira profile.yaml, rubrica.yaml e bateria.json.",
  },

  estudo: {
    rodar: "Rodar o estudo",
    titulo: "Rodar o estudo",
    descricao: (perfil: string): string =>
      `O lançador gera o par de respostas de "${perfil}". Se houver Judge configurado, também o avalia; nos dois casos, você pode seguir para a anotação cega.`,
    confirmar: "Rodar os três",
    rodarSoAte: (etapa: string): string => `Rodar só o ${etapa}`,
    rodarDeNovo: "Rodar de novo",
    gerarEJulgar: "Gerar e julgar",
    gerarParaRotular: "Gerar para anotação cega",
    corrijaBloqueios: "Resolva os bloqueios acima",
    irParaRotulagem: "Abrir anotação cega",
    cancelar: "Ocultar progresso (o estudo continua)",
    custo: {
      gpu: "minutos de GPU",
      money: "custa dinheiro",
      none: "só lê",
    },
    falhou: "falhou",
    falhouTexto:
      "A sequência parou no passo acima. Os seguintes não rodaram: julgar um run que nunca foi gerado produz confusão, não artefato.",
    pronto: "pronto",
    prontoTexto:
      "O run está no disco com o manifesto — hashes dos GGUF, rubrica, jurados, SHA do git e plataforma. É o artefato, e é nele que uma afirmação se apoia.",
    prontoParaRotular:
      "Os pares de respostas estão prontos. O julgamento automático ficou pendente, mas a anotação cega já pode começar.",
    rotulagemCegaTitulo: "Anotação cega",
    paresNaDemo: (n: number): string =>
      `${n.toLocaleString()} ${n === 1 ? "par" : "pares"} nesta rodada`,
    rotulagemCegaDescricao:
      "Depois de gerar, o botão abaixo abre um par como Primeira resposta e Segunda resposta. A identidade dos modelos e o voto do Judge automático ficam ocultos enquanto você decide.",
    falhouAoIniciar: "O estudo não pôde ser iniciado.",
    qualPerfil: "Qual estudo",
    escolhaPerfil: "Escolha um perfil…",
    semPerfilResolvido:
      "Escolha qual estudo rodar. Há mais de um perfil no disco, e escolher por você seria adivinhar qual — e o próximo passo gasta minutos de GPU.",
    nenhumPerfil:
      "Ainda não há perfil de estudo no disco. Um perfil é o diretório com profile.yaml, a bateria de casos e a rubrica — é o que diz quais modelos são comparados, por quais critérios e por quais jurados.",
    modoExploratorio: "Rodada exploratória desta demonstração",
    modoExploratorioDescricao:
      "O lançador pula a checagem de contaminação e gera um par. O julgamento automático é opcional; a anotação humana cega fica disponível depois. Esta demonstração não é evidência publicável.",
  },

  juri: {
    tituloDaSala: "A sala do júri",
    convocar: "Convocar o júri",
    convocarDica:
      "Inicia imediatamente a quantidade de chamadas exibida ao lado do botão, com o mesmo protocolo do lote — inclusive a troca de posição.",
    deliberando: "Deliberando",
    desistir: "Ocultar deliberação (as chamadas continuam)",
    voltar: "Voltar à conversa",
    avaliarRespostas: "Avaliar com jurados",
    avaliarRespostasDescricao:
      "Opcional. Escolha jurados independentes somente quando quiser uma avaliação formal do último par; a conversa comum não precisa desta etapa.",
    assentos: "Assentos",
    escolherJurados: "Escolher os jurados",
    semJurados: "Nenhum jurado sentado",
    semJuradosDica:
      "Um júri precisa de pelo menos duas famílias distintas. Modelo local conta — a lei é sobre família, e não sobre local versus remoto.",
    familiaDesconhecida: "família desconhecida",
    painelNaoSeSustenta: "Isto não é um painel decorrelacionado",
    empate: "empate",
    semVeredito: "sem veredito válido",
    inconsistente: "inconsistente sob troca",
    absteve: "absteve-se",
    veredito: "Veredito",
    swapDiscordou: "as ordens discordaram",
    swapDica:
      "O mesmo jurado deu vereditos opostos vendo o mesmo conteúdo na outra ordem. Isso é falha do juiz neste par, e não empate.",
    naoEPainel: "não é painel",
    abstencoes: (n: number): string =>
      n === 1 ? "1 abstenção" : `${n} abstenções`,
    concordancia: (pct: number): string =>
      `${pct}% dos jurados consistentes votaram no vencedor.`,
    concordanciaSemPainel:
      "Com jurados da mesma família este número sai alto por construção, e não diz nada sobre acordo.",
    excluidos: (nomes: string): string =>
      `Excluídos da contagem por inconsistência: ${nomes}. Registrado, nunca em silêncio.`,
    chamadas: (n: number): string => `${n} chamadas ao juiz`,
    rubrica: "rubrica",
    precisaDePar:
      "Pergunte algo primeiro: o júri julga um par de respostas, e ainda não há nenhum.",
    candidatoSemFamilia:
      "Um dos modelos julgados não está na lista local, então a família dele é desconhecida — a regra de que jurado não pode ser da família de um candidato não pode ser verificada para ele.",
    juradoDaFamiliaDoCandidato: (familia: string) =>
      `Indisponível: ${familia} já é família de um dos candidatos.`,
    familiasDosCandidatosDesabilitadas:
      "As famílias dos candidatos ficam desabilitadas aqui: um modelo não pode julgar a própria família. Configure GPT e Claude em Configuração › Juiz para o painel da PoC.",
  },

  procedencia: {
    titulo: "Adicionar um modelo",
    descricao:
      "Quatro caminhos de entrada, e só um deles baixa algo. O que o assento precisa é de um nome que ele consiga chamar.",
    abaInstalado: "Nesta máquina",
    abaArquivo: "Arquivo local",
    abaHub: "Hugging Face",
    abaApi: "API remota",

    // ── o hub ──
    placeholderBusca: "Buscar GGUF — modelo, família ou autor…",
    procurar: "Buscar",
    buscarPrimeiro: "Digite um nome e busque",
    buscarPrimeiroDica:
      "O catálogo é grande, e a lista vem ordenada por download — a proxy barata de “este repositório funciona”.",
    nenhumResultado: "Nada encontrado",
    nenhumResultadoDica:
      "Aqui aparecem só repositórios que publicam GGUF — o formato que o Ollama roda. Repositório com pesos em outro formato não aparece.",
    precisaAceitar: "licença",
    precisaAceitarDica:
      "Este repositório pede que você aceite a licença no site antes. Sem token do Hugging Face o download falha, e a mensagem viria do Ollama três telas depois do lugar onde daria para entender.",
    quantizacoes: "Quantização, da menor para a maior",
    quantizacoesDica:
      "Escolher quantização é escolher quanto de VRAM gastar. Menor roda em menos e responde pior — e o quanto pior é exatamente o que a Arena serve para medir.",
    abrirNoHub: "Abrir no Hugging Face",
    baixar: "Baixar",
    baixando: "Baixando",
    baixadoOk: (nome: string): string => `${nome} está pronto para usar.`,
    baixarDica:
      "O Delphi entrega o nome ao Ollama, que resolve o repositório, baixa, converte e registra. São gigabytes: deixe a tela aberta.",

    // ── o que já está aqui ──
    instaladoVazio: "Nenhum modelo instalado",
    instaladoVazioDica:
      "Nada foi baixado nesta máquina ainda. A aba do Hugging Face baixa o primeiro.",
    semGguf: "sem .gguf resolvido",
    semGgufDica:
      "Responde em conversa, mas não entra em estudo: o relatório registra o hash do arquivo, e procedência sem arquivo é afirmação sem nada atrás.",
    usar: "Usar",

    // ── arquivo ──
    arquivoCampo: "Caminho completo do .gguf",
    arquivoPlaceholder: "/Users/voce/models/modelo-Q4_K_M.gguf",
    arquivoConferir: "Conferir",
    arquivoDica:
      "Ler antes de aceitar, e não depois: arquitetura e quantização divergentes entre os assentos invalidam a comparação, e descobrir isso na configuração custa um clique.",

    // ── api ──
    apiTexto:
      "Aqui não há o que baixar — um provedor remoto roda os pesos. O que falta é a chave, e a tela de chaves tem o link para o console de cada provedor.",
    apiBotao: "Abrir a tela de chaves",
  },

  ferramentas: {
    titulo: "Ferramentas",
    descricao:
      "Sem nenhuma ferramenta ativa, os modelos respondem do que já sabem — e a comparação deixa de medir o que você queria medir.",
    intro:
      "O conjunto ativo é sempre idêntico entre os modelos comparados. Os executores são simulados e determinísticos — um resultado que variasse invalidaria a comparação. O que se observa aqui é qual ferramenta cada modelo escolheu chamar, e com quais argumentos.",
    abrirAtivos: "Ativos de imagem",
    ativosDica:
      "Envie e catalogue as imagens devolvidas pelas ferramentas de mídia.",
    semParametro: "sem parâmetros",
    contrato: "Contrato",
    deNome: "Dê um nome a ela.",
    adicionada: "Ferramenta adicionada.",
    nenhumaTitulo: "Nenhuma ferramenta registrada",
    nenhumaDescricao:
      "Sem ferramentas, os modelos respondem do que já sabem. Registre a primeira abaixo.",
    nova: "Nova ferramenta",
    novaSubtitulo: "Entra ativa e visível para os dois modelos.",
    campoNome: "Nome",
    placeholderNome: "minhaFerramenta",
    campoOQueFaz: "O que ela faz",
    ativasDeTotal: (ativas: number, total: number) =>
      `${ativas} de ${total} ativas`,
    nenhumaAtiva: "nenhuma ativa",
    semAtivaDica:
      "Sem nenhuma ferramenta ativa, os modelos respondem do que já sabem — e a comparação deixa de medir escolha de ferramenta.",
    apagar: "Apagar",
    confirmarApagar: (nome: string) =>
      `Apagar “${nome}”? Os dois modelos deixam de poder chamá-la.`,
  },

  parametros: {
    titulo: "Parâmetros",
    naoAplicado: "não aplicado",
    naoAplicadoDica:
      "Há edições não aplicadas. O servidor ainda está rodando com os valores anteriores.",
    identicos: "idênticos para os dois modelos",
    aplicados: "Aplicados aos dois modelos.",
    prefacio: "Estes parâmetros são aplicados",
    prefacioForte: "aos dois modelos",
    prefacioFim:
      ". É o que faz qualquer diferença entre as colunas vir do treino, e não da configuração.",
    instrucao: "Instrução",
    instrucaoDescricao:
      "O prompt de sistema que abre toda conversa, idêntico nas duas colunas.",
    amostragem: "Amostragem",
    amostragemDescricao: "Como o modelo escolhe o próximo token.",
    reprodutibilidade: "Reprodutibilidade",
    reprodutibilidadeDescricao:
      "A semente que alimenta a amostragem dos dois modelos.",
    aleatoria: "aleatória",
    vazioAleatorio: "Vazio = aleatória por turno",
    contexto: "Contexto",
    contextoDescricao:
      "Quantos tokens o modelo mantém em memória — e o que isso custa de VRAM.",
    aleatoriedade: "Aleatoriedade",
    massaAcumulada: "Massa acumulada",
    candidatos: "Candidatos",
  },

  onboarding: {
    primeirosPassos: "primeiros passos",
    voltarAosPrimeirosPassos: "Voltar aos primeiros passos",
    naoLeuEstado: "Não foi possível ler o estado da plataforma",
    entrarNaPlataforma: "Entrar na plataforma",
    continuar: "Continuar",
    voltar: "Voltar",
    pular: "Pular e entrar na plataforma",
    resolvidos: (feitos: number, total: number) =>
      `${feitos} de ${total} resolvidos`,
    resolvaParaSeguir: "Resolva este passo para continuar",
    voltarDepois:
      "Você pode voltar a este guia quando quiser pelo fim da barra lateral.",
    passoDe: (n: number, total: number) => `Passo ${n} de ${total}`,
    opcionalAgora: "opcional por enquanto",
    passos: {
      tese: {
        titulo: "O que é o Delphi",
        resumo: "dois modelos, julgamento medido",
      },
      ollama: { titulo: "O motor", resumo: "inicie o Ollama" },
      modelos: {
        titulo: "Os dois assentos",
        resumo: "escolha o modelo ou os modelos locais",
      },
      juiz: { titulo: "Os jurados", resumo: "conecte GPT e Sonnet" },
      rodada: {
        titulo: "A primeira rodada",
        resumo: "gerar, julgar, rotular, analisar",
      },
    },
    naoConfigurado: "não configurado",
    naoRodando: "não está rodando",
    caminhoExemplo:
      "/Users/voce/models/m.Q4_K_M.gguf · /home/voce/models/… · C:\\models\\…",
    modelosSalvos: "Modelos salvos.",
    teseTitulo:
      "Qual dos dois modelos é melhor — e quanto podemos confiar na resposta?",
    teseDescricao:
      "Ferramentas comuns devolvem uma nota. O Delphi devolve uma nota com incerteza e mede o juiz antes de confiar nele.",
    ferramentaComumDiz: "Uma ferramenta comum diz",
    delphiDiz: "O Delphi diz",
    ferramentaComumResultado: "o modelo B venceu 62%",
    delphiResultadoNota:
      "corrigido para um juiz que concorda com humanos em 87% dos casos e favorece a primeira posição em 5%",
    comoFunciona: "O caminho em quatro passos",
    comoFuncionaDescricao:
      "Gerar e julgar produzem dados, os rótulos humanos medem o juiz e a análise reúne tudo. Cada etapa fica separada porque tem um custo diferente.",
    porQueRotular: "Por que rotular à mão",
    porQueRotularDescricao:
      "O juiz também é uma LLM: pode preferir respostas longas ou a primeira posição. Uma pequena amostra humana e cega mede esse erro para o resultado final não ser apenas a opinião de um modelo sobre outro.",
    motorTitulo: "O motor",
    noAr: "no ar",
    motorDescricao:
      "O Ollama carrega os modelos locais e gera as respostas. O Delphi nunca conversa diretamente com a GPU.",
    motorOk:
      "O Ollama está respondendo. Nada para fazer aqui; siga para os assentos dos modelos.",
    instalarOllama: "1. Instale o Ollama, se necessário",
    ouNoMac: "ou, no Mac,",
    manterOllama: "2. Deixe o Ollama rodando",
    terminalOcupado:
      "O terminal fica ocupado enquanto o Ollama roda. Deixe essa janela aberta.",
    verificarAgora: "Verificar agora",
    verificandoAutomaticamente: "conferindo sozinho a cada 3 segundos",
    modelosTitulo: "Os dois assentos",
    configurado: "configurados",
    modelosDescricao:
      "Escolha o que ocupa A e B. Para comparar treino, use checkpoints diferentes com a mesma arquitetura, quantização e chat template.",
    modelosProveniencia:
      "Cada assento precisa do arquivo .gguf no disco para o Delphi registrar sua impressão digital e tornar a rodada reproduzível.",
    escritoEm: "gravado em",
    juizTitulo: "Os jurados",
    juizDescricao:
      "Os jurados comparam as duas respostas na nuvem. Esta é a única etapa em que conteúdo do estudo sai da sua máquina.",
    configurarJuizes: "Configure um Judge do Foundry",
    configurarJuizesDescricao:
      "Para a PoC curta, conecte o GPT Sol ou o Sonnet 5. Uma segunda família independente é opcional e transforma a avaliação individual em painel.",
    abrirChaves: "Abrir chaves de API",
    porQueDuasFamilias: "Quando a segunda família importa",
    porQueDuasFamiliasDescricao:
      "Um Judge é válido, mas não mede concordância entre jurados. Adicione outra família independente quando precisar de um painel; repetir o mesmo modelo não é evidência independente.",
    juizRespondendo: (rotulo: string) => `${rotulo} está respondendo.`,
    umaFamilia:
      "Uma família está pronta: basta para esta PoC, mas não forma um painel independente.",
    primeiraRodada: "A primeira rodada",
    rodadasNoDisco: (n: number) =>
      n === 1 ? "1 rodada do estudo" : `${n} rodadas do estudo`,
    primeiraRodadaDescricao:
      "Use o perfil de PoC com um par. Ele faz 2 gerações locais, até 2 chamadas de Judge e exatamente 1 escolha humana cega.",
    jaTemRodadas: (n: number) =>
      n === 1
        ? "Você já tem 1 rodada do estudo. Entre na plataforma para acompanhar a etapa atual."
        : `Você já tem ${n} rodadas do estudo. Entre na plataforma para acompanhar a etapa atual.`,
    semRodada:
      "Ainda não há rodada do estudo. Os exemplos sintéticos ficam separados, então a tela Estudo abrirá limpa e mostrará este primeiro passo.",

    teseGerar: "os dois modelos respondem a mesma bateria de casos",
    teseGerarCusto: "custa GPU e tempo",
    teseJulgar: "um júri de LLMs compara as respostas, par por par",
    teseJulgarCusto: "custa dinheiro de API",
    teseRotular: "você rotula uma amostra à mão, sem saber qual modelo é qual",
    teseRotularCusto: "custa a sua hora",
    teseAnalisar: "sai o número, com intervalo, corrigido pelo erro do juiz",
    teseAnalisarCusto: "não custa nada",
    ondeLinhaDeComando: "linha de comando",
    ondeInterfaceOuCli: "no aplicativo ou na linha de comando",
    ondeAqui: "aqui no aplicativo",

    rodadaGerar:
      "Os dois assentos respondem ao único caso do perfil curto. A opção exploratória pula a checagem de contaminação e fica registrada no artefato.",
    rodadaJulgar:
      "O júri compara as respostas, nas duas ordens de apresentação. Precisa de uma chave de juiz.",
    rodadaRotular:
      "Abra Anotação cega. Compare as duas respostas e escolha a melhor sem saber qual modelo é qual; nenhuma chave de Judge é necessária.",
    rodadaAnalisar:
      "O relatório exploratório demonstra o formato da saída. Um par é deliberadamente pouco demais para comparar os modelos.",
  },

  modelos: {
    naoRodando: "não está rodando",
    ollamaNoAr: "Ollama está no ar",
    ollamaEsta: "O Ollama",
    naoAlcancouOllama: "Não foi possível acessar o Ollama em localhost:11434.",
    ollamaExplicacao:
      "É o Ollama que carrega os modelos e gera as respostas. Sem ele, não há o que configurar aqui.",
    instaleEm: "Instale em",
    rodeNoTerminal: "e rode isto num terminal que ficará aberto:",
    caminhoExemplo:
      "/Users/voce/models/m.Q4_K_M.gguf · /home/voce/models/… · C:\\models\\…",
    depoisRecarregue: "Depois recarregue esta página.",
    jaNoOllama: "Já no Ollama",
    baixarRotulo: "Baixar",
    arquivoRotulo: "Arquivo .gguf",
    jaNoOllamaDica: "Escolha entre os modelos que este Ollama já tem.",
    baixarDica: "Baixa do registro do Ollama, com progresso.",
    arquivoDica: "Aponta para um arquivo no disco. Ele fica onde está.",
    origem: "Origem do modelo",
    ggufNaoAchado:
      "Não encontrei o arquivo .gguf deste modelo no armazenamento do Ollama. Ele consegue conversar, mas não pode entrar no estudo.",
    falhaNoDownload: "Falha no download.",
    baixouSemGguf: "O modelo baixou, mas não encontrei o .gguf dele no disco.",
    podeConversarNaoEstudar:
      "Ele consegue conversar, mas não pode entrar no estudo.",
    downloadParaAssento: (assento: string) =>
      `Quando o download terminar, este modelo será selecionado no assento ${assento}. Nada muda no estudo até você salvar abaixo.`,
    cancelarDownload: "Parar download",
    downloadCancelado: (nome: string) => `Download de ${nome} interrompido.`,
    baixadoNoAssento: (nome: string, assento: string) =>
      `${nome} foi baixado e selecionado no assento ${assento}. Salve os assentos para aplicar.`,
    notaSugestao: (nome: string, notaOriginal: string) =>
      ({
        "qwen3:4b": "Cabe em 8 GB de RAM. Um bom ponto de partida.",
        "qwen3:8b": "Qualidade melhor; ainda roda em um computador comum.",
        "llama3.2:3b": "O menor modelo útil. Rápido para experimentar.",
        "gemma3:4b": "Outra família — útil como jurado independente.",
        "phi4-mini": "Bom raciocínio para o tamanho.",
      })[nome] ?? notaOriginal,
    semModelosOllama:
      "O Ollama ainda não tem modelos. Baixe um ou aponte para um arquivo.",
    modeloNoAssento: "Modelo que responde neste assento",
    selecioneModelo: "Selecione um modelo…",
    semArquivo: "sem arquivo",
    baixado: (nome: string) => `${nome} baixado.`,
    outroNomeRegistro: "Ou informe um nome do registro",
    baixar: "Baixar",
    catalogoCompletoPrefixo: "O catálogo completo está em",
    catalogoCompletoSufixo: "A lista acima é uma sugestão, não um limite.",
    caminhoArquivo: "Caminho do arquivo",
    verificar: "Verificar",
    arrasteArquivo:
      "Arraste o arquivo do Finder ou cole o caminho. Ele continua onde está; nada é copiado.",
    semAugmentation: "Sem augmentation",
    assento: (key: string) => `Assento ${key}`,
    nenhumNoAssento: "Nenhum modelo selecionado",
    configurado: "configurado agora",
    alteracaoPendente: "ainda não salvo",
    foraDosAssentos: "Instalados no Ollama, mas fora do estudo",
    foraDosAssentosDica:
      "Baixar coloca o modelo na biblioteca local do Ollama. Para usar um destes, selecione-o dentro do assento A ou B e depois salve os assentos.",
    pronto: "pronto",
    remover: "Remover",
    nomeExibicao: "Nome exibido",
    nomeOllama: "Nome no Ollama",
    arquivo: "arquivo",
    detalhesAvancados: "Nome exibido e detalhes técnicos",
    avisoComparacaoDescritiva:
      "Os assentos têm diferenças estruturais. Você pode comparar as respostas, mas esta rodada isoladamente não atribui a diferença ao data augmentation.",
    detalhesTecnicos: "Detalhes técnicos",
    salvarModelos: (n: number) =>
      n === 1 ? "Salvar 1 modelo" : `Salvar ${n} modelos`,
    reinicieTitulo: "Reinicie o servidor para aplicar a mudança",
    reinicieDescricao:
      "Os modelos são carregados na inicialização. Pare o servidor com Ctrl+C e rode novamente:",
    aplicadosAgora: "Aplicado agora",
    aplicadosAgoraDescricao:
      "A Arena e as novas conversas já usam os assentos acima. Não precisa reiniciar.",
    assentos: "Assentos",
    assentosDescricao:
      "Escolha os dois modelos que respondem como A e B. O Judge automático é configurado separadamente e nunca ocupa um desses assentos.",
    ambosDePe: "os dois de pé",
    umBastaParaConversar:
      "Um modelo basta para conversar na Arena, mas não para comparar.",
    escreveEm: "Escreve em",
    descricao:
      "Escolha quais modelos respondem como A e B. Baixar adiciona um modelo ao Ollama; ele só entra no estudo depois que você o seleciona em um assento e salva.",
    descricaoControle:
      "Nesta PoC, A e B usam o mesmo modelo de propósito. Modelos baixados ficam na biblioteca local do Ollama até você selecionar um assento e salvar.",
    assentosDescricaoControle:
      "Mantenha exatamente o mesmo modelo em A e B. O resultado esperado é maioria de empates e nenhuma preferência consistente por uma posição.",
  },

  armazenamento: {
    comum: {
      indisponivelDica:
        "A causa mais provável é o banco configurado não estar respondendo. A tela de Armazenamento diz qual modo está no ar e como resolver.",
      irParaArmazenamento: "Abrir Armazenamento",
      carregarMais: "Carregar mais",
    },

    retomada: {
      titulo: "Continuar a última conversa",
      retomar: "Retomar",
      retomarDica:
        "Os turnos gravados voltam — com as notas do roteador, então o limiar continua reclassificando — e o próximo turno cai nesta conversa. Escrever sem retomar começa uma nova.",
      indisponivel:
        "Não foi possível ler as conversas gravadas, então não há o que oferecer aqui:",
    },

    banco: {
      secao: "Preparo",
      titulo: "Armazenamento",
      descricao:
        "Onde as conversas e os ativos ficam guardados. O backend em disco é modo suportado — o PostgreSQL é o que se liga para teste massivo e anotação concorrente.",
      modo: "Modo atual",
      atende: "atendendo",
      naoAtende: "não atende",
      disco: "Backend em disco",
      discoDica:
        "Nada a instalar e nada a configurar: `uv run delphi` basta, e tudo é gravado no diretório de dados.",
      postgres: "PostgreSQL",
      conectando: "Conectando",
      migrando: "Migrando",
      indisponivel: "Indisponível",
      migracaoFalhou: "A migration falhou",
      schemaIncompativel: "Schema incompatível",
      desligado: "Desligado neste processo",
      conectadoA: "Conectado a",
      senhaMascarada:
        "O servidor mascara a senha, e ela nunca volta — nem mascarada dentro de um campo de formulário.",
      origem: "De onde veio a URL",
      origemShell: "export no shell",
      origemShellDica:
        "Ela foi exportada antes de o servidor subir. Desconectar vale para esta sessão, e ela volta no próximo boot.",
      origemArquivo: "salva aqui",
      origemArquivoDica:
        "Guardada em `~/.delphi/credentials.json`, a 0600, fora do repositório.",
      versao: "Versão do schema",
      versaoDica: "Aplicada sobre disponível.",
      migracaoPendente: "Migration pendente",
      migrar: "Aplicar as migrations",
      migrou: "O schema está em dia.",
      erroMigrar: "A migration não passou.",
      conectarTitulo: "Conectar o PostgreSQL",
      conectarDescricao:
        "Opcional. O Delphi abre a conexão e lê o schema antes de trocar qualquer coisa — se o banco não responder, o backend que está atendendo continua atendendo.",
      campoUrl: "URL do banco",
      campoUrlAria: "URL de conexão do PostgreSQL",
      campoUrlPlaceholder: "postgresql://usuario:senha@host:porta/banco",
      campoOculto:
        "O campo é oculto porque a URL carrega a senha. Use o exemplo abaixo se você subiu o banco que vem junto.",
      usarExemplo: "Usar o exemplo que vem junto",
      usarExemploDica:
        "Preenche o campo com a URL que casa com o compose.yaml. A credencial de lá é local e fictícia.",
      guardar: "Guardar para o próximo boot",
      conectar: "Conectar",
      conectou: "Conectado. O Delphi passa a ler do PostgreSQL.",
      erroConectar: "O banco não aceitou a conexão.",
      desconectar: "Desconectar",
      desconectou: "De volta ao backend em disco.",
      desconectarDica:
        "As conversas gravadas no PostgreSQL saem de vista, do mesmo jeito que as de disco saem quando você conecta. Nada é apagado de nenhum dos dois lados.",
      dockerTitulo: "Ainda não tem banco?",
      dockerDescricao:
        "O compose.yaml traz um PostgreSQL na porta 5433 — escolhida para não colidir com um que você já tenha instalado.",
      dockerNaoExecuta:
        "Esta tela não executa Docker. Copie o comando e rode no seu terminal: um servidor que roda comando de shell a pedido do navegador é outra classe de problema.",
      avisoTitulo: "Antes de conectar",
      avisoConversas: (quantas: string, aoMenos: boolean): string =>
        `${quantas}${aoMenos ? "+" : ""} conversa(s) gravada(s) em disco vão sair de vista.`,
      avisoIntactas:
        "Elas continuam em disco, intactas. O que muda é de onde o Delphi lê — ainda não há importação.",
      sombraTitulo: "Existe um export que não está em uso",
      sombraTexto:
        "DELPHI_DATABASE_URL está definida no ambiente, e a URL salva aqui a substituiu. Mudar aquela variável não muda nada enquanto você não desconectar.",
      erroLer: "Não foi possível ler o estado do armazenamento",
      desligadoDica:
        "O armazenamento está desligado neste processo. Defina DELPHI_DATABASE_URL e reinicie o servidor, ou suba-o sem desligar o armazenamento.",
    },

    conversas: {
      secao: "Explorar",
      titulo: "Conversas",
      descricao:
        "Todas as sessões de Arena e de Roteamento que foram gravadas, da mexida mais recente para a mais antiga.",
      historico: "Histórico",
      historicoDica:
        "As conversas de Arena e de Roteamento gravadas até aqui. Reabra uma e leia os turnos.",
      ativosDica: "As imagens que apareceram nestas conversas.",
      filtroAria: "Filtrar por tipo",
      todas: "Todas",
      arena: "Arena",
      relay: "Roteamento",
      arquivadasAria: "Conversas arquivadas",
      soAtivas: "Ativas",
      comArquivadas: "Com arquivadas",
      arquivada: "arquivada",
      turnos: (n: number): string => `${n} ${n === 1 ? "turno" : "turnos"}`,
      semNome: (tipo: string, n: number): string =>
        `${tipo} · ${n} ${n === 1 ? "turno" : "turnos"}`,
      semNomeDica:
        "Ninguém nomeou esta conversa. A contagem de turnos é o que a identifica até que alguém o faça.",
      renomear: "Renomear",
      campoTitulo: "Título da conversa",
      salvarTitulo: "Salvar o título",
      limparTitulo: "Deixar em branco limpa o título.",
      renomeou: "Título salvo.",
      arquivar: "Arquivar",
      desarquivar: "Desarquivar",
      apagar: "Apagar esta conversa",
      apagarTitulo: "Apagar esta conversa?",
      apagarDescricao: "Esta não volta.",
      apagarAlternativa:
        "Arquivar esconde e mantém. Apagar leva os turnos junto, e uma conversa que virou caso de bateria não é recuperável de lugar nenhum.",
      apagarConfirmar: "Apagar de vez",
      apagou: "Conversa apagada.",
      verTurnos: "Ver os turnos",
      turnosTitulo: "Turnos",
      turnosVazio: "Nenhum turno foi gravado nesta conversa ainda.",
      turnoOrdinal: (n: number): string => `Turno ${n}`,
      entreguePor: "entregue por",
      erroNaResposta: "geração interrompida no meio",
      erroTurnos: "Não foi possível ler os turnos",
      vazioTitulo: "Nenhuma conversa gravada",
      vazioDescricao:
        "A Arena e o Roteamento gravam aqui conforme você conversa. Abra uma das duas e pergunte alguma coisa.",
      vazioFiltroTitulo: "Nada sob este filtro",
      vazioFiltroDescricao:
        "Nenhuma conversa deste tipo foi gravada. Experimente ver todas, inclusive as arquivadas.",
      erroListar: "Não foi possível listar as conversas",
    },

    ativos: {
      secao: "Explorar",
      titulo: "Ativos",
      descricao:
        "As imagens que a plataforma pode mostrar, endereçadas por digest — os mesmos bytes recebem o mesmo nome em qualquer máquina, e é isso que permite a uma rodada afirmar que mostrou a mesma imagem que outra.",
      soltar: "Solte as imagens aqui",
      soltarDica:
        "JPEG e PNG. O tipo é decidido pelo conteúdo, não pelo nome do arquivo nem pelo que o navegador declara.",
      escolher: "Escolher arquivos",
      escolherAria: "Escolher arquivos de imagem para enviar",
      enviando: "Enviando…",
      enviado: (nome: string): string => `${nome} entrou no acervo.`,
      jaExistia: (nome: string): string =>
        `${nome} já estava no acervo — mesmos bytes, mesmo digest.`,
      erroGrande: (nome: string): string => `${nome} é grande demais.`,
      erroConteudo: (nome: string): string =>
        `${nome} não é conteúdo que sirva: só JPEG e PNG, decididos pelo conteúdo.`,
      erroEnvio: (nome: string): string => `${nome} não foi guardado.`,
      dimensoes: (largura: number, altura: number): string =>
        `${largura} × ${altura}`,
      digest: "SHA-256",
      copiar: "Copiar o digest inteiro",
      copiou: "Digest copiado.",
      semBytes: "fora do acervo",
      naoCopiou: "O navegador recusou o acesso à área de transferência.",
      miniaturaAlt: (nome: string): string => `Ativo ${nome}`,
      noAcervo: (quantos: string): string => `${quantos} no acervo`,
      vazioTitulo: "Nenhum ativo ainda",
      vazioDescricao:
        "Solte um JPEG ou um PNG acima, ou escolha os arquivos no disco. Nada mais na plataforma precisa mudar.",
      erroListar: "Não foi possível listar os ativos",

      catalogar: "Catalogar",
      catalogarDica:
        "Diga qual mídia esta imagem é. O modelo pede uma ordem, e o catálogo é o que transforma esse número nestes bytes.",
      catalogarImovel: "Imóvel",
      catalogarOrdem: "Ordem",
      catalogarTipo: "Tipo",
      catalogarCategoria: "Categoria",
      catalogarSalvar: "Vincular",
      catalogarPronto: (imovel: string, ordem: number): string =>
        `Vinculado como ordem ${ordem} de ${imovel}.`,
      catalogarFalhou: "Não foi possível catalogar este ativo.",
      catalogarIncompleto: "Preencha imóvel, ordem, tipo e categoria.",
      verCatalogo: (imovel: string): string => `Ver o catálogo de ${imovel} →`,
    },
  },

  catalogo: {
    titulo: "Catálogo por imóvel",
    descricao:
      "O modelo pede o catálogo do imóvel, lê as categorias, e escolhe as ordens que respondem à pergunta. A categoria é o índice de busca — é a única parte da linha que descreve o conteúdo.",
    imovel: "Imóvel",
    imovelNaLista: (imovel: string, quantas: number): string =>
      `${imovel} — ${quantas} ${quantas === 1 ? "mídia" : "mídias"}`,

    ordem: "Ordem",
    tipo: "Tipo",
    categoria: "Categoria",

    linhaDoModelo: "Linha que o modelo lê",
    linhaDesatualizada: "Não salvo — esta linha ainda é a que está gravada.",

    categoriaFraca:
      "Esta categoria não descreve o conteúdo, então não há como buscar por ela. O modelo escolhe as ordens só pela categoria.",
    ordemOcupada: (ordem: number): string =>
      `A ordem ${ordem} já é de outra mídia deste imóvel. Salvar substitui.`,
    buracoNaSequencia: (faltando: string): string =>
      `Furos na sequência: ${faltando}. O modelo lê as ordens que recebe, e nunca pede uma que não está lá.`,

    miniaturaAlt: (ordem: number, categoria: string): string =>
      `Ordem ${ordem}: ${categoria}`,

    incompleto: "Preencha ordem, tipo e categoria.",
    salvo: (imovel: string, ordem: number): string =>
      `Salvo como ordem ${ordem} de ${imovel}.`,
    falhouAoSalvar: "Não foi possível salvar esta mídia.",

    vazioTitulo: "Nenhum imóvel tem catálogo ainda",
    vazioDescricao:
      "Catalogue uma imagem em Ferramentas › Ativos de imagem para dizer de que imóvel e de que ordem ela é. Ela aparece aqui logo depois.",
    imovelVazioTitulo: "Este imóvel está sem mídia",
    imovelVazioDescricao:
      "Todas as mídias deste imóvel foram descatalogadas. Os bytes continuam no acervo.",

    erroListar: "Não foi possível listar os imóveis catalogados",
    erroImovel: "Não foi possível carregar o catálogo deste imóvel",
  },

  midias: {
    mostradas: (quantas: number): string =>
      quantas === 1
        ? "Mostrado nesta resposta"
        : `Mostrados nesta resposta (${quantas})`,
    resultadosDeImoveis: "Resultados de imóveis",
    dadosDoCatalogo: "Dados do catálogo",
    encontrados: (quantos: number): string =>
      quantos === 1 ? "1 imóvel encontrado" : `${quantos} imóveis encontrados`,
    resultadosOcultos: (visiveis: number, ocultos: number): string =>
      `Mostrando os primeiros ${visiveis}. Há mais ${ocultos} no rastro técnico; refine a busca para reduzir a lista.`,
    nenhumImovel: "Nenhum imóvel corresponde a esta busca.",
    imagensApresentadas: "Mídias mostradas na resposta",
    nenhumaMidia: "Nenhuma mídia foi devolvida para este imóvel.",
    imovel: "Imóvel",
    midia: "Mídia",
    arquivo: "Arquivo",
    disponivel: "disponível",
    indisponivel: "indisponível",
    quartos: (n: string): string => `${n} quartos`,
    banheiros: (n: string): string => `${n} banheiros`,
    area: (n: string): string => `${n} m²`,
    semArquivoCatalogado: "Mídia sem arquivo catalogado",
    semDigest: "sem digest do conteúdo",
    abrirArquivo: "Abrir arquivo",
    fotoAnterior: "Foto anterior",
    proximaFoto: "Próxima foto",
    galeriaRolavel: "Fotos do imóvel; role horizontalmente",
    miniaturaDoImovel: (categoria: string, imovel: string): string =>
      `${categoria} do imóvel ${imovel}`,
    rastroTecnico: "Rastro técnico das ferramentas",
    miniaturaAlt: (digest: string): string => `Imagem ${digest}`,
    semBytes: "fora do acervo",
  },
};

export const DICIONARIOS: Record<Idioma, Dicionario> = { en: EN, pt: PT };
