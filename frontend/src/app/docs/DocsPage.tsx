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
import { useIdioma } from "../../shared/i18n";
import {
  DEMONSTRACAO_COMANDO,
  DISCO,
  ENSAIO_COMANDO,
  PASSOS,
  ROTEAMENTO,
  type Passo,
} from "./passos";
import { TEXTOS_DOS_DOCS, type TextosDosDocs } from "./textos";

/**
 * O passo a passo, dentro da aplicação.
 *
 * Ele existia — no `README.md`, seção "A study, end to end" — e não era
 * alcançável: o servidor serve a interface e a API, e nenhum `.md` do
 * repositório. Quem abria a plataforma tinha sete telas e nenhuma ordem entre
 * elas, e a ordem é justamente o que não se adivinha.
 *
 * ## A numeração é informação
 *
 * Marcador numerado é o enfeite mais fácil de gastar sem motivo. Aqui há
 * motivo: a sequência é uma dependência real, cada passo lê o que o anterior
 * escreveu, e pular um não dá erro imediato — dá um resultado que a análise
 * recusa depois. O número é o aviso.
 *
 * ## Estrutura e prosa são arquivos diferentes
 *
 * `passos.ts` tem comando, custo, artefato e link; `textos.ts` tem o que se lê,
 * nos dois idiomas. A junção é pelo `id`, e o tipo `IdDoPasso` faz prosa
 * faltante ser erro de compilação. Comando é identificador — `uv run delphi
 * generate` não roda traduzido — e tê-lo no mesmo objeto da prosa é o convite
 * para alguém traduzir os dois juntos.
 */

function Comando({ children }: { children: string }) {
  return (
    <pre className="m-0 select-all overflow-x-auto whitespace-pre rounded-md bg-sunken px-3 py-2 font-mono text-xs leading-relaxed text-primary">
      {children}
    </pre>
  );
}

/** O selo de custo. Âmbar porque é instrumento a pagar, não medição errada. */
function Custo({ tipo, t }: { tipo: "api" | "gpu"; t: TextosDosDocs }) {
  return (
    <StatusBadge
      status="degradado"
      size="sm"
      title={tipo === "api" ? t.custaApiTitulo : t.seguraGpuTitulo}
    >
      {tipo === "api" ? t.custaApi : t.seguraGpu}
    </StatusBadge>
  );
}

function PassoItem({
  passo,
  n,
  t,
}: {
  passo: Passo;
  n: number;
  t: TextosDosDocs;
}) {
  const navegar = useNavigate();
  const texto = t.passos[passo.id];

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
          <h3 className="text-sm font-semibold text-primary">{texto.titulo}</h3>
          {passo.custo && <Custo tipo={passo.custo} t={t} />}
        </div>

        <p className="max-w-[72ch] text-sm leading-relaxed text-secondary">
          {texto.diz}
        </p>

        {passo.comando && <Comando>{passo.comando}</Comando>}

        {texto.ressalva && (
          /*
            A ressalva vem DEPOIS do comando, e recuada. Antes, ela atrasa quem
            só quer copiar a linha; ausente, ela deixa a pessoa concluir coisa
            que o run não sustenta.
          */
          <p className="max-w-[72ch] border-l-2 border-default pl-3 text-xs leading-relaxed text-tertiary">
            {texto.ressalva}
          </p>
        )}

        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          {(passo.deixa ?? texto.deixa) && (
            <p className="mono min-w-0 text-2xs text-tertiary">
              → {passo.deixa ?? texto.deixa}
            </p>
          )}
          {passo.tela && texto.telaLabel && (
            <ActionButton
              variant="ghost"
              size="sm"
              iconAfter={<ChevronRightIcon size={13} />}
              onClick={() => navegar(passo.tela!)}
            >
              {texto.telaLabel}
            </ActionButton>
          )}
        </div>
      </div>
    </li>
  );
}

export function DocsPage() {
  const { idioma } = useIdioma();
  const t = TEXTOS_DOS_DOCS[idioma];

  return (
    <PageContainer maxWidth="wide">
      <PageHeader
        eyebrow={t.eyebrow}
        title={t.titulo}
        description={t.descricao}
      />

      <Secao titulo={t.secaoEstudo} descricao={t.secaoEstudoDiz}>
        {/*
          A TRILHA REAL DA RODADA, com o estágio em `judged`.

          É o mesmo `StageRail` que a lista de rodadas usa, e o estágio não é
          escolha estética: ele deixa "rotular" como o PRÓXIMO passo. É a etapa
          que as pessoas pulam — dá trabalho, não custa nada e parece opcional —
          e a documentação abre mostrando a rodada parada exatamente ali.
        */}
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border border-subtle p-4">
          <StageRail stage="judged" />
          <p className="min-w-0 flex-1 text-xs text-tertiary">{t.trilha}</p>
        </div>

        <ol className="space-y-6">
          {PASSOS.map((p, i) => (
            <PassoItem key={p.id} passo={p} n={i + 1} t={t} />
          ))}
        </ol>
      </Secao>

      <Secao titulo={t.secaoEnsaio} descricao={t.secaoEnsaioDiz}>
        <div className="grid gap-4 lg:grid-cols-2">
          {[
            { ...t.ensaio, comando: ENSAIO_COMANDO },
            { ...t.demonstracao, comando: DEMONSTRACAO_COMANDO },
          ].map((bloco) => (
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

      <Secao titulo={t.secaoRoteamento} descricao={t.secaoRoteamentoDiz}>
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
                  {t.roteamento[r.id]}
                  {"custo" in r && r.custo && <Custo tipo={r.custo} t={t} />}
                </p>
              </div>
            </li>
          ))}
        </ol>
      </Secao>

      <Secao titulo={t.secaoDisco} descricao={t.secaoDiscoDiz}>
        <DataCard padding="none" className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[30rem] text-sm">
              <thead>
                <tr className="border-b border-subtle">
                  <th className="px-4 py-2 text-left text-2xs font-semibold uppercase tracking-wider text-tertiary">
                    {t.colunaArquivo}
                  </th>
                  <th className="px-4 py-2 text-left text-2xs font-semibold uppercase tracking-wider text-tertiary">
                    {t.colunaConteudo}
                  </th>
                  <th className="px-4 py-2 text-right text-2xs font-semibold uppercase tracking-wider text-tertiary">
                    {t.colunaSai}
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
                      {t.disco[linha.id]}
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
                        {linha.publicavel ? t.sai : t.naoSai}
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
