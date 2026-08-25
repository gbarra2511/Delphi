import { NavLink } from "react-router-dom";
import {
  AnnotateIcon,
  ArenaIcon,
  HomeIcon,
  CheckCircleIcon,
  GaugeIcon,
  RunsIcon,
  SettingsIcon,
  SlidersIcon,
  ToolsIcon,
} from "../shared/ui";
import type { SetupStatus } from "../features/setup/api";

/**
 * Navegação lateral, agrupada pelo MÉTODO — não por tipo de tela.
 *
 * A versão anterior era uma fileira de seis chips iguais no topo. Isso dizia
 * três coisas erradas ao mesmo tempo: que tudo tem a mesma importância, que não
 * há ordem entre as coisas, e que "Bateria" e "Runs" são irmãs. Não são —
 * Runs é o pipeline com rigor (swap, júri, bootstrap, artefato publicável) e a
 * Sondagem é uma rodada rápida que não produz artefato nenhum.
 *
 * Cada item carrega uma linha dizendo **para que serve**. Não é enfeite: quem
 * abre a plataforma pela primeira vez não sabe o que é "anotar", e um menu que
 * só diz o substantivo transfere para a pessoa o trabalho de adivinhar.
 */

type Item = {
  to: string;
  label: string;
  hint: string;
  icon: typeof RunsIcon;
  /** `/` casa com tudo sem isto — todo item ficaria ativo o tempo todo. */
  exact?: boolean;
};

type Grupo = { titulo: string; nota?: string; itens: Item[] };

const GRUPOS: Grupo[] = [
  {
    titulo: "Começar",
    itens: [
      {
        to: "/",
        label: "Início",
        hint: "o método, onde você está, e o próximo passo",
        icon: HomeIcon,
        exact: true,
      },
    ],
  },
  {
    titulo: "Estudo",
    nota: "o caminho com rigor — é daqui que sai número publicável",
    itens: [
      {
        to: "/runs",
        label: "Rodadas",
        hint: "os resultados: qual modelo venceu, com barra de erro",
        icon: RunsIcon,
      },
      {
        to: "/annotate",
        label: "Anotação",
        hint: "rotular à mão para medir o quanto o juiz erra",
        icon: AnnotateIcon,
      },
    ],
  },
  {
    titulo: "Explorar",
    nota: "sem rigor — serve para tatear, não vira resultado",
    itens: [
      {
        to: "/arena",
        label: "Arena",
        hint: "conversar com os dois modelos lado a lado",
        icon: ArenaIcon,
      },
      {
        to: "/eval",
        label: "Sondagem",
        hint: "rodada rápida na memória, sem artefato",
        icon: GaugeIcon,
      },
    ],
  },
  {
    titulo: "Configurar",
    itens: [
      {
        to: "/setup",
        label: "Modelos",
        hint: "quais modelos entram na comparação",
        icon: SettingsIcon,
      },
      {
        to: "/tools",
        label: "Ferramentas",
        hint: "o que os modelos podem chamar",
        icon: ToolsIcon,
      },
      {
        to: "/settings",
        label: "Parâmetros",
        hint: "temperatura, contexto — iguais para os dois",
        icon: SlidersIcon,
      },
    ],
  },
];

function ItemLink({ item, compacto }: { item: Item; compacto: boolean }) {
  const Icon = item.icon;
  return (
    <NavLink
      to={item.to}
      end={item.exact}
      title={compacto ? `${item.label} — ${item.hint}` : undefined}
      className={({ isActive }) =>
        [
          "group relative flex items-start gap-2.5 rounded-lg py-2 pl-3 pr-2.5",
          "transition-colors duration-200",
          // Item ativo: superfície recuada + FILETE VIOLETA à esquerda. É o
          // segundo dos cinco lugares onde o acento é permitido — chrome de
          // navegação, nunca dado.
          isActive
            ? "bg-pressed before:absolute before:inset-y-1.5 before:left-0 before:w-[3px] before:rounded-full before:bg-accent before:content-['']"
            : "hover:bg-raised",
        ].join(" ")
      }
    >
      {({ isActive }) => (
        <>
          <span
            className={`mt-0.5 flex-none ${
              isActive ? "text-primary" : "text-tertiary"
            }`}
          >
            <Icon size={16} strokeWidth={isActive ? 2.25 : 2} />
          </span>
          {!compacto && (
            <span className="min-w-0">
              <span
                className={`block text-sm font-medium leading-tight ${
                  isActive ? "text-primary" : "text-secondary"
                }`}
              >
                {item.label}
              </span>
              <span className="mt-0.5 block text-2xs leading-snug text-tertiary">
                {item.hint}
              </span>
            </span>
          )}
        </>
      )}
    </NavLink>
  );
}

