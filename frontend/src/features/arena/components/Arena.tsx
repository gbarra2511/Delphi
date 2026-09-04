import { useEffect, useRef } from "react";
import type { ModelInfo, Timings } from "../api";
import type { Answer, Exchange, TraceEntry } from "../useArena";
import {
  ArenaIcon,
  BoltIcon,
  EmptyState,
  MidiasDaResposta,
  ModelSeal,
  RAIL,
  RespostaFormatada,
  ResultadosDeFerramentas,
} from "../../../shared/ui";
import { digestsDeResultados } from "../../../shared/lib/ativos";
import { midiasDeResultados } from "../../../shared/lib/resultadosImobiliarios";
import { duracaoMs } from "../../../shared/lib/format";
import { useT, type Dicionario } from "../../../shared/i18n";

/**
 * Rótulo do modelo.
 *
 * `models.yaml` traz coisas como "Com augmentation (placeholder)". O
 * parentético é ressalva, não nome: no cabeçalho ele competia com o rótulo em
 * peso igual e empurrava o nome real para fora em telas estreitas. Aqui ele
 * desce um degrau de peso e cor, e o nome fica sozinho na primeira leitura.
 */
function RotuloModelo({
  label,
  className = "",
}: {
  label: string;
  className?: string;
}) {
  const m = label.match(/^(.*?)\s*\(([^)]+)\)\s*$/);
  if (!m) return <span className={`truncate ${className}`}>{label}</span>;
  return (
    <span className={`inline-flex min-w-0 items-baseline gap-1.5 ${className}`}>
      <span className="truncate">{m[1]}</span>
      <span className="flex-none text-xs font-normal text-tertiary">
        {m[2]}
      </span>
    </span>
  );
}

function IdentidadeDoModelo({
  model,
  streaming = false,
  compacta = false,
  t,
}: {
  model: ModelInfo;
  streaming?: boolean;
  compacta?: boolean;
  t: Dicionario;
}) {
  return (
    <div
      data-model={model.key}
      className={
        compacta
          ? "inline-flex w-fit max-w-full items-center gap-2.5 rounded-lg border border-default bg-card px-2.5 py-1.5 shadow-sm"
          : "flex min-h-10 w-fit max-w-full min-w-0 items-center gap-2.5 rounded-lg border border-default bg-card px-3 py-2 shadow-sm"
      }
    >
      <ModelSeal modelKey={model.key} size={compacta ? 20 : 24} />
      <div className="min-w-0 flex-1">
        <RotuloModelo
          label={model.label}
          className={`block font-semibold leading-tight text-primary ${
            compacta ? "text-xs" : "text-sm"
          }`}
        />
        {!compacta && (
          <code className="mt-0.5 block truncate font-mono text-2xs leading-tight text-tertiary">
            {model.ollama_name}
          </code>
        )}
      </div>
      {streaming && (
        <span className="flex-none whitespace-nowrap rounded-full bg-[color:var(--m-soft)] px-2 py-0.5 text-2xs font-medium text-[color:var(--m)]">
          {t.arena.gerando}
        </span>
      )}
    </div>
  );
}

function Metrics({
  t: timings,
  best,
  dic,
}: {
  t: Timings;
  best: boolean;
  dic: Dicionario;
}) {
  return (
    <div
      className={`flex w-fit flex-wrap items-center gap-4 rounded-md px-3 py-1.5 font-mono text-xs tabular-nums ${
        best
          ? "bg-[color:var(--m-soft)] text-[color:var(--m)] ring-1 ring-[color:var(--m-line)]"
          : "bg-sunken text-secondary"
      }`}
      title={best ? dic.arena.turnoMaisRapido : undefined}
    >
      <span className="inline-flex items-center gap-1.5">
        {best && <BoltIcon size={12} className="flex-none" />}
        <b className={best ? "font-semibold" : "font-semibold text-primary"}>
          {timings.tokens_per_second}
        </b>{" "}
        tok/s
      </span>
      <span>
        <b className="font-semibold text-primary">
          {Math.round(timings.ttft_ms)}ms
        </b>{" "}
        {dic.arena.ateOPrimeiroToken}
      </span>
      <span>
        <b className="font-semibold text-primary">{timings.tokens_generated}</b>{" "}
        tokens
      </span>
      <span>
        <b className="font-semibold text-primary">
          {duracaoMs(timings.total_ms)}
        </b>
      </span>
    </div>
  );
}

