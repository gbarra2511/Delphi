import { useCallback, useEffect, useRef } from "react";

/**
 * A cúpula do fundo do hero — e ela É o bootstrap, não enfeite.
 *
 * O desenho é uma meia-tinta: pontos numa grade hexagonal, com o brilho
 * concentrado no aro de um círculo enorme. No chão da cúpula, a densidade dos
 * pontos desenha a **distribuição das 2000 reamostragens** da taxa de vitória —
 * quatro modas, uma por modelo do campo.
 *
 * Decoração não teria merecido o espaço. Este é o número que o painel reporta,
 * e a página abre mostrando a forma dele.
 */

/**
 * Onde o topo da cúpula fica, em fração da altura da seção.
 *
 * **Subiu de 0,34 para 0,24.** No desenho original o arco pousava baixo demais:
 * o aro — que é a única parte nítida — caía atrás do cartão do aplicativo, e o
 * que sobrava visível era só a névoa. Mais alto, o aro cruza a faixa dos
 * jurados e a cúpula lê como cúpula em vez de sombra no pé.
 *
 * É a única constante que vale mexer para reposicionar a cena inteira.
 */
const TOPO_DA_CUPULA = 0.24;

/** Raio do arco, em fração da largura. Maior que 1 de propósito: a curvatura
 *  visível é suave, e um raio pequeno faria a cúpula parecer uma bola. */
const RAIO = 0.92;

/** As quatro modas da densidade: centro, dispersão e altura relativa. */
const MODAS = [
  { centro: -0.3, largura: 0.2, altura: 0.52 },
  { centro: 0.02, largura: 0.14, altura: 1.0 },
  { centro: 0.38, largura: 0.18, altura: 0.66 },
  { centro: -0.62, largura: 0.16, altura: 0.3 },
];

const PASSO = 6;

export function useBootstrapDome(escuro: boolean) {
  const canvas = useRef<HTMLCanvasElement | null>(null);

  const desenhar = useCallback(() => {
    const c = canvas.current;
    const pai = c?.parentElement;
    if (!c || !pai) return;

    const L = pai.clientWidth;
    const A = pai.clientHeight;
    if (!L || !A) return;

    // Teto de 2 no DPR: acima disso o ganho é invisível e o custo do preenchimento
    // de milhares de arcos deixa de ser.
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    c.width = Math.round(L * dpr);
    c.height = Math.round(A * dpr);
    const g = c.getContext("2d");
    if (!g) return;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, L, A);

    const rgb = escuro ? "255,255,255" : "14,19,31";
    const raio = L * RAIO;
    const cx = L / 2;
    const cy = A * TOPO_DA_CUPULA + raio;
    const meio = PASSO / 2;
    const chao = A * 0.995;
    const amplitude = A * 0.2;

    for (let linha = 0, y = 0; y < A; linha++, y += PASSO) {
      // Deslocamento alternado: grade hexagonal, não quadriculada. Quadriculada
      // produz corredores verticais que o olho lê como listras.
      const desloca = linha % 2 ? meio : 0;

      for (let x = -meio; x < L + PASSO; x += PASSO) {
        const px = x + desloca;
        const d = Math.hypot(px - cx, y - cy);
        const dentro = d < raio;

        // O aro: uma faixa estreita de luz onde a cúpula encontra o escuro.
        let v = Math.exp(-Math.pow((d - raio) / (raio * 0.028), 2)) * 0.95;

        if (dentro) {
          v += 0.11 * Math.pow(1 - (raio - d) / raio, 0.35);

          const t = (px - cx) / (L * 0.5);
          const densidade = MODAS.reduce(
            (soma, m) =>
              soma +
              m.altura * Math.exp(-Math.pow((t - m.centro) / m.largura, 2)),
            0
          );
          const cume = chao - amplitude * densidade;
          if (y > cume)
            v += 0.92 * Math.min(1, (y - cume) / (amplitude * 0.42));
        }

        // Some em direção ao topo, para o texto do hero não competir com o campo.
        v *= Math.min(1, Math.max(0, (y - A * 0.12) / (A * 0.3)));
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
    // Redesenha com atraso: `resize` dispara dezenas de vezes ao arrastar a
    // janela, e cada desenho percorre alguns milhares de pontos.
    let janela: number | undefined;
    const aoRedimensionar = () => {
      window.clearTimeout(janela);
      janela = window.setTimeout(desenhar, 120);
    };
    window.addEventListener("resize", aoRedimensionar);
    return () => {
      window.clearTimeout(janela);
      window.removeEventListener("resize", aoRedimensionar);
    };
  }, [desenhar]);

  return canvas;
}