/**
 * Estado do ambiente, fixo no rodapé da barra.
 *
 * Estava enterrado: se o Ollama caísse ou o `models.yaml` apontasse para um
 * arquivo que sumiu, a primeira notícia vinha de uma tela vazia três cliques
 * adiante. Aqui é vermelho quando impede de trabalhar, e discreto quando está
 * tudo certo — a regra de cor do `DESIGN.md` vale também para o chrome.
 */
function Ambiente({
  status,
  erro,
}: {
  status: SetupStatus | null;
  erro: string | null;
}) {
  if (erro) {
    return (
      <div className="border-t border-default px-3 py-3">
        <span className="flex items-start gap-2">
          <span className="mt-1 h-2 w-2 flex-none rounded-full bg-red-500" />
          <span className="min-w-0">
            <span className="block text-xs font-semibold text-red-700 dark:text-red-400">
              Não consegui checar o ambiente
            </span>
            <span className="block text-xs text-gray-500 dark:text-gray-400">
              o servidor respondeu com erro
            </span>
          </span>
        </span>
      </div>
    );
  }
  if (!status) {
    return (
      <div className="border-t border-default px-3 py-3">
        <div className="skeleton-wave h-8 rounded-md" />
      </div>
    );
  }

  const problema = !status.ollama.available
    ? "Ollama parado"
    : !status.ready
      ? "Nenhum modelo configurado"
      : null;

  return (
    <NavLink
      to="/setup"
      className="block border-t border-default px-3 py-3 transition-colors duration-200 hover:bg-raised"
    >
      {problema ? (
        <span className="flex items-start gap-2">
          <span className="mt-1 h-2 w-2 flex-none rounded-full bg-red-500" />
          <span className="min-w-0">
            <span className="block text-xs font-semibold text-red-700 dark:text-red-400">
              {problema}
            </span>
            <span className="block text-xs text-gray-500 dark:text-gray-400">
              clique para resolver
            </span>
          </span>
        </span>
      ) : (
        <span className="flex items-start gap-2">
          <CheckCircleIcon
            size={13}
            className="mt-0.5 flex-none text-gray-400 dark:text-gray-500"
          />
          <span className="min-w-0">
            <span className="block text-xs font-medium text-gray-600 dark:text-gray-300">
              {status.configured.length} modelo
              {status.configured.length === 1 ? "" : "s"}
            </span>
            <span className="block truncate text-xs text-gray-500 dark:text-gray-400">
              {status.configured.map((m) => m.key.toUpperCase()).join(" · ")}
            </span>
          </span>
        </span>
      )}
    </NavLink>
  );
}

export function AppSidebar({
  status,
  erro = null,
  compacto = false,
}: {
  status: SetupStatus | null;
  erro?: string | null;
  compacto?: boolean;
}) {
  return (
    <nav
      aria-label="Seções"
      className={`flex h-full flex-col border-r border-default bg-sunken ${
        compacto ? "w-14" : "w-64"
      }`}
    >
      <div className="min-h-0 flex-1 overflow-y-auto scrollbar-thin px-2 py-3">
        {GRUPOS.map((grupo, i) => (
          <div key={grupo.titulo} className={i > 0 ? "mt-5" : ""}>
            {!compacto && (
              <div className="px-2.5 pb-1.5">
                <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
                  {grupo.titulo}
                </p>
                {grupo.nota && (
                  <p className="mt-0.5 text-2xs leading-snug text-tertiary">
                    {grupo.nota}
                  </p>
                )}
              </div>
            )}
            <div className="space-y-0.5">
              {grupo.itens.map((item) => (
                <ItemLink key={item.to} item={item} compacto={compacto} />
              ))}
            </div>
          </div>
        ))}
      </div>

      {!compacto && <Ambiente status={status} erro={erro} />}
    </nav>
  );
}

export default AppSidebar;
