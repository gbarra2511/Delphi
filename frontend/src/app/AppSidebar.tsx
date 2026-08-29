import { NavLink } from "react-router-dom";
import {
  AnnotateIcon,
  ArenaIcon,
  ChevronRightIcon,
  DocsIcon,
  FileIcon,
  GaugeIcon,
  LayersIcon,
  MessageIcon,
  RelayIcon,
  RunsIcon,
  SettingsIcon,
} from "../shared/ui";
import type { SetupStatus } from "../features/setup/api";
import { useT, type Dicionario } from "../shared/i18n";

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

function grupos(c: ContagensDaNavegacao | null, t: Dicionario): Grupo[] {
  return [
    {
      titulo: t.nav.grupoEstudo,
      itens: [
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
        { to: "/routing", label: t.nav.routing, icon: LayersIcon },
      ],
    },
    {
      titulo: t.nav.grupoExplorar,
      itens: [
        { to: "/arena", label: t.nav.arena, icon: ArenaIcon },
        /*
         * "Relay" — o roteamento ao vivo.
         *
         * O nome descreve o mecanismo em vez de nomear a feature: num revezamento
         * o bastao passa de um corredor para o outro SEM parar a corrida, que e
         * exatamente o que acontece quando o roteador entrega o turno ao modelo
         * remoto levando o contexto junto. "Routing" ja e a tela que MEDE a
         * curva; usar a mesma palavra nas duas faria a navegacao ter dois itens
         * que parecem o mesmo lugar.
         */
        { to: "/relay", label: t.nav.relay, icon: RelayIcon },
        /*
         * "Probe" saiu. Ele nomeava o ato de sondar e nao dizia o que a tela
         * entrega: um lote de casos rodado rapido, sem swap, sem juri e sem
         * bootstrap — modelo na bancada. "Bench" carrega as duas leituras que
         * importam, bancada e benchmark, e diz que o resultado nao sai publicado.
         */
        { to: "/probe", label: t.nav.bench, icon: GaugeIcon },
        /*
         * `t.nav.*`, como todo item desta barra — e nao o titulo da propria
         * tela, que foi a primeira tentativa. A vitrine da pagina inicial
         * espelha a barra ATRAVES do bloco `nav` (ver `AppPreview`), entao um
         * item que busca o nome em outro lugar sai da barra e nao chega la.
         */
        { to: "/conversations", label: t.nav.conversas, icon: MessageIcon },
        { to: "/assets", label: t.nav.ativos, icon: FileIcon },
      ],
    },
    /*
     * Não há grupo "Preparo".
     *
     * Configuração saiu da lista e foi para o pé, em preto — ver
     * `Configuracao` abaixo. Um grupo com um item só é um cabeçalho de seção
     * gasto para anunciar uma linha.
     */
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
        {grupos(contagens, t).map((grupo, i) => (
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

      {/*
        Recolhida, o cartão vira um ladrilho e o sinal vira um ponto no canto.
        O texto vai embora, o SINAL não: esconder o estado junto com a largura
        faria a barra recolhida mentir por omissão — o Ollama pode cair
        enquanto ela está fechada.
      */}
      {/*
        O PASSO A PASSO, acima de Configuração e em voz baixa.

        Ele não entra nos grupos porque não é destino de trabalho: `Study` produz
        artefato publicável e `Explore` se olha sem publicar; documentação não é
        nenhum dos dois. Fica no pé, onde o olho vai quando não sabe o que fazer
        em seguida — que é exatamente quando ela serve.

        E é `ghost`, não preto: preto nesta aplicação é a ação que ela EXIGE, e
        só Configuração é. Duas coisas pretas no mesmo pé fariam as duas
        parecerem opcionais.
      */}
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
