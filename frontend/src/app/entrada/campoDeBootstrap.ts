/**
 * O campo de pontos da tela de entrada — a MATEMÁTICA, sem o canvas.
 *
 * O desenho é uma meia-tinta: pontos numa grade hexagonal, com o brilho
 * concentrado no aro de um círculo enorme. Descendo, a densidade dos pontos
 * desenha a **distribuição das 2000 reamostragens** da taxa de vitória — quatro
 * modas, uma por modelo do campo. Decoração não teria merecido o espaço; este é
 * o número que o painel reporta, e a página abre mostrando a forma dele.
 *
 * ## Por que isto mora fora do hook
 *
 * Porque é a única parte que se pode OLHAR sem um navegador. Duas revisões
 * seguidas desta tela foram gastas em erros de composição que só apareciam na
 * captura de tela, e `intensidade()` sendo uma função pura de `(x, y)` permite
 * rasterizar o campo num script e conferir a forma antes de subir. O hook fica
 * com o que é mesmo do canvas: DPR, redimensionamento, cor.
 */

/** Passo da grade, em px de CSS. Também é o diâmetro máximo do ponto. */
export const PASSO = 6;

/**
 * Onde o topo da cúpula fica, em fração da altura da página.
 *
 * É a única constante que vale mexer para reposicionar a cena inteira. Subiu de
 * 0,34 para 0,24 porque no valor antigo o aro — a única parte nítida — caía
 * atrás do cartão do aplicativo, e o que sobrava visível era só a névoa.
 */
const TOPO_DA_CUPULA = 0.24;

/** Raio do arco, em fração da largura. Maior que a meia-largura de propósito: a
 *  curvatura visível é suave, e um raio pequeno faria a cúpula parecer bola. */
const RAIO = 0.92;

/** As quatro modas da densidade: centro, dispersão e altura relativa. */
const MODAS = [
  { centro: -0.3, largura: 0.2, altura: 0.52 },
  { centro: 0.02, largura: 0.14, altura: 1.0 },
  { centro: 0.38, largura: 0.18, altura: 0.66 },
  { centro: -0.62, largura: 0.16, altura: 0.3 },
];

/**
 * O PISO do interior da cúpula, e ele é a correção principal desta revisão.
 *
 * Sem piso, o interior é `0.11 * (1 - (raio-d)/raio)^0.35`: um termo que só
 * acende perto do aro e vai a zero no fundo. Como o círculo é enorme, a página
 * inteira abaixo do arco cai no fundo dele — e o desenho MORRIA logo depois da
 * faixa dos jurados, deixando dois terços da tela em preto liso. A cúpula
 * parecia um sorriso no topo em vez de um espaço fechado.
 */
const PISO_INTERNO = 0.055;

/**
 * O quanto o campo adensa DESCENDO, do topo do arco até o fim da página.
 *
 * Um piso constante resolve o preto liso mas produz papel de parede: textura
 * uniforme que não vai a lugar nenhum. O gradiente dá direção — o campo fica
 * mais denso onde a distribuição está, e o olho desce a página com ele.
 */
const DESCIDA = 0.1;

/** Onde a névoa começa a existir e onde ela chega inteira, em fração da altura.
 *  O topo fica limpo para o texto não competir com o campo. */
const SUBIDA = { inicio: 0.12, alcance: 0.3 };

/**
 * Quanto do campo sobra na última linha da PÁGINA, abaixo da dobra.
 *
 * A textura não podia terminar onde a dobra termina. Terminando ali, ela virava
 * uma faixa no alto da tela com um corte horizontal duro no pé, e o cartão da
 * plataforma ficava apoiado em preto liso — o desenho parava no meio do
 * caminho. Agora o campo atravessa a dobra e vai até o fim da página, perdendo
 * força na descida.
 *
 * Perdendo força, e não constante: abaixo da dobra quase tudo está DENTRO da
 * distribuição, então sem decaimento a metade de baixo da página viraria um
 * bloco branco. A primeira tentativa decaiu ao longo do que sobrava de página e
 * foi exatamente isso — pela metade da descida o corpo da distribuição ainda
 * estava a 75%, e um retângulo quase branco de 800px tomava a tela.
 *
 * O decaimento é exponencial e tem escala em PX, não em fração de página: a luz
 * se dissolve em ~300px logo depois da dobra e o resto da página é a textura no
 * piso, valha ela 400px ou 4000. A página termina em textura em vez de terminar
 * num corte — e sem virar um bloco.
 *
 * O valor caiu de 0,13 para 0,07 depois de os cards existirem. Sozinho, 0,13
 * lia como textura; com seis cards de texto por cima, lia como ruído atrás da
 * leitura. O piso serve para o fundo não morrer, não para ser notado.
 */
