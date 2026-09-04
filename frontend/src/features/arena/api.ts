import { json } from "../../shared/lib/http";
import type {
  ChatMessage,
  Config,
  ModelInfo,
  Timings,
} from "../../shared/lib/domain";

export type { ChatMessage, Config, ModelInfo, Timings };

export type Scenario = {
  id: string;
  title: string;
  message: string;
  history: ChatMessage[];
};

export type WriteMode = "dry_run" | "confirm" | "automatic";

/**
 * Escritas são uma política do TURNO, não uma decisão deixada para o modelo.
 * Em comparação, só um assento pode persistir; os dois continuam livres para
 * propor a mesma atualização para que a diferença de comportamento seja
 * observável sem produzir duas gravações.
 */
export type ToolPolicy = {
  write_mode: WriteMode;
  writer: string | null;
};

export type StreamEvent =
  | { type: "token"; model: string; text: string }
  | {
      type: "tool_call";
      model: string;
      tool: string;
      arguments: Record<string, unknown>;
      call_id?: string | null;
    }
  | {
      type: "tool_result";
      model: string;
      tool: string;
      result: unknown;
      call_id?: string | null;
      outcome?: string | null;
      proposal_id?: string | null;
      lead_context_id?: string | null;
    }
  | { type: "done"; model: string; timings: Timings }
  | { type: "error"; model: string; message: string }
  /**
   * A conversa em que este turno foi GRAVADO — e o id vem do servidor.
   *
   * O cliente inventava o seu (`s${Date.now()}`) e o mandava; o store novo gera
   * o próprio em `criar()`, e é ele que a tela de Conversations endereça. Duas
   * identidades para a mesma conversa exigiriam uma tabela de correspondência, e
   * a do cliente não endereçaria nada. Ver `api.gravar_conversa`.
   *
   * Chega no FIM do stream, junto com a gravação. Não chega quando não há
   * armazenamento — e aí a conversa funciona sem sobreviver ao F5.
   */
  | { type: "conversation"; id: string }
  | {
      type: "tool_policy";
      model: string;
      write_mode: WriteMode;
      writer: string | null;
      database_available: boolean;
    }
  /** Identidade opaca emitida pelo servidor; nunca é escolhida pelo modelo. */
  | { type: "lead_context"; id: string }
  /**
   * O turno não foi gravado. Não é erro da conversa: a resposta está na tela.
   *
   * Silenciar deixaria o único sintoma para depois do F5, quando já não há o que
   * fazer.
   */
  | { type: "storage"; message: string };

/**
 * Só os cenários. Modelos, config e health são recursos de PLATAFORMA e vivem
 * em `shared/lib/platform` — a arena os exibe, mas não os possui.
 */
export const arenaApi = {
  scenarios: () => json<Scenario[]>("/api/scenarios"),
};

/**
 * Abre o stream de chat e entrega cada evento ao callback.
 *
 * Não passa pelo `useResource`: não há um "resultado", há uma sequência. Quem
 * acumula é `useArena`.
 */
export async function streamChat(
  body: {
    message: string;
    targets: string[];
    history: ChatMessage[];
    seed: number;
    /** Ausente no primeiro turno: quem cria a conversa é o servidor. */
    conversation_id?: string | null;
    /** Ausente até o servidor criar/adotar o contexto do lead. */
    lead_context_id?: string | null;
    tool_policy?: ToolPolicy;
  },
  onEvent: (event: StreamEvent) => void
): Promise<void> {
  const resp = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!resp.ok || !resp.body) {
    const detail = await resp.json().catch(() => ({ detail: resp.statusText }));
    throw new Error(detail.detail ?? "Falha ao iniciar o stream.");
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      if (!frame.startsWith("data: ")) continue;
      try {
        onEvent(JSON.parse(frame.slice(6)) as StreamEvent);
      } catch {
        /* frame corrompido: ignora, nao derruba a sessao */
      }
    }
  }
}

/** Confirma exatamente a proposta validada identificada pelo id opaco. */
export function confirmLeadProposal(proposalId: string) {
  return json<{
    status: "written";
    applied: boolean;
    proposal_id: string;
    lead_context_id: string;
    version?: number;
    replayed?: boolean;
  }>(`/api/tools/lead-proposals/${encodeURIComponent(proposalId)}/confirm`, {
    method: "POST",
  });
}

/* ── O JÚRI AO VIVO ──────────────────────────────────────────────────────── */

/**
 * Um assento do júri, como a rota o recebe.
 *
 * `family` é o que a FONTE declarou: para modelo local, o `family` que o Ollama
 * respondeu em `/api/setup/ollama-models`. Nunca um palpite feito aqui a partir
 * do nome — a lei da família mora no servidor, e duplicá-la em TypeScript daria
 * duas leis divergindo.
 */
export type AssentoDoJuri = {
  provider: string;
  model?: string | null;
  family?: string | null;
};

export type EventoDoJuri =
  /** Quem senta, a família de cada um, se o painel se sustenta, e o CUSTO. */
  | {
      type: "panel";
      seats: {
        juror: string;
        label: string;
        provider: string;
        model: string | null;
        family: string | null;
        local: boolean;
      }[];
      holds: boolean;
      reason: string | null;
      requests: number;
      rubric: string;
      rubric_sha256: string;
    }
  | { type: "asked"; juror: string; order: string; index: number }
  | {
      type: "replied";
      juror: string;
      order: string;
      index: number;
      /** A palavra CRUA do juiz — para a tela mostrar o que ele disse. */
      winner: string | null;
      /**
       * QUEM ganhou, no espaço dos modelos, já desinvertido pelo servidor.
       *
       * `null` quando o jurado se absteve ou respondeu fora do vocabulário. A
       * conta não é feita aqui de propósito: a regra mora em `unswap`, num lugar
       * só. Ver a nota em `useJuri`.
       */
      winner_model: string | null;
      rationale: string | null;
      error: string | null;
    }
  | {
      type: "verdict";
      winner: string;
      scores: Record<string, Record<string, number>>;
      position_consistent: boolean;
      juror_agreement: number | null;
      abstentions: number;
      excluded_jurors: string[];
      panel_holds: boolean;
      panel_reason: string | null;
    }
  | { type: "error"; error: string };

/**
 * Convoca o júri sobre UM par, entregando cada evento na hora.
 *
 * Stream e não requisição comum pelo mesmo motivo do chat: não há "um
 * resultado", há uma sequência — e a sequência É a tela. Um júri de três com
 * swap são seis chamadas, e uma requisição muda por trinta segundos é
 * indistinguível de uma que travou.
 */
export async function convocarJuri(
  body: {
    message: string;
    title?: string;
    responses: Record<string, string>;
    jurors: AssentoDoJuri[];
    candidates?: AssentoDoJuri[];
  },
  onEvent: (evento: EventoDoJuri) => void
): Promise<void> {
  const resp = await fetch("/api/jury", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!resp.ok || !resp.body) {
    const detalhe = await resp
      .json()
      .catch(() => ({ detail: resp.statusText }));
    throw new Error(detalhe.detail ?? "O júri não pôde ser convocado.");
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      if (!frame.startsWith("data: ")) continue;
      try {
        onEvent(JSON.parse(frame.slice(6)) as EventoDoJuri);
      } catch {
        /* frame corrompido: ignora, não derruba a deliberação */
      }
    }
  }
}
