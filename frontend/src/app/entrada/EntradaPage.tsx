import { useEffect, useState } from "react";
import { AppPreview } from "./components/AppPreview";
import { Controles } from "./components/Controles";
import { Lockup } from "./components/Lockup";
import { PROVEDORES } from "./dados";
import { TEXTOS, type Idioma } from "./textos";
import { useBootstrapDome } from "./useBootstrapDome";

/**
 * A tela de entrada: TELA CHEIA, sem caixa.
 *
 * ## Duas correções sobre a versão anterior
 *
 * A primeira portou o desenho ao pé da letra e virou página de marketing — seis
 * retângulos empilhados, incluindo uma folha de marca que era material de
 * referência e não conteúdo.
 *
 * A segunda enfiou o que sobrou **dentro de um retângulo com borda**, e isso
 * matava justamente o efeito: a cúpula é um arco mais largo que o viewport, e
 * uma caixa de 72rem com `overflow: hidden` cortava as duas pontas dele. O aro —
 * a única parte nítida do desenho — ficava fora da tela.
 *
 * Agora o campo de pontos é **full-bleed**: ele sangra de borda a borda, e o
 * conteúdo flutua sobre ele com largura de leitura própria. Fundo e conteúdo
 * têm larguras diferentes porque servem a coisas diferentes — um preenche, o
 * outro se lê.
 *
 * ## A ordem é o argumento
 *
 * A cúpula acende, o logo e a tese chegam, os jurados aparecem, e a plataforma
 * sobe pela borda de baixo. O intervalo é a última coisa a existir na tela
 * porque é o que o produto entrega: chegar por último faz dele acréscimo, não
 * moldura.
 *
 * ## Tema e idioma
 *
 * Nasce escura, ao contrário do resto da aplicação — a cúpula é um campo de
 * pontos claros, e no claro ela perde a força que faz dela a assinatura. As duas
 * escolhas persistem, e o tema é escrito no `<html>` para valer também nas telas
 * internas: preferência que se perde ao entrar não é preferência.
 *
 * O idioma **não** se propaga. A plataforma é em inglês por decisão anterior, e
 * a costura está anotada em `textos.ts`.
 */

const CHAVE_DO_TEMA = "delphi:tema";
const CHAVE_DO_IDIOMA = "delphi:idioma";

/** Os três tempos da entrada, em ms. Ver a nota de ordem no módulo. */
const TEMPOS = [80, 520, 980];

function lerGuardado<T extends string>(chave: string, padrao: T): T {
  try {
    return (window.localStorage.getItem(chave) as T | null) ?? padrao;
  } catch {
    return padrao;
  }
}

