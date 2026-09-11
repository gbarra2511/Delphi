import { useCallback, useEffect, useState } from "react";

/**
 * O tema, num lugar só.
 *
 * Estava em dois: a tela de entrada tinha a própria cópia da chave, do padrão e
 * da escrita no `<html>`, e o `index.html` tinha um script em linha com a mesma
 * regra escrita à mão. Duas cópias já eram uma, e Configuração ia ser a
 * terceira — três cópias de uma regra divergem em silêncio, e a divergência
 * aparece como a tela piscando ao contrário.
 *
 * O script de `index.html` continua existindo e é necessário: ele aplica a
 * classe ANTES do bundle carregar. Sem ele a página pisca branca em cada
 * recarga, porque o `<body>` já tem cor antes de o React montar. Ele é a única
 * cópia legítima, e há um teste que falha se as duas divergirem.
 */

export const CHAVE_DO_TEMA = "delphi:tema";

export type Tema = "escuro" | "claro";

/**
 * O tema guardado, ou o padrão.
 *
 * **Escuro é o padrão**, e a regra é `!== "claro"` e não `=== "escuro"`: sem
 * nada guardado, escuro. Escrita ao contrário, quem nunca escolheu cairia no
 * claro — e a plataforma é leitura de número por horas, em cima de um desenho
 * que é um campo de pontos claros.
 */
export function lerTema(): Tema {
  try {
    return window.localStorage.getItem(CHAVE_DO_TEMA) === "claro"
      ? "claro"
      : "escuro";
  } catch {
    return "escuro";
  }
}

/** Escreve a classe no `<html>` e persiste. O `<html>` é o que faz o tema valer
 *  em todas as telas, e não só na que está montada. */
export function aplicarTema(tema: Tema): void {
  document.documentElement.classList.toggle("dark", tema === "escuro");
  try {
    window.localStorage.setItem(CHAVE_DO_TEMA, tema);
  } catch {
    /* modo privado bloqueia a escrita: a tela funciona, só não lembra */
  }
}

/** O tema como estado, para quem tem um controle na tela. */
export function useTema(): {
  tema: Tema;
  escuro: boolean;
  definir: (t: Tema) => void;
  alternar: () => void;
} {
  const [tema, setTema] = useState<Tema>(lerTema);

  useEffect(() => aplicarTema(tema), [tema]);

  /*
    Escuta OUTRAS abas.

    Sem isto, quem deixa a plataforma aberta em duas abas e troca o tema numa
    delas fica com as duas discordando até recarregar — e a que não mudou volta a
    escrever o valor antigo quando alguém mexer nela.
  */
  useEffect(() => {
    function aoMudar(e: StorageEvent) {
      if (e.key === CHAVE_DO_TEMA) setTema(lerTema());
    }
    window.addEventListener("storage", aoMudar);
    return () => window.removeEventListener("storage", aoMudar);
  }, []);

  const definir = useCallback((t: Tema) => setTema(t), []);
  const alternar = useCallback(
    () => setTema((v) => (v === "escuro" ? "claro" : "escuro")),
    []
  );

  return { tema, escuro: tema === "escuro", definir, alternar };
}

/**
 * O tema que está VALENDO no documento, para quem só precisa ler.
 *
 * `useTema` é o dono: escreve a classe e persiste. Os efeitos visuais — orbe,
 * feixe, metal — só precisam saber sobre que fundo estão desenhando, e chamar
 * `useTema` em cada um reescreveria a preferência a cada montagem. Este lê a
 * classe do `<html>` e acompanha a troca, inclusive a feita em outra tela.
 */
export function useEscuroNoDocumento(): boolean {
  const [escuro, setEscuro] = useState(
    () =>
      typeof document !== "undefined" &&
      document.documentElement.classList.contains("dark")
  );

  useEffect(() => {
    const raiz = document.documentElement;
    const ler = () => setEscuro(raiz.classList.contains("dark"));
    ler();
    const observador = new MutationObserver(ler);
    observador.observe(raiz, { attributes: true, attributeFilter: ["class"] });
    return () => observador.disconnect();
  }, []);

  return escuro;
}
