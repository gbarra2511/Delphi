import type { OrbState } from "thinking-orbs";
import type { EstadoEstagio, Estagios } from "../useRelay";
import type { Momento } from "../api";
import { Orbe } from "../../../shared/ui";
import { duracaoMs } from "../../../shared/lib/format";
import type { Dicionario } from "../../../shared/i18n";

/**
 * Os três tempos do turno, enquanto eles acontecem.
 *
 * **Nasceu de um defeito de leitura, não de vontade de enfeitar.** A tela
 * mostrava só resultados: os tokens do local apareciam e, depois de segundos
 * sem nada, o cartão do roteador surgia pronto. O julgamento — que é a coisa
 * que esta aba existe para explicar — era exatamente a parte invisível.
 *
 * A ordem dos passos segue o MOMENTO, e é aí que a trilha ensina o mecanismo
 * sem uma linha de texto: no `depois` o local vem antes do juiz; no `antes` o
 * juiz vem primeiro e o local pode nem correr.
 *
 * É o mesmo desenho do `StageRail` das rodadas — quatro degraus com o
 * alcançado preenchido. Reusar a forma é o que faz as duas telas parecerem o
 * mesmo instrumento.
 */
/**
 * O verbo de cada passo, desenhado pelo orbe enquanto ele corre.
 *
 * Três animações diferentes para três trabalhos diferentes: o juiz RESOLVE (as
 * faixas embaralham e voltam no lugar), o local COMPÕE texto, o remoto é uma
 * CONEXÃO saindo da máquina. Um spinner igual nos três dizia só "espere".
 */
const VERBO: Record<keyof Estagios, OrbState> = {
  judge: "solving",
  local: "composing",
  remote: "connecting",
};

function rotulo(chave: string, t: Dicionario): string {
  if (chave === "local") return t.relay.papelLocal;
  if (chave === "judge") return t.relay.papelJuiz;
  return t.relay.papelRemoto;
}

export function PipelineRail({
  estagios,
  ms,
  momento,
  t,
}: {
  estagios: Estagios;
  ms: Partial<Record<string, number>>;
  momento: Momento;
  t: Dicionario;
}) {
  const ordem: (keyof Estagios)[] =
    momento === "antes"
      ? ["judge", "local", "remote"]
      : ["local", "judge", "remote"];

  return (
    <ol className="flex flex-wrap items-center gap-x-1 gap-y-2">
      {ordem.map((chave, i) => {
        const estado = estagios[chave];
        return (
          <li key={chave} className="flex items-center gap-1">
            {i > 0 && (
              <span
                className={`mr-1 h-px w-4 flex-none ${
                  estado === "esperando"
                    ? "bg-[color:var(--border-default)]"
                    : "bg-[color:var(--border-strong)]"
                }`}
                aria-hidden="true"
              />
            )}
            <Passo
              chave={chave}
              rótulo={rotulo(chave, t)}
              estado={estado}
              ms={ms[chave]}
              t={t}
            />
          </li>
        );
      })}
    </ol>
  );
}

/**
 * Um passo.
 *
 * `pulado` é riscado, não apagado: um turno em que o remoto não correu precisa
 * dizer que ele EXISTIA e não foi usado — apagá-lo faria a trilha de um turno
 * local parecer a de um sistema sem remoto nenhum.
 */
function Passo({
  chave,
  rótulo,
  estado,
  ms,
  t,
}: {
  chave: keyof Estagios;
  rótulo: string;
  estado: EstadoEstagio;
  ms?: number;
  t: Dicionario;
}) {
  const tom: Record<EstadoEstagio, string> = {
    esperando: "bg-sunken text-tertiary",
    correndo: "bg-action text-action-fg",
    feito: "bg-sunken text-primary ring-1 ring-inset ring-strong",
    pulado: "bg-transparent text-muted line-through",
    falhou: "bg-invalid-bg text-invalid-fg",
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md px-2 py-1 ${tom[estado]}`}
      title={
        estado === "pulado"
          ? t.relay.estagioNaoCorreu
          : estado === "correndo"
            ? t.relay.estagioRodandoAgora
            : undefined
      }
    >
      {/* O passo que corre é `bg-action`, que inverte com o tema. */}
      {estado === "correndo" && (
        <Orbe estado={VERBO[chave]} fundo="invertido" className="-my-1" />
      )}
      <span className="mono text-2xs uppercase tracking-wider">{rótulo}</span>
      {/*
        O tempo aparece só depois de existir. Um `—` reservando o espaço faria
        cada passo nascer com um buraco onde vai entrar número.
      */}
      {ms !== undefined && (
        <span className="mono text-2xs tabular-nums opacity-70">
          {duracaoMs(ms)}
        </span>
      )}
    </span>
  );
}

export default PipelineRail;
