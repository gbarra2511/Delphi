import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { Toaster } from "sonner";
import { AppSidebar } from "./AppSidebar";
import { setupApi, type SetupStatus } from "../features/setup/api";
import { listarRuns } from "../shared/lib/runs";
import type { ContagensDaNavegacao } from "./AppSidebar";
import {
  ChevronRightIcon,
  MenuIcon,
  PanelLeftIcon,
  SearchIcon,
  XIcon,
} from "../shared/ui";
import "../styles/base.css";

/**
 * O shell: marca, barra lateral e o `<Outlet />`.
 *
 * A navegação era uma fileira de seis chips iguais no topo. Ela dizia três
 * coisas erradas ao mesmo tempo — que tudo tem a mesma importância, que não há
 * ordem entre as coisas, e que as telas do pipeline e as de exploração são
 * irmãs. A barra lateral agrupa pelo método e sobra espaço para cada item
 * dizer para que serve, que era a informação que faltava.
 *
 * O estado do ambiente é buscado AQUI, uma vez, e desce para a barra: ele
 * governa a navegação inteira. Se não há modelo configurado, quase nada da
 * plataforma funciona, e isso precisa estar visível de qualquer tela em vez de
 * aparecer como uma tela vazia três cliques adiante.
 */
/**
 * A trilha lê a rota, e só ela.
 *
 * Não recebe título por prop: uma tela que precisa registrar o próprio nome no
 * shell esquece de fazê-lo, e o rastro fica errado sem ninguém notar. Ler a
 * URL é a única fonte que não pode divergir do que está na tela.
 */
const NOMES: Record<string, string> = {
  runs: "Rodadas",
  annotate: "Anotação",
  arena: "Arena",
  eval: "Sondagem",
  setup: "Modelos",
  tools: "Ferramentas",
  settings: "Parâmetros",
};

function Trilha() {
  const { pathname } = useLocation();
  const partes = pathname.split("/").filter(Boolean);
  if (partes.length === 0) return null;

  const trilha = partes.map((p, i) => ({
    // O segundo segmento de `/runs/<id>` é o identificador, que já é legível.
    rotulo: i === 0 ? (NOMES[p] ?? p) : decodeURIComponent(p),
    to: "/" + partes.slice(0, i + 1).join("/"),
  }));

  return (
    <nav
      aria-label="Trilha"
      className="hidden min-w-0 items-center gap-2 text-xs text-secondary sm:flex"
    >
      <span className="text-tertiary" aria-hidden="true">
        /
      </span>
      {trilha.map((b, i) => (
        <span key={b.to} className="flex min-w-0 items-center gap-2">
          {i > 0 && (
            <ChevronRightIcon size={12} className="flex-none text-muted" />
          )}
          {i === trilha.length - 1 ? (
            <span className="truncate font-medium text-primary">
              {b.rotulo}
            </span>
          ) : (
            <NavLink to={b.to} className="truncate hover:text-primary">
              {b.rotulo}
            </NavLink>
          )}
        </span>
      ))}
    </nav>
  );
}

