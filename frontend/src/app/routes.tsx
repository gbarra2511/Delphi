import { createBrowserRouter, Navigate } from "react-router-dom";
import { AppShell } from "./AppShell";
import { EntradaPage } from "./entrada/EntradaPage";
import { OnboardingPage } from "./onboarding/OnboardingPage";
import { ConfigPage } from "./config/ConfigPage";
import { CredentialsPage } from "../features/credentials/CredentialsPage";
import { DocsPage } from "./docs/DocsPage";
import { NotFound } from "./NotFound";
import { RunsPage } from "../features/runs/RunsPage";
import { RunPage } from "../features/runs/RunPage";
import { RoutingPage } from "../features/routing/RoutingPage";
import { RoutingRunPage } from "../features/routing/RoutingRunPage";
import { AnnotatePage } from "../features/annotate/AnnotatePage";
import { ArenaPage } from "../features/arena/ArenaPage";
import { RelayPage } from "../features/relay/RelayPage";
import { EvalPage } from "../features/eval/EvalPage";
import { JudgePage } from "../features/eval/JudgePage";
import { ToolsPage } from "../features/tools/ToolsPage";
import { SettingsPage } from "../features/settings/SettingsPage";
import { SetupPage } from "../features/setup/SetupPage";
import { ConversationsPage } from "../features/conversations/ConversationsPage";
import { AssetsPage } from "../features/assets/AssetsPage";
import { StorePage } from "../features/store/StorePage";

/**
 * O mapa de rotas.
 *
 * Três camadas, e a divisão vem do PRODUTO, não da conveniência de código:
 *
 * 1. **Fora do shell** — `/` e `/start`. A entrada e o onboarding não têm
 *    barra lateral, e a ausência é o ponto: oferecer sete destinos a quem
 *    ainda não sabe o que nenhum deles faz é devolver a pergunta em forma de
 *    menu.
 *
 * 2. **Estudo** — `/runs`, `/annotate`, `/routing`. Produzem artefato
 *    publicável.
 *
 * 3. **Explorar** e **Configuração** — o resto. `/arena` e `/probe` não viram
 *    resultado; `/config/*` é preparo.
 *
 * **Os caminhos ficam em inglês, e os rótulos também.** Caminho é
 * identificador, e `/runs/<id>` está documentado no README como a URL que se
 * cola no chat — traduzir quebraria todo link já compartilhado.
 *
 * Esta nota dizia que o rótulo era "Rodadas". Isso ficou VELHO na troca da
 * plataforma para inglês, e sobreviveu porque comentário não compila: a barra
 * usa `label: "Runs"` desde então. Documentação que mente é pior que ausente —
 * quem lê para aprender a convenção aprende a regra errada e a aplica na tela
 * seguinte.
 *
 * Todo estado que sobrevive a um F5 mora aqui. Sem carregamento preguiçoso, de
 * propósito: o bundle é pequeno e roda em localhost, e `React.lazy` trocaria
 * uma latência que não existe por estados de suspense a desenhar.
 */
export const router = createBrowserRouter([
  // ── fora do shell: sem navegação, sem para onde fugir ──────────────────
  { path: "/", element: <EntradaPage /> },
  { path: "/start", element: <OnboardingPage /> },

  {
    path: "/",
    element: <AppShell />,
    children: [
      // ── estudo ──────────────────────────────────────────────────────
      // O passo a passo. Ele existia no `README.md` e nao era alcancavel: o
      // servidor serve a interface e a API, e nenhum `.md` do repositorio.
      { path: "docs", element: <DocsPage /> },

      { path: "runs", element: <RunsPage /> },
      { path: "runs/:runId", element: <RunPage /> },
      { path: "annotate", element: <AnnotatePage /> },
      { path: "annotate/:runId", element: <AnnotatePage /> },
      { path: "routing", element: <RoutingPage /> },
      { path: "routing/:runId", element: <RoutingRunPage /> },

      // ── explorar ────────────────────────────────────────────────────
      { path: "arena", element: <ArenaPage /> },
      { path: "relay", element: <RelayPage /> },
      { path: "probe", element: <EvalPage /> },
      /*
       * As conversas de Arena e Relay, e o acervo de imagens.
       *
       * Ficam em "explorar" e nao em "configuracao" porque nao sao ajuste:
       * sao a exploracao que ANTECEDE o estudo. A rodada continua sendo o
       * artefato, e nenhuma das duas telas escreve dentro de `runs/`.
       */
      { path: "conversations", element: <ConversationsPage /> },
      { path: "assets", element: <AssetsPage /> },

      // ── configuração ────────────────────────────────────────────────
      { path: "config", element: <ConfigPage /> },
      { path: "config/models", element: <SetupPage /> },
      { path: "config/judge", element: <JudgePage /> },
      // As chaves de API. Sem uma, quatro das sete telas ficam decorativas:
      // `judge` nao roda, `analyze` nao tem veredito para cortar, a curva de
      // deferimento nao existe e o roteamento nao tem alvo remoto.
      { path: "config/keys", element: <CredentialsPage /> },
      { path: "config/tools", element: <ToolsPage /> },
      { path: "config/params", element: <SettingsPage /> },
      /*
       * Armazenamento. Esta tela existe pela mesma licao que fez o servidor
       * subir com ambiente incompleto: a tela que ensina a configurar so
       * existe DENTRO do servidor, e exigir a variavel de ambiente antes
       * repetiria o erro de pedir o problema resolvido para poder ajudar.
       */
      { path: "config/storage", element: <StorePage /> },

      /*
       * Redirecionamentos dos caminhos antigos.
       *
       * Não são cortesia: a interface já esteve no ar com estes endereços, e
       * um link colado num chat que passa a dar 404 é a forma mais barata de
       * fazer alguém desconfiar da ferramenta inteira.
       */
      { path: "setup", element: <Navigate to="/config/models" replace /> },
      { path: "tools", element: <Navigate to="/config/tools" replace /> },
      { path: "settings", element: <Navigate to="/config/params" replace /> },
      { path: "eval", element: <Navigate to="/probe" replace /> },

      { path: "*", element: <NotFound /> },
    ],
  },
]);
