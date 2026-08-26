/**
 * A marca do Delphi: um conclave, e a medida em que ele converge.
 *
 * Cinco assentos num arco — o júri de famílias distintas. Abaixo deles uma
 * estimativa pontual com a barra de erro atravessada: o ponto cheio é o número,
 * os dois traços verticais são os limites do intervalo.
 *
 * As duas metades do produto num só desenho, e é por isso que a marca é esta e
 * não uma letra num ladrilho: **quem dá o veredito** (o arco) e **como vários
 * vereditos viram um só, com incerteza** (o intervalo). O `D` que estava aqui
 * antes não dizia nada sobre o que a plataforma faz.
 *
 * ## Uma cor plana, e isso é requisito
 *
 * Tudo sai de `currentColor`. Preto sobre branco e branco sobre tinta são o
 * MESMO desenho — não há segunda cor para inverter errado, nem gradiente que
 * suma no favicon. A silhueta sobrevive a 16px porque o traço é grosso
 * (1,9 de 24) e não há detalhe menor que o ponto.
 *
 * É a mesma lei do `DESIGN.md`: acromático carrega dado. A marca é identidade,
 * e identidade nesta aplicação não gasta matiz.
 */
export function DelphiMark({
  size = 24,
  className = "",
  title,
}: {
  size?: number | string;
  className?: string;
  /**
   * Quando presente, a marca é uma IMAGEM com nome acessível; ausente, ela é
   * decoração e sai da árvore.
   *
   * O padrão é decoração porque no lugar mais comum — ao lado da palavra
   * "Delphi" — o leitor de tela já vai ler o nome, e anunciar "Delphi, imagem,
   * Delphi" é a mesma informação duas vezes.
   */
  title?: string;
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      className={`flex-none ${className}`.trim()}
      role={title ? "img" : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
    >
      {/* Os cinco assentos, em arco. */}
      <circle cx="3.6" cy="13.4" r="1.55" fill="currentColor" />
      <circle cx="6.4" cy="8.6" r="1.55" fill="currentColor" />
      <circle cx="12" cy="6.9" r="1.55" fill="currentColor" />
      <circle cx="17.6" cy="8.6" r="1.55" fill="currentColor" />
      <circle cx="20.4" cy="13.4" r="1.55" fill="currentColor" />
      {/* A barra de erro: o eixo e os dois limites. */}
      <path
        d="M5.5 19h13"
        stroke="currentColor"
        strokeWidth="1.9"
        strokeLinecap="round"
      />
      <path
        d="M5.5 16.9v4.2M18.5 16.9v4.2"
        stroke="currentColor"
        strokeWidth="1.9"
        strokeLinecap="round"
      />
      {/* A estimativa pontual. Maior que os assentos: é a conclusão. */}
      <circle cx="12" cy="19" r="2.5" fill="currentColor" />
    </svg>
  );
}

export default DelphiMark;
