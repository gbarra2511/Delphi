import { useEffect, useState } from "react";
import { AppPreview } from "./components/AppPreview";
import { Etapas } from "./components/Etapas";
import { FolhaDaMarca } from "./components/FolhaDaMarca";
import { Hachura } from "./components/Hachura";
import { Hero } from "./components/Hero";
import { LandingNav } from "./components/LandingNav";
import { Metodo } from "./components/Metodo";

/**
 * A tela inicial.
 *
 * Desenhada no Claude Design e portada para React com os tokens do repositório
 * — as vinte variáveis que ela usa já existiam em `styles/ds/`, o que é o teste
 * de que o design system e o código não divergiram.
 *
 * ## A tese, na ordem em que ela aparece
 *
 * A página abre com a **cúpula do bootstrap** ao fundo: a distribuição das 2000
 * reamostragens, desenhada em meia-tinta. Decoração não teria merecido o
 * espaço — aquele é o número que o painel reporta.
 *
 * Depois vêm os **jurados**, com o Ollama de ponto vazio: ele roda os
 * candidatos, e por isso não pode julgar. E então a **plataforma de verdade**,
 * com o `IntervalBar` real e os mesmos números — não uma captura de tela, que
 * envelheceria em silêncio.
 *
 * ## Tema
 *
 * Nasce ESCURO, ao contrário do resto da aplicação. A cúpula é um campo de
 * pontos claros sobre fundo escuro, e no claro ela perde a força que faz dela o
 * elemento de assinatura. A alternância existe e persiste, e escrever no
 * `<html>` faz a escolha valer também nas telas internas — um tema que só vale
 * na página inicial seria uma preferência que se perde ao entrar.
 */

/** Onde a preferência de tema mora. Mesmo prefixo da barra recolhida. */
const CHAVE_DO_TEMA = "delphi:tema";

/**
 * Os quatro tempos da entrada, em ms.
 *
 * A ordem é o argumento — cópia, cúpula, jurados, aplicativo — e o intervalo é a
 * última coisa a existir na tela porque é o que o produto entrega. Chegar por
 * último faz dele acréscimo, não moldura.
 */
const TEMPOS = [60, 420, 900, 1350];

export function EntradaPage() {
  const [escuro, setEscuro] = useState(() => {
    try {
      const guardado = window.localStorage.getItem(CHAVE_DO_TEMA);
      // Ausente = escuro. A entrada é a única tela que nasce assim, e o motivo
      // está no comentário do módulo.
      return guardado === null ? true : guardado === "escuro";
    } catch {
      return true;
    }
  });

  const [estagio, setEstagio] = useState(0);

  useEffect(() => {
    const raiz = document.documentElement;
    raiz.classList.toggle("dark", escuro);
    try {
      window.localStorage.setItem(CHAVE_DO_TEMA, escuro ? "escuro" : "claro");
    } catch {
      /* modo privado: a preferência não persiste, e a tela funciona igual */
    }
  }, [escuro]);

  useEffect(() => {
    // `prefers-reduced-motion` pula para o estado final. Não é uma versão
    // degradada: é a mesma página, sem a encenação.
    const reduzido = window.matchMedia?.(
      "(prefers-reduced-motion: reduce)"
    ).matches;
    if (reduzido) {
      setEstagio(TEMPOS.length);
      return;
    }
    const relogios = TEMPOS.map((t, i) =>
      window.setTimeout(() => setEstagio(i + 1), t)
    );
    return () => relogios.forEach(window.clearTimeout);
  }, []);

  return (
    <div className="min-h-full overflow-y-auto scrollbar-thin bg-page px-fluid-md pb-fluid-lg text-primary">
      <div className="mx-auto w-full max-w-6xl">
        <LandingNav
          escuro={escuro}
          aoAlternarTema={() => setEscuro((v) => !v)}
        />
        <Hachura />

        <Hero estagio={estagio} escuro={escuro}>
          <AppPreview />
        </Hero>

        <Hachura />
        <Metodo />
        <Hachura />
        <Etapas />
        <Hachura />
        <FolhaDaMarca />

        <footer className="mt-2.5 flex flex-wrap items-center justify-between gap-3.5 rounded-lg border border-default px-fluid-md py-4 font-mono text-[0.72rem] text-secondary">
          <span>delphi · plataforma local de pesquisa</span>
          <span className="tabular-nums">
            bootstrap hierárquico, 2000 reamostragens
          </span>
          <span>gerar · julgar · rotular · analisar</span>
        </footer>
      </div>
    </div>
  );
}

export default EntradaPage;
