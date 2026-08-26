import { useNavigate } from "react-router-dom";
import {
  ActionButton,
  ChevronRightIcon,
  DataCard,
  PageContainer,
  PageHeader,
  Secao,
  StatusBadge,
} from "../../shared/ui";
import { StageRail } from "../../features/runs/components/StageRail";
import {
  DEMONSTRACAO,
  DISCO,
  ENSAIO,
  PASSOS,
  ROTEAMENTO,
  type Passo,
} from "./passos";

/**
 * O passo a passo, dentro da aplicação.
 *
 * Ele existia — no `README.md`, seção "A study, end to end" — e não era
 * alcançável: o servidor serve a interface e a API, e nenhum `.md` do
 * repositório. Quem abria a plataforma tinha sete telas e nenhuma ordem entre
 * elas, e a ordem é justamente o que não se adivinha: `judge` não roda sem
 * `generate`, `analyze` recusa sem `judge`.
 *
 * ## A numeração é informação
 *
 * Marcador numerado é o enfeite mais fácil de gastar sem motivo. Aqui há
 * motivo: a sequência é uma dependência real, cada passo lê o que o anterior
 * escreveu, e pular um não dá erro imediato — dá um resultado que a análise
 * recusa depois. O número é o aviso.
 *
 * ## O custo aparece por passo
 *
 * Dois dos sete gastam dinheiro e um gasta GPU. É o que decide se a pessoa roda
 * hoje ou amanhã, e esconder isso num parágrafo de rodapé transforma uma
 * decisão informada numa surpresa na fatura.
 */

function Comando({ children }: { children: string }) {
  return (
    <pre className="m-0 select-all overflow-x-auto whitespace-pre rounded-md bg-sunken px-3 py-2 font-mono text-xs leading-relaxed text-primary">
      {children}
    </pre>
  );
}

/** O selo de custo. Âmbar porque é instrumento a pagar, não medição errada. */
function Custo({ tipo }: { tipo: "api" | "gpu" }) {
  return (
    <StatusBadge
      status="degradado"
      size="sm"
      title={
        tipo === "api"
          ? "This step calls the judge API, and every call is paid."
          : "This step runs the local models and holds the GPU for as long as it takes."
      }
    >
      {tipo === "api" ? "costs API" : "holds the GPU"}
    </StatusBadge>
  );
}

function PassoItem({ passo, n }: { passo: Passo; n: number }) {
  const navegar = useNavigate();
  return (
    <li className="flex min-w-0 items-start gap-4">
      {/*
        O número mora num ladrilho e não num parêntese: numa lista de sete, a
        coluna dos números é o que permite voltar ao passo 4 sem ler os outros
        seis. `tabular-nums` porque a coluna tem de alinhar.
      */}
      <span
        className="mt-0.5 grid h-7 w-7 flex-none place-items-center rounded-lg bg-sunken text-xs font-bold tabular-nums text-secondary"
        aria-hidden="true"
      >
        {n}
      </span>

      <div className="min-w-0 flex-1 space-y-2">
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <h3 className="text-sm font-semibold text-primary">{passo.titulo}</h3>
          {passo.custo && <Custo tipo={passo.custo} />}
        </div>

        <p className="max-w-[72ch] text-sm leading-relaxed text-secondary">
          {passo.diz}
        </p>

        {passo.comando && <Comando>{passo.comando}</Comando>}

        {passo.ressalva && (
          /*
            A ressalva vem DEPOIS do comando, e recuada. Antes, ela atrasa quem
            só quer copiar a linha; ausente, ela deixa a pessoa concluir coisa
            que o run não sustenta.
          */
          <p className="max-w-[72ch] border-l-2 border-default pl-3 text-xs leading-relaxed text-tertiary">
            {passo.ressalva}
          </p>
        )}

        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          {passo.deixa && (
            <p className="mono min-w-0 text-2xs text-tertiary">
              → {passo.deixa}
            </p>
          )}
          {passo.tela && (
            <ActionButton
              variant="ghost"
              size="sm"
              iconAfter={<ChevronRightIcon size={13} />}
              onClick={() => navegar(passo.tela!.to)}
            >
              {passo.tela.label}
            </ActionButton>
          )}
        </div>
      </div>
    </li>
  );
}

