import { TELAS } from "../dados";
import type { TEXTOS } from "../textos";

/**
 * Os cards das features, e eles carregam o MÉTODO — não o rótulo outra vez.
 *
 * A tentação era repetir a barra lateral com uma frase mais longa. Cada card
 * aqui diz o que a tela **garante** que um script caseiro não garante — a barra
 * de erro contando as duas fontes, a posição trocada, a taxa de escalada lida
 * contra o acaso — e termina no artefato que fica no disco. É outro nível de
 * informação, não o mesmo nível esticado; a linha de dica que a miniatura
 * carregava saiu justamente porque ela era o mesmo nível.
 *
 * ## Sem preenchimento
 *
 * Os cards são só um fio de borda. Fundo opaco aqui apagaria a metade de baixo
 * do campo de pontos, que é exatamente o que se pediu para atravessar a página
 * — seis retângulos sólidos são um muro. Com o fio, a textura passa por baixo e
 * o card continua sendo um card.
 */
export function Features({ t }: { t: (typeof TEXTOS)[keyof typeof TEXTOS] }) {
  return (
    <div className="grid gap-fluid-sm">
      <h2 className="text-center font-heading text-[0.95rem] font-semibold text-secondary">
        {t.telas}
      </h2>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {TELAS.map((tela) => {
          const f = t.features[tela];
          return (
            <div
              key={tela}
              className="grid content-start gap-2 rounded-lg border border-subtle p-4 transition-colors duration-200 hover:border-default"
            >
              <h3 className="font-heading text-[0.95rem] font-semibold text-primary">
                {tela}
              </h3>
              <p className="text-[0.82rem] leading-relaxed text-secondary">
                {f.diz}
              </p>
              {/*
                O artefato em mono e depois de um fio: é o que sobra no disco
                quando a tela fecha, e por isso se lê como saída e não como mais
                uma frase. Numa plataforma cujo argumento é "não acredite sem
                barra de erro", nomear o arquivo é parte do argumento.
              */}
              <p className="mono border-t border-subtle pt-2 text-2xs text-tertiary">
                {f.saida}
              </p>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default Features;