export function AppShell() {
  const [status, setStatus] = useState<SetupStatus | null>(null);
  const [contagens, setContagens] = useState<ContagensDaNavegacao | null>(null);
  const [erroAmbiente, setErroAmbiente] = useState<string | null>(null);
  const [menuAberto, setMenuAberto] = useState(false);

  /*
   * Recolhida ou não — e a escolha sobrevive ao recarregamento.
   *
   * Quem recolhe a barra fez isso para dar largura à arena, e reabri-la a cada
   * navegação desfaria a decisão a cada clique. É preferência de layout, não
   * estado de tela: `localStorage` é o lugar certo, e falhar na leitura (modo
   * privado, storage cheio) só significa começar aberta.
   */
  const [recolhida, setRecolhida] = useState(() => {
    try {
      return window.localStorage.getItem("delphi:barra") === "recolhida";
    } catch {
      return false;
    }
  });

  function alternarBarra() {
    setRecolhida((v) => {
      const proximo = !v;
      try {
        window.localStorage.setItem(
          "delphi:barra",
          proximo ? "recolhida" : "aberta"
        );
      } catch {
        /* preferência não persistida não impede de usar */
      }
      return proximo;
    });
  }
  const { pathname } = useLocation();

  useEffect(() => {
    let vivo = true;
    // Falhar aqui não derruba a navegação — as telas continuam alcançáveis —,
    // mas TAMBÉM não some: a barra mostra o que aconteceu. Engolir deixaria o
    // rodapé num esqueleto eterno, indistinguível de "ainda carregando".
    setupApi
      .status()
      .then((s) => {
        if (!vivo) return;
        setStatus(s);
        setErroAmbiente(null);
      })
      .catch((e: unknown) => {
        if (vivo) setErroAmbiente(e instanceof Error ? e.message : String(e));
      });
    /*
     * As contagens da navegação. Falham em silêncio de propósito, e a exceção
     * é nomeada: um selo de pendência ausente não impede ninguém de trabalhar,
     * e derrubar a barra inteira porque a contagem falhou seria trocar um
     * detalhe por um bloqueio.
     */
    listarRuns()
      .then((runs) => {
        if (!vivo) return;
        setContagens({
          semAnalise: runs.filter((r) => r.stage === "judged").length,
          semGoldSet: runs.filter(
            (r) => r.stage === "judged" && r.counts.annotations === 0
          ).length,
        });
      })
      .catch(() => undefined);

    return () => {
      vivo = false;
    };
  }, [pathname]);

  // Navegar fecha a gaveta no celular. Sem isto, tocar num item leva para a
  // tela nova com o menu ainda por cima dela.
  useEffect(() => setMenuAberto(false), [pathname]);

  return (
    <div className="flex h-full min-h-0 bg-sunken">
      {/*
        Pular a navegação. A barra tem seis destinos — quem navega por teclado
        atravessaria todos a cada troca de tela. Invisível até receber foco.
      */}
      <a
        href="#conteudo"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-action focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-action-fg"
      >
        Pular para o conteúdo
      </a>

      {/* Barra fixa a partir de `lg`. Abaixo disso vira gaveta: 240px numa
          tela de 375px não deixam conteúdo nenhum. */}
      <div className="hidden flex-none flex-col lg:flex">
        <Marca compacto={recolhida} aoAlternar={alternarBarra} />
        {recolhida && (
          <button
            type="button"
            onClick={alternarBarra}
            aria-label="Expandir navegação"
            aria-expanded={false}
            className="mx-auto mb-1 grid h-8 w-8 flex-none place-items-center rounded-lg text-tertiary transition-colors duration-200 hover:bg-raised hover:text-primary"
          >
            <PanelLeftIcon size={16} />
          </button>
        )}
        <div className="min-h-0 flex-1">
          <AppSidebar
            status={status}
            contagens={contagens}
            erro={erroAmbiente}
            compacto={recolhida}
          />
        </div>
      </div>

      {menuAberto && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <button
            type="button"
            aria-label="Fechar menu"
            onClick={() => setMenuAberto(false)}
            className="absolute inset-0 bg-gray-900/40 backdrop-blur-sm"
          />
          <div className="absolute inset-y-0 left-0 flex w-60 flex-col bg-sunken shadow-xl">
            <Marca aoFechar={() => setMenuAberto(false)} />
            <div className="min-h-0 flex-1">
              <AppSidebar
                status={status}
                contagens={contagens}
                erro={erroAmbiente}
              />
            </div>
          </div>
        </div>
      )}

      {/*
        O CONTEÚDO É A SUPERFÍCIE ELEVADA.
        
        Nas duas referências o painel de trabalho flutua sobre o fundo, e a
        navegação fica recuada atrás dele. É a inversão do que eu tinha: antes
        a barra é que tinha fundo próprio e o conteúdo era a página. Assim o
        olho separa "onde eu ando" de "o que eu leio" pela profundidade, e não
        por um fio de 1px.
      */}
      <div className="flex min-h-0 min-w-0 flex-1 flex-col p-0 lg:py-2 lg:pr-2">
        <div className="flex min-h-0 flex-1 flex-col overflow-hidden bg-page lg:rounded-2xl lg:shadow-sm lg:ring-1 lg:ring-black/[0.04]">
          <header className="flex flex-none items-center gap-3 border-b border-subtle px-4 py-2.5 sm:px-5">
            <button
              type="button"
              onClick={() => setMenuAberto((v) => !v)}
              aria-label="Abrir menu"
              aria-expanded={menuAberto}
              className="grid h-9 w-9 flex-none place-items-center rounded-lg text-secondary transition-colors duration-200 hover:bg-raised lg:hidden"
            >
              <MenuIcon size={18} />
            </button>

            <Trilha />

            <div className="flex-1" />

            {/*
              A busca é o topo do painel, como nas duas referências. Ela filtra
              a lista de rodadas — não é uma promessa de busca global que o
              servidor não sustenta.
            */}
            <NavLink
              to="/runs"
              className="hidden items-center gap-2 rounded-lg bg-sunken px-3 py-1.5 text-xs text-tertiary transition-colors duration-200 hover:text-secondary sm:flex"
            >
              <SearchIcon size={13} className="flex-none" />
              <span>Buscar rodada</span>
            </NavLink>
          </header>

          <main
            id="conteudo"
            tabIndex={-1}
            className="flex min-h-0 min-w-0 flex-1 flex-col"
          >
            <Outlet />
          </main>
        </div>
      </div>

      <Toaster position="bottom-right" richColors closeButton />
    </div>
  );
}

