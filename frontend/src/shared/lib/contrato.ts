import type { z } from "zod";

/**
 * Valida a resposta do servidor contra o schema, em TEMPO DE EXECUÇÃO.
 *
 * O Zod aqui não é preferência de estilo — ele paga uma dívida concreta. Dois
 * bugs chegaram à tela de runs porque o tipo TypeScript do relatório estava
 * errado e o compilador não tinha como saber: `ceiling` era um dicionário por
 * anotador e o tipo dizia `number`, o que renderizava `NaN`; e `n_pairs` não
 * existia no JSON, o que renderizava `undefined`. **Tipo é promessa de
 * compilação; schema é verificação de execução, e só o segundo pega backend que
 * mudou.**
 *
 * A mensagem diz que é bug da aplicação, e não configuração errada: uma
 * incompatibilidade de contrato nunca é culpa de quem está usando, e mandar essa
 * pessoa reler o que digitou é o pior desfecho possível.
 *
 * Vive em `shared/` porque duas features precisam dele — foi o que a regra de
 * "feature não importa de feature vizinha" cobrou quando o seletor de modelo
 * apareceu.
 */
export async function validado<T extends z.ZodTypeAny>(
  schema: T,
  promessa: Promise<unknown>
): Promise<z.infer<T>> {
  const bruto = await promessa;
  const r = schema.safeParse(bruto);
  if (!r.success) {
    throw new Error(
      "The server response did not match this screen's contract. " +
        "This is a bug, not a misconfiguration.\n" +
        r.error.issues
          .map((i) => `  ${i.path.join(".") || "(root)"}: ${i.message}`)
          .join("\n")
    );
  }
  return r.data;
}
