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
import { AptidaoPage } from "../features/setup/aptidao/AptidaoPage";
import { JudgePage } from "../features/judge/JudgePage";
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
 * 2. **Os cinco da barra** — `/models`, `/arena`, `/routing`, `/runs`,
 *    `/annotate`. São as cinco intenções que a plataforma atende.
 *
 * 3. **O que se alcança de dentro de um dos cinco** — `/probe` por Models,
 *    `/conversations` por Arena e por Routing, `/assets` por Conversations,
 *    `/routing/curve` por Routing. Continuam sendo rotas de primeira classe:
 *    o que mudou é de onde se chega, não o que existe.
 *
 * 4. **Configuração** — `/config/*`, o preparo que não é trabalho.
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
      // O passo a passo. Ele existia no `README.md` e nao era alcancavel: o
      // servidor serve a interface e a API, e nenhum `.md` do repositorio.
      { path: "docs", element: <DocsPage /> },

      // ── os cinco da barra ───────────────────────────────────────────
      /*
       * Models na RAIZ, e nao mais em `/config/models`.
       *
       * O endereco antigo afirmava que escolher o modelo e ajuste de
       * preferencia. E o primeiro trabalho da plataforma: sem os dois assentos
       * de pe, todas as outras telas sao decorativas.
       */
      { path: "models", element: <SetupPage /> },
      { path: "arena", element: <ArenaPage /> },
      /*
       * `/routing` abre o ROTEADOR AO VIVO — o que antes era `/relay`.
       *
       * A troca segue a pergunta que a pessoa traz: quem clica em "Routing"
       * quer ver o roteador decidir, nao a lista de curvas ja medidas. A curva
       * e a MEDICAO daquilo, e desceu um nivel.
       */
      { path: "routing", element: <RelayPage /> },
      /*
       * O segmento estatico vem ANTES do dinamico.
       *
       * O React Router v6 pontua estatico acima de dinamico e acertaria mesmo
       * na ordem inversa, mas a ordem no arquivo e o que um leitor humano usa
       * para decidir se `/routing/curve` cai na lista ou vira um `runId`
       * chamado "curve" — e essa duvida custa mais que a linha.
       */
      { path: "routing/curve", element: <RoutingPage /> },
      /*
       * INALTERADA de proposito: `/routing/<runId>` e a URL que ja foi
       * compartilhada apontando para a curva de uma rodada, e ela continua
       * apontando para exatamente a mesma tela.
       */
      { path: "routing/:runId", element: <RoutingRunPage /> },
      { path: "runs", element: <RunsPage /> },
      { path: "runs/:runId", element: <RunPage /> },
      { path: "annotate", element: <AnnotatePage /> },
      { path: "annotate/:runId", element: <AnnotatePage /> },

      // ── alcancaveis de dentro de um dos cinco ────────────────────────
      /*
       * `/probe` continua existindo, e agora ele diz a verdade.
       *
       * Era o Bench — um SEGUNDO pipeline que rodava a bateria sem swap, sem
       * juri, sem bootstrap e sem gravar artefato. Ele foi removido; a pergunta
       * que valia ("este modelo serve para que?") virou a sonda de aptidao.
       *
       * NAO redireciona para `/models`, e a escolha e deliberada. A seção de
       * aptidao aparece dentro de Models — e essa e a casa dela, porque a
       * pergunta e sobre o modelo —, mas `/models` e uma tela longa e a seção
       * fica abaixo da dobra. Um link colado num chat que leva a uma tela onde
       * voce tem de PROCURAR o que o link prometia e so um pouco melhor que um
       * 404: a conclusao de quem clica e que o link envelheceu.
       *
       * O componente e o mesmo nos dois lugares. Duas telas renderizando a
       * mesma seção nao e duplicacao; duas IMPLEMENTACOES seriam, e era
       * exatamente isso que o Bench era.
       */
      { path: "probe", element: <AptidaoPage /> },
      /*
       * As conversas de Arena e de Routing, e o acervo de imagens.
       *
       * Sairam da barra e nao do produto. A entrada de Conversations fica na
       * Arena e no Routing — e o historico do que se faz la —, e a de Assets
       * fica dentro de Conversations, porque as imagens do acervo sao as que
       * apareceram nas conversas. Nenhuma das duas escreve dentro de `runs/`.
       */
      { path: "conversations", element: <ConversationsPage /> },
      { path: "assets", element: <AssetsPage /> },

      // ── configuração ────────────────────────────────────────────────
      { path: "config", element: <ConfigPage /> },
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
       *
       * **Cada um aponta para o destino FINAL, nunca para outro redirecionamento.**
       * `/setup` apontava para `/config/models`, que agora é ele próprio um
       * desvio: a cadeia passaria a ser `/setup → /config/models → /models`,
       * dois saltos de história do navegador para um endereço só. Quem chegasse
       * por `/setup` e apertasse "voltar" ficaria preso num pingue-pongue.
       */
      { path: "setup", element: <Navigate to="/models" replace /> },
      { path: "config/models", element: <Navigate to="/models" replace /> },
      { path: "relay", element: <Navigate to="/routing" replace /> },
      { path: "tools", element: <Navigate to="/config/tools" replace /> },
      { path: "settings", element: <Navigate to="/config/params" replace /> },
      { path: "eval", element: <Navigate to="/probe" replace /> },

      { path: "*", element: <NotFound /> },
    ],
  },
]);
