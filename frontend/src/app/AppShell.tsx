import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { Toaster } from "sonner";
import { AppSidebar } from "./AppSidebar";
import { setupApi, type SetupStatus } from "../features/setup/api";
import { listarRuns } from "../shared/lib/runs";
import type { ContagensDaNavegacao } from "./AppSidebar";
import { ChevronRightIcon, MenuIcon, XIcon } from "../shared/ui";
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
    <div className="flex h-full min-h-0 flex-col">
      {/*
        Pular a navegação. A barra lateral tem sete destinos, cada um com uma
        linha de dica — quem navega por teclado atravessaria os catorze focos a
        cada troca de tela. Invisível até receber foco, e aí vira o primeiro
        elemento visível da página.
      */}
      <a
        href="#conteudo"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-action focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-action-fg"
      >
        Pular para o conteúdo
      </a>

      <header className="flex flex-none items-center gap-3 border-b border-default bg-page/85 px-4 py-2.5 backdrop-blur-md sm:px-5">
        <button
          type="button"
          onClick={() => setMenuAberto((v) => !v)}
          aria-label={menuAberto ? "Fechar menu" : "Abrir menu"}
          aria-expanded={menuAberto}
          className="grid h-9 w-9 flex-none place-items-center rounded-lg text-secondary transition-colors duration-200 hover:bg-raised lg:hidden"
        >
          <MenuIcon size={18} />
        </button>

        {/*
          A marca: `D` em ladrilho ink. Não existe logotipo — nenhum arquivo de
          marca acompanha o projeto —, e desenhar um para preencher a lacuna
          poria no sistema um ativo que nada sustenta.
        */}
        <NavLink to="/" className="flex min-w-0 items-center gap-2.5">
          <span className="grid h-7 w-7 flex-none place-items-center rounded-md bg-action font-heading text-sm font-bold text-action-fg">
            D
          </span>
          <span className="min-w-0">
            <span className="block whitespace-nowrap font-heading text-sm font-semibold tracking-tight text-primary">
              Delphi
            </span>
            <span className="block whitespace-nowrap text-2xs text-tertiary">
              LLM Oracle · local
            </span>
          </span>
        </NavLink>

        {/*
          Trilha. A aplicação passou a ter URLs coláveis e profundidade
          (`/runs/<id>`), e sem ela não há noção de onde você está dentro de
          uma rodada — só o botão "voltar" da página, que não diz de onde.
        */}
        <Trilha />
      </header>

      <div className="flex min-h-0 flex-1">
        {/* Barra fixa a partir de `lg`. Abaixo disso ela vira gaveta: 256px de
            menu numa tela de 375px não deixam conteúdo nenhum. */}
        <div className="hidden flex-none lg:block">
          <AppSidebar
            status={status}
            contagens={contagens}
            erro={erroAmbiente}
          />
        </div>

        {menuAberto && (
          <div className="fixed inset-0 z-40 lg:hidden">
            <button
              type="button"
              aria-label="Fechar menu"
              onClick={() => setMenuAberto(false)}
              className="absolute inset-0 bg-gray-900/40 backdrop-blur-sm"
            />
            <div className="absolute inset-y-0 left-0 w-64 bg-white shadow-xl dark:bg-dark-500">
              <div className="flex items-center justify-end p-2">
                <button
                  type="button"
                  onClick={() => setMenuAberto(false)}
                  aria-label="Fechar menu"
                  className="grid h-9 w-9 place-items-center rounded-lg text-gray-500 hover:bg-gray-100 dark:hover:bg-dark-hover"
                >
                  <XIcon size={18} />
                </button>
              </div>
              <AppSidebar
                status={status}
                contagens={contagens}
                erro={erroAmbiente}
              />
            </div>
          </div>
        )}

        <main
          id="conteudo"
          tabIndex={-1}
          className="flex min-h-0 min-w-0 flex-1 flex-col"
        >
          <Outlet />
        </main>
      </div>

      {/* Sem toast, a única forma de dizer "salvo" era um texto que some no
          scroll. `richColors` respeita a lei de cor: erro em vermelho, aviso em
          âmbar — os dois significados que o `DESIGN.md` já reserva. */}
      <Toaster position="bottom-right" richColors closeButton />
    </div>
  );
}

export default AppShell;
