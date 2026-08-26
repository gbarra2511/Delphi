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
    cancelar: "Cancel",
    salvar: "Save",
    descartar: "Discard",
    apagar: "Delete",
    fechar: "Close",
    carregando: "Loading…",
    tentarDeNovo: "Try again",
    naoMedido: "not measured",
    custaApi: "Calls the API.",
    seguraGpu: "Holds the GPU.",
  },

  nav: {
    grupoEstudo: "Study",
    grupoExplorar: "Explore",
    runs: "Runs",
    label: "Label",
    routing: "Routing",
    arena: "Arena",
    relay: "Relay",
    bench: "Bench",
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
} satisfies Record<string, Record<string, unknown>>;

/** A forma exigida dos dois idiomas. Ver a nota do módulo. */
export type Dicionario = typeof EN;

const PT: Dicionario = {
  comum: {
    voltar: "Voltar",
    cancelar: "Cancelar",
    salvar: "Salvar",
    descartar: "Descartar",
    apagar: "Apagar",
    fechar: "Fechar",
    carregando: "Carregando…",
    tentarDeNovo: "Tentar de novo",
    naoMedido: "não medido",
    custaApi: "Chama a API.",
    seguraGpu: "Segura a GPU.",
  },

  nav: {
    grupoEstudo: "Estudo",
    grupoExplorar: "Explorar",
    runs: "Rodadas",
    label: "Rotular",
    routing: "Roteamento",
    arena: "Arena",
    relay: "Revezamento",
    bench: "Bancada",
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
};

export const DICIONARIOS: Record<Idioma, Dicionario> = { en: EN, pt: PT };
