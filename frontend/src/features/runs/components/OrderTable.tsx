import { contagem, percentual } from "../../../shared/lib/format";

/**
 * A auditoria do swap: para onde foram os pares julgados nas duas ordens.
 *
 * Sem isto, "taxa de inconsistência: 12%" é um número que ninguém consegue
 * conferir. Com isto, dá para ver de onde os 12% saíram — e, mais importante,
 * distinguir um juiz que **contradiz** (ordem AB diz A, ordem BA diz B) de um
 * que **hesita** (uma ordem empata, a outra decide). São patologias
 * diferentes: a primeira é viés de posição, a segunda é rubrica ambígua.
 *
 * Note que não desenhamos uma matriz 3×3 cheia. O relatório agrega os quatro
 * cruzamentos com empate num único `n_mixed`, e inventar células separadas a
 * partir dele seria mostrar uma decomposição que o dado não tem.
 */

export type Ordens = {
  n_aa: number;
  n_bb: number;
  n_ab: number;
  n_ba: number;
  n_ee: number;
  n_mixed: number;
};

type Categoria = {
  chave: keyof Ordens;
  rotulo: string;
  leitura: string;
  grupo: "acordo" | "contradicao" | "misto";
};

const CATEGORIAS: Categoria[] = [
  {
    chave: "n_aa",
    rotulo: "Acordo em A",
    leitura: "as duas ordens deram A",
    grupo: "acordo",
  },
  {
    chave: "n_bb",
    rotulo: "Acordo em B",
    leitura: "as duas ordens deram B",
    grupo: "acordo",
  },
  {
    chave: "n_ee",
    rotulo: "Acordo em empate",
    leitura: "as duas ordens empataram",
    grupo: "acordo",
  },
  {
    chave: "n_ab",
    rotulo: "Contradição A→B",
    leitura: "a ordem AB deu A; a BA, B",
    grupo: "contradicao",
  },
  {
    chave: "n_ba",
    rotulo: "Contradição B→A",
    leitura: "a ordem AB deu B; a BA, A",
    grupo: "contradicao",
  },
  {
    chave: "n_mixed",
    rotulo: "Misto",
    leitura: "uma ordem empatou, a outra decidiu",
    grupo: "misto",
  },
];

/** Preenchimento por grupo — acordo é dado, o resto é instrumento degradado. */
const PREENCHIMENTO: Record<Categoria["grupo"], string> = {
  acordo: "bg-gray-900 dark:bg-gray-100",
  contradicao: "bg-yellow-500 dark:bg-yellow-400",
  misto: "bg-gray-300 dark:bg-dark-border",
};

export function OrderTable({ ordens }: { ordens: Ordens }) {
  const total =
    ordens.n_aa +
    ordens.n_bb +
    ordens.n_ee +
    ordens.n_ab +
    ordens.n_ba +
    ordens.n_mixed;

  if (total === 0) {
    return (
      <p className="text-sm text-gray-500 dark:text-gray-400">
        Nenhum par foi julgado nas duas ordens — sem swap não há o que auditar.
      </p>
    );
  }

  const porGrupo = {
    acordo: ordens.n_aa + ordens.n_bb + ordens.n_ee,
    contradicao: ordens.n_ab + ordens.n_ba,
    misto: ordens.n_mixed,
  };

  return (
    <div className="space-y-4">
      {/* Barra empilhada: a proporção antes do detalhe. */}
      <div
        role="img"
        aria-label={`De ${total} pares: ${porGrupo.acordo} em acordo, ${porGrupo.contradicao} em contradição, ${porGrupo.misto} mistos.`}
        className="flex h-3 w-full overflow-hidden rounded-full bg-gray-100 dark:bg-dark-hover"
      >
        {(["acordo", "contradicao", "misto"] as const).map((grupo) =>
          porGrupo[grupo] > 0 ? (
            <div
              key={grupo}
              className={PREENCHIMENTO[grupo]}
              style={{ width: `${(porGrupo[grupo] / total) * 100}%` }}
            />
          ) : null
        )}
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[26rem] text-sm">
          <thead>
            <tr className="border-b border-gray-200 text-left dark:border-dark-border">
              <th className="pb-2 pr-4 text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">
                Categoria
              </th>
              <th className="pb-2 pr-4 text-right text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">
                Pares
              </th>
              <th className="pb-2 text-right text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">
                Fração
              </th>
            </tr>
          </thead>
          <tbody>
            {CATEGORIAS.map((c) => {
              const n = ordens[c.chave];
              return (
                <tr
                  key={c.chave}
                  className="border-b border-gray-100 last:border-b-0 dark:border-dark-border/50"
                >
                  <td className="py-2 pr-4">
                    <span className="flex items-center gap-2">
                      <span
                        className={`h-2 w-2 flex-none rounded-full ${PREENCHIMENTO[c.grupo]}`}
                        aria-hidden="true"
                      />
                      <span className="min-w-0">
                        <span className="block font-medium text-gray-900 dark:text-gray-100">
                          {c.rotulo}
                        </span>
                        <span className="block text-xs text-gray-500 dark:text-gray-400">
                          {c.leitura}
                        </span>
                      </span>
                    </span>
                  </td>
                  <td className="py-2 pr-4 text-right font-mono tabular-nums text-gray-900 dark:text-gray-100">
                    {contagem(n)}
                  </td>
                  <td className="py-2 text-right font-mono tabular-nums text-gray-500 dark:text-gray-400">
                    {percentual(n / total, total)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default OrderTable;
