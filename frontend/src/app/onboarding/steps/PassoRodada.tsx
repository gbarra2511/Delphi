import type { Panorama } from "../../home/panorama";
import { Comando } from "../../../features/setup/SetupPage";
import { CheckCircleIcon, StatusBadge } from "../../../shared/ui";

/**
 * Passo 5. A primeira rodada.
 *
 * Aqui a interface entrega o bastão para o terminal, e diz por quê. Um botão
 * "Gerar" produziria uma rodada cuja origem ninguém reconstrói seis meses
 * depois — a proveniência (SHA do git, árvore suja, plataforma, impressão
 * digital dos GGUF) só existe onde o comando roda.
 */

const SEQUENCIA = [
  {
    n: 1,
    comando: "delphi generate --profile profiles/delphi --quick",
    texto:
      "Os dois modelos respondem à bateria de referência. `--quick` roda uma fração do custo para você ver o caminho inteiro — e o run sai marcado como não-publicável, de propósito.",
  },
  {
    n: 2,
    comando: "delphi judge --run runs/<id> --profile profiles/delphi",
    texto:
      "O júri compara as respostas, nas duas ordens de apresentação. Precisa de uma chave de juiz.",
  },
  {
    n: 3,
    comando: null,
    texto:
      "Volte aqui e abra Anotação. Você rotula uma amostra à mão, sem saber qual modelo é qual.",
  },
  {
    n: 4,
    comando:
      "delphi analyze --run runs/<id> --preregistration preregistro.yaml",
    texto:
      "Sai o número, com intervalo e corrigido pelo erro do juiz. Copie `preregistro.example.yaml` antes — o desfecho primário fica fixado antes de você ver o resultado.",
  },
];

export function PassoRodada({ panorama }: { panorama: Panorama }) {
  const temRodada = panorama.runs.length > 0;

  return (
    <div className="space-y-6">
      <header className="space-y-3">
        <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
          Passo 5 de 5
        </p>
        <h1 className="flex flex-wrap items-center gap-3 text-2xl font-semibold tracking-tight text-primary sm:text-3xl">
          A primeira rodada
          {temRodada && (
            <StatusBadge status="dado">
              {panorama.runs.length} no disco
            </StatusBadge>
          )}
        </h1>
        <p className="max-w-[62ch] text-base leading-relaxed text-secondary">
          Daqui em diante o terminal faz o trabalho pesado, e não é preguiça de
          interface: um botão "Gerar" produziria uma rodada cuja origem ninguém
          reconstrói seis meses depois. A proveniência só existe onde o comando
          roda.
        </p>
      </header>

      <ol className="space-y-3">
        {SEQUENCIA.map((s) => (
          <li
            key={s.n}
            className="flex items-start gap-3 rounded-lg border border-default bg-card p-4"
          >
            <span
              className="mt-px grid h-6 w-6 flex-none place-items-center rounded-full bg-action text-2xs font-bold tabular-nums text-action-fg"
              aria-hidden="true"
            >
              {s.n}
            </span>
            <span className="min-w-0 flex-1 space-y-2">
              <span className="block max-w-[62ch] text-sm leading-relaxed text-secondary">
                {s.texto}
              </span>
              {s.comando && (
                <span className="block overflow-x-auto">
                  <Comando>{s.comando}</Comando>
                </span>
              )}
            </span>
          </li>
        ))}
      </ol>

      {temRodada ? (
        <p className="flex items-start gap-2.5 rounded-lg border border-default bg-sunken p-4 text-sm text-secondary">
          <CheckCircleIcon
            size={15}
            className="mt-0.5 flex-none text-primary"
          />
          <span className="min-w-0 max-w-[62ch]">
            Você já tem {panorama.runs.length} rodada
            {panorama.runs.length === 1 ? "" : "s"} no disco. Entre na
            plataforma — a lista de Rodadas mostra o intervalo de cada uma sem
            precisar abrir.
          </span>
        </p>
      ) : (
        <p className="max-w-[62ch] rounded-lg border border-dashed border-strong bg-sunken p-4 text-sm leading-relaxed text-secondary">
          Nenhuma rodada ainda. Você pode entrar na plataforma agora e voltar ao
          terminal quando quiser — a tela de Rodadas repete estes comandos com o
          identificador já preenchido.
        </p>
      )}
    </div>
  );
}

export default PassoRodada;
