/**
 * Executa a geometria do conclave e verifica o que uma captura de tela não pega.
 *
 * Rodado por `tests/test_conclave.py`, e não à mão: verificação que ninguém
 * executa não vale nada, e o `pytest` é quem roda em todo commit.
 *
 * Com `--svg <caminho>` também escreve o desenho para olhar, e isso não é
 * conveniência: a primeira versão da geometria passava em TODAS as verificações
 * numéricas e estava errada na tela de três formas — espaço morto embaixo,
 * linhas do tamanho de tracinhos, e recuo circular num nó retangular. As três
 * apareceram renderizando e olhando. Os testes abaixo existem porque o olho
 * achou os defeitos primeiro.
 *
 *   node --experimental-strip-types scripts/verificar-conclave.ts --svg /tmp/x.svg
 */

import { writeFileSync } from "node:fs";
import {
  conclave,
  ENTRELINHA_DO_ROTULO,
  linhaAteONo,
  MAX_CARACTERES,
  MIN_PASSO,
  RAIO_DO_ASSENTO,
} from "../src/shared/ui/conclave.ts";

let falhas = 0;

function ok(condicao: boolean, o_que: string, porque: string) {
  if (condicao) return;
  falhas += 1;
  console.error(`FALHOU: ${o_que}\n        ${porque}`);
}

// AS MESMAS MEDIDAS QUE `SalaDoJuri` usa. Verificar uma caixa diferente da que
// se desenha é verificar outra composição — o script tinha 480x320 enquanto o
// componente tinha 520x340, e nada apontava a divergência.
const NO = { largura: 232, altura: 112 };
const CAIXA = { largura: 520, altura: 340, no: NO, margem: 34 };
const quase = (a: number, b: number, tol = 0.5) => Math.abs(a - b) <= tol;

// ── um jurado é um juiz único, e fica no TOPO ──────────────────────────────
{
  const c = conclave(1, CAIXA);
  ok(c.assentos.length === 1, "um jurado dá um assento", "veio " + c.assentos.length);
  ok(
    quase(c.assentos[0].centro.x, CAIXA.largura / 2),
    "o assento único fica centrado",
    "um juiz único no canto pareceria um painel com assentos vazios"
  );
  ok(
    c.assentos[0].centro.y < c.centro.y,
    "o assento fica ACIMA do centro",
    "o arco ocupa a metade de cima; o par julgado vive embaixo dele"
  );
  ok(c.passo === 0, "sem vizinho, não há passo", "passo=" + c.passo);
}

// ── dois jurados: simétricos, e NENHUM no topo ─────────────────────────────
{
  const c = conclave(2, CAIXA);
  const [esq, dir] = c.assentos;
  ok(
    quase(CAIXA.largura / 2 - esq.centro.x, dir.centro.x - CAIXA.largura / 2),
    "dois assentos são simétricos em torno do eixo",
    "assimetria num painel de dois lê como um assento faltando"
  );
  ok(
    quase(esq.centro.y, dir.centro.y),
    "e ficam na mesma altura",
    "alturas diferentes sugerem hierarquia entre jurados, que não existe"
  );
  ok(
    !quase(esq.centro.x, CAIXA.largura / 2, 20),
    "nenhum dos dois ocupa o topo",
    "o topo é do assento do meio, e num painel par não há meio"
  );
}

// ── cinco jurados: o desenho da marca ─────────────────────────────────────
{
  const c = conclave(5, CAIXA);
  ok(c.assentos.length === 5, "cinco assentos", "veio " + c.assentos.length);
  ok(
    quase(c.assentos[2].centro.x, CAIXA.largura / 2),
    "o do meio fica no topo",
    "é o assento que a marca põe no ápice do arco"
  );
  ok(
    quase(c.assentos[0].centro.y, c.assentos[4].centro.y) &&
      quase(c.assentos[1].centro.y, c.assentos[3].centro.y),
    "os pares espelhados têm a mesma altura",
    "o arco precisa ler como arco, não como escada"
  );
  ok(c.passo >= MIN_PASSO, "cinco assentos ainda respiram", "passo=" + c.passo);
}

