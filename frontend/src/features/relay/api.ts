import { json } from "../../shared/lib/http";

/**
 * Quando a decisão é tomada.
 *
 * `depois` mede a resposta local; `antes` prevê pela mensagem e gera uma vez
 * só. Ver `delphi/routing/live.py:MOMENTOS` — a diferença não é de gosto, é de
 * o número ser medição ou aposta.
 */
export type Momento = "antes" | "depois";

/** O que o roteador precisa, e o que falta. Lido ANTES de custar dinheiro. */
export type RelayStatus = {
  ready: boolean;
  reason: string | null;
  default_threshold: number;
  local: string | null;
  local_label: string | null;
  judge: { available: boolean; label: string; model: string | null };
  /**
   * O destino remoto como ele É — não como o perfil o pediu.
   *
   * O perfil declara uma PREFERÊNCIA de provedor, e a máquina resolve pelo que
   * há de credencial: um perfil que exige `anthropic` só funciona na máquina de
   * quem o escreveu, e numa ferramenta local e open source quem baixa tem outra
   * chave — uma pessoa tem Foundry, a maioria tem a API da Anthropic, outra tem
   * OpenAI.
   *
   * Este objeto reportava `perfil.remote` cru, então com a preferência
   * substituída a tela afirmava `backend: anthropic` enquanto o Foundry
   * atendia. A identidade do destino remoto é parte da medição.
   */
  remote: {
    key: string;
    /** Quem VAI responder. */
    backend: string;
    label: string;
    model: string;
    /** O que o perfil pediu. `null` quando ele não opinou. */
    requested_backend: string | null;
    /** A preferência que não pôde ser atendida, quando houve troca. */
    substituted: string | null;
    available: boolean;
    /**
     * A tabela de preço ainda descreve quem respondeu?
     *
     * Ela vem do perfil, com fonte e data, e descreve o modelo DECLARADO.
     * Substituição entre FAMÍLIAS a torna ficção — `deferral.py` calcularia a
     * economia com números de um provedor que não atendeu. Entre deployments do
     * mesmo modelo (Claude API e Foundry) o modelo é o mesmo e ela vale.
     */
    /**
     * `true` quando o preço descreve quem respondeu, `false` quando descreve
     * outro fornecedor, `null` quando o perfil não afirma preço nenhum.
     *
     * Os três são diferentes: `false` é um aviso, `null` é silêncio. Testar por
     * falsidade colapsaria os dois e faria a tela avisar sobre um preço que
     * ninguém declarou.
     */
    price_matches_answerer: boolean | null;
    price: {
      input_per_mtok: number;
      output_per_mtok: number;
      currency: string;
    };
  } | null;
  /**
   * Por que não há remoto — quando não há.
   *
   * Duas ausências diferentes: o perfil não declara `remote`, ou declara e a
   * credencial não está no ambiente. São dois consertos distintos, e uma
   * mensagem só mandaria a pessoa procurar no lugar errado.
   */
  remote_reason: string | null;
  moments: Momento[];
  /** Ausente somente quando o servidor nao conseguiu carregar o perfil. */
  profile?: string;
};

export type Estagio = "local" | "judge" | "remote";

/** Os dois que podem ENTREGAR uma resposta. O juiz decide, não responde. */
export type Destino = "local" | "remote";

export type EventoRelay =
  | { type: "mode"; mode: Momento; threshold: number }
  | {
      type: "stage";
      stage: Estagio;
      state: "start" | "end";
      model?: string;
      ms?: number;
      timings?: Timings;
    }
  | { type: "token"; stage: Estagio; text: string }
  | {
      type: "tool_call";
      stage: Estagio;
      tool: string;
      arguments: Record<string, unknown>;
    }
  | { type: "tool_result"; stage: Estagio; tool: string; result: unknown }
  | {
      type: "route";
      escalate: boolean;
      confidence: number | null;
      threshold: number;
      label: string;
      rationale: string;
      reason: string;
      ms?: number;
      /** `true` no modo `antes`: previsão, não medição. */
      predicted?: boolean;
    }
  /**
   * Quem respondeu. `judge` não entra: ele decide, não entrega — e um tipo que
   * permite `delivered: judge` deixa a tela ter que tratar um caso que o
   * servidor nunca emite.
   */
  | { type: "delivered"; stage: Destino }
  | { type: "error"; stage: Estagio; message: string }
  /**
   * A conversa em que este turno foi GRAVADO — e o id vem do servidor.
   *
   * `kind: "relay"` no store: é o valor do `CHECK` do schema e o filtro de
   * `/api/conversations?kind=`. A tela passou a se chamar Routing, o dado não —
   * mudar o valor gravado invalidaria o histórico que já existe.
   *
   * Chega no FIM do stream. Não chega quando não há armazenamento.
   */
  | { type: "conversation"; id: string }
  /** O turno não foi gravado. A resposta está na tela; o F5 é que a perde. */
  | { type: "storage"; message: string };

export type Timings = {
  ttft_ms: number;
  tokens_generated: number;
  tokens_per_second: number;
  total_ms: number;
};

export const relayApi = {
  status: () => json<RelayStatus>("/api/relay/status"),
};

/**
 * Um turno, como sequência de eventos.
 *
 * Não passa pelo `useResource`: não há um "resultado" a carregar, há três
 * estágios que chegam em ordem — e a ordem é o que a tela existe para mostrar.
 */
export async function streamRelay(
  body: {
    message: string;
    history: { role: string; content: string }[];
    threshold: number;
    moment: Momento;
    /** Ausente no primeiro turno: quem cria a conversa é o servidor. */
    conversation_id?: string | null;
  },
  onEvent: (e: EventoRelay) => void
): Promise<void> {
  const resp = await fetch("/api/relay", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!resp.ok || !resp.body) {
    const detail = await resp.json().catch(() => ({ detail: resp.statusText }));
    throw new Error(detail.detail ?? "Could not start the turn.");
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
      const linha = frame.split("\n").find((l) => l.startsWith("data: "));
      if (!linha) continue;
      try {
        onEvent(JSON.parse(linha.slice(6)) as EventoRelay);
      } catch {
        // Frame partido não derruba o turno: o próximo chega inteiro. Engolir
        // aqui é diferente de engolir um erro do servidor — o servidor manda
        // `type: "error"`, e esse a tela mostra.
      }
    }
  }
}
