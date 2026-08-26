import { ActionButton } from "../../../shared/ui";
import { TEXTOS } from "../textos";
import type { Idioma } from "../../../shared/i18n";

/**
 * Idioma e tema, no alto e à direita. Nada mais.
 *
 * **O Entrar saiu daqui e desceu.** Ele estava no canto de cima, junto com os
 * dois seletores, e isso punha a ação principal da tela no lugar de menor peso
 * visual — acima da marca, acima da tese, num canto que o olho usa para
 * controles de janela. Agora ele fica depois dos jurados, onde a leitura
 * termina: quem chegou até ali sabe o que a plataforma faz e a decisão de
 * entrar passou a ser informada. Ver `Acoes`.
 *
 * O que sobra aqui é preferência, não destino. Idioma e tema mudam COMO a tela
 * se lê, e por isso pertencem à borda: são ajustes do instrumento, não passos do
 * caminho.
 *
 * **A marca pequena que ficava aqui também saiu.** O logo está no centro da
 * tela, e "Delphi" duas vezes na mesma dobra é a mesma informação dita duas
 * vezes — a segunda enfraquece a primeira.
 */
export function Controles({
  idioma,
  aoTrocarIdioma,
  escuro,
  aoTrocarTema,
}: {
  idioma: Idioma;
  aoTrocarIdioma: () => void;
  escuro: boolean;
  aoTrocarTema: () => void;
}) {
  const t = TEXTOS[idioma];

  return (
    <div className="flex items-center justify-end gap-1.5">
      {/*
        O rótulo do botão é o idioma de DESTINO, não o atual.

        Um botão que mostra "EN" estando em inglês faz metade das pessoas clicar
        achando que vai mudar PARA inglês. Mostrar o destino é o que torna o
        clique previsível.
      */}
      <ActionButton
        variant="ghost"
        size="sm"
        onClick={aoTrocarIdioma}
        title={t.idiomaTitulo}
      >
        {t.idioma}
      </ActionButton>
      <ActionButton variant="ghost" size="sm" onClick={aoTrocarTema}>
        {t.tema(escuro)}
      </ActionButton>
    </div>
  );
}

export default Controles;
