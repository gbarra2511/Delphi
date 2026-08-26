import { DelphiMark } from "../../../shared/ui";
import { TAMANHOS_DA_MARCA } from "../dados";

/**
 * A folha de marca: a mesma marca em quatro tamanhos e nos dois fundos.
 *
 * Ela existe na página inicial e não num PDF de manual porque é aqui que a
 * afirmação pode ser CONFERIDA: se a silhueta sobrevive a 16px e se inverte sem
 * perder nada, você vê. Num manual, é uma promessa.
 *
 * O menor tamanho é o do favicon, de propósito — 16 pixels é o único teste
 * que importa para uma marca de produto local.
 */
export function FolhaDaMarca() {
  return (
    <section
      id="marca"
      className="grid gap-7 rounded-lg border border-default px-fluid-md py-fluid-lg"
    >
      <div className="grid max-w-[62ch] gap-2.5">
        <span className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
          a marca
        </span>
        <h2 className="font-heading text-section font-semibold text-primary">
          Um conclave, e a medida em que ele converge.
        </h2>
        <p className="text-sm leading-relaxed text-secondary">
          Assentos num arco, e abaixo deles uma estimativa pontual com a barra
          de erro atravessada. Uma cor plana só, para que preto e branco sejam o
          mesmo desenho, e a silhueta se mantenha em 16 pixels.
        </p>
      </div>

      <div className="flex flex-wrap gap-4">
        <div className="flex min-w-0 flex-[1_1_18.75rem] items-end justify-center gap-7 rounded-lg border border-default bg-card px-5 py-8 shadow-sm">
          {TAMANHOS_DA_MARCA.map((t) => (
            <DelphiMark key={t} size={t} className="text-primary" />
          ))}
        </div>

        {/*
          As duas superfícies, lado a lado. `bg-white` e `bg-ink-600` são as
          PRIMITIVAS, não os tokens semânticos — de propósito: a folha demonstra
          a marca sobre branco e sobre tinta em absoluto, e um token que inverte
          com o tema mostraria o mesmo par duas vezes.
        */}
        <div className="flex min-w-0 flex-[1_1_18.75rem] overflow-hidden rounded-lg border border-default">
          <div className="grid flex-1 content-center justify-items-center gap-3 bg-white px-3 py-7">
            <DelphiMark size={58} className="text-ink-600" />
            <span className="mono text-[0.69rem] text-ink-600/60">
              tinta sobre branco
            </span>
          </div>
          <div className="grid flex-1 content-center justify-items-center gap-3 bg-ink-600 px-3 py-7">
            <DelphiMark size={58} className="text-white" />
            <span className="mono text-[0.69rem] text-white/70">
              branco sobre tinta
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}

export default FolhaDaMarca;
