import { useCallback, useRef, useState } from "react";
import { convocarJuri, type AssentoDoJuri, type EventoDoJuri } from "./api";

/**
 * O estado de uma deliberação, acumulado dos eventos do stream.
 *
 * ## Por que o estado do assento tem QUATRO valores e não três
 *
 * `aguardando`, `deliberando`, `respondeu`, `absteve`. A abstenção é separada de
 * "respondeu" porque falha de provedor **não é veredito**: contá-la como empate
 * empurraria o resultado para o meio e esconderia quantos jurados de fato
 * julgaram. É a mesma distinção que `JudgeReply.abstained` faz no servidor, e
 * ela precisa sobreviver até o pixel — um assento cinza-claro "sem resposta" e
 * um assento que votou empate são coisas diferentes na tela.
 *
 * ## As duas ordens de um jurado ficam separadas
 *
 * Cada assento guarda o vencedor de `ab` e de `ba`. Quando eles discordam, o
 * jurado foi **inconsistente sob troca de posição** — deu vereditos opostos
 * vendo o mesmo conteúdo em outra ordem. Fundir os dois num só campo apagaria
 * exatamente o defeito que o swap existe para revelar.
 */

export type EstadoDoAssento =
  "aguardando" | "deliberando" | "respondeu" | "absteve";

export type Assento = {
  juror: string;
  label: string;
  provider: string;
  model: string | null;
  family: string | null;
  local: boolean;
  estado: EstadoDoAssento;
  /** O vencedor que o jurado apontou em cada ordem de apresentação. */
  votos: { ab?: string | null; ba?: string | null };
  rationale: string | null;
  erro: string | null;
};

export type Painel = {
  holds: boolean;
  reason: string | null;
  requests: number;
  rubric: string;
};

export type Veredito = Extract<EventoDoJuri, { type: "verdict" }>;

/**
 * O jurado discordou de si mesmo entre as duas ordens?
 *
 * `undefined` enquanto falta uma das ordens — e isso não é o mesmo que "foi
 * consistente". Um assento com uma ordem só não sustenta a afirmação, e a tela
 * precisa poder ficar calada em vez de dar um selo verde antes da hora.
 */
export function inconsistente(a: Assento): boolean | undefined {
  const { ab, ba } = a.votos;
  if (!ab || !ba) return undefined;
  // Comparação direta: os dois lados já chegam no espaço dos modelos e no mesmo
  // vocabulário (`a`, `b`, `empate`), normalizados pelo servidor. Normalizar de
  // novo aqui seria a terceira cópia da mesma regra.
  return ab !== ba;
}

/**
 * A REGRA DE DESINVERSÃO NÃO MORA AQUI, e isso é deliberado.
 *
 * Na ordem `ba` as respostas são apresentadas trocadas, então um juiz que diz
 * "A" está dizendo que o modelo B ganhou. A tradução é `unswap`, em
 * `delphi/protocols/pairwise.py`, e o stream já entrega `winner_model` pronto.
 *
 * Escrever a conta aqui seria uma linha — e poria a regra em duas linguagens.
 * Com o sinal trocado numa delas, TODO jurado consistente pareceria
 * inconsistente e vice-versa: não há erro, não há teste vermelho, sai um viés de
 * posição perfeito com números plausíveis. Há teste no servidor guardando isto.
 */

export function useJuri() {
  const [assentos, setAssentos] = useState<Assento[]>([]);
  const [painel, setPainel] = useState<Painel | null>(null);
  const [veredito, setVeredito] = useState<Veredito | null>(null);
  const [deliberando, setDeliberando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const cancelado = useRef(false);

  const limpar = useCallback(() => {
    setAssentos([]);
    setPainel(null);
    setVeredito(null);
    setErro(null);
  }, []);

  const patch = useCallback(
    (juror: string, fn: (a: Assento) => Assento) =>
      setAssentos((atual) => atual.map((a) => (a.juror === juror ? fn(a) : a))),
    []
  );

  const convocar = useCallback(
    async (body: {
      message: string;
      responses: Record<string, string>;
      jurors: AssentoDoJuri[];
      candidates?: AssentoDoJuri[];
    }) => {
      limpar();
      cancelado.current = false;
      setDeliberando(true);
      try {
        await convocarJuri(body, (e) => {
          if (cancelado.current) return;
          switch (e.type) {
            case "panel":
              setPainel({
                holds: e.holds,
                reason: e.reason,
                requests: e.requests,
                rubric: e.rubric,
              });
              setAssentos(
                e.seats.map((s) => ({
                  ...s,
                  estado: "aguardando" as const,
                  votos: {},
                  rationale: null,
                  erro: null,
                }))
              );
              break;
            case "asked":
              patch(e.juror, (a) => ({ ...a, estado: "deliberando" }));
              break;
            case "replied":
              patch(e.juror, (a) => {
                const ordem = e.order === "ba" ? "ba" : "ab";
                const votos = {
                  ...a.votos,
                  // `winner_model` já vem desinvertido do servidor. Ver a nota
                  // acima sobre por que a conta não é feita aqui.
                  [ordem]: e.winner_model,
                };
                // O assento só sai de `deliberando` quando as DUAS ordens
                // chegaram. Marcar no primeiro veredito acenderia o assento
                // antes de o swap ter sido perguntado, e a inconsistência
                // apareceria depois, contradizendo o que a tela já afirmou.
                const completo =
                  votos.ab !== undefined && votos.ba !== undefined;
                const houveErro = e.error !== null || a.erro !== null;
                return {
                  ...a,
                  votos,
                  rationale: e.rationale ?? a.rationale,
                  erro: e.error ?? a.erro,
                  estado: !completo
                    ? "deliberando"
                    : houveErro
                      ? "absteve"
                      : "respondeu",
                };
              });
              break;
            case "verdict":
              setVeredito(e);
              break;
            case "error":
              setErro(e.error);
              break;
          }
        });
      } catch (e) {
        setErro((e as Error).message);
      } finally {
        setDeliberando(false);
      }
    },
    [limpar, patch]
  );

  /** Desiste da deliberação. Os eventos que ainda chegarem são ignorados. */
  const desistir = useCallback(() => {
    cancelado.current = true;
    setDeliberando(false);
  }, []);

  return {
    assentos,
    painel,
    veredito,
    deliberando,
    erro,
    convocar,
    desistir,
    limpar,
  };
}
