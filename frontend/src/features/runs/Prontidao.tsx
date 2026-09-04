/**
 * O que acontece se eu rodar este estudo agora — na tela, antes do botão.
 *
 * Os portões do Delphi eram descobertos EM SÉRIE: você clicava, ia ao terminal,
 * levava a recusa da contaminação, resolvia, rodava de novo, levava a recusa do
 * pré-registro. Cada parede custava uma ida ao terminal para aprender uma regra
 * que a plataforma já sabia desde o começo.
 *
 * É a MESMA resposta do `delphi doctor`, pela mesma função pura no servidor.
 * Duas implementações da mesma pergunta divergem, e a divergência apareceria no
 * pior momento — a tela dizendo que dá para rodar e o terminal recusando.
 *
 * ## A FRASE É MONTADA AQUI, e essa é a decisão do arquivo
 *
 * A API manda `code` e `data` — nunca a frase pronta. A primeira versão usava o
 * `title` que vinha do servidor, e o painel apareceu em inglês no meio de uma
 * tela em português: uma sentença já montada não tem como ser traduzida.
 *
 * É o mesmo defeito que `test_shared_ui_nao_crava_STRING_DO_DICIONARIO_PT` pega
 * dentro dos componentes; aqui ele entrava pela rede, que é por onde nenhum
 * teste de string olhava.
 *
 * `title` e `action` continuam existindo na resposta — para o TERMINAL, que não
 * tem dicionário.
 *
 * ## Três severidades, e a do meio é a que faltava
 *
 * `impede` é ambiente quebrado: não há o que escolher, há o que consertar.
 * `decida` é bifurcação — `--allow-uncontaminated` está a um argumento de
 * distância e nada está quebrado. `avisa` não trava nada; muda o SIGNIFICADO do
 * resultado.
 */

import { useResource } from "../../shared/lib/useResource";
import { json } from "../../shared/lib/http";
import { useT } from "../../shared/i18n";
import { useNavigate } from "react-router-dom";
import { ActionButton, StatusBadge } from "../../shared/ui";
import type { Status } from "../../shared/ui/StatusBadge";

type Severidade = "impede" | "decida" | "avisa" | "ok";

type Checagem = {
  code: string;
  severity: Severidade;
  stage: string | null;
  data: Record<string, unknown>;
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
  // Confirmação factual, não resultado estatístico: verde é só para IC decisivo.
  ok: "dado",
};

type Texto = { titulo: string; acao: string };

/**
 * Busca a prontidão de um perfil.
 *
 * Extraído do componente porque o BOTÃO de rodar precisa dos mesmos dados: sem
 * isto ele ficava habilitado com o `judge` bloqueado, gerava por horas e falhava
 * no segundo passo. Duas buscas para a mesma pergunta divergiriam — e a
 * divergência apareceria como a tela dizendo que dá para rodar enquanto o painel
 * logo acima diz que não.
 */
export function usarProntidao(
  perfil: string | null,
  exploratory: boolean = false
) {
  return useResource(
    () =>
      json<Preflight>(
        "/api/study/preflight" +
          `?exploratory=${exploratory}` +
          (perfil ? `&profile=${encodeURIComponent(perfil)}` : "")
      ),
    [perfil, exploratory]
  );
}

