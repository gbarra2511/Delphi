import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { Toaster } from "sonner";
import { AppSidebar } from "./AppSidebar";
import { setupApi, type SetupStatus } from "../features/setup/api";
import { MenuIcon, RunsIcon, XIcon } from "../shared/ui";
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
export function AppShell() {
  const [status, setStatus] = useState<SetupStatus | null>(null);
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
    return () => {
      vivo = false;
    };
  }, [pathname]);

  // Navegar fecha a gaveta no celular. Sem isto, tocar num item leva para a
  // tela nova com o menu ainda por cima dela.
  useEffect(() => setMenuAberto(false), [pathname]);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <header className="flex flex-none items-center gap-3 border-b border-gray-200 bg-white/80 px-4 py-3 backdrop-blur-md sm:px-6 dark:border-dark-border dark:bg-dark-500/80">
        <button
          type="button"
          onClick={() => setMenuAberto((v) => !v)}
          aria-label={menuAberto ? "Fechar menu" : "Abrir menu"}
          aria-expanded={menuAberto}
          className="grid h-9 w-9 flex-none place-items-center rounded-lg text-gray-600 transition-colors duration-200 hover:bg-gray-100 lg:hidden dark:text-gray-300 dark:hover:bg-dark-hover"
        >
          {menuAberto ? <MenuIcon size={18} /> : <MenuIcon size={18} />}
        </button>

        <NavLink to="/" className="flex min-w-0 items-center gap-3">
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
      </header>

      <div className="flex min-h-0 flex-1">
        {/* Barra fixa a partir de `lg`. Abaixo disso ela vira gaveta: 256px de
            menu numa tela de 375px não deixam conteúdo nenhum. */}
        <div className="hidden flex-none lg:block">
          <AppSidebar status={status} erro={erroAmbiente} />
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
              <AppSidebar status={status} erro={erroAmbiente} />
            </div>
          </div>
        )}

        <main className="flex min-h-0 min-w-0 flex-1 flex-col">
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