/** Resumo de uma linha para o cabecalho fechado do trace. */
function summarize(payload: unknown): string {
  /*
    Resultado de ferramenta pode ser TEXTO — `discoverAvailableMedias` devolve o
    catálogo em texto de propósito. `Object.entries("Nome do…")` não levanta, e
    é pior por isso: devolve os CARACTERES indexados, e o cabeçalho do trace
    mostrava `0: N  1: o  2: m  …` como se fosse um objeto de três campos.
  */
  if (typeof payload === "string") {
    const limpo = payload.replace(/\s+/g, " ").trim();
    return limpo.length > 60 ? limpo.slice(0, 60) + "…" : limpo;
  }
  if (typeof payload !== "object" || payload === null) return String(payload);

  const entries = Object.entries(payload);
  if (entries.length === 0) return "{}";
  const parts = entries.slice(0, 3).map(([k, v]) => {
    const val = Array.isArray(v)
      ? `[${v.length}]`
      : typeof v === "object" && v !== null
        ? "{…}"
        : String(v);
    return `${k}: ${val.length > 16 ? val.slice(0, 16) + "…" : val}`;
  });
  return parts.join("  ") + (entries.length > 3 ? "  …" : "");
}

function Trace({ entry }: { entry: TraceEntry }) {
  /*
    `in` SÓ VALE SOBRE OBJETO, e o resultado de ferramenta nem sempre é um.

    `ToolRegistry.execute` devolve `dict | str`, e `discoverAvailableMedias`
    devolve TEXTO de propósito — é assim que o dataset real responde, e os
    modelos foram fine-tunados lendo essa forma. `"error" in "Nome do
    empreendimento: …"` levanta `TypeError`, e o `ErrorBoundary` do router
    trocava a Arena inteira por uma tela de erro.

    O defeito é antigo e nunca tinha aparecido porque ninguém tinha exercitado
    uma ferramenta de texto na Arena — só apareceu quando as fotos passaram a
    chegar na conversa e alguém finalmente pediu o catálogo.
  */
  const payload: unknown = entry.payload;
  const erroDaFerramenta =
    entry.kind === "result" &&
    typeof payload === "object" &&
    payload !== null &&
    "error" in payload
      ? String((payload as { error: unknown }).error)
      : null;
  const isError = erroDaFerramenta !== null;
  const arrow = entry.kind === "call" ? "→" : isError ? "✕" : "←";
  const label =
    entry.kind === "call"
      ? `called ${entry.tool}`
      : isError
        ? `${entry.tool} — ${erroDaFerramenta}`
        : `${entry.tool} replied`;

  return (
    <div
      className={`overflow-hidden rounded-lg ${
        isError ? "bg-red-50 dark:bg-red-900/20" : "bg-sunken"
      }`}
    >
      <div
        className={`flex items-center gap-2 px-4 py-3 font-mono text-xs ${
          isError ? "text-red-700 dark:text-red-300" : "text-secondary"
        }`}
      >
        <span
          className={`flex-none font-bold ${isError ? "" : "text-[color:var(--m)]"}`}
          aria-hidden="true"
        >
          {arrow}
        </span>
        <span className="flex-none">{label}</span>
        <code className="min-w-0 flex-1 truncate text-right text-tertiary">
          {summarize(entry.payload)}
        </code>
      </div>
      <pre className="overflow-x-auto px-4 pb-4 font-mono text-xs leading-relaxed text-secondary">
        {JSON.stringify(entry.payload, null, 2)}
      </pre>
    </div>
  );
}

function AnswerView({
  answer,
  best,
  t,
}: {
  answer: Answer;
  best: boolean;
  t: Dicionario;
}) {
  /*
    As imagens saem do RESULTADO das ferramentas desta resposta.

    Não há evento próprio no stream, e não deveria haver: quem mostrou a imagem
    foi a ferramenta, e o digest já veio no retorno dela (`medias[].sha256`).
    Derivar aqui é o que garante que a bolha nunca desenhe uma foto que o modelo
    não recebeu — e é a mesma derivação que o servidor faz para gravar
    `RespostaGravada.assets`, contra o mesmo campo.
  */
  /*
    A LISTA GRAVADA GANHA da derivada, quando ela existe.

    `answer.assets` só existe em turno que voltou do disco, e ali ela é a fonte
    melhor: é a mesma lista que a auditoria usa, ordenada e sem repetição nos
    dois backends do store, e sobrevive a um `tool_calls` podado. Ao vivo não há
    outra fonte que a derivação abaixo — o turno ainda não foi gravado.

    Digest sem bytes não quebra a bolha: `MidiasDaResposta` troca a imagem por um
    quadro do mesmo tamanho que mostra o digest e diz que os bytes saíram do
    acervo.
  */
  const resultados = answer.trace
    .filter((e) => e.kind === "result")
    .map((e) => e.payload);
  const digests = answer.assets ?? digestsDeResultados(resultados);
  const descritos = new Set(
    midiasDeResultados(resultados).midias.flatMap((midia) =>
      midia.sha ? [midia.sha] : []
    )
  );
  const digestsSemDescricao = digests.filter((sha) => !descritos.has(sha));

  return (
    <div className="flex flex-col gap-3">
      <RespostaFormatada texto={answer.text} streaming={answer.streaming} />
      <ResultadosDeFerramentas resultados={resultados} />
      <MidiasDaResposta digests={digestsSemDescricao} />
      {answer.trace.length > 0 && (
        <details className="group rounded-lg bg-sunken">
          <summary className="trace-summary cursor-pointer select-none px-4 py-3 text-xs font-medium text-secondary transition-colors duration-200 hover:bg-pressed">
            {t.midias.rastroTecnico}
          </summary>
          <div className="space-y-2 border-t border-subtle p-2">
            {answer.trace.map((entry, i) => (
              <Trace key={i} entry={entry} />
            ))}
          </div>
        </details>
      )}
      {answer.error && (
        <p
          role="alert"
          className="m-0 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-300"
        >
          {answer.error}
        </p>
      )}
      {answer.timings && <Metrics t={answer.timings} best={best} dic={t} />}
    </div>
  );
}

