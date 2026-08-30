import type { Rota, Turno } from "./useRelay";

/**
 * A regra do limiar, do lado do cliente — e por que ela mora num arquivo só.
 *
 * **Esta é a mesma regra de `routing/live.py:redecidir`.** O docstring de
 * `live.py` chama isso de requisito, e a razão é forte: `SlmConfidencePolicy`
 * varre o orçamento de escalação sobre um run congelado, o roteador ao vivo
 * decide um turno agora, e a tela reconta turnos já decididos. Se os três
 * discordarem, a curva medida deixa de descrever o que a pessoa viu acontecer.
 *
 * Existe como módulo próprio porque tem DOIS leitores no mesmo lugar — a frase
 * embaixo da conversa e a fita no topo dela —, e a alternativa era a `RelayPage`
 * exportar a função para o próprio filho importar de volta. Um ciclo de
 * importação para uma comparação de dois termos.
 */

/**
 * O que ESTE limiar faria com uma nota já registrada. Não chama nada.
 *
 * `confidence === null` escala, e não é o mesmo que confiança zero: o juiz não
 * produziu rótulo utilizável, e escalar por precaução é a política declarada em
 * `Decisao`. Zero é "a resposta é ruim"; ausência é "não se sabe" — e os dois
 * têm conserto diferente.
 */
export function escalariaNoLimiar(rota: Rota, limiar: number): boolean {
  return rota.confidence === null || rota.confidence < limiar;
}

/** Um turno que já tem decisão. Os que ainda correm não entram em conta. */
export type TurnoDecidido = Turno & { rota: Rota };

export function turnosDecididos(turnos: Turno[]): TurnoDecidido[] {
  return turnos.filter((t): t is TurnoDecidido => Boolean(t.rota));
}

/**
 * A conta da conversa no limiar atual, e se ela ainda descreve o que aconteceu.
 *
 * `simulado` não pergunta se o controle foi movido — pergunta se mover mudou
 * algum destino. Um limiar deslocado que não vira nenhum turno deixa a frase
 * verdadeira sobre o passado, e carimbá-la de simulação ali ensinaria a pessoa a
 * ignorar o carimbo justamente quando ele passa a importar.
 */
export function contarNoLimiar(turnos: Turno[], limiar: number) {
  const decididos = turnosDecididos(turnos);
  const remoto = decididos.filter((t) =>
    escalariaNoLimiar(t.rota, limiar)
  ).length;
  return {
    total: decididos.length,
    remoto,
    local: decididos.length - remoto,
    simulado: decididos.some(
      (t) => escalariaNoLimiar(t.rota, limiar) !== t.rota.escalate
    ),
  };
}
