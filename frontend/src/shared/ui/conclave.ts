/**
 * A geometria do conclave: N assentos num arco, voltados para o par no centro.
 *
 * É o desenho da marca em tamanho de tela. A marca tem cinco assentos em arco e
 * uma estimativa pontual embaixo; a sala tem os jurados em arco e, no centro, o
 * par sendo julgado. **A mesma figura diz as duas metades do produto** — quem dá
 * o veredito, e como vários vereditos viram um só.
 *
 * ## Por que isto é um módulo puro, e não coordenadas dentro do JSX
 *
 * Porque uma função pura pode ser olhada sem navegador. Duas revisões da tela de
 * entrada foram gastas em erros de composição que só apareciam numa captura de
 * tela; desde então a matemática sai do componente e ganha um script que a
 * executa — `scripts/verificar-conclave.ts`, que roda dentro do `pytest`.
 *
 * E funcionou aqui: a primeira versão passava em todas as verificações
 * numéricas e ficava **errada na tela** de três formas que nenhuma delas via —
 * um terço de espaço morto embaixo, linhas de conexão do tamanho de tracinhos,
 * e o recuo das linhas calculado como raio de círculo quando o nó central é um
 * retângulo. As três só apareceram renderizando o SVG e olhando.
 *
 * ## O NÓ CENTRAL ENTRA NA CONTA
 *
 * A função recebe o tamanho do nó, e não só a caixa. Duas razões, e as duas
 * foram defeito antes de serem regra:
 *
 * 1. **A linha termina na BORDA DO RETÂNGULO**, não a uma distância fixa do
 *    centro. Com recuo circular, a linha do assento lateral morria longe da
 *    caixa e a do assento do topo virava um traço de 20px.
 * 2. **A composição é ancorada pelo nó.** O arco sobe a partir do topo do nó, e
 *    o nó se apoia na base da caixa. Sem isso, o desenho flutuava no terço de
 *    cima e o resto ficava vazio.
 *
 * ## A marca NÃO reusa estas coordenadas, e isso é deliberado
 *
 * Os cinco pontos de `DelphiMark` são posicionados à mão. Num glifo de 16px o
 * arco precisa de ajuste ótico — espaçamento perfeitamente regular lê como
 * irregular quando o traço tem 1,9 de 24. Numa sala de 400px não precisa.
 * Fingir que as duas geometrias são a mesma função obrigaria uma das duas a
 * ficar errada; elas são a mesma FIGURA, com tolerâncias diferentes.
 */

export type Ponto = { x: number; y: number };

export type Retangulo = { largura: number; altura: number };

export type AssentoGeometrico = {
  /** Onde o assento fica. */
  centro: Ponto;
  /** Onde o rótulo vai — o assento empurrado para FORA do arco. */
  rotulo: Ponto;
  /**
   * Alinhamento do texto do rótulo. Assento à esquerda do centro alinha à
   * direita, e vice-versa: o texto cresce para fora do desenho em vez de passar
   * por cima dele.
   */
  ancora: "start" | "middle" | "end";
  /** O traço do assento até a borda do nó central, já recuado nas duas pontas. */
  linha: { x1: number; y1: number; x2: number; y2: number };
  /** Graus. Serve para depuração e para o script de verificação. */
  angulo: number;
};

export type Conclave = {
  /** O centro do nó — o par sendo julgado. */
  centro: Ponto;
  no: Retangulo;
  assentos: AssentoGeometrico[];
  /** Graus entre assentos vizinhos. Menor que `MIN_PASSO` = arco apertado. */
  passo: number;
};

/**
 * Abaixo disto os assentos encostam e o desenho deixa de ler como painel.
 *
 * Não é limite duro — a função continua devolvendo as posições, e quem chama
 * decide. Recusar a desenhar um júri grande seria pior que desenhá-lo apertado.
 */
export const MIN_PASSO = 22;

