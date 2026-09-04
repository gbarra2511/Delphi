import { ActionLink, ChevronRightIcon, DocsIcon } from "../../../shared/ui";
import type { TEXTOS } from "../textos";

/**
 * Entrar e o passo a passo, logo abaixo dos jurados.
 *
 * ## Por que aqui e não no canto de cima
 *
 * O Entrar morava junto com os seletores de idioma e tema, no alto à direita.
 * Aquele canto é onde o olho procura controle de janela, não onde ele procura a
 * ação de uma página — e a ação principal ficava com o menor peso visual da
 * tela, acima da marca e acima da tese.
 *
 * Depois dos jurados, a ordem passa a ser um argumento: a marca, a tese que a
 * plataforma sustenta, quem julga e por que o Ollama não pode julgar — e só aí o
 * convite. Quem clica já sabe o que vai encontrar.
 *
 * ## Duas ações, e uma delas não é opcional por acaso
 *
 * `Enter` é sólido e `Guided setup` é contornado. Um botão sólido por tela é a
 * regra desta aplicação, e a hierarquia diz o que a tela quer que você faça.
 * Mas o segundo existe porque o passo a passo estava ESCONDIDO: ele vivia no
 * `README.md` do repositório, e o servidor serve a interface e a API — nenhum
 * `.md`. Quem abria a plataforma recebia sete telas e nenhuma ordem entre elas.
 */
export function Acoes({ t }: { t: (typeof TEXTOS)[keyof typeof TEXTOS] }) {
  return (
    <div className="flex flex-wrap items-center justify-center gap-3">
      {/*
        OS ÍCONES ESTAVAM TROCADOS ENTRE OS DOIS BOTÕES.
        "Configuração guiada" levava a seta e "Entrar" levava o livro — o livro
        é `DocsIcon`, e ele pertence ao passo a passo; a seta é o gesto de
        entrar. Cada botão prometia o destino do outro.

        A POSIÇÃO também segue o sentido: livro ANTES do texto, porque
        classifica o que vem depois; seta DEPOIS, porque aponta para onde se vai.
      */}
      <ActionLink to="/start" size="md" icon={<DocsIcon size={15} />}>
        {t.docs}
      </ActionLink>
      <ActionLink
        to="/runs"
        variant="outline"
        size="md"
        iconAfter={<ChevronRightIcon size={15} />}
      >
        {t.entrar}
      </ActionLink>
    </div>
  );
}

export default Acoes;
