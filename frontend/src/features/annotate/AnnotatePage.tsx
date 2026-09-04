import { useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { annotateApi, type QuestionPreview } from "./api";
import { Annotate } from "./components/Annotate";
import { useResource } from "../../shared/lib/useResource";
import { contagem, dataHora } from "../../shared/lib/format";
import { runDeDemonstracao } from "../../shared/lib/runs";
import {
  ActionButton,
  AlertTriangleIcon,
  AnnotateIcon,
  DataCard,
  DataCardHeader,
  EmptyState,
  ErrorState,
  PageContainer,
  PageHeader,
  Skeleton,
  StatusBadge,
} from "../../shared/ui";
import { useT } from "../../shared/i18n";

/**
 * Antessala da anotação: escolher o run e dizer quem está anotando.
 *
 * Separada da tela em si por um motivo de foco. Uma vez que a pessoa começa,
 * ela faz mais de cem julgamentos seguidos, e todo controle que sobra na tela é
 * distração. Depois de entrar, só se sai voltando aqui de propósito.
 *
 * Run e anotador vivem na URL (`/annotate/:runId?quem=...`). Uma sessão de
 * anotação dura horas e sobrevive a fechar o navegador; guardar isso em
 * `useState` significava recomeçar a escolha a cada F5, e — pior — não havia
 * como mandar a alguém o link da fila dela.
 */

/** Caixa normal, não versalete — ver a nota em `setup/SetupPage.tsx`. */
const LABEL = "block text-xs font-medium text-secondary";

const CAMPO =
  "mt-2 w-full rounded-lg border border-strong bg-card px-3 py-2 text-sm text-primary transition-colors duration-200 focus:border-accent";

function ImportarPerguntas({
  annotator,
  aoConcluir,
}: {
  annotator: string;
  aoConcluir: (runId: string) => void;
}) {
  const t = useT();
  const navegar = useNavigate();
  const perfis = useResource(() => annotateApi.profiles(), []);
  const [profile, setProfile] = useState("");
  const [arquivo, setArquivo] = useState<{
    filename: string;
    content: string;
  } | null>(null);
  const [preview, setPreview] = useState<QuestionPreview | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [validando, setValidando] = useState(false);
  const [gerando, setGerando] = useState(false);

  const disponiveis =
    perfis.status === "ready" ? perfis.data.filter((p) => p.ok) : [];
  const perfilEscolhido =
    profile ||
    disponiveis.find((p) => p.name === "morada-poc")?.name ||
    disponiveis[0]?.name ||
    "";

  async function escolher(file: File | undefined) {
    setPreview(null);
    setErro(null);
    if (!file || !perfilEscolhido) return;
    setValidando(true);
    try {
      const payload = { filename: file.name, content: await file.text() };
      const resultado = await annotateApi.previewQuestions({
        profile: perfilEscolhido,
        ...payload,
      });
      setArquivo(payload);
      setPreview(resultado);
    } catch (e) {
      setArquivo(null);
      setErro((e as Error).message);
    } finally {
      setValidando(false);
    }
  }

  async function gerar() {
    if (!arquivo || !preview || !perfilEscolhido) return;
    setGerando(true);
    setErro(null);
    try {
      const resultado = await annotateApi.importQuestions({
        profile: perfilEscolhido,
        ...arquivo,
      });
      aoConcluir(resultado.run_id);
      if (annotator.trim()) {
        navegar(
          `/annotate/${encodeURIComponent(resultado.run_id)}?quem=${encodeURIComponent(annotator.trim())}`
        );
      }
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setGerando(false);
    }
  }

  return (
    <details className="rounded-lg border border-default bg-card p-4">
      <summary className="cursor-pointer text-sm font-semibold text-primary">
        {t.label.importarPerguntas}
      </summary>
      <div className="mt-4 space-y-4">
        <p className="max-w-[66ch] text-sm leading-relaxed text-secondary">
          {t.label.importarPerguntasDescricao}
        </p>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className={LABEL}>
            {t.label.perfilDoLote}
            <select
              value={perfilEscolhido}
              onChange={(e) => {
                setProfile(e.target.value);
                setArquivo(null);
                setPreview(null);
              }}
              className={CAMPO}
            >
              {disponiveis.map((p) => (
                <option key={p.name} value={p.name}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <label className={LABEL}>
            {t.label.arquivoDePerguntas}
            <input
              type="file"
              accept=".txt,.csv,.json,.jsonl,text/plain,text/csv,application/json"
              disabled={!perfilEscolhido || validando || gerando}
              onChange={(e) => void escolher(e.target.files?.[0])}
              className={`${CAMPO} file:mr-3 file:rounded-md file:border-0 file:bg-sunken file:px-3 file:py-1 file:text-xs file:font-semibold file:text-primary`}
            />
          </label>
        </div>

        <p className="text-xs text-secondary">{t.label.formatosImportacao}</p>
        {validando && (
          <p className="text-sm text-secondary">{t.label.validandoArquivo}</p>
        )}
        {erro && (
          <p role="alert" className="text-sm text-red-600 dark:text-red-400">
            {erro}
          </p>
        )}
        {preview && (
          <div className="space-y-3 rounded-lg bg-sunken p-3">
            <p className="text-sm font-semibold text-primary">
              {t.label.previewImportacao(
                preview.questions,
                preview.generations
              )}
            </p>
            <ul className="space-y-1 text-xs text-secondary">
              {preview.preview.map((item) => (
                <li key={item.id} className="truncate" title={item.message}>
                  {item.id} · {item.title}
                </li>
              ))}
            </ul>
            <p className="text-xs text-secondary">
              {t.label.importacaoExploratoria}
            </p>
            <ActionButton onClick={() => void gerar()} loading={gerando}>
              {gerando
                ? t.label.gerandoPares
                : t.label.gerarPares(preview.questions)}
            </ActionButton>
          </div>
        )}
      </div>
    </details>
  );
}

export function AnnotatePage() {
  const { runId } = useParams();
  const [busca] = useSearchParams();
  const quem = busca.get("quem") ?? "";

  // Fila ativa: run e anotador definidos na URL.
  if (runId && quem) {
    return <FilaAtiva runId={runId} annotator={quem} />;
  }
  return <Antessala runIdInicial={runId ?? ""} />;
}

function FilaAtiva({ runId, annotator }: { runId: string; annotator: string }) {
  const t = useT();
  const navegar = useNavigate();
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <Annotate runId={runId} annotator={annotator} />
      <div className="flex-none border-t border-default px-4 py-3 sm:px-6 lg:px-8">
        <div className="mx-auto w-full max-w-6xl">
          <ActionButton
            variant="ghost"
            size="sm"
            onClick={() => navegar("/annotate")}
          >
            {t.label.sairDaFila}
          </ActionButton>
        </div>
      </div>
    </div>
  );
}

function Antessala({ runIdInicial }: { runIdInicial: string }) {
  const t = useT();
  const navegar = useNavigate();
  const recurso = useResource(() => annotateApi.runs(), []);
  const [runId, setRunId] = useState(runIdInicial);
  const [annotator, setAnnotator] = useState("");

  const cabecalho = (
    <PageHeader
      eyebrow={t.nav.grupoEstudo}
      title={t.label.titulo}
      description={t.label.descricao}
    />
  );

  if (recurso.status === "loading") {
    return (
      <PageContainer maxWidth="narrow">
        {cabecalho}
        <Skeleton className="h-64 rounded-lg" />
      </PageContainer>
    );
  }

  if (recurso.status === "error") {
    return (
      <PageContainer maxWidth="narrow">
        {cabecalho}
        <ErrorState error={recurso.error} retry={recurso.retry} />
      </PageContainer>
    );
  }

  // Os exemplos sintéticos exercitam a interface, mas não devem virar a fila
  // padrão de uma pessoa — muito menos na PoC, em que têm até 120 pares. A
  // rodada criada ao vivo aparece sozinha aqui assim que o júri termina.
  const runs = recurso.data.filter((run) => !runDeDemonstracao(run));
  const importador = (
    <ImportarPerguntas
      annotator={annotator}
      aoConcluir={(novoRun) => {
        setRunId(novoRun);
        recurso.refresh();
      }}
    />
  );
  if (runs.length === 0) {
    return (
      <PageContainer maxWidth="narrow">
        {cabecalho}
        {importador}
        {/* Sem cartão em volta do vazio: moldura de objeto para o que não é
            objeto. O `EmptyState` já se centra sozinho. */}
        <EmptyState
          icon={<AnnotateIcon size={24} strokeWidth={1.75} />}
          headingLevel={2}
          title={t.label.semRunTitulo}
          description={t.label.semRunDescricao}
        >
          <ActionButton onClick={() => navegar("/runs?launch=1")}>
            {t.label.criarPrimeiraRodada}
          </ActionButton>
        </EmptyState>
      </PageContainer>
    );
  }

  const selecionado = runId || runs[0].run_id;
  const escolhido = runs.find((r) => r.run_id === selecionado);

  return (
    <PageContainer maxWidth="narrow">
      {cabecalho}

      {importador}

      <DataCard padding="lg" className="space-y-5">
        {/*
          "4 run(s)" saiu. O plural entre parênteses é o autor pedindo que o
          leitor resolva a gramática, e "run" é o nome interno: a navegação, a
          lista e o relatório dizem RODADA.
        */}
        <DataCardHeader
          title={t.label.entrarNaFila}
          subtitle={t.label.rodadasComPares(runs.length, contagem(runs.length))}
        />

        <div>
          <label htmlFor="anot-run" className={LABEL}>
            {t.label.campoRun}
          </label>
          <select
            id="anot-run"
            value={selecionado}
            onChange={(e) => setRunId(e.target.value)}
            className={CAMPO}
          >
            {runs.map((r) => (
              <option key={r.run_id} value={r.run_id}>
                {r.run_id} — {t.label.paresContagem(r.pairs, contagem(r.pairs))}
                {r.quick ? t.label.modoRapidoSufixo : ""}
              </option>
            ))}
          </select>

          {escolhido && (
            <p className="mt-2 flex flex-wrap items-center gap-2 text-xs text-secondary">
              <span>{dataHora(escolhido.created_at)}</span>
              {escolhido.quick && (
                <StatusBadge status="invalido" title={t.label.modoRapidoDica}>
                  {t.label.modoRapido}
                </StatusBadge>
              )}
            </p>
          )}

          {escolhido?.quick && (
            <p className="mt-2 flex max-w-[66ch] items-start gap-2 text-xs text-degraded-fg">
              <AlertTriangleIcon size={14} className="mt-0.5 flex-none" />
              <span>
                {t.label.avisoModoRapido} <strong>{t.label.recusa}</strong>{" "}
                {t.label.avisoModoRapidoFim}
              </span>
            </p>
          )}
        </div>

        <div>
          <label htmlFor="anot-quem" className={LABEL}>
            {t.label.quemEstaRotulando}
          </label>
          <input
            id="anot-quem"
            value={annotator}
            onChange={(e) => setAnnotator(e.target.value)}
            placeholder={t.label.placeholderNome}
            autoComplete="off"
            className={CAMPO}
          />
          <p className="mt-2 max-w-[66ch] text-xs text-secondary">
            {t.label.notaNome}
          </p>
        </div>

        {/*
          Não é de largura inteira, e ele DIZ por que está desligado.

          Um primário preto em `opacity-40` esticado por 700px é uma laje
          cinza — o objeto mais pesado do cartão é o botão que não funciona. E
          nada explicava: quem chega vê "Começar" apagado e não sabe se falta
          preencher algo ou se a plataforma está quebrada. A razão ao lado
          custa uma linha de 11px e resolve as duas coisas.
        */}
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-default pt-4">
          <ActionButton
            size="lg"
            disabled={!selecionado || !annotator.trim()}
            onClick={() =>
              navegar(
                `/annotate/${encodeURIComponent(selecionado)}?quem=${encodeURIComponent(annotator.trim())}`
              )
            }
          >
            {t.label.comecar}
          </ActionButton>
          {!annotator.trim() && (
            <span className="text-xs text-secondary">
              {t.label.escrevaNome}
            </span>
          )}
        </div>
      </DataCard>
    </PageContainer>
  );
}

export default AnnotatePage;
