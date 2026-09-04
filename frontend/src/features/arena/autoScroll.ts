type SuperficieDeScroll = {
  scrollTop: number;
  clientHeight: number;
  scrollHeight: number;
};

const LIMIAR_DO_FIM = 1;

export class ControleDeAutoScroll {
  private acompanhaFim = true;

  registrarScroll(superficie: SuperficieDeScroll) {
    const distanciaDoFim =
      superficie.scrollHeight - superficie.clientHeight - superficie.scrollTop;
    this.acompanhaFim = distanciaDoFim <= LIMIAR_DO_FIM;
  }

  atualizarConteudo(superficie: SuperficieDeScroll) {
    if (this.acompanhaFim) superficie.scrollTop = superficie.scrollHeight;
  }
}