/**
 * Abertura total do arco, em graus — medida NA MARCA.
 *
 * Os cinco pontos de `DelphiMark` num quadro de 24: o do topo em (12, 6.9) e os
 * das pontas em (3.6, 13.4). Isso dá cerca de 53° de cada lado da vertical, ou
 * 106 de abertura. Era 140 aqui, e os extremos ficavam quase na horizontal —
 * encostando no canto do nó, o que reduzia a linha de conexão a 5px e fazia o
 * desenho ler como um leque, não como um conclave.
 */
const ABERTURA = 106;

/** Raio do assento. A linha nasce na borda dele, não no meio. */
export const RAIO_DO_ASSENTO = 15;

/** O quanto o rótulo se afasta da BORDA do assento, ao longo do raio. */
const AFASTAMENTO = 10;

/**
 * Largura reservada para o rótulo lateral, e ela não é opcional.
 *
 * Os assentos das pontas têm o texto crescendo para FORA (`text-anchor` `end` à
 * esquerda, `start` à direita). Sem reservar essa faixa, o arco se estende até a
 * margem e o rótulo é cortado pela borda do SVG — foi exatamente o que aconteceu:
 * "Claude API" apareceu como "de API".
 *
 * O número é um orçamento, não uma medida: a geometria não pode medir texto. Quem
 * desenha corta o rótulo em `MAX_CARACTERES` para caber nele.
 */
const RESERVA_LATERAL = 104;

/** Caracteres que caibam em `RESERVA_LATERAL` a 11px monoespaçado. */
export const MAX_CARACTERES = 15;

/** Distância entre as duas linhas do rótulo. Quem desenha usa o mesmo valor. */
export const ENTRELINHA_DO_ROTULO = 13;

/** Altura da maiúscula a 11px. É o que sobe acima da linha de base do rótulo. */
const ALTURA_DA_MAIUSCULA = 11;

export function conclave(
  n: number,
  {
    largura,
    altura,
    no,
    margem = 30,
    abertura = ABERTURA,
  }: {
    largura: number;
    altura: number;
    /** O par julgado. Ancora a composição e recorta as linhas. */
    no: Retangulo;
    margem?: number;
    abertura?: number;
  }
): Conclave {
  const cx = largura / 2;

  // O nó se APOIA na base, e o arco sobe dele. Ancorar no meio da caixa deixava
  // o desenho inteiro no terço de cima com o resto vazio.
  const cy = altura - margem - no.altura / 2;

  const total_ = Math.max(1, Math.floor(n));
  const passo_ = total_ > 1 ? abertura / (total_ - 1) : 0;

  // O RAIO VERTICAL DEPENDE DE QUANTOS SÃO, e isso não é refinamento.
  //
  // Com número ímpar há um assento no ápice (90°) e ele encosta na margem. Com
  // número PAR não há ápice: os mais altos ficam a `passo/2` da vertical, e um
  // raio fixo os deixa abaixo do topo — sobrando uma faixa morta acima do
  // desenho. Foi o que apareceu com dois jurados, e a asserção de preenchimento
  // não pegou porque só rodava com cinco.
  //
  // Então o raio é calculado a partir do ângulo do assento MAIS ALTO, para que
  // ele caia na margem qualquer que seja o número de jurados.
  // E a conta olha a ANCORA do assento mais alto, nao um espaco fixo. O rotulo
  // do assento central fica inteiro acima dele (duas linhas empilhadas para
  // cima); o de um assento lateral ocupa so uma linha acima, porque a segunda
  // desce. Usar o mesmo espaco para os dois deixava faixa morta nos paineis
  // pares — 23px com dois jurados, 14 com quatro.
  const anguloMaisAlto = total_ % 2 === 1 ? 90 : 90 - passo_ / 2;
  const senMaisAlto = Math.sin((anguloMaisAlto * Math.PI) / 180) || 1;
  const cosMaisAlto = Math.cos((anguloMaisAlto * Math.PI) / 180);
  const noApice = Math.abs(cosMaisAlto) <= 0.2;

  const empurraoDoRotulo = RAIO_DO_ASSENTO + AFASTAMENTO;
  const acimaDoAssento =
    empurraoDoRotulo * senMaisAlto +
    ALTURA_DA_MAIUSCULA +
    (noApice ? ENTRELINHA_DO_ROTULO : 0);

  const ry = (cy - margem - acimaDoAssento) / senMaisAlto;

  // O horizontal desconta a faixa reservada ao rótulo lateral — sem isso o
  // texto das pontas é cortado pela borda do SVG, e "Claude API" sai como
  // "de API". O `ry * 1.15` impede o arco de virar uma elipse muito achatada
  // numa caixa larga, o que poria os extremos rentes ao nó.
  const rx = Math.min(largura / 2 - margem - RESERVA_LATERAL, ry * 1.15);

  const total = total_;
  const passo = passo_;
  const centro = { x: cx, y: cy };

  const assentos: AssentoGeometrico[] = [];
  for (let i = 0; i < total; i += 1) {
    // Da esquerda para a direita: o ângulo DECRESCE, porque 180° é a esquerda e
    // 0° a direita. A ordem importa além do desenho — ela é a ordem do DOM, e
    // quem navega por teclado ou leitor de tela percorre os assentos como lê.
    const angulo = total > 1 ? 90 + abertura / 2 - i * passo : 90;
    const rad = (angulo * Math.PI) / 180;
    const cos = Math.cos(rad);
    const sen = Math.sin(rad);

    const ponto = { x: cx + rx * cos, y: cy - ry * sen };

    const ancora = cos < -0.2 ? "end" : cos > 0.2 ? "start" : "middle";
    const empurrao = RAIO_DO_ASSENTO + AFASTAMENTO;

    assentos.push({
      centro: ponto,
      rotulo: {
        x: ponto.x + empurrao * cos,
        // O assento do topo tem o rótulo ACIMA dele, e o bloco tem duas linhas:
        // sem subir a segunda linha inteira, a família cai dentro do círculo.
        y:
          ponto.y -
          empurrao * sen -
          (ancora === "middle" ? ENTRELINHA_DO_ROTULO : 0),
      },
      ancora,
      linha: linhaAteONo(ponto, centro, no),
      angulo,
    });
  }

  return { centro, no, assentos, passo };
}

