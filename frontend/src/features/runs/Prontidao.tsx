/**
 * O que acontece se eu rodar este estudo agora — na tela, antes do botão.
 *
 * Os portões do Delphi eram descobertos EM SÉRIE: você clicava, ia ao terminal,
 * levava a recusa da contaminação, resolvia, rodava de novo, levava a recusa do
 * pré-registro. Cada parede custava uma ida ao terminal para aprender uma regra
 * que a plataforma já sabia desde o começo.
 *
 * Este painel é a MESMA resposta do `delphi doctor`, pela mesma função pura no
 * servidor. Duas implementações da mesma pergunta divergem, e a divergência
 * apareceria no pior momento — a tela dizendo que dá para rodar e o terminal
 * recusando.
 *
 * ## Três severidades, e a do meio é a que faltava
 *
 * `impede` é ambiente quebrado: não há o que escolher, há o que consertar.
 * `decida` é bifurcação — `--allow-uncontaminated` está a um argumento de
 * distância e nada está quebrado. `avisa` não trava nada; muda o SIGNIFICADO do
 * resultado.
 *
 * Achatar `decida` em `impede` era o que fazia o resumo dizer "não dá para rodar
 * nada" com o ambiente inteiro de pé — e mandava a pessoa procurar defeito onde
 * não havia.
 */

import { useResource } from "../../shared/lib/useResource";
import { json } from "../../shared/lib/http";
import { StatusBadge } from "../../shared/ui";
import type { Status } from "../../shared/ui/StatusBadge";

type Severidade = "impede" | "decida" | "avisa";

type Checagem = {
  code: string;
  severity: Severidade;
  title: string;
  action: string | null;
  stage: string | null;
};

type Orcamento = {
  cases: number;
  generations: number;
  judge_calls: number;
  pairs_to_label: number;
};

export type Preflight = {
  profile: string | null;
  checks: Checagem[];
  budget: Orcamento | null;
  stages: Record<string, { ready: boolean; decisions: string[] }>;
};

/**
 * A severidade no vocabulário visual que a aplicação já tem.
 *
 * `decida` é `dado` — acromático, sem juízo de valor — de propósito: uma escolha
 * pendente não é defeito, e pintá-la de vermelho ensinaria a pessoa a ler
 * bifurcação como erro. `avisa` é `degradado` porque é exatamente isso: o
 * instrumento roda e o resultado significa menos do que parece.
 */
const TOM: Record<Severidade, Status> = {
  impede: "invalido",
  decida: "dado",
  avisa: "degradado",
};

const ROTULO: Record<Severidade, string> = {
  impede: "blocks",
  decida: "decide",
  avisa: "careful",
};

export function Prontidao({ perfil }: { perfil: string | null }) {
  const dados = useResource(
    () =>
      json<Preflight>(
        "/api/study/preflight" +
          (perfil ? `?profile=${encodeURIComponent(perfil)}` : "")
      ),
    [perfil]
  );

  // Sem perfil resolvido não há estudo sobre o qual responder. Desenhar uma
  // caixa vazia seria mobília — e a tela já explica a ambiguidade acima.
  if (dados.status !== "ready" || !dados.data.profile) return null;

  const { checks, budget, stages } = dados.data;

  return (
    <div className="space-y-3 rounded-xl border border-default p-3.5">
      <p className="text-xs font-semibold uppercase tracking-wide text-tertiary">
        If you run it now
      </p>

      {checks.length === 0 && (
        <p className="text-sm text-secondary">
          Nothing in the way. Every check passed.
        </p>
      )}

      <ul className="space-y-2.5">
        {checks.map((c) => (
          <li key={c.code} className="flex flex-col gap-1">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <StatusBadge status={TOM[c.severity]} size="sm">
                {ROTULO[c.severity]}
                {c.stage ? ` ${c.stage}` : ""}
              </StatusBadge>
              <span className="text-sm text-primary">{c.title}</span>
            </div>
            {c.action && (
              <p className="max-w-[70ch] pl-0.5 text-xs leading-relaxed text-secondary">
                {c.action}
              </p>
            )}
          </li>
        ))}
      </ul>

      {budget && (
        <div className="border-t border-default pt-3">
          {/*
            Gerações e chamadas de juiz NUNCA viram um total único: GPU é tempo e
            tempo se recupera; chamada paga não. Um número só faria as duas
            parecerem a mesma coisa na hora de decidir.

            `tabular-nums` porque são três números empilhados — sem ele os
            dígitos dançam de linha em linha.
          */}
          <dl className="grid grid-cols-3 gap-3 tabular-nums">
            <Medida n={budget.generations} rotulo="generations" nota="GPU time" />
            <Medida n={budget.judge_calls} rotulo="judge calls" nota="usually paid" />
            <Medida
              n={budget.pairs_to_label}
              rotulo="pairs to label"
              nota="your own work"
            />
          </dl>
        </div>
      )}

      <p className="text-xs text-tertiary">
        {(["generate", "judge", "analyze"] as const)
          .map((e) => {
            const s = stages[e];
            if (!s) return `${e} —`;
            if (!s.ready) return `${e} blocked`;
            return s.decisions.length ? `${e} needs a choice` : `${e} ready`;
          })
          .join(" · ")}
      </p>
    </div>
  );
}

function Medida({
  n,
  rotulo,
  nota,
}: {
  n: number;
  rotulo: string;
  nota: string;
}) {
  return (
    <div>
      <dt className="text-lg font-semibold text-primary">
        {n.toLocaleString()}
      </dt>
      <dd className="text-xs text-secondary">
        {rotulo}
        <span className="block text-tertiary">{nota}</span>
      </dd>
    </div>
  );
}
