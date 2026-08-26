import type { Turno } from "../useRelay";
import { taxa } from "../../../shared/lib/format";
import type { Dicionario } from "../../../shared/i18n";

/**
 * A FITA: a sequência de decisões, uma célula por turno.
 *
 * É o elemento de assinatura desta aba, e o motivo é que a alternância — subir
 * ao remoto numa mensagem difícil, voltar ao local na seguinte, sem perder o
 * fio — é a tese inteira do roteamento. Ela existia nos dados desde o começo e
 * não existia na tela: cada turno mostrava a sua decisão, e o PADRÃO entre
 * elas, que é o que se veio ver, tinha que ser montado de cabeça rolando para
 * cima.
 *
 * Duas leis do `DESIGN.md` mandam aqui:
 *
 * - **Forma é identidade.** Local é preenchido, remoto é vazado — a mesma
 *   distinção dos selos A/B. Não é matiz, então sobrevive ao daltonismo, ao
 *   preto e branco e ao slide projetado.
 * - **Cromático é estado epistêmico.** A única cor da fita é o âmbar da
 *   abstenção: um turno que escalou porque o juiz não soube dizer é um turno em
 *   que o instrumento falhou, e isso não pode ler igual a "a resposta era
 *   ruim".
 */

type Celula = {
  turno: Turno;
  /**
   * O que o ROTEADOR decidiu — não necessariamente quem entregou.
   *
   * A distinção importa e não é hipotética: sem credencial remota, um turno
   * que escalou é entregue pelo local. Se a fita lesse a entrega, ela mostraria
   * uma conversa inteira em "local" e a alternância — que é a coisa que ela
   * existe para tornar legível — desapareceria justamente quando o roteador
   * estava trabalhando.
   */
  destino: "local" | "remote" | "pendente";
  /** Decidiu remoto e o remoto não respondeu: o local cobriu. */
  divergiu: boolean;
  /** Mudou de destino em relação ao turno anterior decidido. */
  virou: boolean;
};

function celulas(turnos: Turno[]): Celula[] {
  const saida: Celula[] = [];
  let anterior: "local" | "remote" | null = null;

  for (const turno of turnos) {
    const rota = turno.rota;
    const destino: Celula["destino"] = rota
      ? rota.escalate
        ? "remote"
        : "local"
      : "pendente";
    const divergiu =
      destino === "remote" &&
      turno.entregue !== null &&
      turno.entregue !== "remote";
    const virou =
      destino !== "pendente" && anterior !== null && destino !== anterior;
    if (destino !== "pendente") anterior = destino;
    saida.push({ turno, destino, divergiu, virou });
  }
  return saida;
}