// ── A FIGURA PREENCHE A CAIXA ─────────────────────────────────────────────
//
// O defeito que o olho pegou: a composição inteira vivia no terço de cima, com
// o resto vazio. Nenhuma verificação de simetria ou de ordem via isso.
{
  const c = conclave(5, CAIXA);
  const topo = Math.min(...c.assentos.map((a) => a.centro.y)) - RAIO_DO_ASSENTO;
  const base = c.centro.y + NO.altura / 2;

  // O que encosta na margem é o RÓTULO, e não o assento: o bloco de texto fica
  // acima do círculo do assento do topo, e é ele o elemento mais alto do
  // desenho. Medir o assento aqui dava 28px de folga fantasma.
  const ALTURA_DA_MAIUSCULA = 11;
  const rotuloMaisAlto =
    Math.min(...c.assentos.map((a) => a.rotulo.y)) - ALTURA_DA_MAIUSCULA;
  ok(
    rotuloMaisAlto >= CAIXA.margem - 2 && rotuloMaisAlto <= CAIXA.margem + 10,
    "o elemento mais alto do desenho encosta na margem de cima",
    `o rótulo mais alto começa em ${rotuloMaisAlto.toFixed(1)}, esperado perto ` +
      `de ${CAIXA.margem} (assento em ${topo.toFixed(1)}): sobra em cima é ` +
      "desenho flutuando, e falta é texto cortado"
  );
  ok(
    quase(CAIXA.altura - base, CAIXA.margem, 1),
    "e o nó central se apoia na margem de baixo",
    `sobra=${(CAIXA.altura - base).toFixed(1)}, esperado ~${CAIXA.margem}: ` +
      "espaço morto embaixo foi o primeiro defeito desta geometria"
  );
}

// ── NENHUM ASSENTO SOBREPÕE O NÓ ──────────────────────────────────────────
//
// A primeira versão desta verificação exigia que os extremos ficassem FORA da
// largura do nó, e isso estava errado: num arco raso — que é o da marca — os
// extremos ficam ACIMA do nó, não ao lado. A restrição verdadeira é só esta,
// mais a do comprimento da linha, que já existe.
{
  for (const n of [1, 2, 3, 5, 7]) {
    const c = conclave(n, CAIXA);
    for (const a of c.assentos) {
      const dx = Math.abs(a.centro.x - c.centro.x);
      const dy = Math.abs(a.centro.y - c.centro.y);
      const dentro =
        dx < NO.largura / 2 + RAIO_DO_ASSENTO &&
        dy < NO.altura / 2 + RAIO_DO_ASSENTO;
      ok(
        !dentro,
        `com ${n} jurados, o assento a ${a.angulo.toFixed(0)}° não encosta no nó`,
        `dx=${dx.toFixed(1)} dy=${dy.toFixed(1)} contra ` +
          `(${NO.largura / 2 + RAIO_DO_ASSENTO}, ${NO.altura / 2 + RAIO_DO_ASSENTO})`
      );
    }
  }
}

// ── O RÓTULO CABE DENTRO DA CAIXA ─────────────────────────────────────────
//
// Os laterais crescem para FORA. Sem faixa reservada o texto é cortado pela
// borda do SVG — "Claude API" saiu como "de API" no primeiro render.
{
  const c = conclave(5, CAIXA);
  const LARGURA_POR_CARACTERE = 6.6; // 11px monoespaçado
  const orcamento = MAX_CARACTERES * LARGURA_POR_CARACTERE;

  for (const a of c.assentos) {
    const inicio = a.ancora === "end" ? a.rotulo.x - orcamento : a.rotulo.x;
    const fim = a.ancora === "start" ? a.rotulo.x + orcamento : a.rotulo.x;
    ok(
      inicio >= -1 && fim <= CAIXA.largura + 1,
      `o rótulo do assento a ${a.angulo.toFixed(0)}° cabe na caixa`,
      `vai de ${inicio.toFixed(1)} a ${fim.toFixed(1)} numa caixa de ` +
        `0..${CAIXA.largura} — texto cortado pela borda do SVG`
    );
  }
}

