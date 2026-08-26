import { DelphiMark } from "../../../shared/ui";
import type { TEXTOS } from "../textos";

/**
 * O rodapé: autoria, ano, e uma linha dizendo o que a coisa é.
 *
 * A linha da direita não é slogan — é uma ressalva. "Instrumento de medição, não
 * um ranking" é a diferença entre o que esta plataforma faz e o que quase toda
 * página com modelos lado a lado faz, e ela cabe no rodapé porque é onde alguém
 * que rolou até o fim está pronto para lê-la.
 *
 * Um fio em cima e nada mais. O rodapé é o fim do campo de pontos, e o campo já
 * está desenhando o fim — encher isto de links faria a página terminar duas
 * vezes.
 */
export function Rodape({ t }: { t: (typeof TEXTOS)[keyof typeof TEXTOS] }) {
  return (
    <footer className="flex flex-wrap items-center justify-between gap-x-fluid-sm gap-y-2 border-t border-subtle pt-fluid-sm">
      <span className="flex items-center gap-2.5">
        <DelphiMark size={16} className="text-tertiary" />
        <span className="text-xs text-secondary">{t.autoria}</span>
      </span>
      <span className="mono text-2xs text-tertiary">{t.rodape}</span>
    </footer>
  );
}

export default Rodape;
