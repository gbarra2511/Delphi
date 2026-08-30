import { DelphiMark, ModelSeal, StatusBadge } from "../../../shared/ui";
import { IntervalBar } from "../../../features/runs/components/IntervalBar";
import { DESFECHO, NAV_DO_APP, RANKING, TITULO_DA_TELA } from "../dados";
import type { ItemDaNav } from "../dados";
import { percentual } from "../../../shared/lib/format";
import { useT, type Dicionario } from "../../../shared/i18n";

/**
 * A miniatura da plataforma, e ela é a PLATAFORMA — não um `.png`.
 *
 * O `IntervalBar` aqui é o mesmo componente que o relatório usa, com os mesmos
 * números. Uma captura de tela envelheceria em silêncio: o desenho mudaria e a
 * página inicial continuaria mostrando a versão de seis meses atrás, prometendo
 * uma interface que não existe mais.
 *
 * ## O cartão FECHOU embaixo
 *
 * Ele saía pela borda de baixo sem borda inferior, como uma janela que continua
 * — o convite a entrar, feito por recorte em vez de por seta. O recorte só lê
 * como convite quando não há nada depois: agora há os cards e o rodapé, e uma
 * borda que falta no meio da página lê como defeito, não como gesto.
 */
/**
 * Um item da barra, e o ativo é uma PÍLULA ELEVADA — não um filete colorido.
 *
 * Era `border-l-accent bg-pressed`: um filete do acento mais fundo tingido, que
 * é como a barra real fazia antes de mudar. Dois problemas, e o segundo é o que
 * conta. O primeiro é que a miniatura mentia sobre o aplicativo. O segundo é que
 * era a única mancha de cor de marca na tela inteira, encostada num desenho que
 * é branco sobre tinta — e por isso lia como pertencendo a outra paleta.
 *
 * Elevação é o canal que sobra quando não se pode gastar cor: a superfície sobe
 * um degrau sobre a coluna recuada, e o olho lê "você está aqui" sem comparar
 * tons. É o que a barra real faz.
 */
/* `TITULO_DA_TELA` mora em `dados.ts`: os cards de `Features` usam o mesmo mapa
   para intitular cada tela com o nome que o aplicativo dá a ela. */

function Item({ item, t }: { item: ItemDaNav; t: Dicionario }) {
  return (
    <div
      className={`grid gap-px rounded-md px-2 py-1.5 ${
        item.active ? "bg-card shadow-sm ring-1 ring-black/[0.04]" : ""
      }`}
    >
      <span
        className={`text-[0.78rem] ${
          item.active
            ? "font-semibold text-primary"
            : "font-medium text-secondary"
        }`}
      >
        {TITULO_DA_TELA[item.label](t)}
      </span>
    </div>
  );
}

