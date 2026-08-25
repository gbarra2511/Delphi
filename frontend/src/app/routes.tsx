import { createBrowserRouter } from "react-router-dom";
import { AppShell } from "./AppShell";
import { HomePage } from "./home/HomePage";
import { NotFound } from "./NotFound";
import { RunsPage } from "../features/runs/RunsPage";
import { RunPage } from "../features/runs/RunPage";
import { AnnotatePage } from "../features/annotate/AnnotatePage";
import { ArenaPage } from "../features/arena/ArenaPage";
import { EvalPage } from "../features/eval/EvalPage";
import { ToolsPage } from "../features/tools/ToolsPage";
import { SettingsPage } from "../features/settings/SettingsPage";
import { SetupPage } from "../features/setup/SetupPage";

/**
 * O mapa de rotas, e nada mais.
 *
 * Todo estado que sobrevive a um F5 mora aqui: run selecionado, anotador. É o
 * que torna `/runs/2026-08-24T14-03-11--piloto` uma coisa que se cola no chat
 * — e o objeto central desta plataforma existe justamente para ser discutido
 * com outra pessoa.
 *
 * Sem carregamento preguiçoso, de propósito: o bundle inteiro é pequeno e roda
 * em localhost. `React.lazy` aqui trocaria uma latência que não existe por
 * estados de suspense que precisariam ser desenhados.
 */
export const router = createBrowserRouter([
  {
    path: "/",
    element: <AppShell />,
    children: [
      // `/` era um redirecionamento para a lista de rodadas. Quem abria a
      // plataforma pela primeira vez caia numa lista vazia ou num formulario
      // de configuracao, sem nada dizendo o que a ferramenta faz nem por onde
      // comecar. Agora e uma tela.
      { index: true, element: <HomePage /> },
      { path: "runs", element: <RunsPage /> },
      { path: "runs/:runId", element: <RunPage /> },
      { path: "annotate", element: <AnnotatePage /> },
      { path: "annotate/:runId", element: <AnnotatePage /> },
      { path: "arena", element: <ArenaPage /> },
      { path: "eval", element: <EvalPage /> },
      { path: "tools", element: <ToolsPage /> },
      { path: "settings", element: <SettingsPage /> },
      { path: "setup", element: <SetupPage /> },
      { path: "*", element: <NotFound /> },
    ],
  },
]);
