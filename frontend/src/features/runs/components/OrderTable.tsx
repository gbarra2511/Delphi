import { contagem, percentual } from "../../../shared/lib/format";
import { useT, type Dicionario } from "../../../shared/i18n";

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

function categorias(t: Dicionario): Categoria[] {
  const c = t.runs.categorias;
  return [
    {
      chave: "n_aa",
      rotulo: c.aa.rotulo,
      leitura: c.aa.leitura,
      grupo: "acordo",
    },
    {
      chave: "n_bb",
      rotulo: c.bb.rotulo,
      leitura: c.bb.leitura,
      grupo: "acordo",
    },
    {
      chave: "n_ee",
      rotulo: c.ee.rotulo,
      leitura: c.ee.leitura,
      grupo: "acordo",
    },
    {
      chave: "n_ab",
      rotulo: c.ab.rotulo,
      leitura: c.ab.leitura,
      grupo: "contradicao",
    },
    {
      chave: "n_ba",
      rotulo: c.ba.rotulo,
      leitura: c.ba.leitura,
      grupo: "contradicao",
    },
    {
      chave: "n_mixed",
      rotulo: c.mixed.rotulo,
      leitura: c.mixed.leitura,
      grupo: "misto",
    },
  ];
}

/** Preenchimento por grupo — acordo é dado, o resto é instrumento degradado. */
const PREENCHIMENTO: Record<Categoria["grupo"], string> = {
  acordo: "bg-action",
  contradicao: "bg-yellow-500 dark:bg-yellow-400",
  misto: "bg-inconclusive-border",
};

export function OrderTable({ ordens }: { ordens: Ordens }) {
  const t = useT();
  const CATEGORIAS = categorias(t);
  const total =
    ordens.n_aa +
    ordens.n_bb +
    ordens.n_ee +
    ordens.n_ab +
    ordens.n_ba +
    ordens.n_mixed;

  if (total === 0) {
    return <p className="text-sm text-secondary">{t.runs.semAuditoria}</p>;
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
        aria-label={t.runs.resumoAuditoria(
          contagem(total),
          contagem(porGrupo.acordo),
          contagem(porGrupo.contradicao),
          contagem(porGrupo.misto)
        )}
        className="flex h-3 w-full overflow-hidden rounded-full bg-sunken"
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
            <tr className="border-b border-default text-left">
              <th className="pb-2 pr-4 text-xs font-semibold uppercase tracking-wide text-secondary">
                {t.runs.categoria}
              </th>
              <th className="pb-2 pr-4 text-right text-xs font-semibold uppercase tracking-wide text-secondary">
                {t.runs.pares}
              </th>
              <th className="pb-2 text-right text-xs font-semibold uppercase tracking-wide text-secondary">
                {t.runs.proporcao}
              </th>
            </tr>
          </thead>
          <tbody>
            {CATEGORIAS.map((c) => {
              const n = ordens[c.chave];
              return (
                <tr
                  key={c.chave}
                  className="border-b border-subtle last:border-b-0"
                >
                  <td className="py-2 pr-4">
                    <span className="flex items-center gap-2">
                      <span
                        className={`h-2 w-2 flex-none rounded-full ${PREENCHIMENTO[c.grupo]}`}
                        aria-hidden="true"
                      />
                      <span className="min-w-0">
                        <span className="block font-medium text-primary">
                          {c.rotulo}
                        </span>
                        <span className="block text-xs text-secondary">
                          {c.leitura}
                        </span>
                      </span>
                    </span>
                  </td>
                  <td className="py-2 pr-4 text-right font-mono tabular-nums text-primary">
                    {contagem(n)}
                  </td>
                  <td className="py-2 text-right font-mono tabular-nums text-secondary">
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
