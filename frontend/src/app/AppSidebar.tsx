import { NavLink } from "react-router-dom";
import {
  AnnotateIcon,
  ArenaIcon,
  ChevronRightIcon,
  DocsIcon,
  HubIcon,
  RelayIcon,
  RunsIcon,
  SettingsIcon,
} from "../shared/ui";
import type { SetupStatus } from "../features/setup/api";
import { useT, type Dicionario } from "../shared/i18n";

/**
 * Navegação lateral: CINCO destinos, lista plana.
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
 *
 * ## Eram oito itens em dois grupos, e cinco deles não passavam no teste básico
 *
 * "Relay", "Probe/Bench", "Conversations", "Assets" e um segundo "Routing":
 * ninguém que abre a plataforma pela primeira vez sabe o que qualquer um deles
 * faz. A causa não é o rótulo, é o CRITÉRIO — a barra estava organizada pelo que
 * o sistema TEM (uma tela por feature, uma feature por diretório) e não pelo que
 * a pessoa QUER FAZER. Escolher um modelo, comparar dois, rotear, estudar o
 * resultado, rotular: são cinco intenções, e as outras três telas são degraus
 * DENTRO de uma delas, não irmãs delas.
 *
 * Nenhuma tela some. `/probe` entra por Models — "este modelo serve para quê?" é
 * pergunta sobre o modelo —, `/conversations` entra por Arena e por Routing, que
 * é de onde as conversas saem, e `/assets` entra por Ferramentas.
 *
 * ## Sem títulos de grupo
 *
 * O próprio arquivo já tinha o argumento, escrito para o grupo "Preparo": um
 * cabeçalho de seção é peso morto quando anuncia pouca coisa. Com cinco itens
 * numa lista só, dois cabeçalhos gastariam duas linhas de cinza claro para
 * dividir cinco linhas em três e duas — e a divisão que eles anunciavam era
 * justamente a que parou de valer.
 */

type Item = {
  to: string;
  label: string;
  icon: typeof RunsIcon;
  /** Quantas pendências há aqui. Zero não desenha nada. */
  contagem?: number;
};

export type ContagensDaNavegacao = {
  /** Rodadas julgadas sem relatório — o passo que falta com mais frequência. */
  semAnalise: number;
  /** Rodadas julgadas sem nenhuma anotação humana. */
  semGoldSet: number;
};

/**
 * A ordem é a do MÉTODO, e ela também ensina.
 *
 * Escolher os modelos vem primeiro porque sem eles nada roda; comparar e rotear
 * são as duas coisas que se fazem com modelos escolhidos; estudar o resultado e
 * rotular vêm depois porque dependem de já haver rodada em disco.
 */
