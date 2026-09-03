import {
  listarRuns,
  runDeDemonstracao,
  type RunListing,
} from "../../shared/lib/runs";
import { setupApi, type SetupStatus } from "../../features/setup/api";
import { judgeApi, type JudgeInfo } from "../../features/judge/api";

/**
 * O estado da plataforma, reunido de três rotas que já existiam.
 *
 * Mora em `app/` e não em `features/` de propósito. Ele lê de `runs` e de
 * `setup` ao mesmo tempo, e uma feature não pode importar da irmã — quem
 * COMPÕE features é a camada de aplicação. Pôr isto em `features/home/` faria
 * o teste de arquitetura falhar, e com razão: apagar `setup` quebraria uma
 * feature que ninguém lembraria que dependia dela.
 *
 * Nada de backend novo: a tela inicial não precisa saber nada que as outras já
 * não saibam — ela precisa saber tudo AO MESMO TEMPO, que é justamente o que
 * nenhuma delas fazia.
 */

export type EstadoDoJuiz = {
  disponivel: boolean;
  rotulo: string;
  razao: string | null;
  /** Quantas FAMÍLIAS distintas têm credencial. O júri precisa de ≥2. */
  familias: number;
  /**
   * O provedor em uso não está na lista de famílias.
   *
   * Acontece com o Foundry e com um endpoint `chat/completions` arbitrário:
   * os dois julgam, mas nenhum é uma família nova — Foundry é um deployment
   * de Claude. Sem esta distinção a tela dizia "0 de 3 com credencial" com o
   * juiz no ar, que é contraditório e some com a confiança em tudo o mais que
   * ela afirma.
   */
  foraDaLista: boolean;
};

export type Panorama = {
  setup: SetupStatus;
  runs: RunListing[];
  juiz: EstadoDoJuiz;
};

export async function carregarPanorama(): Promise<Panorama> {
  /*
   * O estado do juiz saiu de `/api/eval/battery` e virou `judgeApi.status()`.
   *
   * Aquela rota devolvia a lista de casos da bateria do Bench COM o estado do
   * juiz dentro, e as duas coisas nunca tiveram relação: o Bench foi removido, e
   * o estado do juiz continua com três consumidores. Aqui só o segundo
   * interessava, e a tela inicial carregava a bateria inteira para ler seis
   * campos dela.
   */
  const [setup, runs, juiz] = await Promise.all([
    setupApi.status(),
    listarRuns(),
    judgeApi.status(),
  ]);

  const j: JudgeInfo = juiz;
  const familias = j.providers.filter((p) => p.configured).length;

  return {
    setup,
    runs,
    juiz: {
      disponivel: j.available,
      rotulo: j.provider_label,
      razao: j.reason,
      familias,
      foraDaLista:
        j.available && !j.providers.some((p) => p.name === j.provider),
    },
  };
}

/* ── O próximo passo ──────────────────────────────────────────────────────
 *
 * A costura que faltava. Gerar, julgar e analisar vivem na CLI; anotar vive na
 * web. Quem está começando pula entre terminal e navegador sem nada dizendo
 * qual é a vez — e o método tem uma ordem que a interface não contava.
 *
 * Um passo por vez, e o primeiro que estiver pendente. Uma lista de cinco
 * pendências não orienta ninguém; ela devolve a pergunta.
 */

export type Passo = {
  id: string;
  titulo: string;
  porque: string;
  /** Rota interna, quando a web resolve. */
  para?: string;
  /** Comando de terminal, quando só a CLI resolve. */
  comando?: string;
  /** Bloqueia o resto: não adianta seguir sem resolver. */
  bloqueio?: boolean;
};

export function proximoPasso(p: Panorama): Passo {
  const runs = p.runs.filter((run) => !runDeDemonstracao(run));
  if (!p.setup.ollama.available) {
    return {
      id: "ollama",
      titulo: "Start Ollama",
      porque:
        "It is what loads the models and generates the answers. Without it, nothing in the platform works.",
      comando: "ollama serve",
      bloqueio: true,
    };
  }

  if (!p.setup.ready) {
    return {
      id: "modelos",
      titulo: "Pick the two models",
      porque:
        "Delphi compares two. Each needs a .gguf file on disk — that is where the fingerprint comes from, and the fingerprint is what makes the result reproducible.",
      // `/models`, e nao mais `/config/models`: o passo bloqueante tem de levar
      // ao destino final, nao a um redirecionamento.
      para: "/models",
      bloqueio: true,
    };
  }

  if (runs.length === 0) {
    return {
      id: "gerar",
      titulo: "Generate the first run",
      porque:
        "Both models answer the same battery of cases. It is born on the command line because that is where provenance exists — the git SHA, the platform, the fingerprint of each GGUF.",
      comando: "delphi generate --profile profiles/delphi --quick",
    };
  }

  const semJulgar = runs.filter((r) => r.stage === "generated");
  if (semJulgar.length > 0) {
    if (!p.juiz.disponivel) {
      return {
        id: "credencial",
        titulo: "Configure a judge key",
        porque:
          "There is a generated run waiting to be judged, and no provider has a credential. Export ANTHROPIC_API_KEY, OPENAI_API_KEY or GEMINI_API_KEY.",
        para: "/config/judge",
        bloqueio: true,
      };
    }
    return {
      id: "julgar",
      titulo: "Judge the generated run",
      porque:
        "A jury of LLMs compares the answers pair by pair, in both presentation orders.",
      comando: `delphi judge --run runs/${semJulgar[0].run_id} --profile profiles/delphi`,
    };
  }

  const julgadoSemGold = runs.filter(
    (r) => r.stage === "judged" && r.counts.annotations === 0
  );
  if (julgadoSemGold.length > 0) {
    return {
      id: "anotar",
      titulo: "Label a sample by hand",
      porque:
        "It is what makes the judgment trustworthy. Without a gold set, the result is one LLM's opinion about another LLM, with nobody having checked whether it is worth anything.",
      para: `/annotate/${encodeURIComponent(julgadoSemGold[0].run_id)}`,
    };
  }

  const semAnalise = runs.filter((r) => r.stage === "judged");
  if (semAnalise.length > 0) {
    return {
      id: "analisar",
      titulo: "Run the analysis",
      porque:
        "Costs neither GPU nor API — it only reads the run. Out comes the number with an interval, corrected for judge error.",
      comando: `delphi analyze --run runs/${semAnalise[0].run_id} --preregistration preregistro.yaml`,
    };
  }

  const analisado = runs.find((r) => r.stage === "analyzed");
  return {
    id: "ler",
    titulo: "Read the report",
    porque:
      "Every run has been analyzed. What is left is interpretation — and checking judge health before believing the number.",
    para: analisado ? `/runs/${encodeURIComponent(analisado.run_id)}` : "/runs",
  };
}

/** Quantas rodadas alcançaram cada estágio. Um run analisado passou por todos. */
export function contagemPorEstagio(runs: RunListing[]) {
  const ordem = ["frozen", "generated", "judged", "analyzed"];
  const alcance = (r: RunListing) => ordem.indexOf(r.stage);
  return {
    gerado: runs.filter((r) => alcance(r) >= 1).length,
    julgado: runs.filter((r) => alcance(r) >= 2).length,
    anotado: runs.filter((r) => r.counts.annotations > 0).length,
    analisado: runs.filter((r) => alcance(r) >= 3).length,
  };
}
