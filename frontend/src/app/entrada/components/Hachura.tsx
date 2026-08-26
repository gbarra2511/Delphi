/**
 * O filete hachurado que separa as seções.
 *
 * Diagonais a 45° em vez de uma linha: uma linha reta seria mais uma borda numa
 * página que já tem bordas em toda seção, e sumiria. A hachura lê como corte —
 * a marca de "aqui muda de assunto" — sem gastar espaço nem peso.
 *
 * Os `2px 6px` do gradiente são a ESPECIFICAÇÃO do padrão (largura do traço e
 * do vão), não um degrau de espaçamento. O teste de pixel isenta linhas com
 * `gradient(` justamente por isso.
 */
export function Hachura() {
  return (
    <div
      aria-hidden="true"
      className="mx-fluid-md h-2.5"
      style={{
        backgroundImage:
          "repeating-linear-gradient(135deg, var(--border-default) 0 1px, transparent 1px 7px)",
      }}
    />
  );
}

export default Hachura;
