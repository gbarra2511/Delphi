import { runsApi, type RunListing } from "../../features/runs/api";
import { setupApi, type SetupStatus } from "../../features/setup/api";
import { json } from "../../shared/lib/http";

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

type JuizBruto = {
  available: boolean;
  provider: string | null;
  provider_label: string;
  reason: string | null;
  providers: { name: string; label: string; configured: boolean }[];
};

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
  const [setup, runs, bateria] = await Promise.all([
    setupApi.status(),
    runsApi.list(),
    json<{ judge: JuizBruto }>("/api/eval/battery"),
  ]);

  const j = bateria.judge;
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
  if (!p.setup.ollama.available) {
    return {
      id: "ollama",
      titulo: "Inicie o Ollama",
      porque:
        "É ele que carrega os modelos e gera as respostas. Sem ele nada da plataforma funciona.",
      comando: "ollama serve",
      bloqueio: true,
    };
  }

  if (!p.setup.ready) {
    return {
      id: "modelos",
      titulo: "Escolha os dois modelos",
      porque:
        "O Delphi compara dois. Cada um precisa de um arquivo .gguf no disco — é dele que sai a impressão digital que torna o resultado reproduzível.",
      para: "/setup",
      bloqueio: true,
    };
  }

  if (p.runs.length === 0) {
    return {
      id: "gerar",
      titulo: "Gere a primeira rodada",
      porque:
        "Os dois modelos respondem à mesma bateria de casos. Nasce na linha de comando porque é lá que a proveniência existe — SHA do git, plataforma, impressão digital dos GGUF.",
      comando: "delphi generate --profile profiles/delphi --quick",
    };
  }

  const semJulgar = p.runs.filter((r) => r.stage === "generated");
  if (semJulgar.length > 0) {
    if (!p.juiz.disponivel) {
      return {
        id: "credencial",
        titulo: "Configure uma chave de juiz",
        porque:
          "Há rodada gerada esperando julgamento, e nenhum provedor tem credencial. Exporte ANTHROPIC_API_KEY, OPENAI_API_KEY ou GEMINI_API_KEY.",
        para: "/eval",
        bloqueio: true,
      };
    }
    return {
      id: "julgar",
      titulo: "Julgue a rodada gerada",
      porque:
        "Um júri de LLMs compara as respostas aos pares, nas duas ordens de apresentação.",
      comando: `delphi judge --run runs/${semJulgar[0].run_id} --profile profiles/delphi`,
    };
  }

  const julgadoSemGold = p.runs.filter(
    (r) => r.stage === "judged" && r.counts.annotations === 0
  );
  if (julgadoSemGold.length > 0) {
    return {
      id: "anotar",
      titulo: "Anote uma amostra à mão",
      porque:
        "É o que torna o julgamento confiável. Sem gold set, o resultado é a opinião de um LLM sobre outro LLM, sem ninguém ter verificado se ela vale alguma coisa.",
      para: `/annotate/${encodeURIComponent(julgadoSemGold[0].run_id)}`,
    };
  }

  const semAnalise = p.runs.filter((r) => r.stage === "judged");
  if (semAnalise.length > 0) {
    return {
      id: "analisar",
      titulo: "Rode a análise",
      porque:
        "Não custa GPU nem API — só lê o run. Sai o número com intervalo, corrigido pelo erro do juiz.",
      comando: `delphi analyze --run runs/${semAnalise[0].run_id} --preregistration preregistro.yaml`,
    };
  }

  const analisado = p.runs.find((r) => r.stage === "analyzed");
  return {
    id: "ler",
    titulo: "Leia o relatório",
    porque:
      "Todas as rodadas foram analisadas. O que resta é interpretar — e conferir a saúde do juiz antes de acreditar no número.",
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
