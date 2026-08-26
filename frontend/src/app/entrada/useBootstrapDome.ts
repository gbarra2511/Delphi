import { useCallback, useEffect, useRef } from "react";
import { criarCampo, PASSO } from "./campoDeBootstrap";

/**
 * Rasteriza a cúpula do bootstrap num `<canvas>` do tamanho do pai.
 *
 * A forma do campo mora em `campoDeBootstrap.ts` — aqui fica só o que é do
 * canvas: densidade de pixel, redimensionamento e a cor do tema. A separação
 * existe para que a matemática possa ser renderizada fora do navegador e
 * conferida com o olho antes de subir.
 *
 * ## Dois tamanhos, e é por isso que o hook devolve dois refs
 *
 * O canvas cobre a PÁGINA inteira; a geometria do desenho é medida na primeira
 * DOBRA. Uma medida só não dava: com tudo dimensionado pela página, o cartão da
 * plataforma tapava a metade de baixo do desenho; com tudo dimensionado pela
 * dobra, a textura terminava num corte horizontal duro e o cartão ficava
 * apoiado em preto liso.
 *
 * Então `canvas` vai no contêiner de rolagem e `dobra` na seção da primeira
 * tela. O desenho fica inteiro no que se vê de uma vez, e a textura atravessa
 * até o fim.
 */
export function useBootstrapDome(escuro: boolean) {
  const canvas = useRef<HTMLCanvasElement | null>(null);
  const dobra = useRef<HTMLElement | null>(null);

  const desenhar = useCallback(() => {
    const c = canvas.current;
    const pai = c?.parentElement;
    if (!c || !pai) return;

    const L = pai.clientWidth;
    const A = pai.clientHeight;
    if (!L || !A) return;

    // Sem a seção da dobra montada, a página inteira é a dobra: o desenho sai
    // completo e sem a cauda, que é degradação honesta em vez de tela vazia.
    const altura = dobra.current?.clientHeight || A;

    // Teto de 2 no DPR: acima disso o ganho é invisível e o custo de preencher
    // milhares de arcos deixa de ser.
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    c.width = Math.round(L * dpr);
    c.height = Math.round(A * dpr);
    const g = c.getContext("2d");
    if (!g) return;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, L, A);

    const intensidade = criarCampo(L, altura);
    const rgb = escuro ? "255,255,255" : "14,19,31";
    const meio = PASSO / 2;

    for (let linha = 0, y = 0; y < A; linha++, y += PASSO) {
      // Deslocamento alternado: grade hexagonal, não quadriculada. Quadriculada
      // produz corredores verticais que o olho lê como listras.
      const desloca = linha % 2 ? meio : 0;

      for (let x = -meio; x < L + PASSO; x += PASSO) {
        const px = x + desloca;
        const v = intensidade(px, y);
        if (v < 0.02) continue;

        const alfa = Math.min(1, v) * (escuro ? 0.92 : 0.62);
        const r = Math.min(
          meio * 0.98,
          meio * 0.42 + meio * 0.72 * Math.min(1, v)
        );
        g.fillStyle = `rgba(${rgb},${alfa.toFixed(3)})`;
        g.beginPath();
        g.arc(px, y, r, 0, Math.PI * 2);
        g.fill();
      }
    }
  }, [escuro]);

  useEffect(() => {
    desenhar();

    // Redesenha com atraso: um redimensionamento dispara dezenas de vezes ao
    // arrastar a janela, e cada desenho percorre alguns milhares de pontos.
    let janela: number | undefined;
    const agendar = () => {
      window.clearTimeout(janela);
      janela = window.setTimeout(desenhar, 120);
    };

    /*
      Observa os ELEMENTOS, não a janela.

      Nem a página nem a dobra dependem só do viewport: a fonte de título chega
      depois do primeiro desenho, e trocar para português faz a tese passar de
      duas linhas para três. Nos dois casos a altura muda sem que a janela mude
      de tamanho, e um campo desenhado para a altura antiga fica com a
      distribuição no lugar errado — visível como a crista cortada no meio.
    */
    const olho = new ResizeObserver(agendar);
    const pai = canvas.current?.parentElement;
    if (pai) olho.observe(pai);
    if (dobra.current) olho.observe(dobra.current);
    window.addEventListener("resize", agendar);

    return () => {
      window.clearTimeout(janela);
      olho.disconnect();
      window.removeEventListener("resize", agendar);
    };
  }, [desenhar]);

  return { canvas, dobra };
}
