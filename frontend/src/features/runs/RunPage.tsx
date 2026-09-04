import { useState } from "react";
import { useParams } from "react-router-dom";
import {
  runsApi,
  ressalvas,
  type Decisao,
  type LinhaDeCategoria,
  type PorCategoria,
  type RunDetail,
  type RunReport,
} from "./api";
import { IntervalBar } from "./components/IntervalBar";
import { OrderTable } from "./components/OrderTable";
import { StageRail } from "./components/StageRail";
import { useResource } from "../../shared/lib/useResource";
import {
  AUSENTE,
  coeficiente,
  contagem,
  dataHora,
  duracao,
  excluiONulo,
  hashCurto,
  percentual,
  pontos,
  shaCurto,
  valorP,
} from "../../shared/lib/format";
import {
  ActionButton,
  ChevronRightIcon,
  Comando,
  Secao,
  EmptyState,
  ErrorState,
  GaugeIcon,
  Hash,
  KeyValue,
  Metric,
  PageContainer,
  PageHeader,
  PlayIcon,
  Skeleton,
  StatusBadge,
  type Status,
} from "../../shared/ui";
import { useT } from "../../shared/i18n";
import { runDeDemonstracao } from "../../shared/lib/runs";

/**
 * A página do relatório — e a coisa que mudou aqui não foi o conteúdo.
 *
 * Esta tela mostrava **mais de trinta medições de uma vez**: taxa observada,
 * intervalo, correção, inconsistência, viés de posição, verbosidade, α, κ,
 * matriz de confusão, auditoria de swap, tabela de ordens, procedência. Não
 * faltava informação — faltava HIERARQUIA. Quem abriu a tela para decidir algo
 * saía sem decidir, porque o olho não tinha onde pousar.
 *
 * Agora abrem DUAS coisas: a decisão e onde o modelo ganha e onde perde. Todo o
 * resto continua na tela e no `report.json`, um clique abaixo, em "Como isso
 * foi medido" — que é para quem foi CONFERIR, e não para quem foi decidir.
 *
 * ## O selo e a frase não podem discordar
 *
 * O selo do topo vinha do INTERVALO e dizia "decisivo". `report.decision` pode
 * dizer `untrustworthy` num run cujo intervalo exclui o nulo — é o que acontece
 * com viés de posição significativo. Dois lugares dizendo coisas diferentes
 * sobre a mesma rodada é pior que o problema original, então há uma autoridade
 * só acima da dobra, e o selo do `IntervalBar` voltou a afirmar o que ele de
 * fato sabe: uma propriedade do intervalo ("exclui o nulo"), não um veredito.
 */

/* ── limiares de leitura ───────────────────────────────────────────────────
 * São convenções da literatura, não descobertas nossas, e ficam nomeadas para
 * que a tela não espalhe números mágicos. Cruzá-los pinta a métrica de âmbar:
 * o instrumento está degradado, o run continua válido.
 */
const LIMIAR_INCONSISTENCIA = 0.2;
const LIMIAR_ALPHA = 0.667; // Krippendorff: abaixo disto a rubrica não opera
const LIMIAR_KAPPA = 0.6;
const LIMIAR_VERBOSIDADE = 0.3; // |tau_b| a partir do qual o tamanho explica o voto
const LIMIAR_P = 0.05;

/**
 * BLOCO 2 — onde ganha e onde perde.
 *
 * "B vence 77,7% das vezes" decide se o treino valeu a pena e não diz **nada**
 * sobre o que consertar: pode ser um modelo uniformemente melhor, ou um que
 * ficou excelente em agendar visita e regrediu em prompt injection. As duas
 * leituras levam a próximos passos opostos.
 *
 * ## Três regras vêm do servidor e a tela não pode desrespeitá-las
 *
 * 1. **O n vai junto, sempre** — inclusive nas linhas que trazem taxa. Uma tela
 *    que mostra só o efeito não deixa quem lê descontar nada.
 * 2. **Linha com poucos pares decididos NÃO tem taxa.** Ela sai numa lista
 *    própria, com o n e o mínimo. Inventar barra ou número para ela seria
 *    exatamente o que `por_categoria.py` se recusou a fazer.
 * 3. **Nenhuma marca de significância por linha.** Nove intervalos de 95% lado
 *    a lado produziriam nove selos, e alguém publicaria o melhor deles.
 *
 * ## A orientação segue o VENCEDOR, não o `positive_model`
 *
 * O recorte reporta a taxa de `positive_model` (tipicamente `b`). Quando quem
 * vence é o outro modelo, "onde ganha" com o sinal de B faria a coluna da
 * esquerda listar as derrotas do vencedor logo abaixo de uma frase dizendo que
 * ele é melhor. O delta é simétrico entre os pares decididos, então inverter o
 * sinal alinha o recorte à decisão sem recalcular nada.
 */
/**
 * O rotulo legivel de um modelo, a partir da CHAVE.
 *
 * `decision.winner` traz `"b"`, que e o assento — nao o nome. Mostrar a chave
 * crua na frase mais importante da tela faria a resposta ser "b e melhor", que
 * nao diz nada a quem nao montou o estudo.
 *
 * `null` quando o manifesto nao conhece a chave: quem chama decide o que fazer,
 * e nenhum dos dois inventa nome.
 */