export function AppPreview() {
  const t = useT();
  return (
    <div className="mx-auto grid max-w-[60rem] grid-cols-[minmax(0,1fr)] overflow-hidden rounded-lg border border-strong bg-card shadow-md sm:grid-cols-[11.75rem_minmax(0,1fr)]">
      {/*
        A barra some abaixo de `sm`. Numa tela de 375px ela comeria metade da
        largura e o cartão de resultado — que é o que a miniatura existe para
        mostrar — ficaria ilegível.
      */}
      {/*
        A coluna é RECUADA (`bg-sunken`), como a barra real: sem isso a pílula
        do item ativo seria `bg-card` sobre `bg-card` e não existiria.
      */}
      <div className="hidden content-start gap-1 border-r border-subtle bg-sunken p-3 sm:grid">
        <div className="flex items-center gap-2.5 px-1 pb-3">
          {/*
            A MARCA no ladrilho, não a letra `D`.

            O `D` era um marcador de posição de quando a marca não existia. Ele
            também contradizia o desenho: o arco de cinco assentos com o
            intervalo embaixo diz o que a plataforma faz, e uma inicial não diz
            nada. Mesmo argumento do `DelphiMark`, aplicado no único lugar que
            tinha ficado para trás.
          */}
          <span className="grid h-[22px] w-[22px] place-items-center rounded-md bg-action text-action-fg">
            <DelphiMark size={14} />
          </span>
          <span className="font-heading text-[0.84rem] font-semibold text-primary">
            Delphi
          </span>
        </div>
        {/*
          UMA LISTA, e antes eram dois grupos com cabeçalho.

          O código aqui decidia o título do grupo com
          `g.grupo === "Study" ? t.nav.grupoEstudo : t.nav.grupoExplorar` — uma
          comparação com uma string crua de `dados.ts`, que casava com a barra
          real só por coincidência de escrita. Com a barra plana ela não tem o
          que comparar, e o pior desfecho seria o silencioso: a vitrine
          continuaria desenhando dois cabeçalhos que a barra não tem mais, e
          voltaria a prometer uma interface que não existe — o defeito que esta
          miniatura foi construída para não ter.
        */}
        <div className="grid gap-1">
          {NAV_DO_APP.map((item) => (
            <Item key={item.label} item={item} t={t} />
          ))}
        </div>

        {/*
          Configuração no PÉ e em preto, como na barra real: é o único destino
          que a plataforma exige antes de tudo, e ação primária aqui é preta.
        */}
        <div className="mt-3 rounded-md bg-action px-2 py-1.5">
          <span className="text-[0.78rem] font-semibold text-action-fg">
            {t.nav.settings}
          </span>
        </div>
      </div>

      <div className="grid min-w-0 content-start">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-subtle px-4 py-3">
          <div className="flex min-w-0 flex-wrap items-baseline gap-2.5">
            <span className="font-heading text-[0.94rem] font-semibold text-primary">
              Run
            </span>
            <span className="mono tabular-nums text-[0.72rem] text-secondary">
              2026-08-25T09-14-02
            </span>
          </div>
          <div className="flex items-center gap-2">
            <StatusBadge
              status="decisivo"
              size="sm"
              title="O intervalo não contém 50,0%."
            >
              decisive
            </StatusBadge>
            <StatusBadge status="dado" size="sm">
              publishable
            </StatusBadge>
          </div>
        </div>

        <div className="grid min-w-0 gap-4 p-4">
          <IntervalBar
            label="Win rate — qwen3-4b-aug against the field"
            ponto={DESFECHO.ponto}
            baixo={DESFECHO.baixo}
            alto={DESFECHO.alto}
            n={DESFECHO.n}
            confianca={DESFECHO.confianca}
            corrigido={DESFECHO.corrigido}
          />

          <div className="grid min-w-0 gap-2 border-t border-subtle pt-4">
            <div className="flex flex-wrap items-baseline justify-between gap-3">
              <span className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
                the field
              </span>
              <span className="mono text-[0.72rem] text-secondary">
                4 models · 240 pairs
              </span>
            </div>
            {RANKING.map((r) => (
              <div
                key={r.name}
                className="flex min-w-0 flex-wrap items-center gap-3"
              >
                <ModelSeal modelKey={r.seat} size={20} />
                <span className="mono min-w-0 text-xs text-primary [overflow-wrap:anywhere]">
                  {r.name}
                </span>
                <span className="flex-1" />
                {/*
                  A precisão segue o n — 240 pares sustentam uma casa decimal.
                  É o mesmo `percentual` do relatório, não um `toFixed` local:
                  duas regras de arredondamento fariam a página inicial e a tela
                  de rodada discordarem sobre o mesmo número.
                */}
                <span className="font-heading text-[0.97rem] font-bold tabular-nums tracking-tight text-primary">
                  {percentual(r.ponto, DESFECHO.n)}
                </span>
                <span className="w-[11ch] text-right text-xs tabular-nums text-secondary">
                  [{percentual(r.baixo, DESFECHO.n)}–
                  {percentual(r.alto, DESFECHO.n)}]
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

export default AppPreview;