export function EntradaPage() {
  const [escuro, setEscuro] = useState(
    () => lerGuardado(CHAVE_DO_TEMA, "escuro") === "escuro"
  );
  const [idioma, setIdioma] = useState<Idioma>(() =>
    lerGuardado<Idioma>(CHAVE_DO_IDIOMA, "en")
  );
  const [estagio, setEstagio] = useState(0);

  const t = TEXTOS[idioma];
  const canvas = useBootstrapDome(escuro);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", escuro);
    try {
      window.localStorage.setItem(CHAVE_DO_TEMA, escuro ? "escuro" : "claro");
    } catch {
      /* modo privado: não persiste, e a tela funciona igual */
    }
  }, [escuro]);

  useEffect(() => {
    // `lang` no documento, não só no estado: é o que faz leitor de tela trocar
    // de voz e o navegador oferecer a tradução certa.
    document.documentElement.lang = idioma === "pt" ? "pt-BR" : "en";
    try {
      window.localStorage.setItem(CHAVE_DO_IDIOMA, idioma);
    } catch {
      /* idem */
    }
  }, [idioma]);

  useEffect(() => {
    // `prefers-reduced-motion` pula para o fim. Não é versão degradada: é a
    // mesma tela, sem a encenação.
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
      setEstagio(TEMPOS.length);
      return;
    }
    const relogios = TEMPOS.map((ms, i) =>
      window.setTimeout(() => setEstagio(i + 1), ms)
    );
    return () => relogios.forEach(window.clearTimeout);
  }, []);

  return (
    <div className="relative min-h-full overflow-y-auto scrollbar-thin bg-page text-primary">
      {/*
        A CAMADA DO FUNDO, de borda a borda.

        `absolute inset-0` sobre o contêiner que cresce com o conteúdo: a cúpula
        acompanha a altura da página em vez de ficar presa a uma faixa. E sem
        `overflow: hidden` em volta, o arco sangra até as bordas do viewport —
        que é o que faz dele cúpula e não um sorriso.
      */}
      <canvas
        ref={canvas}
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 block h-full w-full transition-opacity duration-1000 ease-fluid"
        style={{ opacity: estagio >= 1 ? 1 : 0 }}
      />

      {/*
        O conteúdo, com largura de LEITURA. Diferente da do fundo de propósito:
        um preenche, o outro se lê.
      */}
      <div className="relative mx-auto grid w-full max-w-6xl gap-fluid-md px-fluid-md pb-fluid-md pt-fluid-sm">
        <Controles
          idioma={idioma}
          aoTrocarIdioma={() => setIdioma((v) => (v === "en" ? "pt" : "en"))}
          escuro={escuro}
          aoTrocarTema={() => setEscuro((v) => !v)}
        />

        <div
          className="grid justify-items-center gap-4 pt-fluid-lg text-center transition-all duration-700 ease-fluid"
          style={{
            opacity: estagio >= 1 ? 1 : 0,
            transform: estagio >= 1 ? "none" : "translateY(0.75rem)",
          }}
        >
          <Lockup />
          <h1 className="balance max-w-[26ch] font-heading text-section font-semibold text-primary">
            {t.tese}
          </h1>
          {/*
            A legenda faz a cúpula ser argumento em vez de textura. Sem ela
            aquilo é um degradê de pontos; com ela é a medição que o produto
            entrega, mostrada antes de ser explicada.
          */}
          <p className="mono max-w-[46ch] text-[0.72rem] text-tertiary">
            {t.cupula}
          </p>
        </div>

        {/*
          OS JURADOS, e o Ollama com o ponto VAZIO — ele roda os candidatos, e
          por isso não pode julgar. A regra do §6.2 desenhada como um ponto que
          não foi preenchido, com `title` dizendo por quê.
        */}
        <div
          className="grid justify-items-center gap-3 transition-opacity duration-700 ease-fluid"
          style={{ opacity: estagio >= 2 ? 1 : 0 }}
        >
          <span className="text-center text-[0.78rem] text-secondary">
            {t.jurados}
          </span>
          <div className="flex flex-wrap items-center justify-center gap-x-fluid-sm gap-y-2">
            {PROVEDORES.map((p) => (
              <span
                key={p.name}
                className="flex min-w-0 items-center gap-2"
                title={p.seat ? undefined : `${p.name} ${t.semAssento}`}
              >
                <span
                  className={`h-2 w-2 flex-none rounded-full border-[1.5px] border-[color:var(--text-secondary)] ${
                    p.seat
                      ? "bg-[color:var(--text-secondary)]"
                      : "bg-transparent"
                  }`}
                  aria-hidden="true"
                />
                <span className="whitespace-nowrap font-heading text-[0.84rem] font-semibold text-secondary">
                  {p.name}
                </span>
              </span>
            ))}
          </div>
        </div>

        {/*
          A plataforma DE VERDADE — o mesmo `IntervalBar` do relatório, com os
          mesmos números. Sai pela borda de baixo como uma janela que continua
          abaixo da dobra: o convite a entrar, feito por recorte em vez de por
          seta.
        */}
        <div
          className="transition-all duration-700 ease-fluid"
          style={{
            opacity: estagio >= 3 ? 1 : 0,
            transform: estagio >= 3 ? "none" : "translateY(1.25rem)",
          }}
        >
          <AppPreview />
        </div>
      </div>
    </div>
  );
}

export default EntradaPage;
