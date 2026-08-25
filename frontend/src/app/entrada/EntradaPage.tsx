import { useNavigate } from "react-router-dom";
import { carregarPanorama } from "../home/panorama";
import { concluido } from "../onboarding/passos";
import { useResource } from "../../shared/lib/useResource";
import {
  ActionButton,
  AnnotateIcon,
  ArenaIcon,
  ChevronRightIcon,
  LayersIcon,
  RunsIcon,
  Skeleton,
} from "../../shared/ui";

/**
 * A entrada.
 *
 * Uma tela, um botão. Ela não mostra estado, não mostra métrica e não oferece
 * navegação — se oferecesse, seria um painel, e painel é o que se dá a quem já
 * sabe o que procurar.
 *
 * A pergunta que ela responde é uma só: **o que é isto, e por onde eu começo.**
 *
 * Para quem já configurou, o botão muda de "Começar" para "Entrar" e vai
 * direto às rodadas. Refazer o onboarding continua possível — mas deixar de
 * oferecê-lo primeiro é o que impede a tela de virar um pedágio diário.
 */

const CANTOS = [
  {
    icon: RunsIcon,
    titulo: "Rodadas",
    texto: "o resultado: qual modelo venceu, com barra de erro",
  },
  {
    icon: AnnotateIcon,
    titulo: "Anotação",
    texto: "você rotula à mão para medir o quanto o juiz erra",
  },
  {
    icon: LayersIcon,
    titulo: "Roteamento",
    texto: "vale mandar ao modelo remoto só o que precisa?",
  },
  {
    icon: ArenaIcon,
    titulo: "Arena",
    texto: "conversar com os dois modelos lado a lado",
  },
];

export function EntradaPage() {
  const navegar = useNavigate();
  const recurso = useResource(() => carregarPanorama(), []);

  const pronto = recurso.status === "ready" && concluido(recurso.data);

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto scrollbar-thin">
      <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col justify-center px-6 py-16 sm:px-10">
        <div className="anim-fade-in space-y-10">
          <header className="space-y-5">
            <span className="inline-flex items-center gap-2.5">
              <span className="grid h-9 w-9 flex-none place-items-center rounded-lg bg-action font-heading text-base font-bold text-action-fg">
                D
              </span>
              <span className="min-w-0">
                <span className="block font-heading text-base font-semibold tracking-tight text-primary">
                  Delphi
                </span>
                <span className="block text-2xs text-tertiary">
                  LLM Oracle · roda na sua máquina
                </span>
              </span>
            </span>

            <h1 className="balance max-w-[18ch] text-4xl font-semibold leading-[1.1] tracking-tight text-primary sm:text-5xl">
              Qual dos dois modelos é melhor
            </h1>

            <p className="max-w-[58ch] text-lg leading-relaxed text-secondary">
              E o quanto dá para acreditar nisso. Ferramentas de avaliação
              devolvem um número; o Delphi devolve um número{" "}
              <strong className="font-semibold text-primary">
                com barra de erro
              </strong>{" "}
              — e mede o quanto o próprio juiz erra antes de acreditar nele.
            </p>
          </header>

          <div className="flex flex-wrap items-center gap-4">
            {recurso.status === "loading" ? (
              <Skeleton className="h-11 w-44 rounded-lg" />
            ) : (
              <>
                {/*
                  O único botão de acento do produto inteiro que não é um passo
                  agêntico — e é o mais defensável: ele é a razão de a tela
                  existir. Não há segunda ação competindo com ele.
                */}
                <ActionButton
                  variant="accent"
                  size="lg"
                  iconAfter={<ChevronRightIcon size={16} />}
                  onClick={() => navegar(pronto ? "/runs" : "/start")}
                >
                  {pronto ? "Entrar" : "Começar"}
                </ActionButton>

                {pronto && (
                  <button
                    type="button"
                    onClick={() => navegar("/start")}
                    className="text-sm font-medium text-tertiary transition-colors duration-200 hover:text-primary"
                  >
                    rever a configuração
                  </button>
                )}
              </>
            )}
          </div>

          <div className="space-y-3 border-t border-default pt-8">
            <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
              O que tem dentro
            </p>
            <ul className="grid gap-x-8 gap-y-4 sm:grid-cols-2">
              {CANTOS.map((c) => {
                const Icon = c.icon;
                return (
                  <li key={c.titulo} className="flex items-start gap-2.5">
                    <Icon
                      size={15}
                      className="mt-0.5 flex-none text-tertiary"
                    />
                    <span className="min-w-0">
                      <span className="block text-sm font-medium text-primary">
                        {c.titulo}
                      </span>
                      <span className="block text-xs leading-snug text-secondary">
                        {c.texto}
                      </span>
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>

          <p className="max-w-[58ch] text-xs leading-relaxed text-tertiary">
            Gerar, julgar e analisar acontecem na linha de comando — é lá que a
            proveniência existe. Esta interface lê o que eles produzem, e faz a
            única parte que precisa de gente: a anotação às cegas.
          </p>
        </div>
      </main>
    </div>
  );
}

export default EntradaPage;
