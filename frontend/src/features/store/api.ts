import { json, asPost } from "../../shared/lib/http";

/**
 * Contrato de `store/api.py` — superfície do OPERADOR, não de domínio.
 *
 * ## O tipo é a garantia de que a senha não volta
 *
 * Não há campo para a URL crua, e a ausência é deliberada — o mesmo precedente
 * de `features/credentials/api.ts`. `url` é a forma **mascarada** que o servidor
 * monta; a tela nunca a remonta a partir de campo nenhum, porque remontar
 * exigiria ter as partes, e ter as partes é ter a senha.
 *
 * ## `filesystem` não é falha
 *
 * É modo suportado, e o README promete que `uv run delphi` basta. A tela que
 * consome este tipo trata `filesystem` como estado normal; quem trata como
 * degradação empurra Postgres para quem não pediu.
 */

export type EstadoDaLoja =
  /** Sem URL — backend em disco, tudo operante. */
  | "filesystem"
  | "connecting"
  | "migrating"
  | "ready"
  /** Postgres configurado e quebrado: a capability fica indisponível. */
  | "unavailable"
  | "migration_failed"
  | "incompatible_schema"
  /**
   * O runtime foi desligado neste processo. Não está em `StoreState` no
   * servidor, mas `GET /api/store` o emite quando não há runtime injetado.
   */
  | "disabled";

export type Armazenamento = {
  state: EstadoDaLoja;
  /** Acionável e sanitizado — nunca URL completa, senha ou SQL. */
  reason: string | null;
  current_version: number | null;
  latest_version: number | null;
  /** A URL **mascarada**, ou `null` no modo disco. Nunca a senha. */
  url: string | null;
  /**
   * Há um `export DELPHI_DATABASE_URL` ativo que a URL salva substituiu.
   *
   * É sobre DIVERGÊNCIA, não coincidência: quem salvou e depois exportou o
   * mesmo valor não recebe alarme, porque alarme sobre nada ensina a ignorar
   * alarme.
   */
  shadowing: boolean;
  /** `shell` = exportada antes do boot; `file` = salva aqui. */
  source: "shell" | "file" | null;
  /**
   * Quantas conversas o backend em disco tem AGORA. `null` quando o modo
   * corrente já é Postgres — aí não há nada prestes a sair de vista.
   */
  on_disk_conversations: number | null;
  /** A contagem bateu no teto e o número real é maior. */
  on_disk_at_least: boolean;
  /** O comando do compose. A tela o mostra para COPIAR e nunca o executa. */
  compose_command: string;
  /** A URL que casa com o `compose.yaml`. Credencial local e fictícia. */
  example_url: string;
};

/** O estado depois de conectar, mais o aviso do `SUP-006`. */
export type ResultadoDaConexao = Armazenamento & {
  /** Quantas conversas saíram de vista agora. Continuam em disco, intactas. */
  hidden_conversations: number;
  warning: string | null;
};

export const storeApi = {
  ler: () => json<Armazenamento>("/api/store"),

  /**
   * Testa a URL e, se o banco servir, passa a usar o Postgres.
   *
   * A sonda sobe inteira antes de qualquer troca: se o banco não responder, o
   * que está servindo continua exatamente como estava. `persist` guarda em
   * `~/.delphi/credentials.json` a 0600, fora do repositório.
   */
  conectar: (url: string, persist: boolean) =>
    json<ResultadoDaConexao>("/api/store/connection", asPost({ url, persist })),

  desconectar: () =>
    json<Armazenamento>("/api/store/connection", { method: "DELETE" }),

  // Sem corpo: a rota não declara um.
  migrar: () => json<Armazenamento>("/api/store/migrate", { method: "POST" }),
};

/** O modo em uso serve pedidos? `filesystem` e `ready` servem; o resto, não. */
export function serve(estado: Armazenamento): boolean {
  return estado.state === "filesystem" || estado.state === "ready";
}

/** Há migration para aplicar. `filesystem` não tem schema, então nunca. */
export function temPendencia(estado: Armazenamento): boolean {
  if (estado.state === "filesystem" || estado.state === "disabled")
    return false;
  if (estado.latest_version === null) return false;
  return (estado.current_version ?? 0) < estado.latest_version;
}
