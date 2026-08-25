import { useNavigate } from "react-router-dom";
import { carregarPanorama, contagemPorEstagio } from "../home/panorama";
import { concluido } from "../onboarding/passos";
import { useResource } from "../../shared/lib/useResource";
import { contagem } from "../../shared/lib/format";
import {
  ActionButton,
  AnnotateIcon,
  ChevronRightIcon,
  JudgeIcon,
  RunsIcon,
  Skeleton,
  TerminalIcon,
} from "../../shared/ui";

/**
 * A tela inicial.
 *
 * Marca, subtítulo, descrição — e o **passo a passo aqui dentro**, não atrás
 * do botão. Foi o pedido, e ele está certo: um botão "Começar" sozinho pede um
 * ato de fé. Ver os quatro passos antes de clicar é o que transforma
 * "começar o quê?" em "ah, é isso".
 *
 * Os passos mostram o SEU estado. Quem já rodou três rodadas não vê uma
 * apresentação genérica: vê onde parou. É a mesma leitura do onboarding, e ela
 * vem do servidor, nunca de uma marca de "já visitou".
 */

type Passo = {
  n: number;
  nome: string;
  texto: string;
  custo: string;
  onde: "cli" | "web";
  icon: typeof RunsIcon;
};

const PASSOS: Passo[] = [
  {
    n: 1,
    nome: "Gerar",
    texto: "Os dois modelos respondem à mesma bateria de casos.",
    custo: "GPU e tempo",
    onde: "cli",
    icon: TerminalIcon,
  },
  {
    n: 2,
    nome: "Julgar",
    texto: "Um júri de LLMs compara as respostas, aos pares e nas duas ordens.",
    custo: "dinheiro de API",
    onde: "cli",
    icon: JudgeIcon,
  },
  {
    n: 3,
    nome: "Anotar",
    texto:
      "Você rotula uma amostra à mão, sem saber qual modelo é qual. É o que mede o quanto o juiz erra.",
    custo: "a sua hora",
    onde: "web",
    icon: AnnotateIcon,
  },
  {
    n: 4,
    nome: "Analisar",
    texto:
      "Sai o número, com intervalo — e corrigido pela taxa de erro do passo 3.",
    custo: "nada, e é recomputável",
    onde: "cli",
    icon: RunsIcon,
  },
];