// ── O RÓTULO DO ASSENTO DO TOPO NÃO INVADE O PRÓPRIO ASSENTO ──────────────
//
// O bloco tem DUAS linhas. Sem subir a segunda, a família cai dentro do
// círculo — segundo defeito visível no primeiro render.
{
  const c = conclave(3, CAIXA);
  const topo = c.assentos.find((a) => a.ancora === "middle");
  ok(topo !== undefined, "há um assento no topo num painel de três", "não há");
  if (topo) {
    const segundaLinha = topo.rotulo.y + ENTRELINHA_DO_ROTULO;
    ok(
      segundaLinha < topo.centro.y - RAIO_DO_ASSENTO,
      "as duas linhas do rótulo ficam acima do círculo",
      `a segunda linha em y=${segundaLinha.toFixed(1)} contra o topo do ` +
        `círculo em ${(topo.centro.y - RAIO_DO_ASSENTO).toFixed(1)}`
    );
  }
}

// ── a ordem é da ESQUERDA para a DIREITA ──────────────────────────────────
{
  const c = conclave(4, CAIXA);
  const xs = c.assentos.map((a) => a.centro.x);
  const ordenado = [...xs].sort((p, q) => p - q);
  ok(
    JSON.stringify(xs) === JSON.stringify(ordenado),
    "os assentos saem em ordem de leitura",
    "a ordem do array é a ordem do DOM: quem usa teclado ou leitor de tela " +
      "percorre os assentos como lê, e fora de ordem o painel fica ilegível"
  );
}

// ── painel grande aperta, e o módulo AVISA em vez de recusar ───────────────
{
  const c = conclave(9, CAIXA);
  ok(c.assentos.length === 9, "nove assentos são desenhados", "veio " + c.assentos.length);
  ok(
    c.passo < MIN_PASSO,
    "e o passo cai abaixo do mínimo confortável",
    "quem chama decide o que fazer; recusar a desenhar seria pior que apertado"
  );
}

// ── o rótulo cresce para FORA do desenho ──────────────────────────────────
{
  const c = conclave(3, CAIXA);
  const [esq, meio, dir] = c.assentos;
  ok(
    esq.rotulo.x < esq.centro.x && dir.rotulo.x > dir.centro.x,
    "o rótulo se afasta do centro do arco",
    "rótulo para dentro passaria por cima das linhas e do par julgado"
  );
  ok(
    esq.ancora === "end" && dir.ancora === "start" && meio.ancora === "middle",
    "e o alinhamento acompanha o lado",
    "texto alinhado para o lado errado invade o desenho conforme cresce"
  );
}

// ── A LINHA TERMINA NA BORDA DO RETÂNGULO ─────────────────────────────────
//
// O segundo defeito que o olho pegou: recuo circular num nó largo e baixo. O
// mesmo raio que encosta na borda de cima para longe da lateral, então a linha
// do assento do topo virava um traço de 20px e as laterais morriam no vazio.
{
  const c = conclave(5, CAIXA);
  for (const a of c.assentos) {
    const { x2, y2 } = a.linha;
    const dxRel = Math.abs(x2 - c.centro.x);
    const dyRel = Math.abs(y2 - c.centro.y);
    const naBorda =
      quase(dxRel, NO.largura / 2, 1) || quase(dyRel, NO.altura / 2, 1);

    ok(
      naBorda,
      `a linha do assento a ${a.angulo.toFixed(0)}° morre NA borda do nó`,
      `parou em (${dxRel.toFixed(1)}, ${dyRel.toFixed(1)}) de ` +
        `(${NO.largura / 2}, ${NO.altura / 2}) — recuo circular num retângulo`
    );
    ok(
      dxRel <= NO.largura / 2 + 1 && dyRel <= NO.altura / 2 + 1,
      "e não entra no nó",
      "linha por dentro atravessa o par julgado"
    );

    const comprimento = Math.hypot(a.linha.x2 - a.linha.x1, a.linha.y2 - a.linha.y1);
    ok(
      comprimento > 24,
      `e é visível (${comprimento.toFixed(0)}px)`,
      "traço curto lê como ruído, não como conexão — foi o defeito da linha " +
        "do assento do topo"
    );
  }
}

