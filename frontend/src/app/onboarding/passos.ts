import type { Panorama } from "../home/panorama";

/**
 * Os passos do onboarding, e — mais importante — como saber se cada um já está
 * feito.
 *
 * `feito` lê o estado REAL do servidor, nunca uma marca de "já vi esta tela".
 * Duas consequências, e as duas são o ponto:
 *
 * 1. **Retomável.** Fechar o navegador no meio não perde nada: ao voltar, o
 *    fluxo abre no primeiro passo pendente.
 * 2. **Honesto.** Um passo marcado como visto mas cujo efeito foi desfeito —
 *    o Ollama caiu, o `.gguf` sumiu — volta a ficar pendente. Um onboarding
 *    que guarda "concluído" num `localStorage` mente exatamente nesse caso.
 */

export type PassoId = "tese" | "ollama" | "modelos" | "juiz" | "rodada";

export type DefinicaoDePasso = {
  id: PassoId;
  /** O rótulo do trilho. Curto — ele aparece cinco vezes na lateral. */
  titulo: string;
  /** Uma linha, no trilho, dizendo o que se resolve aqui. */
  resumo: string;
  feito: (p: Panorama) => boolean;
  /**
   * Dá para seguir sem resolver? A tese é leitura e o juiz é adiável; Ollama
   * e modelos, não — sem eles nada gera.
   */
  opcional?: boolean;
};

export const PASSOS: DefinicaoDePasso[] = [
  {
    id: "tese",
    titulo: "What Delphi is",
    resumo: "two models, a judge, and the error bar",
    // Leitura não tem estado. Ela conta como feita assim que existe qualquer
    // sinal de que a pessoa já usou a plataforma.
    feito: (p) => p.setup.ready || p.runs.length > 0,
  },
  {
    id: "ollama",
    titulo: "The engine",
    resumo: "Ollama has to be up",
    feito: (p) => p.setup.ollama.available,
  },
  {
    id: "modelos",
    titulo: "The two models",
    resumo: "one per seat, with its .gguf on disk",
    feito: (p) => p.setup.ready,
  },
  {
    id: "juiz",
    titulo: "The judge",
    resumo: "who compares the answers",
    feito: (p) => p.juiz.disponivel,
    // Dá para gerar sem juiz e julgar depois. Travar aqui obrigaria a ter
    // cartão de crédito antes de ver a ferramenta funcionar.
    opcional: true,
  },
  {
    id: "rodada",
    titulo: "The first run",
    resumo: "generate, judge, label, analyze",
    feito: (p) => p.runs.length > 0,
    opcional: true,
  },
];

/** O primeiro passo que ainda não está resolvido. */
export function primeiroPendente(p: Panorama): number {
  const i = PASSOS.findIndex((passo) => !passo.feito(p));
  return i === -1 ? PASSOS.length - 1 : i;
}

/** O onboarding terminou quando o que é obrigatório está resolvido. */
export function concluido(p: Panorama): boolean {
  return PASSOS.filter((x) => !x.opcional).every((x) => x.feito(p));
}