export function EntradaPage() {
  const navegar = useNavigate();
  const recurso = useResource(() => carregarPanorama(), []);

  const pronto = recurso.status === "ready" && concluido(recurso.data);
  const feitos =
    recurso.status === "ready"
      ? (() => {
          const c = contagemPorEstagio(recurso.data.runs);
          return [c.gerado, c.julgado, c.anotado, c.analisado];
        })()
      : [0, 0, 0, 0];

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto scrollbar-thin bg-sunken">
      <main className="mx-auto w-full max-w-3xl px-6 py-14 sm:px-10 sm:py-20">
        <div className="anim-fade-in space-y-12">
          {/*
            O bloco de abertura é CENTRADO; os cartões de passo, não.
            
            A diferença é deliberada. Marca, título e ação são um endereço —
            centrar é o que dá a eles o peso de "aqui começa". Os passos são
            leitura, e texto corrido centrado obriga o olho a procurar o
            começo de cada linha.
          */}
          <div className="flex flex-col items-center gap-3 text-center">
            <span className="grid h-11 w-11 flex-none place-items-center rounded-2xl bg-action font-heading text-lg font-bold text-action-fg shadow-sm">
              D
            </span>
            <span className="min-w-0">
              <span className="block font-heading text-lg font-semibold tracking-tight text-primary">
                Delphi
              </span>
              <span className="block text-xs text-tertiary">
                LLM Oracle · roda na sua máquina
              </span>
            </span>
          </div>

          {/* ── título e descrição ────────────────────────────────────── */}
          <header className="space-y-4 text-center">
            <h1 className="balance mx-auto max-w-[16ch] text-4xl font-semibold leading-[1.08] tracking-tight text-primary sm:text-5xl">
              Qual dos dois modelos é melhor
            </h1>
            <p className="mx-auto max-w-[54ch] text-lg leading-relaxed text-secondary">
              E o quanto dá para acreditar nisso. Ferramentas de avaliação
              devolvem um número; o Delphi devolve um número{" "}
              <strong className="font-semibold text-primary">
                com barra de erro
              </strong>{" "}
              — e mede o quanto o próprio juiz erra antes de acreditar nele.
            </p>
          </header>

          {/*
            A ação vem LOGO depois da descrição, e não no fim da página. Quem
            já entendeu não precisa rolar os quatro passos para poder começar —
            e quem não entendeu tem os passos logo abaixo.
          */}
          <div className="flex flex-col items-center gap-3">
            {recurso.status === "loading" ? (
              <Skeleton className="h-12 w-48 rounded-xl" />
            ) : (
              <>
                <ActionButton
                  variant="accent"
                  size="lg"
                  iconAfter={<ChevronRightIcon size={16} />}
                  onClick={() => navegar(pronto ? "/runs" : "/start")}
                >
                  {pronto ? "Entrar na plataforma" : "Começar"}
                </ActionButton>
                <button
                  type="button"
                  onClick={() => navegar("/start")}
                  className="text-sm font-medium text-tertiary transition-colors duration-200 hover:text-primary"
                >
                  {pronto ? "rever a configuração" : "ver os primeiros passos"}
                </button>
              </>
            )}
          </div>

          {/* ── o passo a passo ───────────────────────────────────────── */}
          <section className="space-y-3">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <h2 className="text-sm font-semibold text-primary">
                Como funciona
              </h2>
              <p className="text-xs text-tertiary">
                quatro passos · três na linha de comando, um aqui
              </p>
            </div>

            <ol className="anim-stagger grid gap-2.5 sm:grid-cols-2">
              {PASSOS.map((p, i) => {
                const Icon = p.icon;
                const n = feitos[i];
                const feito = n > 0;
                return (
                  <li
                    key={p.n}
                    className="rounded-2xl bg-card p-4 shadow-sm ring-1 ring-black/[0.04]"
                  >
                    <div className="flex items-start gap-3">
                      <span
                        className={`grid h-8 w-8 flex-none place-items-center rounded-xl text-xs font-bold tabular-nums ${
                          feito
                            ? "bg-action text-action-fg"
                            : "bg-sunken text-tertiary"
                        }`}
                        aria-hidden="true"
                      >
                        {p.n}
                      </span>

                      <div className="min-w-0 flex-1 space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-semibold text-primary">
                            {p.nome}
                          </span>
                          <Icon
                            size={13}
                            className="flex-none text-tertiary"
                            aria-hidden="true"
                          />
                          <span className="ml-auto text-2xs tabular-nums text-tertiary">
                            {/* Zero não vira "0 rodadas": ausência de trabalho
                                não é uma medida de zero. */}
                            {feito ? `${contagem(n)} feito` : "—"}
                          </span>
                        </div>
                        <p className="text-xs leading-relaxed text-secondary">
                          {p.texto}
                        </p>
                        <p className="text-2xs text-tertiary">
                          custa {p.custo} ·{" "}
                          {p.onde === "web" ? "aqui na tela" : "no terminal"}
                        </p>
                      </div>
                    </div>
                  </li>
                );
              })}
            </ol>

            {/*
              O passo 3 parece trabalho manual opcional e é o oposto: é o que
              separa um número de uma medição. Dizer isso na entrada evita que
              alguém pule a anotação e conclua que a plataforma é um chat com
              placar.
            */}
            <p className="max-w-[62ch] rounded-2xl bg-card p-4 text-xs leading-relaxed text-secondary shadow-sm ring-1 ring-black/[0.04]">
              <strong className="font-semibold text-primary">
                O passo 3 é o que não é óbvio.
              </strong>{" "}
              Quem julga no passo 2 é um LLM — e LLM erra, prefere resposta
              longa e prefere quem aparece primeiro. Sem rotular à mão, o
              resultado é a opinião de um modelo sobre outro modelo, sem ninguém
              ter verificado se ela vale alguma coisa.
            </p>
          </section>

          <p className="mx-auto max-w-[56ch] text-center text-xs leading-relaxed text-tertiary">
            Gerar, julgar e analisar acontecem na linha de comando — é lá que a
            proveniência existe. Esta interface lê o que eles produzem, e faz a
            única parte que precisa de gente.
          </p>
        </div>
      </main>
    </div>
  );
}

export default EntradaPage;
