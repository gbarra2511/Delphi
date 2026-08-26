import { json, asPost } from "../../shared/lib/http";

/**
 * Credencial de provedor.
 *
 * **O tipo não tem campo para o valor da chave, e isso é a garantia.** A chave
 * entra por `salvar` e nunca volta: `Provedor` só carrega o nome da variável, um
 * booleano e a origem. Um campo `key` aqui exigiria acrescentar o campo, e isso
 * aparece na revisão — diferente de um `any` que passa.
 */

export type Provedor = {
  provider: string;
  label: string;
  /** A variável de ambiente que a plataforma escreve. É o que a pessoa precisa
   *  saber para conferir por fora, ou para exportar no shell se preferir. */
  env: string;
  configured: boolean;
  /**
   * `"shell"` = exportada no ambiente antes de o servidor subir. `"file"` =
   * salva aqui. `null` = não configurada.
   *
   * A distinção não é curiosidade: chave vinda do shell não é nossa para
   * remover, e o botão de apagar precisa dizer isso em vez de fingir que
   * apagou.
   */
  source: "shell" | "file" | null;
};

export const credentialsApi = {
  list: () => json<Provedor[]>("/api/credentials"),

  /** Aplica agora e, por padrão, guarda para o próximo boot. Devolve a lista
   *  INTEIRA: salvar uma chave muda qual provedor o juiz escolhe. */
  salvar: (provider: string, key: string, persist = true) =>
    json<Provedor[]>(
      `/api/credentials/${encodeURIComponent(provider)}`,
      asPost({ key, persist })
    ),

  remover: (provider: string) =>
    json<Provedor[]>(`/api/credentials/${encodeURIComponent(provider)}`, {
      method: "DELETE",
    }),
};
