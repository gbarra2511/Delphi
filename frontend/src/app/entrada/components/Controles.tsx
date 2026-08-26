import { Link } from "react-router-dom";
import { ActionButton, ChevronRightIcon } from "../../../shared/ui";
import { TEXTOS, type Idioma } from "../textos";

/**
 * Idioma, tema, entrar. Alinhados à direita, e nada mais.
 *
 * **A marca pequena que ficava aqui saiu.** O logo está no centro da tela, e
 * "Delphi" duas vezes na mesma dobra é a mesma informação dita duas vezes — a
 * segunda enfraquece a primeira.
 *
 * Os dois seletores são `ghost` e o Entrar é sólido. Um botão sólido por tela é
 * a regra, e a hierarquia diz o que a tela quer que você faça.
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
      <Link to="/runs">
        <ActionButton size="sm" iconAfter={<ChevronRightIcon size={14} />}>
          {t.entrar}
        </ActionButton>
      </Link>
    </div>
  );
}

export default Controles;
