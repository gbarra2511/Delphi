import { DelphiMark } from "../../../shared/ui";

/**
 * A marca e a palavra, no centro da tela.
 *
 * O símbolo fica **fora do fluxo**, pendurado à esquerda em `right: 100%`. É
 * deliberado: centrar o conjunto (símbolo + palavra) deixaria a palavra
 * deslocada para a direita, e é a palavra que o olho usa para achar o centro.
 * Assim "Delphi" fica centrado de verdade e o símbolo acompanha.
 *
 * Escala junto com o wordmark (`clamp` em `vw`), então a proporção entre os dois
 * é a mesma a 375px e a 2560px.
 */
export function Lockup() {
  return (
    <div className="relative inline-flex items-center justify-center">
      <DelphiMark
        size="clamp(3.25rem, 6.6vw, 5.5rem)"
        className="absolute right-full mr-fluid-sm text-primary"
      />
      <span className="font-heading text-wordmark font-semibold text-primary">
        Delphi
      </span>
    </div>
  );
}

export default Lockup;
