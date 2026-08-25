import { NavLink, Outlet } from "react-router-dom";
import {
  AnnotateIcon,
  ArenaIcon,
  GaugeIcon,
  RunsIcon,
  SlidersIcon,
  ToolsIcon,
} from "../shared/ui";
import "../styles/base.css";

/**
 * O shell: marca, navegação e o `<Outlet />`. Nada mais.
 *
 * A ordem das seções não é histórica, é editorial — ela diz o que a
 * plataforma é. Runs vem primeiro porque o produto do Delphi é a medição; a
 * arena, que era a porta de entrada da v1, é agora uma seção entre outras. Uma
 * navegação que abre na conversa anuncia um brinquedo de chat.
 *
 * As seções estão em dois grupos separados por um filete: as três que
 * produzem conhecimento (runs, anotação, arena) e as três de apoio (bateria,
 * ferramentas, parâmetros). Proximidade define grupo — sem a divisão, seis
 * chips equidistantes dizem que tudo tem a mesma importância.
 */

type Secao = {
  to: string;
  label: string;
  icon: typeof RunsIcon;
  end?: boolean;
};

const PRINCIPAIS: Secao[] = [
  { to: "/runs", label: "Runs", icon: RunsIcon },
  { to: "/annotate", label: "Anotação", icon: AnnotateIcon },
  { to: "/arena", label: "Arena", icon: ArenaIcon },
];

const APOIO: Secao[] = [
  { to: "/eval", label: "Bateria", icon: GaugeIcon },
  { to: "/tools", label: "Ferramentas", icon: ToolsIcon },
  { to: "/settings", label: "Parâmetros", icon: SlidersIcon },
];

function chipClasses(ativo: boolean) {
  return [
    "inline-flex items-center gap-2 rounded-md px-2.5 py-1.5 min-h-[36px] text-sm font-medium",
    "transition-all duration-200 touch-manipulation",
    // Chip ativo: preto sólido com texto branco. Num fundo branco é o maior
    // contraste disponível, então o olho acha o item ativo de longe.
    ativo
      ? "bg-gray-900 text-white shadow-sm dark:bg-gray-100 dark:text-gray-900"
      : "text-gray-500 hover:bg-gray-200/60 hover:text-gray-900 dark:text-gray-400 dark:hover:bg-dark-hover dark:hover:text-gray-100",
  ].join(" ");
}

function Chip({ secao }: { secao: Secao }) {
  const Icon = secao.icon;
  return (
    <NavLink
      to={secao.to}
      end={secao.end}
      className={({ isActive }) => chipClasses(isActive)}
      title={secao.label}
    >
      <Icon size={16} className="flex-shrink-0" />
      {/* Rótulos só a partir de `lg`: seis chips com texto não cabem numa
          janela de 1024px ao lado da marca, e o ícone sozinho já orienta
          quem usa a aplicação todo dia. */}
      <span className="hidden lg:inline">{secao.label}</span>
    </NavLink>
  );
}

export function AppShell() {
  return (
    <>
      <header className="flex flex-none items-center justify-between gap-4 border-b border-gray-200 bg-white/80 px-4 py-3 backdrop-blur-md sm:px-6 lg:px-8 dark:border-dark-border dark:bg-dark-500/80">
        <NavLink to="/runs" className="flex min-w-0 items-center gap-3">
          {/* A marca é o único lugar do cabeçalho que carrega o acento — que
              nesta aplicação é quase preto (`DESIGN.md` §2). */}
          <span className="grid h-7 w-7 flex-none place-items-center rounded-lg bg-gray-900 shadow-sm dark:bg-gray-100">
            <RunsIcon
              size={15}
              className="text-white dark:text-gray-900"
              strokeWidth={2.25}
            />
          </span>
          <span className="whitespace-nowrap text-lg font-semibold tracking-tight text-gray-900 dark:text-gray-100">
            Delphi
          </span>
          <span className="hidden whitespace-nowrap text-xs text-gray-500 sm:inline dark:text-gray-400">
            oráculo de teste para linguagem natural
          </span>
        </NavLink>

        <nav aria-label="Seções" className="flex items-center gap-1">
          <div className="flex gap-0.5 rounded-lg bg-gray-100 p-1 dark:bg-dark-elevated">
            {PRINCIPAIS.map((s) => (
              <Chip key={s.to} secao={s} />
            ))}
          </div>
          <span
            className="mx-1 hidden h-6 w-px bg-gray-200 sm:block dark:bg-dark-border"
            aria-hidden="true"
          />
          <div className="flex gap-0.5 rounded-lg bg-gray-100 p-1 dark:bg-dark-elevated">
            {APOIO.map((s) => (
              <Chip key={s.to} secao={s} />
            ))}
          </div>
        </nav>
      </header>

      <main className="flex min-h-0 flex-1 flex-col">
        <Outlet />
      </main>
    </>
  );
}

export default AppShell;
