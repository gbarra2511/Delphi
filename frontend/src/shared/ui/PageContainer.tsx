import type { ReactNode } from "react";

/**
 * A régua lateral e vertical de toda página que rola.
 *
 * Existe para matar um antipadrão que este código tinha: a constante
 * `RAIL = "px-4 sm:px-6 lg:px-8"` passada como prop `rail` para cinco
 * componentes. Isso é uma primitiva de layout viajando como dado — o sintoma
 * exato de que o componente de layout não existia. Agora a régua muda em um
 * arquivo.
 *
 * O `space-y-6` é a única fonte de espaçamento vertical entre blocos de uma
 * página. Empilhar `mt-*` avulso dentro dela é o que faz a distância entre
 * seções variar de tela para tela.
 */
/**
 * A régua lateral, para as telas que NÃO são um `PageContainer`.
 *
 * São duas na aplicação: a arena, que é uma coluna de altura fixa com um
 * scroller próprio e uma barra de composição colada embaixo; e a fila de
 * anotação, que é tela de foco. Nenhuma das duas rola como página, então
 * envolver em `PageContainer` quebraria o layout — mas a régua tem de ser a
 * mesma, senão o conteúdo salta ao trocar de aba.
 *
 * Importar esta constante é diferente de recebê-la como prop: a dependência
 * fica explícita no arquivo que a usa, em vez de viajar pela árvore.
 */
export const RAIL = "px-4 sm:px-6 lg:px-8";

/**
 * `narrow` para formulário, `prose` para leitura, `wide` para painel.
 *
 * Os nomes dizem o USO, não o tamanho: `md` não informava nada sobre quando
 * escolhê-lo, e a tela seguinte chutava.
 */
const larguras = {
  narrow: "max-w-2xl",
  prose: "max-w-3xl",
  wide: "max-w-6xl",
  full: "max-w-none",
};

export function PageContainer({
  children,
  maxWidth = "prose",
  className = "",
}: {
  children: ReactNode;
  maxWidth?: keyof typeof larguras;
  className?: string;
}) {
  return (
    // `flex-1 min-h-0 overflow-y-auto` porque o shell é uma coluna de altura
    // fixa com UM scroller interno — a arena não rola a página. Sem o
    // `min-h-0` o filho estica e o scroll vai parar no body.
    <div
      className={`flex-1 min-h-0 overflow-y-auto scrollbar-thin ${className}`.trim()}
    >
      <div
        className={`mx-auto w-full min-w-0 ${larguras[maxWidth]} space-y-6 px-4 py-8 sm:px-6 lg:px-8`}
      >
        {children}
      </div>
    </div>
  );
}

export default PageContainer;
