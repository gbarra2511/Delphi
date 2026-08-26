import { Link } from "react-router-dom";
import { ActionButton, ChevronRightIcon, DelphiMark } from "../../../shared/ui";
import { TEXTOS, type Idioma } from "../textos";

/**
 * A linha de controle: marca, idioma, tema, entrar.
 *
 * **Não é uma barra de navegação.** A versão anterior tinha âncoras de seção,
 * `localhost:8000` e quatro links — mobília de página de marketing numa tela
 * que tem uma coisa só para oferecer. Aqui sobrou o que se pode FAZER: trocar
 * idioma, trocar tema, entrar.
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
    <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
      <div className="flex items-center gap-2.5 text-primary">
        <DelphiMark size={22} />
        <span className="font-heading text-[0.97rem] font-semibold tracking-tight">
          Delphi
        </span>
      </div>

      <div className="flex items-center gap-1.5">
        {/*
          O rótulo do botão é o idioma de DESTINO, não o atual.

          Um botão que mostra o estado corrente ("EN" quando já está em inglês)
          faz metade das pessoas clicar achando que vai mudar PARA inglês.
          Mostrar o destino é o que torna o clique previsível.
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
    </div>
  );
}

export default Controles;