// ── linha perfeitamente vertical não vira NaN ─────────────────────────────
{
  const c = conclave(1, CAIXA);
  const l = c.assentos[0].linha;
  ok(
    Number.isFinite(l.x2) && Number.isFinite(l.y2),
    "o assento no topo tem linha finita",
    "componente horizontal zero dividiria por zero e daria NaN, que o SVG " +
      "ignora em silêncio — a linha simplesmente não apareceria"
  );
  ok(
    quase(Math.abs(l.y2 - c.centro.y), NO.altura / 2, 1),
    "e ela para na borda de CIMA do nó",
    "vertical não cruza as bordas laterais"
  );
}

// ── o nó pode ser quadrado, e a conta não pode assumir largo ──────────────
{
  const quadrado = { largura: 120, altura: 120 };
  const l = linhaAteONo({ x: 0, y: 100 }, { x: 100, y: 100 }, quadrado);
  ok(
    quase(Math.abs(l.x2 - 100), 60, 1),
    "num nó quadrado a linha horizontal para na lateral",
    "assumir nó largo poria o fim da linha dentro dele"
  );
}

// ── o desenho, para olhar ─────────────────────────────────────────────────
const alvo = process.argv.indexOf("--svg");
if (alvo !== -1 && process.argv[alvo + 1]) {
  const c = conclave(5, CAIXA);
  const linhas = c.assentos
    .map(
      (a) =>
        `<line x1="${a.linha.x1.toFixed(1)}" y1="${a.linha.y1.toFixed(1)}" x2="${a.linha.x2.toFixed(1)}" y2="${a.linha.y2.toFixed(1)}" stroke="#999" stroke-width="1.5"/>`
    )
    .join("\n  ");
  const bolas = c.assentos
    .map(
      (a) =>
        `<circle cx="${a.centro.x.toFixed(1)}" cy="${a.centro.y.toFixed(1)}" r="${RAIO_DO_ASSENTO}" fill="#111"/>`
    )
    .join("\n  ");
  writeFileSync(
    process.argv[alvo + 1],
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${CAIXA.largura} ${CAIXA.altura}" width="${CAIXA.largura}" height="${CAIXA.altura}">
  <rect width="100%" height="100%" fill="#fff"/>
  ${linhas}
  ${bolas}
  <rect x="${(c.centro.x - NO.largura / 2).toFixed(1)}" y="${(c.centro.y - NO.altura / 2).toFixed(1)}" width="${NO.largura}" height="${NO.altura}" rx="14" fill="#fff" stroke="#111" stroke-width="2"/>
  <line x1="${c.centro.x}" y1="${(c.centro.y - NO.altura / 2).toFixed(1)}" x2="${c.centro.x}" y2="${(c.centro.y + NO.altura / 2).toFixed(1)}" stroke="#111" stroke-width="1"/>
</svg>\n`
  );
  console.log(`svg escrito em ${process.argv[alvo + 1]}`);
}

if (falhas > 0) {
  console.error(`\n${falhas} verificação(ões) da geometria falharam.`);
  process.exit(1);
}
console.log("geometria do conclave: ok");