function rotuloDoModelo(
  manifesto: RunDetail["manifest"],
  chave: string | null
): string | null {
  if (!chave) return null;
  const achado = (manifesto?.models ?? []).find((m) => m.key === chave);
  return achado?.label ?? null;
}

/**
 * A RESPOSTA — o unico bloco que quem veio decidir precisa ler.
 *
 * ## Por que nao ha porcentagem aqui
 *
 * `77,7% [65,1–89,0]` e informacao para quem sabe ler colchete, e ruido para
 * quem nao sabe — que e a maioria de quem abre esta tela. A fracao carrega a
 * mesma ordem de grandeza sem sugerir tres casas de precisao que ~100 pares nao
 * sustentam. O numero exato esta um clique abaixo, em "como isso foi medido".
 *
 * ## `untrustworthy` ganha de tudo, inclusive de um intervalo bonito
 *
 * O `demo-efeito-forte` tem intervalo que exclui o nulo E vies de posicao com
 * p = 0,0005. A tela antiga anunciava o vencedor com selo verde e enterrava o
 * vies num cartao abaixo. Dizer "B e melhor" ali e pior que nao dizer nada: a
 * frase e lembrada e a ressalva nao.
 *
 * Por isso o selo tambem sai de `decision.verdict`, e nao do intervalo. Dois
 * lugares da mesma tela discordando sobre o mesmo run seria pior que o problema
 * original.
 */
function ADecisao({
  decisao,
  manifesto,
  modeloPositivo,
}: {
  decisao: Decisao;
  manifesto: RunDetail["manifest"];
  modeloPositivo: string;
}) {
  const t = useT();
  const tom: Record<Decisao["verdict"], Status> = {
    decisive: "decisivo",
    inconclusive: "inconclusivo",
    uncalibrated: "inconclusivo",
    untrustworthy: "invalido",
    control: "dado",
  };

  const vencedor =
    rotuloDoModelo(manifesto, decisao.winner) ??
    (decisao.winner ?? modeloPositivo).toUpperCase();
  const divergencias = Array.isArray(manifesto.protocol.model_divergences)
    ? manifesto.protocol.model_divergences
    : [];

  return (
    <section className="space-y-3">
      <StatusBadge status={tom[decisao.verdict]} size="sm">
        {t.run.decisaoSelo[decisao.verdict]}
      </StatusBadge>

      <div className="space-y-1">
        <h2 className="text-pretty text-2xl font-semibold tracking-tight text-primary sm:text-3xl">
          {decisao.verdict === "decisive"
            ? t.run.decisaoMelhor(vencedor)
            : decisao.verdict === "inconclusive"
              ? t.run.decisaoIndecisaTitulo
              : decisao.verdict === "uncalibrated"
                ? t.run.decisaoSemCalibracaoTitulo
                : decisao.verdict === "control"
                  ? t.run.decisaoControleTitulo
                  : t.run.decisaoNaoValeTitulo}
        </h2>

        {decisao.verdict === "decisive" && decisao.fraction && (
          <p className="max-w-[60ch] text-base leading-relaxed text-secondary">
            {t.run.decisaoVenceEm(
              String(decisao.fraction[0]),
              String(decisao.fraction[1])
            )}
          </p>
        )}

        {decisao.verdict === "inconclusive" && (
          <p className="max-w-[60ch] text-base leading-relaxed text-secondary">
            {t.run.decisaoIndecisaFrase}
          </p>
        )}

        {decisao.verdict === "uncalibrated" && (
          <p className="max-w-[60ch] text-base leading-relaxed text-secondary">
            {t.run.decisaoSemCalibracaoFrase}
          </p>
        )}

        {decisao.verdict === "control" && (
          <p className="max-w-[60ch] text-base leading-relaxed text-secondary">
            {t.run.decisaoControleFrase}
          </p>
        )}

        {/*
          TODOS os motivos, e nao so o primeiro: esconder o segundo faria a
          pessoa consertar um e voltar para o mesmo lugar. Codigo desconhecido
          aparece cru em vez de sumir — a tela antiga de um servidor novo tem de
          mostrar que ha algo ali.
        */}
        {decisao.verdict === "untrustworthy" && decisao.reasons.length > 0 && (
          <ul className="max-w-[60ch] space-y-1 text-base leading-relaxed text-secondary">
            {decisao.reasons.map((motivo) => (
              <li key={motivo}>
                {t.run.decisaoMotivo[
                  motivo as keyof typeof t.run.decisaoMotivo
                ] ?? motivo}
              </li>
            ))}
          </ul>
        )}
      </div>

      {divergencias.length > 0 && (
        <div
          role="note"
          className="max-w-[66ch] rounded-lg border border-degraded-border bg-degraded-bg px-4 py-3 text-sm text-degraded-fg"
        >
          <p className="font-semibold">{t.run.comparacaoDescritivaTitulo}</p>
          <p className="mt-1 leading-relaxed">
            {t.run.comparacaoDescritivaFrase}
          </p>
        </div>
      )}
    </section>
  );
}