function itens(c: ContagensDaNavegacao | null, t: Dicionario): Item[] {
  return [
    /*
     * Models morava em `/config/models`, e o endereço afirmava algo falso: que
     * escolher o modelo é ajuste de preferência. É o primeiro trabalho de
     * verdade da plataforma — sem os dois assentos de pé, todas as outras telas
     * são decorativas —, e enterrá-lo atrás de "Configuração" fazia a primeira
     * visita começar procurando.
     *
     * `Boxes` é o mesmo glifo do catálogo de pesos: uma pilha de caixas é o que
     * um repositório de modelo é.
     */
    { to: "/models", label: t.nav.models, icon: HubIcon },
    { to: "/arena", label: t.nav.arena, icon: ArenaIcon },
    /*
     * Um item "Routing", e antes eram dois: `/relay` ("Relay") e `/routing`
     * ("Routing"). O comentário antigo defendia o par com o argumento de que
     * "revezamento" nomeia o mecanismo — o bastão passa sem parar a corrida — e
     * de que usar a mesma palavra nas duas faria a navegação ter dois itens que
     * parecem o mesmo lugar. O argumento estava certo sobre o sintoma e errado
     * sobre a cura: eles PARECIAM o mesmo lugar porque, para quem navega, são o
     * mesmo lugar. Roteamento é um assunto, não duas features; a curva de
     * deferral é uma medição feita dentro dele, e agora mora em `/routing/curve`.
     *
     * `Shuffle` fica: duas setas que trocam de faixa é o desenho do que a tela
     * faz. `Layers`, que era da curva, deixa de aparecer na barra.
     */
    { to: "/routing", label: t.nav.relay, icon: RelayIcon },
    /*
     * `/runs` continua sendo `/runs` — a URL está documentada no README como a
     * que se cola num chat —, mas o rótulo virou "Study". "Runs" nomeava o
     * diretório em disco; "Study" nomeia o que se vem fazer aqui.
     */
    {
      to: "/runs",
      label: t.nav.runs,
      icon: RunsIcon,
      contagem: c?.semAnalise,
    },
    {
      to: "/annotate",
      label: t.nav.label,
      icon: AnnotateIcon,
      contagem: c?.semGoldSet,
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
 * Configuração, no pé da barra — e em PRETO.
 *
 * Eram DOIS controles apontando para o mesmo lugar: o item "Configuração" no
 * grupo "Preparo", no meio da lista, e o cartão "Ambiente pronto" no rodapé,
 * os dois levando a `/config`. Um deles era redundante, e o que carregava o
 * estado era justamente o que parecia rodapé de página — coisa que o olho
 * pula. Fundidos num só: o acesso e o sinal são a mesma coisa, porque quem
 * olha o estado do ambiente vai para o mesmo lugar de qualquer maneira.
 *
 * Preto porque é o único destino que a plataforma **exige antes de tudo**: sem
 * modelo configurado, nada nas outras telas funciona. É a ação primária do
 * chrome, e ação primária nesta aplicação é preta.
 *
 * E afastado da borda de baixo, não colado nela. Encostado no fim da coluna
 * ele lia como assinatura de rodapé; um degrau acima, lê como controle.
 */
function Configuracao({
  status,
  erro,
  compacto,
  t,
}: {
  status: SetupStatus | null;
  erro: string | null;
  compacto: boolean;
  t: Dicionario;
}) {
  const problema = erro
    ? t.nav.ambienteNaoVerificado
    : !status
      ? null
      : !status.ollama.available
        ? t.nav.ollamaParado
        : !status.ready
          ? t.nav.semModelo
          : null;

  const carregando = !status && !erro;
  const destino = problema ? "/start" : "/config";

  /*
   * O sinal é ÂMBAR, não vermelho, e a distinção é de significado: o ambiente
   * incompleto é trabalho que falta, não medição inválida. Vermelho nesta
   * aplicação é reservado para afirmação errada.
   *
   * Também é o que se lê sobre preto — vermelho-600 sobre tinta dá 2,3:1 e o
   * ponto desapareceria exatamente quando precisa aparecer.
   */
  if (compacto) {
    return (
      <div className="px-2 pb-4">
        <NavLink
          to={destino}
          title={problema ?? t.nav.settings}
          className="relative mx-auto grid h-10 w-10 place-items-center rounded-xl bg-action text-action-fg shadow-sm transition-shadow duration-200 hover:shadow-md"
        >
          <SettingsIcon size={17} />
          {problema && (
            <span
              className="absolute right-1 top-1 h-2 w-2 rounded-full bg-degraded-dot"
              aria-hidden="true"
            />
          )}
        </NavLink>
      </div>
    );
  }

  return (
    <div className="px-2 pb-4">
      <NavLink
        to={destino}
        className="group block rounded-xl bg-action p-2.5 shadow-sm transition-shadow duration-200 hover:shadow-md"
      >
        <span className="flex items-center gap-2.5">
          <span className="grid h-7 w-7 flex-none place-items-center rounded-lg bg-page">
            <SettingsIcon size={15} className="text-primary" />
          </span>

          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-medium text-action-fg">
              {t.nav.settings}
            </span>
            {/*
              A segunda linha é o ESTADO, e ela muda de peso conforme o que
              tem a dizer. Tudo pronto: quais assentos estão de pé, recuado.
              Algo faltando: o que falta, em peso cheio e com o ponto.
            */}
            {carregando ? (
              <span className="mono block truncate text-2xs text-action-fg opacity-50">
                {t.nav.verificando}
              </span>
            ) : problema ? (
              <span className="flex items-center gap-1.5">
                <span
                  className="h-1.5 w-1.5 flex-none rounded-full bg-degraded-dot"
                  aria-hidden="true"
                />
                <span className="truncate text-2xs font-medium text-action-fg">
                  {problema}
                </span>
              </span>
            ) : (
              <span className="mono block truncate text-2xs text-action-fg opacity-60">
                {status?.configured.map((m) => m.key.toUpperCase()).join(" · ")}{" "}
                · ollama
              </span>
            )}
          </span>

          <ChevronRightIcon
            size={14}
            className="flex-none text-action-fg opacity-40 transition-opacity duration-200 group-hover:opacity-70"
          />
        </span>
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
  const t = useT();
  return (
    <nav
      aria-label={t.nav.secoes}
      className={`flex h-full flex-col bg-sunken ${compacto ? "w-16" : "w-60"}`}
    >
      <div className="min-h-0 flex-1 overflow-y-auto scrollbar-thin px-2 pb-3 pt-1">
        {/*
          Uma lista, sem envelope de grupo. O `space-y` continua sendo `0.5`
          porque a distância entre itens é a mesma de antes — o que sumiu foi o
          salto de `mt-5` que separava os dois grupos, e ele sumiu junto com a
          divisão que existia para anunciar.
        */}
        <div className="space-y-0.5">
          {itens(contagens, t).map((item) => (
            <ItemLink key={item.to} item={item} compacto={compacto} />
          ))}
        </div>
      </div>

      {/*
        Recolhida, o cartão vira um ladrilho e o sinal vira um ponto no canto.
        O texto vai embora, o SINAL não: esconder o estado junto com a largura
        faria a barra recolhida mentir por omissão — o Ollama pode cair
        enquanto ela está fechada.
      */}
      {/*
        O PASSO A PASSO, acima de Configuração e em voz baixa.

        Ele não entra na lista porque não é destino de trabalho: os cinco itens
        acima são coisas que se FAZEM, e documentação é o que se lê quando não se
        sabe qual delas fazer. Fica no pé, onde o olho vai quando não sabe o que
        fazer em seguida — que é exatamente quando ela serve.

        E é `ghost`, não preto: preto nesta aplicação é a ação que ela EXIGE, e
        só Configuração é. Duas coisas pretas no mesmo pé fariam as duas
        parecerem opcionais.
      */}
      <NavLink
        to="/start"
        title={compacto ? t.onboarding.primeirosPassos : undefined}
        className={({ isActive }) =>
          [
            "mx-2 mb-1 flex items-center gap-2.5 rounded-xl px-2.5 py-2 transition-colors duration-200",
            compacto ? "justify-center" : "",
            isActive
              ? "bg-raised text-primary"
              : "text-tertiary hover:bg-raised hover:text-secondary",
          ].join(" ")
        }
      >
        <span className="grid h-7 w-7 flex-none place-items-center">
          <ChevronRightIcon size={15} />
        </span>
        {!compacto && (
          <span className="min-w-0 flex-1 truncate text-sm">
            {t.onboarding.primeirosPassos}
          </span>
        )}
      </NavLink>

      <NavLink
        to="/docs"
        title={compacto ? t.nav.docs : undefined}
        className={({ isActive }) =>
          [
            "mx-2 mb-1 flex items-center gap-2.5 rounded-xl px-2.5 py-2 transition-colors duration-200",
            compacto ? "justify-center" : "",
            isActive
              ? "bg-raised text-primary"
              : "text-tertiary hover:bg-raised hover:text-secondary",
          ].join(" ")
        }
      >
        <span className="grid h-7 w-7 flex-none place-items-center">
          <DocsIcon size={15} />
        </span>
        {!compacto && (
          <span className="min-w-0 flex-1 truncate text-sm">{t.nav.docs}</span>
        )}
      </NavLink>

      <Configuracao status={status} erro={erro} compacto={compacto} t={t} />
    </nav>
  );
}

export default AppSidebar;
