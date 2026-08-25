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
          "group flex items-center gap-2.5 rounded-xl px-2.5 py-2",
          "transition-all duration-200",
          /*
           * O item ativo é uma PÍLULA BRANCA ELEVADA sobre a barra recuada.
           *
           * Antes era fundo tingido mais um filete: dois cinzas quase iguais,
           * e a diferença sumia de relance. Elevação é o canal que sobra
           * quando não se pode gastar cor — a superfície sobe um degrau, e o
           * olho lê "você está aqui" sem precisar comparar tons.
           */
          isActive
            ? "bg-card shadow-sm ring-1 ring-black/[0.04]"
            : "hover:bg-raised",
        ].join(" ")
      }
    >
      {({ isActive }) => (
        <>
          {/*
            O glifo mora num ladrilho quando ativo. É a mesma ideia da pílula,
            um nível abaixo: forma sólida em vez de mudança de tom.
          */}
          <span
            className={`grid h-7 w-7 flex-none place-items-center rounded-lg transition-colors duration-200 ${
              isActive
                ? "bg-action text-action-fg"
                : "text-tertiary group-hover:text-secondary"
            }`}
          >
            <Icon size={15} strokeWidth={isActive ? 2.25 : 2} />
          </span>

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
                O número é trabalho parado, não estatística. Por isso só
                aparece acima de zero: um "0" ao lado de cada item seria ruído
                com aparência de dado.
              */}
              {item.contagem !== undefined && item.contagem > 0 && (
                <span className="tabular flex-none rounded-full bg-action px-1.5 py-px text-2xs font-semibold text-action-fg">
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
  const caixa =
    "block rounded-xl bg-card p-2.5 shadow-sm ring-1 ring-black/[0.04] transition-all duration-200";

  if (erro) {
    return (
      <div className="p-2">
        <div className={caixa}>
          <span className="flex items-center gap-2">
            <span className="h-1.5 w-1.5 flex-none rounded-full bg-invalid-dot" />
            <span className="truncate text-2xs font-medium text-invalid-fg">
              Ambiente não verificado
            </span>
          </span>
        </div>
      </div>
    );
  }

  if (!status) {
    return (
      <div className="p-2">
        <div className="skeleton-wave h-12 rounded-xl" />
      </div>
    );
  }

  const problema = !status.ollama.available
    ? "Ollama parado"
    : !status.ready
      ? "Sem modelo configurado"
      : null;

  return (
    <div className="p-2">
      <NavLink
        to={problema ? "/start" : "/config"}
        className={`${caixa} hover:shadow-md`}
      >
        <span className="flex items-center gap-2.5">
          <span
            className={`grid h-7 w-7 flex-none place-items-center rounded-lg ${
              problema ? "bg-invalid-bg" : "bg-sunken"
            }`}
          >
            <SettingsIcon
              size={14}
              className={problema ? "text-invalid-fg" : "text-tertiary"}
            />
          </span>
          <span className="min-w-0 flex-1">
            <span
              className={`block truncate text-xs font-medium ${
                problema ? "text-invalid-fg" : "text-primary"
              }`}
            >
              {problema ?? "Ambiente pronto"}
            </span>
            <span className="mono block truncate text-2xs text-tertiary">
              {problema
                ? "clique para resolver"
                : `${status.configured.map((m) => m.key.toUpperCase()).join(" · ")} · ollama`}
            </span>
          </span>
        </span>
      </NavLink>
    </div>
  );
}

function AmbientePonto({
  status,
  erro,
}: {
  status: SetupStatus | null;
  erro: string | null;
}) {
  const problema = Boolean(erro) || !status?.ollama.available || !status?.ready;
  return (
    <div className="p-2">
      <NavLink
        to={problema ? "/start" : "/config"}
        title={problema ? "Ambiente com problema" : "Ambiente pronto"}
        className="mx-auto grid h-9 w-9 place-items-center rounded-xl bg-card shadow-sm ring-1 ring-black/[0.04]"
      >
        <span
          className={`h-2 w-2 rounded-full ${
            problema ? "bg-invalid-dot" : "bg-datum-dot"
          }`}
        />
      </NavLink>
    </div>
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
      className={`flex h-full flex-col bg-sunken ${compacto ? "w-16" : "w-60"}`}
    >
      <div className="min-h-0 flex-1 overflow-y-auto scrollbar-thin px-2 pb-3 pt-1">
        {grupos(contagens).map((grupo, i) => (
          <div key={grupo.titulo} className={i > 0 ? "mt-5" : ""}>
            {!compacto && (
              <p className="px-3 pb-1 pt-1 text-2xs font-semibold uppercase tracking-wider text-tertiary">
                {grupo.titulo}
              </p>
            )}
            <div className="space-y-0.5">
              {grupo.itens.map((item) => (
                <ItemLink key={item.to} item={item} compacto={compacto} />
              ))}
            </div>
          </div>
        ))}
      </div>

      {compacto ? (
        /*
          Recolhida, o ambiente vira um ponto. O sinal sobrevive e o texto não:
          esconder o estado junto com a largura faria a barra recolhida mentir
          por omissão — o Ollama pode cair enquanto ela está fechada.
        */
        <AmbientePonto status={status} erro={erro} />
      ) : (
        <Ambiente status={status} erro={erro} />
      )}
    </nav>
  );
}

export default AppSidebar;