export function DocsPage() {
  return (
    <PageContainer maxWidth="wide">
      <PageHeader
        eyebrow="Step by step"
        title="From nothing to a publishable table"
        description="Seven steps, in this order — each one reads what the previous one wrote. Skipping one does not fail immediately: it produces a run the analysis refuses later."
      />

      <Secao
        titulo="The study"
        descricao="The path that produces a number with an interval around it."
      >
        {/*
          A TRILHA REAL DA RODADA, com o estágio em `judged`.

          É o mesmo `StageRail` que a lista de rodadas usa, e o estágio não é
          escolha estética: ele deixa "rotular" como o PRÓXIMO passo. É a etapa
          que as pessoas pulam — dá trabalho, não custa nada e parece opcional —
          e a documentação abre mostrando a rodada parada exatamente ali.

          Esta ideia vinha de uma faixa que a tela de entrada tinha e que foi
          removida quando a entrada virou só o desenho. O conteúdo migrou para
          esta página; isto é o que quase ficou para trás na mudança.
        */}
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border border-subtle p-4">
          <StageRail stage="judged" />
          <p className="min-w-0 flex-1 text-xs text-tertiary">
            Where runs actually stop: judged, with nobody having labelled them.
            Steps 6 and 7 are what turn a judged run into a number you can
            publish.
          </p>
        </div>

        <ol className="space-y-6">
          {PASSOS.map((p, i) => (
            <PassoItem key={p.titulo} passo={p} n={i + 1} />
          ))}
        </ol>
      </Secao>

      <Secao
        titulo="Before it costs"
        descricao="Two ways to see the whole thing work without paying for it."
      >
        <div className="grid gap-4 lg:grid-cols-2">
          {[ENSAIO, DEMONSTRACAO].map((bloco) => (
            <DataCard key={bloco.titulo} padding="md" className="space-y-2">
              <h3 className="text-sm font-semibold text-primary">
                {bloco.titulo}
              </h3>
              <p className="text-sm leading-relaxed text-secondary">
                {bloco.diz}
              </p>
              <Comando>{bloco.comando}</Comando>
            </DataCard>
          ))}
        </div>
      </Secao>

      <Secao
        titulo="Routing — a separate study"
        descricao="Over a frozen run, and it does not belong in the sequence above. To simply watch the router decide, open Relay; to publish the curve, run these three, in this order."
      >
        <ol className="space-y-3">
          {ROTEAMENTO.map((r, i) => (
            <li key={r.comando} className="flex min-w-0 items-start gap-4">
              <span
                className="mt-0.5 grid h-7 w-7 flex-none place-items-center rounded-lg bg-sunken text-xs font-bold tabular-nums text-secondary"
                aria-hidden="true"
              >
                {i + 1}
              </span>
              <div className="min-w-0 flex-1 space-y-1.5">
                <Comando>{r.comando}</Comando>
                <p className="flex flex-wrap items-center gap-x-2 text-xs text-secondary">
                  {r.diz}
                  {r.custo && <Custo tipo={r.custo} />}
                </p>
              </div>
            </li>
          ))}
        </ol>
      </Secao>

      <Secao
        titulo="What stays on disk"
        descricao="The split is structural, not conventional: publishing is copying the root. `data/` never leaves, because it carries text derived from your dataset — and the read API respects the same rule, serving only counts out of it."
      >
        <DataCard padding="none" className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[30rem] text-sm">
              <thead>
                <tr className="border-b border-subtle">
                  <th className="px-4 py-2 text-left text-2xs font-semibold uppercase tracking-wider text-tertiary">
                    File
                  </th>
                  <th className="px-4 py-2 text-left text-2xs font-semibold uppercase tracking-wider text-tertiary">
                    What it holds
                  </th>
                  <th className="px-4 py-2 text-right text-2xs font-semibold uppercase tracking-wider text-tertiary">
                    Leaves the machine
                  </th>
                </tr>
              </thead>
              <tbody>
                {DISCO.map((linha) => (
                  <tr
                    key={linha.caminho}
                    className="border-b border-subtle last:border-b-0"
                  >
                    <td className="mono px-4 py-2 text-xs text-primary">
                      {linha.caminho}
                    </td>
                    <td className="px-4 py-2 text-xs text-secondary">
                      {linha.diz}
                    </td>
                    <td className="px-4 py-2 text-right">
                      {/*
                        Não é verde contra vermelho. "Publicável" não é sucesso
                        e "não publicável" não é erro — são dois lugares
                        diferentes, e a lei desta aplicação diz que cor carrega
                        estado epistêmico. Aqui o canal é a PALAVRA.
                      */}
                      <StatusBadge
                        status={linha.publicavel ? "dado" : "inconclusivo"}
                        size="sm"
                      >
                        {linha.publicavel ? "yes" : "never"}
                      </StatusBadge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </DataCard>
      </Secao>
    </PageContainer>
  );
}

export default DocsPage;