export function Prontidao({
  dados,
  etapas = ["generate", "judge", "analyze"],
}: {
  dados: ReturnType<typeof usarProntidao>;
  etapas?: Array<"generate" | "judge" | "analyze">;
}) {
  const t = useT();
  const navegar = useNavigate();

  // Sem perfil resolvido não há estudo sobre o qual responder. Desenhar uma
  // caixa vazia seria mobília — e a tela já explica a ambiguidade acima.
  if (dados.status !== "ready" || !dados.data.profile) return null;

  const { checks, budget, stages } = dados.data;
  const etapasVisiveis = new Set<string>(etapas);
  const checagensVisiveis = checks.filter(
    (checagem) => !checagem.stage || etapasVisiveis.has(checagem.stage)
  );
  const p = t.prontidao;

  /** A frase de cada checagem, a partir do código e dos dados. */
  function texto(c: Checagem): Texto {
    const d = c.data ?? {};
    const lista = (v: unknown) => (Array.isArray(v) ? v.join(", ") : "");
    const listaJurados = (v: unknown) => {
      if (!Array.isArray(v)) return "";
      const nomes: Record<string, string> = {
        "foundry-claude": "Sonnet via Microsoft Foundry",
        "foundry-openai": "GPT/OpenAI via Microsoft Foundry",
        anthropic: "Claude API",
        openai: "OpenAI",
        gemini: "Gemini",
      };
      return v.map((item) => nomes[String(item)] ?? String(item)).join(", ");
    };

    switch (c.code) {
      case "ollama-parado":
        return { titulo: p.ollamaParado, acao: p.ollamaParadoAcao };
      case "modelo-nao-registrado":
        return {
          titulo: p.modeloAusente(lista(d.nomes)),
          acao: p.modeloAusenteAcao,
        };
      case "modelos-identicos":
        return {
          titulo: p.modelosIguais(
            String(d.a ?? "?"),
            String(d.b ?? "?"),
            d.prova === "digest" ? p.provaDigest : p.provaGguf
          ),
          acao: p.modelosIguaisAcao,
        };
      case "modelos-incompativeis":
        return {
          titulo: p.modelosIncompativeis,
          acao: p.modelosIncompativeisAcao,
        };
      case "modelos-ilegiveis":
        return {
          titulo: p.modelosIlegiveis,
          acao: p.modelosIlegiveisAcao,
        };
      case "controle-identidade-confirmado":
        return {
          titulo: p.controleIdentidadeConfirmado(
            String(d.a ?? "?"),
            String(d.b ?? "?"),
            d.prova === "digest" ? p.provaDigest : p.provaGguf
          ),
          acao: p.controleIdentidadeConfirmadoAcao,
        };
      case "controle-identidade-invalido":
        return {
          titulo: p.controleIdentidadeInvalido,
          acao: p.controleIdentidadeInvalidoAcao,
        };
      case "jurado-sem-credencial":
        return {
          titulo:
            p.semCredencial(
              String((d.faltando as unknown[])?.length ?? "?"),
              String(d.total ?? "?")
            ) + `: ${listaJurados(d.faltando)}`,
          acao: p.semCredencialAcao,
        };
      case "contaminacao-nao-checada":
        return { titulo: p.contaminacao, acao: p.contaminacaoAcao };
      case "preregistro-ausente":
        return { titulo: p.semPreregistro, acao: p.semPreregistroAcao };
      case "perfil-ilegivel":
        return {
          titulo: p.perfilIlegivel(String(d.erro ?? "")),
          acao: p.perfilIlegivelAcao,
        };
      default:
        // Código novo no servidor com a tela antiga: mostra o código cru em vez
        // de sumir com a checagem. Esconder seria dizer que está tudo bem.
        return { titulo: c.code, acao: "" };
    }
  }

  return (
    <div className="space-y-3 rounded-xl border border-default p-3.5">
      <p className="text-xs font-semibold uppercase tracking-wide text-tertiary">
        {p.titulo}
      </p>

      {checagensVisiveis.length === 0 && (
        <p className="text-sm text-secondary">{p.tudoCerto}</p>
      )}

      <ul className="space-y-2.5">
        {checagensVisiveis.map((c) => {
          const { titulo, acao } = texto(c);
          return (
            <li key={c.code} className="flex flex-col gap-1">
              <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <StatusBadge status={TOM[c.severity]} size="sm">
                  {p.gravidade[c.severity]}
                  {c.stage && c.stage in p.etapa.nome
                    ? ` ${p.etapa.nome[c.stage as keyof typeof p.etapa.nome]}`
                    : ""}
                </StatusBadge>
                <span className="text-sm text-primary">{titulo}</span>
              </div>
              {acao && (
                <p className="max-w-[70ch] pl-0.5 text-xs leading-relaxed text-secondary">
                  {acao}
                </p>
              )}
              {c.code === "jurado-sem-credencial" && (
                <div className="pt-1">
                  <ActionButton
                    variant="outline"
                    size="sm"
                    onClick={() => navegar("/config/judge")}
                  >
                    {t.provedoresDeJuiz.configurarTitulo}
                  </ActionButton>
                </div>
              )}
            </li>
          );
        })}
      </ul>

      {budget && (
        <div className="border-t border-default pt-3">
          {/*
            Gerações e chamadas de juiz NUNCA viram um total único: GPU é tempo e
            tempo se recupera; chamada paga não. Um número só faria as duas
            parecerem a mesma coisa na hora de decidir.

            `tabular-nums` porque são três números lado a lado — sem ele os
            dígitos dançam quando o valor muda de perfil para perfil.
          */}
          <dl className="grid grid-cols-3 gap-3 tabular-nums">
            <Medida
              n={budget.generations}
              rotulo={p.medida.geracoes}
              nota={p.medida.geracoesNota}
            />
            <Medida
              n={budget.judge_calls}
              rotulo={p.medida.juiz}
              nota={p.medida.juizNota}
            />
            <Medida
              n={budget.pairs_to_label}
              rotulo={p.medida.rotular}
              nota={p.medida.rotularNota}
            />
          </dl>
        </div>
      )}

      <p className="text-xs text-tertiary">
        {etapas
          .map((etapa) => {
            const s = stages[etapa];
            const nome = p.etapa.nome[etapa];
            if (!s) return `${nome} —`;
            if (!s.ready) return `${nome} ${p.etapa.bloqueada}`;
            return `${nome} ${
              s.decisions.length ? p.etapa.escolha : p.etapa.pronta
            }`;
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