/**
 * O traço do assento até a BORDA do nó central.
 *
 * Recuar por um raio fixo é o erro que estava aqui: o nó é um retângulo largo e
 * baixo, então o mesmo raio que encosta na borda de cima para longe da borda
 * lateral. O resultado era a linha do assento do topo virar um tracinho de 20px
 * enquanto as laterais morriam no vazio.
 *
 * A conta é a interseção do segmento com o retângulo — o fator `t` onde a reta
 * cruza a primeira borda, o menor entre o cruzamento vertical e o horizontal.
 */
export function linhaAteONo(
  assento: Ponto,
  centro: Ponto,
  no: Retangulo
): { x1: number; y1: number; x2: number; y2: number } {
  const dx = centro.x - assento.x;
  const dy = centro.y - assento.y;
  const dist = Math.hypot(dx, dy) || 1;
  const ux = dx / dist;
  const uy = dy / dist;

  const meiaL = no.largura / 2;
  const meiaA = no.altura / 2;

  // Do CENTRO para fora, ao longo de -u, quanto andar até sair do retângulo.
  // `Infinity` quando a componente é zero: uma linha perfeitamente vertical não
  // cruza as bordas laterais, e dividir por zero devolveria NaN em vez disso.
  const tHorizontal =
    ux !== 0 ? meiaL / Math.abs(ux) : Number.POSITIVE_INFINITY;
  const tVertical = uy !== 0 ? meiaA / Math.abs(uy) : Number.POSITIVE_INFINITY;
  const recuoDoNo = Math.min(tHorizontal, tVertical);

  return {
    x1: assento.x + ux * RAIO_DO_ASSENTO,
    y1: assento.y + uy * RAIO_DO_ASSENTO,
    x2: centro.x - ux * recuoDoNo,
    y2: centro.y - uy * recuoDoNo,
  };
}