function OndeGanhaEPerde({
  recorte,
  foco,
  rotuloDoFoco,
}: {
  recorte: PorCategoria;
  foco: string;
  rotuloDoFoco: string;
}) {
  const t = useT();
  const inverter = foco !== recorte.positive_model;

  const linhas = recorte.categories.map((l) => ({
    ...l,
    delta:
      l.delta_vs_null === null
        ? null
        : inverter
          ? -l.delta_vs_null
          : l.delta_vs_null,
  }));

  type Linha = (typeof linhas)[number];
  const comTaxa = linhas.filter(
    (l): l is Linha & { delta: number } => typeof l.delta === "number"
  );

  // Empate exato cai em "onde ganha" com `0` na frente: não é perda, e uma
  // terceira coluna para o caso de medida nula custaria mais atenção do que
  // vale.
  const ganha = comTaxa
    .filter((l) => l.delta >= 0)
    .sort((a, b) => b.delta - a.delta);
  const perde = comTaxa
    .filter((l) => l.delta < 0)
    .sort((a, b) => a.delta - b.delta);
  const suprimidas = linhas.filter((l) => l.delta === null);

  return (
    <Secao
      titulo={t.run.recorteTitulo}
      descricao={t.run.recorteDescricao(rotuloDoFoco)}
      acao={
        recorte.source === "mixed" ? (
          <StatusBadge
            status="degradado"
            size="sm"
            title={t.run.recorteMistoDica}
          >
            {t.run.recorteMisto}
          </StatusBadge>
        ) : undefined
      }
    >
      {comTaxa.length === 0 ? (
        <p className="max-w-[62ch] text-sm text-secondary">
          {t.run.recorteNada}
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-x-10 gap-y-6 sm:grid-cols-2">
          <ColunaDeCategorias titulo={t.run.recorteGanha} linhas={ganha} />
          <ColunaDeCategorias titulo={t.run.recortePerde} linhas={perde} />
        </div>
      )}

      {suprimidas.length > 0 && (
        <div className="space-y-1.5 border-t border-subtle pt-4">
          <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
            {t.run.recorteSuprimidas}
          </p>
          {/* Sem barra e sem número de efeito: o servidor devolveu `null` de
              propósito, e desenhar qualquer coisa aqui seria a tela afirmando o
              que a análise se recusou a afirmar. Só o n e o mínimo. */}
          <ul className="space-y-0.5 text-xs text-secondary">
            {suprimidas.map((l) => (
              <li key={l.category} className="tabular-nums">
                {t.run.recorteSuprimida(
                  l.category,
                  contagem(l.n_decided),
                  contagem(recorte.min_decided_pairs)
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* A nota do bloco, em português. O `note` que vem no JSON é prosa em
          inglês, escrita para o terminal — exibi-la crua poria na tela uma
          sentença que nenhum idioma alcança. */}
      {recorte.note && (
        <p className="max-w-[70ch] border-t border-subtle pt-4 text-xs leading-relaxed text-tertiary">
          {t.run.recorteNota}
        </p>
      )}
    </Secao>
  );
}

function ColunaDeCategorias({
  titulo,
  linhas,
}: {
  titulo: string;
  linhas: (LinhaDeCategoria & { delta: number })[];
}) {
  const t = useT();

  return (
    <div className="min-w-0 space-y-2">
      <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
        {titulo}
      </p>
      {linhas.length === 0 ? (
        <p className="text-sm text-muted">{AUSENTE}</p>
      ) : (
        <ul className="divide-y divide-subtle">
          {linhas.map((l) => (
            <li
              key={l.category}
              className="flex items-baseline justify-between gap-4 py-2"
            >
              <span className="min-w-0">
                {/* O nome da categoria é DECLARADO na bateria — identificador,
                    e identificador não se traduz. */}
                <span className="block truncate text-sm text-primary">
                  {l.category}
                </span>
                <span className="block text-2xs tabular-nums text-tertiary">
                  {t.run.recorteDecididos(contagem(l.n_decided))}
                </span>
              </span>
              <span className="flex-none text-base font-semibold tabular-nums text-primary">
                {pontos(l.delta, l.n_decided)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/**
 * Um recorte do relatório.
 *
 * Deixou de ser `DataCard`: a tela tinha oito cartões empilhados, todos com a
 * mesma borda e a mesma sombra, e quando tudo é cartão nada está elevado.
 * "Saúde do juiz" não é um objeto que se clica ou se remove — é um recorte do
 * mesmo relatório, e agrupá-lo com título e filete já separa.
 *
 * O ladrilho do ícone também saiu. Ele repetia em preto sólido o que o título
 * já dizia em palavras, quatro vezes na mesma tela.
 */
function EnvelopeDeSecao({
  titulo,
  subtitulo,
  children,
}: {
  titulo: string;
  subtitulo?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <Secao titulo={titulo} descricao={subtitulo}>
      {children}
    </Secao>
  );
}

/**
 * O teto da tarefa como UM número, para o KPI.
 *
 * A média é ponderada pelo número de retestes, e anotador sem reteste é
 * **excluído** em vez de contar como zero — não ter sido reteste não é
 * discordar de si mesmo. Contá-lo como zero derrubaria o teto e faria parecer
 * que a tarefa não tem limite superior mensurável, que é o oposto do que o dado
 * diz.
 */
function tetoAgregado(
  ceiling: RunReport["human_calibration"]["ceiling"]
): number | null {
  if (!ceiling) return null;
  const validos = Object.values(ceiling).filter(
    (r) => r.agreement !== null && r.retests > 0
  );
  if (validos.length === 0) return null;
  const peso = validos.reduce((s, r) => s + r.retests, 0);
  return (
    validos.reduce((s, r) => s + (r.agreement as number) * r.retests, 0) / peso
  );
}

function SaudeDoJuiz({ report }: { report: RunReport }) {
  const t = useT();
  const { inconsistency, positional_bias, verbosity, order_table } =
    report.judge_health;

  const inconsistenciaAlta =
    inconsistency?.rate !== null &&
    inconsistency?.rate !== undefined &&
    inconsistency.rate > LIMIAR_INCONSISTENCIA;

  const viesSignificativo =
    positional_bias?.p_value !== null &&
    positional_bias?.p_value !== undefined &&
    positional_bias.p_value < LIMIAR_P;

  const verbosidadeForte =
    verbosity?.tau_b !== null &&
    verbosity?.tau_b !== undefined &&
    Math.abs(verbosity.tau_b) > LIMIAR_VERBOSIDADE;

  return (
    <EnvelopeDeSecao
      titulo={t.run.saudeDoJuiz}
      subtitulo={t.run.saudeDoJuizDescricao}
    >
      <div className="grid grid-cols-1 gap-6 sm:grid-cols-3">
        <Metric
          label={t.run.inconsistencia}
          value={percentual(inconsistency?.rate, inconsistency?.n)}
          status={
            inconsistenciaAlta ? (
              <StatusBadge
                status="degradado"
                title={t.run.inconsistenciaAltaDica(
                  percentual(LIMIAR_INCONSISTENCIA)
                )}
              >
                {t.run.inconsistenciaAlta}
              </StatusBadge>
            ) : undefined
          }
          hint={
            inconsistency
              ? t.run.inconsistenciaDica(
                  inconsistency.convention,
                  contagem(inconsistency.n)
                )
              : t.run.semParesNasDuasOrdens
          }
        />

        <Metric
          label={t.run.viesDePosicao}
          value={coeficiente(positional_bias?.lift)}
          status={
            viesSignificativo ? (
              <StatusBadge
                status="degradado"
                title={t.run.viesSignificativoDica}
              >
                {t.run.significativo}
              </StatusBadge>
            ) : undefined
          }
          hint={
            positional_bias
              ? t.run.viesDica(
                  positional_bias.favours,
                  valorP(positional_bias.p_value),
                  contagem(positional_bias.decisive)
                )
              : t.run.naoEstimavelVies
          }
        />

        <Metric
          label={t.run.verbosidade}
          value={coeficiente(verbosity?.tau_b)}
          status={
            verbosidadeForte ? (
              <StatusBadge
                status="degradado"
                title={t.run.verbosidadeForteDica}
              >
                {t.run.forte}
              </StatusBadge>
            ) : undefined
          }
          hint={
            verbosity
              ? t.run.verbosidadeDica(
                  coeficiente(verbosity.cliff_delta_excluding_ties),
                  contagem(verbosity.n)
                )
              : t.run.poucasObservacoes
          }
        />
      </div>

      <div className="space-y-3 border-t border-subtle pt-5">
        <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
          {t.run.auditoriaDoSwap}
        </p>
        <OrderTable ordens={order_table} />
      </div>
    </EnvelopeDeSecao>
  );
}

function IndependenciaDoJuri({ report }: { report: RunReport }) {
  const t = useT();
  const juri = report.jury_independence;
  if (!juri || juri.jurors.length < 2) return null;

  return (
    <EnvelopeDeSecao
      titulo={t.run.independenciaDoJuri}
      subtitulo={t.run.independenciaDoJuriDescricao(
        contagem(juri.jurors.length)
      )}
    >
      <div className="grid grid-cols-1 gap-6 sm:grid-cols-3">
        <Metric
          label={t.run.kappaEntreJurados}
          value={coeficiente(juri.mean)}
          hint={t.run.kappaEntreJuradosDica}
        />
        <Metric
          label={t.run.unanimidadeDoJuri}
          value={percentual(juri.unanimity, juri.units)}
          hint={t.run.unanimidadeDoJuriDica(contagem(juri.units))}
        />
        <Metric
          label={t.run.descartesDoJuri}
          value={
            Object.keys(juri.discard_rate).length
              ? Object.entries(juri.discard_rate)
                  .map(([nome, taxa]) => `${nome} ${percentual(taxa)}`)
                  .join(" · ")
              : AUSENTE
          }
          hint={t.run.descartesDoJuriDica}
        />
      </div>

      {Object.keys(juri.pairs).length > 0 && (
        <p className="border-t border-subtle pt-4 font-mono text-xs tabular-nums text-secondary">
          {Object.entries(juri.pairs)
            .map(([par, kappa]) => `${par} κ ${coeficiente(kappa)}`)
            .join(" · ")}
        </p>
      )}
    </EnvelopeDeSecao>
  );
}

function CalibracaoHumana({ report }: { report: RunReport }) {
  const t = useT();
  const cal = report.human_calibration;
  const matriz = report.gold_set.confusion_matrix;

  if (cal.annotators === 0) {
    return (
      <EnvelopeDeSecao
        titulo={t.run.calibracaoHumana}
        subtitulo={t.run.semGoldSetDescricao}
      >
        <EmptyState
          title={t.run.semAnotadoresTitulo}
          description={t.run.semAnotadoresDescricao}
        >
          <Comando>{t.run.abraRotular}</Comando>
        </EmptyState>
      </EnvelopeDeSecao>
    );
  }

  const alphaBaixo = cal.alpha !== null && cal.alpha < LIMIAR_ALPHA;
  const kappaBaixo = cal.judge_kappa !== null && cal.judge_kappa < LIMIAR_KAPPA;

  return (
    <EnvelopeDeSecao
      titulo={t.run.calibracaoHumana}
      subtitulo={`${t.run.anotadores(cal.annotators, contagem(cal.annotators))} · ${t.run.paresAdjudicados(contagem(cal.adjudicated))}`}
    >
      <div className="grid grid-cols-1 gap-6 sm:grid-cols-3">
        <Metric
          label="Krippendorff α"
          value={coeficiente(cal.alpha)}
          status={
            alphaBaixo ? (
              <StatusBadge
                status="degradado"
                title={t.run.alphaBaixoDica(coeficiente(LIMIAR_ALPHA))}
              >
                {t.run.baixo}
              </StatusBadge>
            ) : undefined
          }
          hint={t.run.alphaDica}
        />
        <Metric
          label={t.run.tetoDaTarefa}
          value={coeficiente(tetoAgregado(cal.ceiling))}
          hint={
            <>
              {t.run.tetoDica}
              {cal.ceiling && (
                <span className="mt-1 block">
                  {Object.entries(cal.ceiling).map(([quem, r]) => (
                    <span key={quem} className="mr-3 inline-block tabular-nums">
                      {quem} {coeficiente(r.agreement)}
                      <span className="text-tertiary">
                        {" "}
                        {t.run.retestes(r.retests, contagem(r.retests))}
                      </span>
                    </span>
                  ))}
                </span>
              )}
            </>
          }
        />
        <Metric
          label={t.run.kappaDoJuiz}
          value={coeficiente(cal.judge_kappa)}
          status={
            kappaBaixo ? (
              <StatusBadge status="degradado" title={t.run.kappaBaixoDica}>
                {t.run.baixo}
              </StatusBadge>
            ) : undefined
          }
          hint={t.run.kappaDica(contagem(cal.overlap_with_judge))}
        />
      </div>

      {matriz && (
        <div className="space-y-3 border-t border-subtle pt-5">
          <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
            {t.run.matrizConfusao(matriz.positive.toUpperCase())}
          </p>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <Metric
              label={t.run.sensibilidade}
              value={coeficiente(matriz.sensitivity)}
            />
            <Metric
              label={t.run.especificidade}
              value={coeficiente(matriz.specificity)}
            />
            <Metric
              label="Informedness"
              value={coeficiente(matriz.informativeness)}
              hint={t.run.informednessDica}
            />
            <Metric
              label={t.run.padraoOuro}
              value={contagem(matriz.n)}
              hint={t.run.padraoOuroDica}
            />
          </div>
          <p className="font-mono text-xs tabular-nums text-secondary">
            tp {matriz.counts.tp} · fn {matriz.counts.fn} · fp{" "}
            {matriz.counts.fp} · tn {matriz.counts.tn}
          </p>
        </div>
      )}
    </EnvelopeDeSecao>
  );
}

function Proveniencia({ detalhe }: { detalhe: RunDetail }) {
  const t = useT();
  const m = detalhe.manifest;
  const g = m.generation ?? {};
  const contaminacao = m.contamination ?? {};
  const checados = Number(contaminacao.checked_against ?? 0);
  const excluidos =
    (Array.isArray(contaminacao.excluded_by_id)
      ? contaminacao.excluded_by_id.length
      : 0) +
    (Array.isArray(contaminacao.excluded_by_similarity)
      ? contaminacao.excluded_by_similarity.length
      : 0);

  /*
   * O `lg:sticky` saiu daqui e foi para quem POSICIONA.
   *
   * A procedência agora aparece em dois lugares: na barra lateral do relatório
   * antigo, onde ela acompanha a rolagem, e dentro do recolhido "Como isso foi
   * medido", onde acompanhar não faz sentido nenhum. Um componente que carrega
   * a própria posição não serve aos dois — e a posição é decisão de quem monta
   * a página, não do bloco.
   */
  return (
    <aside className="space-y-4">
      <div className="space-y-5">
        <p className="border-b border-default pb-2 text-2xs font-semibold uppercase tracking-wider text-tertiary">
          {t.run.proveniencia}
        </p>

        <div className="space-y-4">
          <KeyValue label={t.run.codigo}>
            <span className="flex flex-wrap items-center gap-2">
              <Hash value={shaCurto(m.git_sha)} />
              {m.git_dirty && (
                <StatusBadge status="degradado" title={t.run.arvoreSujaDica}>
                  {t.run.arvoreSuja}
                </StatusBadge>
              )}
            </span>
          </KeyValue>

          <KeyValue label={t.run.iniciado}>{dataHora(m.created_at)}</KeyValue>
          {detalhe.summary.finished_at && (
            <KeyValue label={t.run.duracao}>
              {duracao(m.created_at, detalhe.summary.finished_at)}
            </KeyValue>
          )}

          <KeyValue label={t.run.geracao}>
            <span className="font-mono text-xs tabular-nums text-secondary">
              temp {g.temperature ?? AUSENTE} · top_p {g.top_p ?? AUSENTE} ·
              top_k {g.top_k ?? AUSENTE} · ctx {g.num_ctx ?? AUSENTE} · seed{" "}
              {g.seed ?? AUSENTE} · n {g.n_samples ?? AUSENTE}
            </span>
          </KeyValue>

          <KeyValue label={t.run.bateria}>
            <Hash value={hashCurto(m.battery_sha256)} />
          </KeyValue>
          <KeyValue label={t.run.contaminacaoLabel}>
            <span className="text-xs text-secondary">
              {checados > 0
                ? t.run.contaminacaoResumo(
                    contagem(checados),
                    contagem(excluidos)
                  )
                : t.run.contaminacaoNaoChecada}
            </span>
          </KeyValue>
          <KeyValue label={t.run.perfil}>
            <Hash value={hashCurto(m.profile_sha256)} />
          </KeyValue>
          <KeyValue label={t.run.desenhoDoEstudo}>
            <span className="text-xs text-secondary">
              {m.study_design === "identity_control"
                ? t.run.controleIdentidade
                : t.run.comparacao}
            </span>
          </KeyValue>
          {m.rubric_sha256 && (
            <KeyValue label={t.run.rubrica(m.rubric_id)}>
              <Hash value={hashCurto(m.rubric_sha256)} />
            </KeyValue>
          )}

          <KeyValue label={t.run.plataforma}>
            <span className="text-xs text-secondary">
              {Object.entries(m.platform ?? {})
                .map(([k, v]) => `${k} ${v}`)
                .join(" · ") || AUSENTE}
            </span>
          </KeyValue>
        </div>
      </div>

      <div className="space-y-4">
        <p className="border-b border-default pb-2 text-2xs font-semibold uppercase tracking-wider text-tertiary">
          {t.run.modelos}
        </p>
        {/* A identidade real é o SHA-256 do GGUF; o resto do cabeçalho serve ao
            R9 — base, quantização e template precisam bater entre os
            candidatos, senão a comparação não mede treino. */}
        {m.models.map((modelo) => (
          <div
            key={modelo.key}
            data-model={modelo.key}
            className="min-w-0 space-y-1.5"
          >
            <p className="flex items-center gap-2 text-sm font-medium text-primary">
              <span
                className="dot-model h-2.5 w-2.5 flex-none rounded-full"
                aria-hidden="true"
              />
              <span className="truncate">{modelo.label}</span>
            </p>
            <p className="pl-4 text-xs text-secondary">
              {[modelo.architecture, modelo.quantization]
                .filter(Boolean)
                .join(" · ") || AUSENTE}
            </p>
            <p className="pl-4" title={modelo.sha256}>
              <Hash value={hashCurto(modelo.sha256)} />
            </p>
          </div>
        ))}
      </div>
    </aside>
  );
}

/**
 * BLOCO 3 — tudo o que a tela mostrava antes, na mesma ordem.
 *
 * Nada foi removido: taxa, intervalo, correção, saúde do juiz, auditoria de
 * swap, calibração humana. O que mudou é que isto deixou de ser a primeira
 * coisa que abre. Com `decision` no relatório, vive dentro de um `<details>`
 * fechado; sem ele — relatório antigo — continua aberto, porque aí o desfecho
 * primário É o topo da tela e recolhê-lo deixaria a página vazia.
 */
function Auditoria({
  report,
  decisao,
}: {
  report: RunReport;
  decisao: Decisao | null | undefined;
}) {
  const t = useT();
  const bootstrap = report.primary_endpoint.bootstrap;

  /*
   * O AVISO QUE IMPEDE A CONTRADIÇÃO.
   *
   * `demo-efeito-forte` tem viés de posição com p = 0,0005 e um intervalo que
   * exclui o nulo: a decisão diz "este resultado não vale" e o selo da barra,
   * duas dobras abaixo, diz "exclui o nulo". As duas afirmações são verdadeiras
   * e a justaposição parece desmentido — então a tela explica a relação entre
   * elas em vez de deixar quem lê achar que um dos dois está errado.
   */
  const contradizAparentemente =
    decisao?.verdict === "untrustworthy" &&
    excluiONulo(bootstrap?.ci_low, bootstrap?.ci_high);

  return (
    <>
      {/*
        O desfecho primário é o herói DESTE bloco, e o tratamento diz isso:
        superfície recuada, borda, e nenhum outro bloco com o mesmo desenho.
        Quando ele era mais um `DataCard` entre oito, a única coisa que o
        distinguia era a ordem — e ordem sozinha não sobrevive a uma rolagem.
      */}
      <div className="space-y-5 rounded-xl border border-default bg-sunken p-5 sm:p-6">
        <div className="space-y-1">
          <h2 className="text-base font-semibold tracking-tight text-primary">
            {t.run.desfechoPrimario}
          </h2>
          <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
            {report.primary_endpoint.definition}
          </p>
        </div>

        {contradizAparentemente && (
          <p className="max-w-[66ch] text-sm leading-relaxed text-secondary">
            {t.run.intervaloAindaAssim}
          </p>
        )}

        <IntervalBar
          label={t.run.taxaDeVitoriaModelo(
            report.primary_endpoint.positive_model.toUpperCase()
          )}
          ponto={bootstrap?.estimate ?? report.primary_endpoint.observed}
          baixo={bootstrap?.ci_low ?? null}
          alto={bootstrap?.ci_high ?? null}
          n={bootstrap?.decided}
          confianca={bootstrap?.confidence}
          corrigido={
            bootstrap?.corrected
              ? {
                  ponto: bootstrap.corrected.estimate,
                  baixo: bootstrap.corrected.ci_low,
                  alto: bootstrap.corrected.ci_high,
                }
              : null
          }
        />
        {bootstrap && (
          <p className="max-w-[66ch] border-t border-default pt-4 text-xs leading-relaxed text-secondary">
            {t.run.reamostragem(
              contagem(bootstrap.clusters),
              contagem(bootstrap.decided),
              contagem(bootstrap.total)
            )}{" "}
            <strong className="font-semibold">{t.run.dentroDoLoop}</strong>
            {t.run.reamostragemFim}
          </p>
        )}
        {!bootstrap && (
          <p className="text-sm text-secondary">
            {t.run.semIntervalo}{" "}
            <strong className="font-semibold tabular-nums text-primary">
              {percentual(report.primary_endpoint.observed)}
            </strong>{" "}
            {t.run.semIntervaloFim}
          </p>
        )}
      </div>

      <SaudeDoJuiz report={report} />
      <IndependenciaDoJuri report={report} />
      <CalibracaoHumana report={report} />

      {report.secondary_endpoints.latency_suppressed_reason && (
        <Secao titulo={t.run.latenciaSuprimida}>
          <p className="max-w-[66ch] text-sm text-secondary">
            {report.secondary_endpoints.latency_suppressed_reason}
          </p>
        </Secao>
      )}
    </>
  );
}

function AcaoDeAnalise({
  runId,
  exploratory,
  aoConcluir,
}: {
  runId: string;
  exploratory: boolean;
  aoConcluir: () => void;
}) {
  const t = useT();
  const [rodando, setRodando] = useState(false);
  const [ultimaLinha, setUltimaLinha] = useState<string | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  async function rodar() {
    if (rodando) return;
    setRodando(true);
    setUltimaLinha(null);
    setErro(null);
    let detalheDaFalha: string | null = null;
    try {
      const fim = await runsApi.analyze(runId, exploratory, (evento) => {
        if (evento.type === "line") {
          detalheDaFalha = evento.text;
          setUltimaLinha(evento.text);
        }
      });
      if (!fim.ok) throw new Error(detalheDaFalha ?? t.run.falhaAnalise);
      aoConcluir();
    } catch (e) {
      setErro(e instanceof Error ? e.message : t.run.falhaAnalise);
    } finally {
      setRodando(false);
    }
  }

  return (
    <div className="flex max-w-lg flex-col items-center gap-3">
      <ActionButton
        size="md"
        icon={<PlayIcon size={15} />}
        loading={rodando}
        onClick={() => void rodar()}
      >
        {rodando ? t.run.rodandoAnalise : t.run.rodarAnalise}
      </ActionButton>
      {rodando && (
        <p aria-live="polite" className="text-xs text-secondary">
          {ultimaLinha ?? t.run.preparandoAnalise}
        </p>
      )}
      {erro && (
        <p
          role="alert"
          className="max-w-md text-sm leading-relaxed text-invalid-fg"
        >
          {erro}
        </p>
      )}
    </div>
  );
}

export function RunPage() {
  const t = useT();
  const { runId = "" } = useParams();
  const recurso = useResource(() => runsApi.get(runId), [runId]);

  if (recurso.status === "loading") {
    return (
      <PageContainer maxWidth="wide">
        <Skeleton className="h-10 w-72 rounded-lg" />
        <Skeleton className="h-56 rounded-lg" />
        <Skeleton className="h-72 rounded-lg" />
      </PageContainer>
    );
  }

  if (recurso.status === "error") {
    return (
      <PageContainer maxWidth="wide">
        <PageHeader
          title={t.run.titulo}
          backTo="/runs"
          backLabel={t.run.voltarTodas}
        />
        <ErrorState error={recurso.error} retry={recurso.retry} />
      </PageContainer>
    );
  }

  const detalhe = recurso.data;
  const { summary, report } = detalhe;
  const avisos = ressalvas(summary, t);
  const contaminacaoChecada =
    Number(detalhe.manifest.contamination.checked_against ?? 0) > 0;

  /*
   * `decision` GOVERNA o desenho da página, e a ausência dela é um estado
   * legítimo: `report.json` é imutável, e um run analisado antes de
   * `analysis/decisao.py` existir continua no disco sem a chave. Nesse caso a
   * página é a de antes, inteira — inventar um veredito a partir do intervalo
   * seria a tela recalculando o que a análise não afirmou.
   */
  const decisao = report?.decision ?? null;
  const recorte = report?.by_category ?? null;

  // Uma coluna estreita quando há decisão: o bloco de cima é uma FRASE, e frase
  // se lê em medida de leitura. A grade larga de duas colunas continua valendo
  // para o relatório antigo, que é painel de medições e precisa da largura.
  const largura = decisao ? "prose" : "wide";

  return (
    <PageContainer maxWidth={largura}>
      <PageHeader
        eyebrow={t.run.titulo}
        title={summary.run_id}
        backTo="/runs"
        backLabel={t.run.voltarTodas}
        subtitle={
          <span className="flex flex-wrap items-center gap-x-3 gap-y-2">
            <StageRail stage={summary.stage} />
            <span>{dataHora(summary.created_at)}</span>
          </span>
        }
        actions={
          <span className="flex flex-wrap items-center gap-2">
            {runDeDemonstracao(summary) && (
              <StatusBadge status="dado" title={t.runs.exemplosAviso}>
                {t.run.exemploSintetico}
              </StatusBadge>
            )}
            {avisos.map((r) => (
              <StatusBadge key={r.rotulo} status={r.status} title={r.porque}>
                {r.rotulo}
              </StatusBadge>
            ))}
          </span>
        }
      />

      {/* As ressalvas invalidantes vêm ANTES dos números, não depois. Se a
          análise se recusa a sustentar tabela a partir deste run, a pessoa
          precisa saber disso antes de passar meia hora lendo os valores. */}
      {avisos
        .filter((r) => r.status === "invalido")
        .map((r) => (
          <p
            key={r.rotulo}
            role="alert"
            className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-900 dark:bg-red-900/20 dark:text-red-300"
          >
            <span className="mt-0.5 font-semibold uppercase tracking-wide">
              {r.rotulo}
            </span>
            <span className="min-w-0 max-w-[66ch]">{r.porque}</span>
          </p>
        ))}

      {/*
        DUAS COISAS VISÍVEIS, e todo o resto recolhido.
        A decisão e o recorte por categoria abrem a página; a auditoria inteira
        — as trinta medições, mais a procedência — vive atrás de um `<details>`
        fechado.
      */}
      {report !== null && decisao !== null && (
        <div className="min-w-0 space-y-8">
          <ADecisao
            decisao={decisao}
            manifesto={detalhe.manifest}
            modeloPositivo={report.primary_endpoint.positive_model}
          />

          {recorte && decisao.verdict === "decisive" && (
            <OndeGanhaEPerde
              recorte={recorte}
              foco={decisao.winner ?? recorte.positive_model}
              rotuloDoFoco={
                rotuloDoModelo(
                  detalhe.manifest,
                  decisao.winner ?? recorte.positive_model
                ) ?? recorte.positive_model.toUpperCase()
              }
            />
          )}

          {/*
            Um filete e uma linha, sem caixa: o recolhido não é um cartão que
            compete com a decisão, é o rodapé dela. `open` fica de fora de
            propósito — quem veio decidir não abre, e quem veio conferir abre
            uma vez.
          */}
          <details className="group border-t border-default">
            <summary className="trace-summary flex cursor-pointer select-none items-center gap-2 py-3 text-sm font-medium text-secondary transition-colors duration-200 hover:text-primary">
              <ChevronRightIcon
                size={14}
                className="flex-none text-tertiary transition-transform duration-200 group-open:rotate-90"
              />
              {t.run.comoFoiMedido}
            </summary>
            <div className="space-y-6 pb-2 pt-2">
              <Auditoria report={report} decisao={decisao} />
              <Proveniencia detalhe={detalhe} />
            </div>
          </details>
        </div>
      )}

      {(report === null || decisao === null) && (
        <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[1fr_19rem]">
          <div className="min-w-0 space-y-6">
            {report === null ? (
              <EmptyState
                icon={<GaugeIcon size={24} strokeWidth={1.75} />}
                title={t.run.semAnaliseTitulo}
                description={t.run.semAnaliseDescricao(
                  contagem(summary.counts.verdicts)
                )}
              >
                <AcaoDeAnalise
                  runId={summary.run_id}
                  exploratory={!contaminacaoChecada || summary.quick}
                  aoConcluir={recurso.refresh}
                />
              </EmptyState>
            ) : (
              <Auditoria report={report} decisao={null} />
            )}
          </div>

          <div className="lg:sticky lg:top-6">
            <Proveniencia detalhe={detalhe} />
          </div>
        </div>
      )}

      {report !== null && summary.counts.annotations > 0 && (
        <div className="space-y-2 border-t border-default pt-5">
          <p className="text-sm font-semibold text-primary">
            {decisao?.verdict === "decisive"
              ? t.run.proximoPasso
              : t.run.exportarPares}
          </p>
          <p className="max-w-[70ch] text-xs leading-relaxed text-secondary">
            {decisao?.verdict === "decisive"
              ? t.run.exportarDescricao
              : t.run.exportarDescricaoExploratoria}
          </p>
          <Comando>{`delphi export --run runs/${summary.run_id} --as preference > pairs.jsonl`}</Comando>
        </div>
      )}
    </PageContainer>
  );
}

export default RunPage;
