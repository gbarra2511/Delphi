import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { Toaster } from "sonner";
import { AppSidebar } from "./AppSidebar";
import { setupApi, type SetupStatus } from "../features/setup/api";
import { listarRuns, runDeDemonstracao } from "../shared/lib/runs";
import type { ContagensDaNavegacao } from "./AppSidebar";
import { useT } from "../shared/i18n";
import {
  DelphiMark,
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
 * O RASTRO DE ROTA SAIU DA BARRA DE CIMA.
 *
 * Ele imprimia `/ probe`, `/ Anotação` — o segmento cru da URL, no canto, em
 * toda tela. Numa navegação de dois níveis isso não orienta ninguém: a barra
 * lateral já marca onde você está, com destaque, e é para lá que o olho vai.
 * O rastro só repetia isso em texto pequeno, e nas rotas aninhadas repetia
 * pior — o identificador de 40 caracteres da rodada como se fosse um nome.
 *
 * Quem precisa subir um nível usa o "Back" do `PageHeader`, que a tela declara
 * porque ela sabe para onde volta.
 */

export function AppShell() {
  const t = useT();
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
        // Os exemplos sintéticos ensinam a ler um relatório, mas não são
        // trabalho pendente do estudo. Contá-los aqui faria a barra anunciar
        // pendências enquanto a tela principal mostra, corretamente, o
        // primeiro estado vazio.
        const rodadasDoEstudo = runs.filter((run) => !runDeDemonstracao(run));
        setContagens({
          semAnalise: rodadasDoEstudo.filter((r) => r.stage === "judged")
            .length,
          semGoldSet: rodadasDoEstudo.filter(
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

  /*
    A GAVETA É UM DIÁLOGO, e faltava tudo que faz um diálogo se comportar.

    Ela abria como um `<div>` por cima da tela e mais nada: `Escape` não
    fechava, a página atrás continuava rolando, `Tab` saía do menu e passeava
    pelo conteúdo invisível atrás do overlay, e ao fechar o foco caía em lugar
    nenhum em vez de voltar ao botão que abriu.

    Nenhuma dessas quatro coisas aparece num teste de tela nem numa captura.
    Todas aparecem para quem navega por teclado, e essa pessoa fica presa: o
    foco está num menu que ela não vê mais, e não há atalho para sair.

    O ciclo de `Tab` é feito à mão porque `inert` ainda não é confiável no
    Safari que este projeto precisa suportar, e uma dependência de foco-trap
    para uma gaveta seria peso maior que o problema.
  */
  const gatilhoDoMenu = useRef<HTMLButtonElement | null>(null);
  const painelDoMenu = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!menuAberto) return;

    const anterior = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const focaveis = () =>
      Array.from(
        painelDoMenu.current?.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])'
        ) ?? []
      );

    // O primeiro item recebe o foco: abrir um menu e deixar o foco atrás dele
    // é o mesmo que não abrir, para quem usa teclado.
    focaveis()[0]?.focus();

    function aoTeclar(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setMenuAberto(false);
        return;
      }
      if (e.key !== "Tab") return;
      const lista = focaveis();
      if (lista.length === 0) return;
      const primeiro = lista[0];
      const ultimo = lista[lista.length - 1];
      const ativo = document.activeElement;
      if (e.shiftKey && ativo === primeiro) {
        e.preventDefault();
        ultimo.focus();
      } else if (!e.shiftKey && ativo === ultimo) {
        e.preventDefault();
        primeiro.focus();
      }
    }

    document.addEventListener("keydown", aoTeclar);
    return () => {
      document.removeEventListener("keydown", aoTeclar);
      document.body.style.overflow = anterior;
      // Devolve o foco ao gatilho. Sem isto, fechar a gaveta larga o foco no
      // `<body>` e o próximo `Tab` recomeça do topo da página.
      gatilhoDoMenu.current?.focus();
    };
  }, [menuAberto]);

  return (
    <div className="flex h-full min-h-0 bg-sunken">
      {/*
        Pular a navegação. A barra tem seis destinos — quem navega por teclado
        atravessaria todos a cada troca de tela. Invisível até receber foco.
      */}
      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-action focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-action-fg"
      >
        {t.nav.pularParaConteudo}
      </a>

      {/* Barra fixa a partir de `lg`. Abaixo disso vira gaveta: 240px numa
          tela de 375px não deixam conteúdo nenhum. */}
      <div className="hidden flex-none flex-col lg:flex">
        <Marca compacto={recolhida} aoAlternar={alternarBarra} />
        {recolhida && (
          <button
            type="button"
            onClick={alternarBarra}
            aria-label={t.nav.expandir}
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
        <div
          className="fixed inset-0 z-40 lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label={t.nav.secoes}
        >
          <button
            type="button"
            aria-label={t.nav.fecharMenu}
            onClick={() => setMenuAberto(false)}
            className="absolute inset-0 bg-action/40 backdrop-blur-sm"
          />
          <div
            ref={painelDoMenu}
            className="absolute inset-y-0 left-0 flex w-60 flex-col bg-sunken shadow-xl"
          >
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
              ref={gatilhoDoMenu}
              type="button"
              onClick={() => setMenuAberto((v) => !v)}
              aria-label={t.nav.abrirMenu}
              aria-expanded={menuAberto}
              className="grid h-9 w-9 flex-none place-items-center rounded-lg text-secondary transition-colors duration-200 hover:bg-raised lg:hidden"
            >
              <MenuIcon size={18} />
            </button>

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
              <span>{t.nav.procurarRodada}</span>
            </NavLink>
          </header>

          <main
            id="content"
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
  const t = useT();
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
        {/*
          A MARCA no ladrilho, não a letra `D`.

          O `D` era marcador de posição de quando a marca não existia, e ele
          contradizia o próprio desenho: o arco de cinco assentos com o
          intervalo embaixo diz o que a plataforma faz, e uma inicial não diz
          nada. Aqui o custo era maior que na entrada — este é o cabeçalho que
          aparece em TODA tela, e era a única letra sobrando num produto que já
          tinha marca.
        */}
        <span className="grid h-8 w-8 flex-none place-items-center rounded-xl bg-action text-action-fg">
          <DelphiMark size={18} />
        </span>
        {!compacto && (
          <span className="min-w-0">
            <span className="block font-heading text-sm font-semibold tracking-tight text-primary">
              Delphi
            </span>
            <span className="block text-2xs text-tertiary">
              {t.nav.subtitulo}
            </span>
          </span>
        )}
      </NavLink>

      {aoFechar && (
        <button
          type="button"
          onClick={aoFechar}
          aria-label={t.nav.fecharMenu}
          className="grid h-8 w-8 place-items-center rounded-lg text-tertiary hover:bg-raised"
        >
          <XIcon size={16} />
        </button>
      )}

      {aoAlternar && !compacto && (
        <button
          type="button"
          onClick={aoAlternar}
          aria-label={t.nav.recolher}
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