const RESTO = 0.07;

export type Intensidade = (px: number, y: number) => number;

/**
 * Prepara o campo para uma página de `L` px de largura.
 *
 * `dobra` é a altura da primeira tela, e é dela que sai TODA a geometria: o arco
 * e a distribuição são dimensionados para caber de uma vez, sem nada em cima.
 * A altura da PÁGINA não entra — o campo é definido para qualquer `y`, e quem
 * decide até onde rasterizar é o canvas. É o que permite ao desenho estar
 * completo na primeira tela e ainda assim não acabar ali.
 *
 * Devolve `intensidade(px, y)` em ~[0, 1]: 0 é ausência de ponto, 1 é ponto
 * cheio. Tudo que depende só do tamanho é calculado uma vez aqui — a chamada
 * por ponto acontece dezenas de milhares de vezes.
 */
export function criarCampo(L: number, dobra: number): Intensidade {
  const A = dobra;
  const raio = L * RAIO;
  const cx = L / 2;
  const cy = A * TOPO_DA_CUPULA + raio;

  /*
    O CHÃO É A ÚLTIMA LINHA DA PÁGINA, não 99,5% dela.

    O valor antigo (`A * 0.995`) somado a uma amplitude proporcional à altura
    punha a crista da distribuição atrás do cartão do aplicativo numa página
    curta e a jogava para fora da vista numa página longa. Ancorada no fim, a
    distribuição é onde a página TERMINA — o desenho encosta na borda de baixo,
    que é o que se pede quando se pede que ele vá até o final.
  */
  const chao = A;

  /*
    A amplitude é limitada pela LARGURA e não só pela altura. Proporcional à
    altura, a crista virava um borrão de meia tela numa página longa; o teto em
    fração de `L` mantém a proporção da curva reconhecível como curva.
  */
  const amplitude = Math.min(A * 0.24, L * 0.14);

  const inicio = A * SUBIDA.inicio;
  const alcance = A * SUBIDA.alcance;

  /** Em quantos px a luz abaixo da dobra cai a ~37%. Amarrada à amplitude da
   *  distribuição: a dissolução tem a escala do que está se dissolvendo. */
  const escala = Math.max(1, amplitude * 0.55);

  return function intensidade(px: number, y: number): number {
    const d = Math.hypot(px - cx, y - cy);

    // O aro: uma faixa estreita de luz onde a cúpula encontra o escuro.
    let v = Math.exp(-Math.pow((d - raio) / (raio * 0.028), 2)) * 0.95;

    if (d < raio) {
      v += PISO_INTERNO;
      v += 0.11 * Math.pow(1 - (raio - d) / raio, 0.35);
      // `min(1, …)`: o gradiente de descida se esgota na dobra. Sem o teto ele
      // continuaria crescendo página abaixo e brigaria com o decaimento.
      v += DESCIDA * Math.min(1, y / A);

      const t = (px - cx) / (L * 0.5);
      const densidade = MODAS.reduce(
        (soma, m) =>
          soma + m.altura * Math.exp(-Math.pow((t - m.centro) / m.largura, 2)),
        0
      );
      const cume = chao - amplitude * densidade;
      if (y > cume) v += 0.92 * Math.min(1, (y - cume) / (amplitude * 0.42));
    }

    // Some em direção ao topo, para o texto não competir com o campo.
    v *= Math.min(1, Math.max(0, (y - inicio) / alcance));

    /*
      E perde força depois da dobra, sem emenda visível.

      Sai de 1 exatamente na linha da dobra — não há degrau ali — e cai para
      `RESTO`, onde fica. É o que faz a textura continuar sob o cartão e ainda
      existir na borda de baixo da página, sem que o meio vire um bloco.
    */
    if (y > dobra) {
      v *= RESTO + (1 - RESTO) * Math.exp(-(y - dobra) / escala);
    }

    return v;
  };
}
