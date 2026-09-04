import { ControleDeAutoScroll } from "../src/features/arena/autoScroll.ts";

let falhas = 0;

function igual(recebido: number, esperado: number, mensagem: string) {
  if (recebido === esperado) return;
  falhas += 1;
  console.error(
    `FALHOU: ${mensagem}: recebeu ${recebido}, esperava ${esperado}`
  );
}

const superficie = {
  scrollTop: 700,
  clientHeight: 300,
  scrollHeight: 1000,
};
const controle = new ControleDeAutoScroll();

superficie.scrollHeight = 1080;
controle.atualizarConteudo(superficie);
igual(superficie.scrollTop, 1080, "acompanha uma conversa que estava no fim");

superficie.scrollTop = 500;
controle.registrarScroll(superficie);
superficie.scrollHeight = 1160;
controle.atualizarConteudo(superficie);
igual(
  superficie.scrollTop,
  500,
  "nao disputa o scroll manual durante o streaming"
);

superficie.scrollTop = 860;
controle.registrarScroll(superficie);
superficie.scrollHeight = 1220;
controle.atualizarConteudo(superficie);
igual(
  superficie.scrollTop,
  1220,
  "retoma o acompanhamento ao voltar para o fim"
);

const superficieDuranteStreaming = {
  scrollTop: 700,
  clientHeight: 300,
  scrollHeight: 1000,
};
const controleDuranteStreaming = new ControleDeAutoScroll();

superficieDuranteStreaming.scrollTop = 684;
controleDuranteStreaming.registrarScroll(superficieDuranteStreaming);
superficieDuranteStreaming.scrollHeight = 1001;
controleDuranteStreaming.atualizarConteudo(superficieDuranteStreaming);
igual(
  superficieDuranteStreaming.scrollTop,
  684,
  "o primeiro passo para cima nao e desfeito pelo proximo token"
);

if (falhas > 0) process.exit(1);
console.log("auto-scroll da Arena: ok");
