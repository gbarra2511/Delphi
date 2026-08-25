import { NavLink } from "react-router-dom";
import {
  AnnotateIcon,
  ArenaIcon,
  GaugeIcon,
  LayersIcon,
  RunsIcon,
  SettingsIcon,
} from "../shared/ui";
import type { SetupStatus } from "../features/setup/api";

/**
 * Navegação lateral, agrupada pelo método.
 *
 * **Cada item carregava uma linha de dica, e agora não carrega.** A mudança
 * parece regressão e é o contrário: as dicas existiam porque nada mais
 * ensinava, e por isso a barra virou um muro de dezoito linhas de cinza claro
 * competindo com o conteúdo em toda tela. Quem ensina agora é o onboarding, uma
 * vez, com espaço para explicar de verdade — e a navegação pode voltar a ser
 * navegação.
 *
 * O que sobrou por item: um glifo, um rótulo, e um número quando ele significa
 * trabalho parado. Nada mais cabe numa coluna de 224px sem virar leitura.
 */

type Item = {
  to: string;
  label: string;
  icon: typeof RunsIcon;
  /** Quantas pendências há aqui. Zero não desenha nada. */
  contagem?: number;
};

type Grupo = { titulo: string; itens: Item[] };

export type ContagensDaNavegacao = {
  /** Rodadas julgadas sem relatório — o passo que falta com mais frequência. */
  semAnalise: number;
  /** Rodadas julgadas sem nenhuma anotação humana. */
  semGoldSet: number;
};

function grupos(c: ContagensDaNavegacao | null): Grupo[] {
  return [
    {
      titulo: "Estudo",
      itens: [
        {
          to: "/runs",
          label: "Rodadas",
          icon: RunsIcon,
          contagem: c?.semAnalise,
        },
        {
          to: "/annotate",
          label: "Anotação",
          icon: AnnotateIcon,
          contagem: c?.semGoldSet,
        },
        { to: "/routing", label: "Roteamento", icon: LayersIcon },
      ],
    },
    {
      titulo: "Explorar",
      itens: [
        { to: "/arena", label: "Arena", icon: ArenaIcon },
        { to: "/probe", label: "Sondagem", icon: GaugeIcon },
      ],
    },
    {
      titulo: "Preparo",
      itens: [{ to: "/config", label: "Configuração", icon: SettingsIcon }],
    },
  ];
}

function ItemLink({ item, compacto }: { item: Item; compacto: boolean }) {
  const Icon = item.icon;
  return (
    <NavLink
      to={item.to}
      title={compacto ? item.label : undefined}
      className={({ isActive }) =>
        [
          "group relative flex items-center gap-2.5 rounded-md py-1.5 pl-3 pr-2",
          "transition-colors duration-200",
          isActive
            ? "bg-pressed before:absolute before:inset-y-1 before:left-0 before:w-[3px] before:rounded-full before:bg-accent before:content-['']"
            : "hover:bg-raised",
        ].join(" ")
      }
    >
      {({ isActive }) => (
        <>
          <Icon
            size={16}
            strokeWidth={isActive ? 2.25 : 2}
            className={`flex-none ${isActive ? "text-primary" : "text-tertiary"}`}
          />
          {!compacto && (
            <>
              <span
                className={`min-w-0 flex-1 truncate text-sm ${
                  isActive
                    ? "font-medium text-primary"
                    : "font-normal text-secondary"
                }`}
              >
                {item.label}
              </span>
              {/*
                O número é trabalho parado, não estatística. Por isso só aparece
                acima de zero: um "0" ao lado de cada item seria ruído com
                aparência de dado.
              */}
              {item.contagem !== undefined && item.contagem > 0 && (
                <span className="tabular flex-none rounded-full bg-datum-bg px-1.5 text-2xs font-semibold text-datum-fg">
                  {item.contagem}
                </span>
              )}
            </>
          )}
        </>
      )}
    </NavLink>
  );
}

/**
 * Estado do ambiente, no pé da barra.
 *
 * Vermelho quando impede de trabalhar, uma linha discreta quando está tudo
 * certo. A regra de cor vale também no chrome: cromático é afirmação sobre a
 * validade do que está na tela.
 */
function Ambiente({
  status,
  erro,
}: {
  status: SetupStatus | null;
  erro: string | null;
}) {
  const base = "block border-t border-default px-3 py-2.5";

  if (erro) {
    return (
      <div className={base}>
        <span className="flex items-center gap-2">
          <span className="h-1.5 w-1.5 flex-none rounded-full bg-invalid-dot" />
          <span className="truncate text-2xs font-medium text-invalid-fg">
            Ambiente não verificado
          </span>
        </span>
      </div>
    );
  }

  if (!status) {
    return (
      <div className={base}>
        <div className="skeleton-wave h-4 rounded" />
      </div>
    );
  }

  const problema = !status.ollama.available
    ? "Ollama parado"
    : !status.ready
      ? "Sem modelo"
      : null;

  return (
    <NavLink
      to={problema ? "/start" : "/config"}
      className={`${base} transition-colors duration-200 hover:bg-raised`}
    >
      <span className="flex items-center gap-2">
        <span
          className={`h-1.5 w-1.5 flex-none rounded-full ${
            problema ? "bg-invalid-dot" : "bg-datum-dot"
          }`}
        />
        <span
          className={`truncate text-2xs ${
            problema ? "font-medium text-invalid-fg" : "text-tertiary"
          }`}
        >
          {problema ??
            `${status.configured.map((m) => m.key.toUpperCase()).join(" · ")} · ollama ativo`}
        </span>
      </span>
    </NavLink>
  );
}

export function AppSidebar({
  status,
  contagens = null,
  erro = null,
  compacto = false,
}: {
  status: SetupStatus | null;
  contagens?: ContagensDaNavegacao | null;
  erro?: string | null;
  compacto?: boolean;
}) {
  return (
    <nav
      aria-label="Seções"
      className={`flex h-full flex-col border-r border-default bg-sunken ${
        compacto ? "w-14" : "w-56"
      }`}
    >
      <div className="min-h-0 flex-1 overflow-y-auto scrollbar-thin px-2 py-3">
        {grupos(contagens).map((grupo, i) => (
          <div key={grupo.titulo} className={i > 0 ? "mt-6" : ""}>
            {!compacto && (
              <p className="px-3 pb-1.5 text-2xs font-semibold uppercase tracking-wider text-tertiary">
                {grupo.titulo}
              </p>
            )}
            <div className="space-y-px">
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
