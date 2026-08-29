import { SpinnerIcon } from "./Icons";
import { tamanho, type PullEvent } from "../lib/modelos";

/**
 * A barra do download de um modelo. Um lugar só, porque são dois chamadores.
 *
 * A tela de configuração já tinha a sua, e o seletor de procedência precisou de
 * outra — e "outra barra parecida" é como duas telas passam a divergir em
 * silêncio: uma trata `completed` ausente como 0, a outra faz a barra
 * desaparecer, e a segunda pisca a cada camada nova como se tivesse travado.
 *
 * ## A barra é ACROMÁTICA, e isso é lei do design
 *
 * Nesta aplicação cor carrega estado epistêmico — verde é "o IC exclui o nulo".
 * Progresso de download não é estado epistêmico nenhum, então pintá-lo de verde
 * afirmaria algo sobre um resultado que ainda não existe.
 *
 * ## `completed` ausente é 0, e não "sem barra"
 *
 * O Ollama manda os primeiros eventos de cada camada sem `completed`. Fazer a
 * barra sumir nesses instantes é o que a fazia piscar.
 */
export function ProgressoDeDownload({
  evento,
  nome,
  dica,
}: {
  evento: PullEvent | null;
  /** O que está sendo baixado. Útil quando o nome é longo (`hf.co/...`). */
  nome?: string;
  dica?: string;
}) {
  const total = evento?.total ?? 0;
  const pct =
    total > 0
      ? Math.min(100, Math.round(((evento?.completed ?? 0) / total) * 100))
      : null;

  return (
    <div className="space-y-2 rounded-xl border border-default bg-sunken px-4 py-3">
      <div className="flex items-center justify-between gap-3 text-xs">
        <span className="inline-flex min-w-0 items-center gap-2 text-secondary">
          <SpinnerIcon size={13} className="flex-none animate-spin" />
          <span className="mono truncate">{nome ?? evento?.status ?? "…"}</span>
        </span>
        {pct !== null && (
          <span className="mono flex-none tabular-nums text-secondary">
            {pct}% · {tamanho(evento?.completed)} / {tamanho(total)}
          </span>
        )}
      </div>

      <div className="h-1.5 overflow-hidden rounded-full bg-pressed">
        <div
          className="h-full bg-action transition-[width] duration-300"
          style={{ width: `${pct ?? 0}%` }}
        />
      </div>

      {(nome || dica) && (
        <p className="text-2xs text-tertiary">
          {evento?.status}
          {dica ? ` · ${dica}` : ""}
        </p>
      )}
    </div>
  );
}

export default ProgressoDeDownload;
