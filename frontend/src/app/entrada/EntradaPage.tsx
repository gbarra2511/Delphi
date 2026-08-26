import { useNavigate } from "react-router-dom";
import { carregarPanorama, contagemPorEstagio } from "../home/panorama";
import { concluido } from "../onboarding/passos";
import { useResource } from "../../shared/lib/useResource";
import { ActionButton, ChevronRightIcon, Skeleton } from "../../shared/ui";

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

/**
 * Um passo do método.
 *
 * Perdeu quatro campos, e cada um por um motivo:
 *
 * - **o ícone** repetia o nome ao lado dele;
 * - **"custa X"** virava 11px de cinza que ninguém lê antes de começar;
 * - **"no terminal"** era dito em três cartões, no meta do cabeçalho E no
 *   parágrafo do rodapé — quatro vezes o mesmo fato. Sobrou uma marca no
 *   único passo que é diferente: o que acontece aqui na tela;
 * - **"4 feito"** era igual nos quatro, então não distinguia nada.
 */
type Passo = {
  n: number;
  nome: string;
  texto: string;
  /** O único que acontece na interface. Os outros três são de terminal. */
  aqui?: boolean;
};

const PASSOS: Passo[] = [
  {
    n: 1,
    nome: "Generate",
    texto: "Both models answer the same battery of cases.",
  },
  {
    n: 2,
    nome: "Judge",
    texto:
      "A jury of LLMs compares the answers, pair by pair and in both orders.",
  },
  {
    n: 3,
    nome: "Label",
    texto:
      "You label a sample by hand, not knowing which model is which. It is what measures how wrong the judge is.",
    aqui: true,
  },
  {
    n: 4,
    nome: "Analyze",
    texto:
      "Out comes the number, with an interval — corrected by the error from step 3.",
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
                LLM Oracle · runs on your machine
              </span>
            </span>
          </div>

          {/* ── título e descrição ────────────────────────────────────── */}
          <header className="space-y-4 text-center">
            <h1 className="balance mx-auto max-w-[16ch] text-4xl font-semibold leading-[1.08] tracking-tight text-primary sm:text-5xl">
              Which of two models is better
            </h1>
            <p className="mx-auto max-w-[54ch] text-lg leading-relaxed text-secondary">
              And how much you can believe it. Evaluation tools hand back a
              number; Delphi hands back a number{" "}
              <strong className="font-semibold text-primary">
                with an error bar
              </strong>{" "}
              — and measures how wrong the judge itself is before believing it.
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
                  {pronto ? "Enter the platform" : "Start"}
                </ActionButton>
                <button
                  type="button"
                  onClick={() => navegar("/start")}
                  className="text-sm font-medium text-tertiary transition-colors duration-200 hover:text-primary"
                >
                  {pronto ? "review the setup" : "see the first steps"}
                </button>
              </>
            )}
          </div>

          <section className="space-y-2.5">
            <h2 className="text-center text-sm font-semibold text-primary">
              How it works
            </h2>

            <ol className="anim-stagger grid gap-2 sm:grid-cols-2">
              {PASSOS.map((p, i) => {
                const feito = feitos[i] > 0;
                return (
                  <li
                    key={p.n}
                    className="flex items-start gap-3 rounded-2xl bg-card p-4 shadow-sm ring-1 ring-black/[0.04]"
                  >
                    <span
                      className={`grid h-7 w-7 flex-none place-items-center rounded-lg text-2xs font-bold tabular-nums ${
                        feito
                          ? "bg-action text-action-fg"
                          : "bg-sunken text-tertiary"
                      }`}
                      aria-hidden="true"
                    >
                      {p.n}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="flex items-center gap-2 text-sm font-semibold text-primary">
                        {p.nome}
                        {p.aqui && (
                          <span className="rounded-full bg-accent-soft px-1.5 py-px text-2xs font-medium text-accent-on">
                            here
                          </span>
                        )}
                      </p>
                      <p className="mt-0.5 text-xs leading-relaxed text-secondary">
                        {p.texto}
                      </p>
                    </div>
                  </li>
                );
              })}
            </ol>

            {/*
              O passo 3 parece trabalho manual opcional e é o oposto: é o que
              separa um número de uma medição.
            */}
            <p className="mx-auto max-w-[62ch] pt-1 text-center text-xs leading-relaxed text-tertiary">
              <strong className="font-semibold text-secondary">
                Step 3 is the part that is not obvious:
              </strong>{" "}
              what judges in step 2 is an LLM, and an LLM errs. Without hand
              labelling, the result is one model&rsquo;s opinion about another —
              with nobody having checked whether it is worth anything.
            </p>
          </section>
        </div>
      </main>
    </div>
  );
}

export default EntradaPage;