/**
 * A marca vive no topo da barra, e não numa faixa própria.
 *
 * A seta que recolhe mora aqui porque é onde ela é procurada — no canto da
 * coisa que ela encolhe. Recolhida, a barra vira um trilho de 64px e a arena
 * ganha a largura de volta, que é o motivo de a seta existir.
 */
function Marca({
  compacto = false,
  aoAlternar,
  aoFechar,
}: {
  compacto?: boolean;
  aoAlternar?: () => void;
  aoFechar?: () => void;
}) {
  return (
    <div
      className={`flex flex-none items-center gap-2 py-4 ${
        compacto ? "justify-center px-2" : "justify-between px-4"
      }`}
    >
      <NavLink
        to="/"
        onClick={aoFechar}
        title={compacto ? "Delphi" : undefined}
        className="flex min-w-0 items-center gap-2.5"
      >
        <span className="grid h-8 w-8 flex-none place-items-center rounded-xl bg-action font-heading text-sm font-bold text-action-fg">
          D
        </span>
        {!compacto && (
          <span className="min-w-0">
            <span className="block font-heading text-sm font-semibold tracking-tight text-primary">
              Delphi
            </span>
            <span className="block text-2xs text-tertiary">LLM Oracle</span>
          </span>
        )}
      </NavLink>

      {aoFechar && (
        <button
          type="button"
          onClick={aoFechar}
          aria-label="Fechar menu"
          className="grid h-8 w-8 place-items-center rounded-lg text-tertiary hover:bg-raised"
        >
          <XIcon size={16} />
        </button>
      )}

      {aoAlternar && !compacto && (
        <button
          type="button"
          onClick={aoAlternar}
          aria-label="Recolher navegação"
          aria-expanded={!compacto}
          className="grid h-8 w-8 flex-none place-items-center rounded-lg text-tertiary transition-colors duration-200 hover:bg-raised hover:text-primary"
        >
          <PanelLeftIcon size={16} />
        </button>
      )}
    </div>
  );
}

export default AppShell;
