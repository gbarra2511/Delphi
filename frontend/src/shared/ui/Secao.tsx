import type { ReactNode } from "react";

/**
 * Um bloco de conteúdo agrupado por um título — sem virar cartão.
 *
 * Existe por causa de um sintoma concreto: a tela de relatório tinha **oito
 * `DataCard` empilhados**. Quando tudo é cartão, nada está elevado — a página
 * vira uma pilha de retângulos brancos sobre fundo branco, com a mesma sombra
 * e a mesma borda, e o olho não tem onde pousar.
 *
 * A regra que separa os dois:
 *
 * - **`DataCard`** para o que é OBJETO — uma rodada na lista, um assento de
 *   modelo, um provedor. Coisas que se pode contar, clicar, remover.
 * - **`Secao`** para o que é AGRUPAMENTO — "saúde do juiz", "calibração
 *   humana". Não são objetos; são recortes do mesmo relatório.
 *
 * O agrupamento é feito por tipografia e por um filete, que é o suficiente:
 * espaço e um título já separam, e a borda do cartão em volta disso é a
 * segunda vez que a mesma informação é dada.
 */
export function Secao({
  titulo,
  descricao,
  acao,
  children,
  className = "",
}: {
  titulo: ReactNode;
  /** Uma linha dizendo o que o bloco mede, quando o título não basta. */
  descricao?: ReactNode;
  acao?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`space-y-4 ${className}`.trim()}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-default pb-2.5">
        <h2 className="text-base font-semibold tracking-tight text-primary">
          {titulo}
        </h2>
        {acao && <div className="flex-none">{acao}</div>}
      </div>

      {descricao && (
        <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
          {descricao}
        </p>
      )}

      {children}
    </section>
  );
}

export default Secao;