function ExchangeView({
  exchange,
  models,
  t,
}: {
  exchange: Exchange;
  models: ModelInfo[];
  t: Dicionario;
}) {
  // Marca a coluna mais rapida, mas so quando as duas ja concluiram.
  const rates = models
    .map((m) => exchange.answers[m.key]?.timings?.tokens_per_second)
    .filter((v): v is number => typeof v === "number");
  const fastest =
    models.length > 1 && rates.length === models.length
      ? Math.max(...rates)
      : null;

  return (
    <article className="flex flex-col gap-5 border-b border-default py-6 last:border-b-0">
      {/*
        Pergunta como balao de chat: preto, alinhado a direita.

        A posicao substitui o rotulo. Balao escuro encostado a direita e a
        convencao universal de "isto foi o usuario que disse" — o "PERGUNTA"
        em versalete e o icone ao lado viraram redundancia pura, e sairam.

        A pergunta continua aparecendo UMA vez, em largura total, e nao
        duplicada por coluna: ela e a mesma para os dois modelos, que e o
        argumento inteiro da arena.
      */}
      <div className="flex justify-end">
        <p className="m-0 max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-action px-4 py-2.5 text-base leading-relaxed text-action-fg [overflow-wrap:anywhere] sm:max-w-[70%]">
          {exchange.question}
        </p>
      </div>

      <div
        className="answers-grid items-start"
        style={{ "--columns": models.length } as React.CSSProperties}
      >
        {models.map((m) => {
          const answer = exchange.answers[m.key];
          const best =
            fastest !== null && answer?.timings?.tokens_per_second === fastest;
          return (
            <div
              key={m.key}
              data-model={m.key}
              className="rail-model min-w-0 border-l-2 border-[color:var(--m-line)] pl-4 md:pl-5"
            >
              {/*
                Empilhado no celular, o cabecalho fixo do topo nao identifica
                mais qual coluna e qual. O rotulo abaixo de `md` faz esse papel.
              */}
              <div className="mb-3 md:hidden">
                <IdentidadeDoModelo model={m} compacta t={t} />
              </div>

              {answer ? (
                <AnswerView answer={answer} best={best} t={t} />
              ) : (
                <p className="m-0 text-sm italic text-tertiary">
                  {t.arena.naoParticipouTurno}
                </p>
              )}
            </div>
          );
        })}
      </div>
    </article>
  );
}

export function Arena({
  models,
  exchanges,
  busy,
}: {
  models: ModelInfo[];
  exchanges: Exchange[];
  busy: boolean;
}) {
  const t = useT();
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = scrollRef.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [exchanges]);

  const last = exchanges[exchanges.length - 1];

  return (
    <div
      ref={scrollRef}
      className={`flex flex-1 min-h-0 flex-col overflow-y-auto scrollbar-thin pb-6 ${RAIL}`}
    >
      {/*
        Cards compactos, sem preencher a coluna. A cor fica contida no selo
        A/B; o fundo neutro não se expande nem cria uma faixa concorrendo com
        a conversa.
      */}
      <div
        className="answers-grid sticky top-0 z-10 hidden border-b border-default bg-page py-2 md:grid"
        style={{ "--columns": models.length } as React.CSSProperties}
      >
        {models.map((m) => {
          const streaming = busy && Boolean(last?.answers[m.key]?.streaming);
          return (
            <IdentidadeDoModelo
              key={m.key}
              model={m}
              streaming={streaming}
              t={t}
            />
          );
        })}
      </div>

      {exchanges.length === 0 ? (
        // `m-auto` centra o vazio no scroller; com trocas, a lista manda no fluxo.
        <EmptyState
          className="m-auto"
          icon={<ArenaIcon size={24} strokeWidth={1.75} />}
          title={
            models.length > 1
              ? t.arena.tituloAbertura
              : t.arena.conversandoCom(models[0]?.label ?? t.arena.oModelo)
          }
          description={
            <>
              {t.arena.escolhaCenarioOuEscreva} <kbd>Enter</kbd>.
              {models.length > 1 && ` ${t.arena.parametrosIguaisNasColunas}`}
            </>
          }
        />
      ) : (
        <div className="flex flex-col">
          {exchanges.map((x) => (
            <ExchangeView key={x.id} exchange={x} models={models} t={t} />
          ))}
        </div>
      )}
    </div>
  );
}
