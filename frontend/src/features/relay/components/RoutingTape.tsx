import type { Turno } from "../useRelay";
import { escalariaNoLimiar } from "../redecidir";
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
 *
 * **A fita responde ao limiar.** Cada célula mostra o lado em que o turno cai
 * com o limiar que está no controle agora, e não o lado em que ele caiu quando
 * aconteceu — arrastar o controle reclassifica a conversa inteira à vista, sem
 * chamar nada, porque a nota do juiz de cada turno já está gravada. As células
 * que trocaram de lado por causa disso ganham um ponto embaixo, e a conta em uma
 * frase embaixo da conversa diz, com um selo, que aquilo é simulação.
 */

type Destino = "local" | "remote" | "pendente";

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
  destino: Destino;
  /**
   * O destino no limiar que está no controle AGORA.
   *
   * **É este que a célula desenha, e a escolha é o coração da fita.** O limiar
   * é o único controle da tela, e mexer nele não gasta nada: a nota do juiz de
   * cada turno já está gravada, então reclassificar a conversa inteira é
   * aritmética. Uma fita que ignorasse o controle deixaria a pessoa mover o
   * limiar e não ver nada acontecer — que é o mesmo que não ter o controle.
   */
  agora: Destino;
  /** O controle mudou o lado deste turno. Marcado por FORMA, nunca por cor. */
  mudou: boolean;
  /** Decidiu remoto e o remoto não respondeu: o local cobriu. */
  divergiu: boolean;
  /** Mudou de destino em relação ao turno anterior, na leitura exibida. */
  virou: boolean;
};

function celulas(turnos: Turno[], limiar: number): Celula[] {
  const saida: Celula[] = [];
  let anterior: "local" | "remote" | null = null;

  for (const turno of turnos) {
    const rota = turno.rota;
    const destino: Destino = rota
      ? rota.escalate
        ? "remote"
        : "local"
      : "pendente";
    const agora: Destino = rota
      ? escalariaNoLimiar(rota, limiar)
        ? "remote"
        : "local"
      : "pendente";
    const divergiu =
      destino === "remote" &&
      turno.entregue !== null &&
      turno.entregue !== "remote";
    /*
      A VIRADA SEGUE O QUE ESTÁ DESENHADO, não o que aconteceu.

      O traço em cima da célula existe para marcar onde a mão troca na
      SEQUÊNCIA que se está olhando. Contá-lo sobre as decisões originais
      enquanto as células mostram outra classificação poria o traço entre duas
      células do mesmo tipo — uma marca apontando para uma troca invisível.
    */
    const virou =
      agora !== "pendente" && anterior !== null && agora !== anterior;
    if (agora !== "pendente") anterior = agora;
    saida.push({
      turno,
      destino,
      agora,
      mudou: destino !== "pendente" && agora !== destino,
      divergiu,
      virou,
    });
  }
  return saida;
}

export function RoutingTape({
  turnos,
  limiar,
  aoEscolher,
  t,
}: {
  turnos: Turno[];
  /** O limiar que está no controle. A fita reclassifica por ele, sem gastar. */
  limiar: number;
  /** Levar até o turno. A fita é um índice, não só um gráfico. */
  aoEscolher: (id: string) => void;
  t: Dicionario;
}) {
  if (turnos.length === 0) return null;

  const lista = celulas(turnos, limiar);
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
                  c.virou ? "bg-[color:var(--text-primary)]" : "bg-transparent"
                }`}
                aria-hidden="true"
              />
              <span
                className={[
                  "block h-6 w-3.5 rounded-sm transition-transform duration-200 group-hover:scale-y-110",
                  c.agora === "remote"
                    ? // Vazado com anel grosso: o selo do modelo B.
                      "border-2 border-[color:var(--text-primary)]"
                    : c.agora === "local"
                      ? "bg-action"
                      : "border border-dashed border-strong",
                  // Âmbar SÓ na abstenção: o instrumento falhou, e isso não é
                  // a mesma coisa que uma resposta ruim.
                  c.turno.rota?.confidence === null && c.agora !== "pendente"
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
              {/*
                O PONTO EMBAIXO: esta célula está no lado em que o LIMIAR a põe,
                e não no lado em que ela terminou.

                Acromático, pela lei do `DESIGN.md`: cromático é estado
                epistêmico, e um turno reclassificado não é degradado — é
                hipotético. O que o distingue do traço de virada, que usa a mesma
                tinta, é POSIÇÃO e FORMA: aquele é uma barra em cima e larga como
                a célula, este é um ponto embaixo. Dois canais que sobrevivem ao
                daltonismo e ao slide em preto e branco.

                Foi um filete tracejado antes, e ele sumia: um `border-b` de 1px
                embaixo de uma coluna de células de 24px não se vê a um metro de
                distância, que é a distância de quem olha uma tela de demonstração.
              */}
              <span
                className={`h-1 w-1 rounded-full ${
                  c.mudou ? "bg-[color:var(--text-primary)]" : "bg-transparent"
                }`}
                aria-hidden="true"
              />
            </button>
          </li>
        ))}
      </ol>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-secondary">
        {/*
          A TAXA SAIU DAQUI, e a fita ficou com o que só ela sabe dizer.

          "43% escalado" aparecia nesta linha, de novo na faixa de controle, e
          a conta embaixo da conversa dizia a mesma coisa numa frase. Três
          lugares para o mesmo número, e nenhum deles é a leitura que a fita
          existe para dar: três em sete escalados pode ser "as três primeiras"
          — um degrau — ou alternância turno a turno, e as duas dizem coisas
          diferentes sobre o roteador. Isso é o que as viradas contam, e é o
          que sobrou aqui.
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

/**
 * A dica da célula, e é ela que carrega a distinção que a forma só insinua.
 *
 * O `destino` que se lê é o EXIBIDO (`agora`), porque é o que a célula
 * desenha — dizer "remoto" numa célula preenchida de local seria a dica
 * contradizendo o que está embaixo do cursor. Quando os dois divergem, a
 * cláusula de `celulaSimulada` diz por quê, e diz também que não foi o que
 * aconteceu.
 */
function rotulo(c: Celula, i: number, t: Dicionario): string {
  const n = t.relay.turnoNumero(i + 1);
  if (c.agora === "pendente") return `${n} — ${t.relay.emExecucao}`;
  const conf =
    c.turno.rota?.confidence === null
      ? t.relay.juizSeAbsteve
      : c.turno.rota
        ? t.relay.confiancaPct(Math.round((c.turno.rota.confidence ?? 0) * 100))
        : "";
  const queda = c.divergiu ? ` · ${t.relay.escalouMasLocalEntregou}` : "";
  const virada = c.virou
    ? c.agora === "remote"
      ? ` · ${t.relay.passouParaRemoto}`
      : ` · ${t.relay.voltouParaLocal}`
    : "";
  const simulada = c.mudou
    ? ` · ${t.relay.celulaSimulada(c.agora === "remote")}`
    : "";
  const destino =
    c.agora === "local" ? t.relay.papelLocal : t.relay.papelRemoto;
  return `${n} — ${destino}${conf ? `, ${conf}` : ""}${virada}${queda}${simulada}`;
}

export default RoutingTape;