export function RoutingTape({
  turnos,
  aoEscolher,
  t,
}: {
  turnos: Turno[];
  /** Levar até o turno. A fita é um índice, não só um gráfico. */
  aoEscolher: (id: string) => void;
  t: Dicionario;
}) {
  if (turnos.length === 0) return null;

  const lista = celulas(turnos);
  const remotos = lista.filter((c) => c.destino === "remote").length;
  const decididos = lista.filter((c) => c.destino !== "pendente").length;
  const divergentes = lista.filter((c) => c.divergiu).length;
  const viradas = lista.filter((c) => c.virou).length;

  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
      <ol className="flex flex-wrap items-end gap-1">
        {lista.map((c, i) => (
          <li key={c.turno.id}>
            <button
              type="button"
              onClick={() => aoEscolher(c.turno.id)}
              title={rotulo(c, i, t)}
              aria-label={rotulo(c, i, t)}
              className="group flex flex-col items-center gap-1"
            >
              {/*
                O TRAÇO DA VIRADA fica ACIMA da célula, não dentro dela.
                
                Dentro, ele competiria com o preenchimento que carrega o
                destino. Acima, ele lê como o que é: uma marca sobre a
                sequência, apontando onde a mão trocou.
              */}
              <span
                className={`h-1 w-full rounded-full ${
                  c.virou ? "bg-primary" : "bg-transparent"
                }`}
                aria-hidden="true"
              />
              <span
                className={[
                  "block h-6 w-3.5 rounded-sm transition-transform duration-200 group-hover:scale-y-110",
                  c.destino === "remote"
                    ? // Vazado com anel grosso: o selo do modelo B.
                      "border-2 border-[color:var(--text-primary)]"
                    : c.destino === "local"
                      ? "bg-action"
                      : "border border-dashed border-strong",
                  // Âmbar SÓ na abstenção: o instrumento falhou, e isso não é
                  // a mesma coisa que uma resposta ruim.
                  c.turno.rota?.confidence === null && c.destino !== "pendente"
                    ? "ring-2 ring-degraded-dot ring-offset-1 ring-offset-page"
                    : "",
                  // Decidiu remoto, entregou local: a célula fica meio
                  // preenchida. Não é "local" nem "remoto" — é o roteador
                  // tendo escolhido algo que não estava disponível, e apagar
                  // isso faria a fita afirmar uma escalação que não houve.
                  c.divergiu
                    ? "bg-gradient-to-t from-action to-transparent"
                    : "",
                ].join(" ")}
                aria-hidden="true"
              />
            </button>
          </li>
        ))}
      </ol>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-secondary">
        <span>
          <span className="tabular-nums font-medium text-primary">
            {taxa(remotos, decididos)}
          </span>{" "}
          {t.relay.taxaEscalada}
        </span>
        {/*
          O NÚMERO DE VIRADAS é a leitura que a taxa não dá. Três em sete
          escalados pode ser "as três primeiras" — um degrau — ou alternância
          turno a turno, e as duas dizem coisas diferentes sobre o roteador.
        */}
        {divergentes > 0 && (
          <span className="text-degraded-fg" title={t.relay.recuouTooltip}>
            <span className="tabular-nums font-medium">{divergentes}</span>{" "}
            {t.relay.recuou}
          </span>
        )}
        {viradas > 0 && (
          <span title={t.relay.passagemDeBastaoTooltip}>
            <span className="tabular-nums font-medium text-primary">
              {viradas}
            </span>{" "}
            {t.relay.passagemDeBastao(viradas)}
          </span>
        )}
        <span className="mono flex items-center gap-2 text-2xs text-tertiary">
          <span className="inline-flex items-center gap-1">
            <span className="h-3 w-2 rounded-sm bg-action" aria-hidden="true" />
            {t.relay.papelLocal}
          </span>
          <span className="inline-flex items-center gap-1">
            <span
              className="h-3 w-2 rounded-sm border-2 border-[color:var(--text-primary)]"
              aria-hidden="true"
            />
            {t.relay.papelRemoto}
          </span>
        </span>
      </div>
    </div>
  );
}

function rotulo(c: Celula, i: number, t: Dicionario): string {
  const n = t.relay.turnoNumero(i + 1);
  if (c.destino === "pendente") return `${n} — ${t.relay.emExecucao}`;
  const conf =
    c.turno.rota?.confidence === null
      ? t.relay.juizSeAbsteve
      : c.turno.rota
        ? t.relay.confiancaPct(Math.round((c.turno.rota.confidence ?? 0) * 100))
        : "";
  const queda = c.divergiu ? ` · ${t.relay.escalouMasLocalEntregou}` : "";
  const virada = c.virou
    ? c.destino === "remote"
      ? ` · ${t.relay.passouParaRemoto}`
      : ` · ${t.relay.voltouParaLocal}`
    : "";
  const destino =
    c.destino === "local"
      ? t.relay.papelLocal
      : c.destino === "remote"
        ? t.relay.papelRemoto
        : c.destino;
  return `${n} — ${destino}${conf ? `, ${conf}` : ""}${virada}${queda}`;
}

export default RoutingTape;
