import { NavLink } from "react-router-dom";
import {
  AnnotateIcon,
  ArenaIcon,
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
};

type Grupo = { titulo: string; nota?: string; itens: Item[] };

const GRUPOS: Grupo[] = [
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
      title={compacto ? `${item.label} — ${item.hint}` : undefined}
      className={({ isActive }) =>
        [
          "group flex items-start gap-2.5 rounded-lg px-2.5 py-2 transition-colors duration-200",
          isActive
            ? // Item ativo: fundo tingido + filete à esquerda. É onde o olho
              // deve pousar, e num sistema acromático quem marca isso é a
              // superfície e a forma, não a cor.
              "bg-gray-100 dark:bg-dark-hover"
            : "hover:bg-gray-50 dark:hover:bg-dark-hover/60",
        ].join(" ")
      }
    >
      {({ isActive }) => (
        <>
          <span
            className={`mt-0.5 flex-none ${
              isActive
                ? "text-gray-900 dark:text-gray-100"
                : "text-gray-400 dark:text-gray-500"
            }`}
          >
            <Icon size={16} strokeWidth={isActive ? 2.25 : 2} />
          </span>
          {!compacto && (
            <span className="min-w-0">
              <span
                className={`block text-sm font-medium leading-tight ${
                  isActive
                    ? "text-gray-900 dark:text-gray-100"
                    : "text-gray-600 dark:text-gray-300"
                }`}
              >
                {item.label}
              </span>
              <span className="mt-0.5 block text-xs leading-snug text-gray-500 dark:text-gray-400">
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
      <div className="border-t border-gray-200 px-3 py-3 dark:border-dark-border">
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
      <div className="border-t border-gray-200 px-3 py-3 dark:border-dark-border">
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
      className="block border-t border-gray-200 px-3 py-3 transition-colors duration-200 hover:bg-gray-50 dark:border-dark-border dark:hover:bg-dark-hover/60"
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
      className={`flex h-full flex-col border-r border-gray-200 bg-gray-50/60 dark:border-dark-border dark:bg-dark-500 ${
        compacto ? "w-14" : "w-64"
      }`}
    >
      <div className="min-h-0 flex-1 overflow-y-auto scrollbar-thin px-2 py-3">
        {GRUPOS.map((grupo, i) => (
          <div key={grupo.titulo} className={i > 0 ? "mt-5" : ""}>
            {!compacto && (
              <div className="px-2.5 pb-1.5">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-gray-400 dark:text-gray-500">
                  {grupo.titulo}
                </p>
                {grupo.nota && (
                  <p className="mt-0.5 text-[11px] leading-snug text-gray-400 dark:text-gray-500">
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
