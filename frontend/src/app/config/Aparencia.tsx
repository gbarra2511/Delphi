import { DataCard, SegmentedControl } from "../../shared/ui";
import { useTema } from "../../shared/lib/tema";
import { useIdioma } from "../../shared/i18n";

/**
 * Tema e idioma, em Configuração.
 *
 * Os dois controles existiam só na tela de ENTRADA, e isso é um problema de
 * alcance: a entrada é uma porta, e quem entrou não volta para ela — a única
 * forma de trocar o tema era abrir `/` de novo. Preferência que exige sair da
 * aplicação para mudar é preferência escondida.
 *
 * ## Por que aqui e não numa barra de topo
 *
 * Um seletor de tema no chrome fica visível em toda tela, e é ruído permanente
 * em troca de uma ação que se faz uma vez. Configuração é onde já mora tudo que
 * se ajusta uma vez e raramente se revisita — modelos, juiz, ferramentas — e o
 * tema pertence à mesma categoria.
 *
 * ## Segmentado e não interruptor
 *
 * Um interruptor de tema obriga a saber qual estado é "ligado". Dois segmentos
 * com o nome de cada tema mostram o que existe e o que está valendo, sem que a
 * pessoa tenha de inferir a convenção. Mesma coisa no idioma: `EN` e `PT` lado a
 * lado, com o atual marcado — diferente do botão da entrada, que mostra o
 * DESTINO porque lá é um botão só.
 */
export function Aparencia() {
  const { escuro, definir: definirTema } = useTema();
  const { idioma, definir: definirIdioma, t } = useIdioma();

  return (
    <DataCard padding="lg" className="space-y-4">
      <div className="space-y-1">
        <h3 className="text-base font-semibold text-primary">
          {t.aparencia.titulo}
        </h3>
        <p className="max-w-[58ch] text-sm leading-relaxed text-secondary">
          {t.aparencia.descricao}
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="min-w-0 space-y-2">
          <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
            {t.aparencia.tema}
          </p>
          <SegmentedControl
            ariaLabel={t.aparencia.tema}
            value={escuro ? "escuro" : "claro"}
            onChange={(v) => definirTema(v === "escuro" ? "escuro" : "claro")}
            options={[
              { value: "escuro", label: t.aparencia.temaEscuro },
              { value: "claro", label: t.aparencia.temaClaro },
            ]}
          />
          <p className="max-w-[46ch] text-xs leading-relaxed text-tertiary">
            {t.aparencia.temaNota}
          </p>
        </div>

        <div className="min-w-0 space-y-2">
          <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
            {t.aparencia.idioma}
          </p>
          <SegmentedControl
            ariaLabel={t.aparencia.idioma}
            value={idioma}
            onChange={(v) => definirIdioma(v === "pt" ? "pt" : "en")}
            options={[
              { value: "en", label: "English" },
              { value: "pt", label: "Português" },
            ]}
          />
          {/*
            A ressalva é o que evita a próxima dúvida: a pessoa troca para
            português, vê `delphi analyze` em inglês e acha que a tradução está
            incompleta. Não está — comando é identificador, e identificador
            traduzido não roda.
          */}
          <p className="max-w-[46ch] text-xs leading-relaxed text-tertiary">
            {t.aparencia.idiomaNota}
          </p>
        </div>
      </div>
    </DataCard>
  );
}

export default Aparencia;
