/**
 * O ativo visto pela tela: a URL dos bytes, e como achar o digest num resultado
 * de ferramenta.
 *
 * ## Por que isto mora em `shared/`
 *
 * Quatro telas mostram imagem de ativo — Arena, Roteamento, Conversas e o
 * acervo. `features/` não importa de `features/` (é regra verificada em
 * `test_frontend_architecture.py`), então o que as quatro compartilham sobe para
 * cá. A alternativa era uma cópia da URL em cada uma, e a cópia esquecida seria
 * a que continua pedindo `/api/assets/{sha}` no dia em que a rota mudar.
 *
 * ## Por que `digestsDeResultados` existe do lado do cliente
 *
 * O servidor deriva a mesma coisa em `delphi_app/tools/midias.py`, e é ele quem
 * GRAVA — a lista do turno vem de lá, e é ela que a auditoria usa. Esta função
 * serve o caso que ainda não foi gravado: **enquanto a resposta está sendo
 * transmitida**, não existe turno nenhum no banco, e as imagens precisam
 * aparecer junto com o texto e não depois de um F5.
 *
 * A duplicação é deliberada e o contrato é o mesmo campo (`medias[].sha256`), o
 * mesmo que os dois lados leem. Se ele mudar, o teste que fixa o formato de fio
 * quebra do lado do Python — que é onde a decisão mora.
 */

/** A URL dos bytes. `ETag` e `immutable` vêm da rota; o navegador cuida do resto. */
export const bytesDoAtivo = (sha: string) =>
  `/api/assets/${encodeURIComponent(sha)}/bytes`;

/** Uma mídia como `present_property` a devolve. `sha256` só existe quando há ativo. */
type MidiaApresentada = { sha256?: unknown };

/**
 * Os digests que uma lista de RESULTADOS de ferramenta mostrou, sem repetição.
 *
 * Tolera qualquer forma. O resultado de uma ferramenta chega pela rede, pode ser
 * `{"error": …}`, e uma tela que estourasse aqui perderia a resposta inteira que
 * já está desenhada por causa de um campo acessório.
 *
 * A ordem é a que o modelo PEDIU — `orders: [2, 1]` mostra a planta antes da
 * fachada, e a bolha desenha nessa ordem.
 */
export function digestsDeResultados(resultados: unknown[]): string[] {
  const vistos = new Set<string>();
  const saida: string[] = [];

  for (const resultado of resultados) {
    if (typeof resultado !== "object" || resultado === null) continue;
    const midias = (resultado as { medias?: unknown }).medias;
    if (!Array.isArray(midias)) continue;

    for (const midia of midias as MidiaApresentada[]) {
      if (typeof midia !== "object" || midia === null) continue;
      const sha = midia.sha256;
      // String não vazia, e só. `undefined` é o caso NORMAL — mídia sem ativo
      // correspondente — e deixá-lo passar faria a tela pedir os bytes de um
      // ativo chamado "undefined".
      if (typeof sha === "string" && sha.length > 0 && !vistos.has(sha)) {
        vistos.add(sha);
        saida.push(sha);
      }
    }
  }
  return saida;
}
