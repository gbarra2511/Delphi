import { z } from "zod";
import { asPost, json } from "../../../shared/lib/http";
import { validado } from "../../../shared/lib/contrato";

/**
 * A sonda de aptidão — "este modelo serve para quê?".
 *
 * **Mora em `features/setup/` e não numa feature própria**, e não é acomodação
 * ao teste de arquitetura: a pergunta é sobre o MODELO, e o lugar onde ela tem
 * contexto é a tela que escolhe os modelos. Uma feature `aptitude` separada
 * obrigaria Models a importar da irmã — que é a regra mais violada do frontend,
 * justamente porque violar resolve o problema imediato e cobra depois.
 *
 * Contrato validado em execução, como o resto de `features/setup/`: o motivo
 * está em `shared/lib/contrato.ts`. Aqui ele importa mais que a média — a tela
 * decide, a partir destes campos, se um modelo pode ocupar assento de jurado, e
 * um campo ausente lido como `undefined` é falsy, o que reprovaria em silêncio
 * um modelo aprovado.
 */

/** Os três códigos de pergunta que a sonda responde. Iguais aos do Python. */
export const CODIGOS = ["responde", "tool-call", "jurado"] as const;
export type CodigoDeAchado = (typeof CODIGOS)[number];

/**
 * A resposta a uma das três perguntas.
 *
 * `reason` é um CÓDIGO e `data` a evidência. `detail` é prosa em inglês, escrita
 * para o terminal — **a tela não a exibe**. Prosa vinda da rede não tem como ser
 * traduzida, e foi assim que o painel de prontidão apareceu inteiro em inglês no
 * meio de uma tela em português.
 */
export const Achado = z.object({
  code: z.enum(CODIGOS),
  passed: z.boolean(),
  reason: z.string(),
  detail: z.string(),
  data: z.record(z.string(), z.unknown()),
  /** As primeiras linhas do que o modelo respondeu, quando reprovou. */
  body: z.string().nullable(),
});
export type Achado = z.infer<typeof Achado>;

export const Aptidao = z.object({
  model: z.string(),
  origin: z.enum(["local", "remoto"]),
  /** Sondar modelo local não custa dinheiro. Sempre `true` por aqui. */
  free: z.boolean(),
  can_be_candidate: z.boolean(),
  can_be_juror: z.boolean(),
  findings: z.array(Achado),
});
export type Aptidao = z.infer<typeof Aptidao>;

export const aptidaoApi = {
  /**
   * Sonda um modelo do Ollama. Três gerações, sequenciais.
   *
   * Sem `AbortSignal` de propósito: abortar a requisição não aborta a geração do
   * outro lado — o Ollama segue com o modelo carregado até terminar —, e um
   * botão de cancelar que não cancela nada é pior que nenhum.
   */
  sondar: (modelo: string) =>
    validado(
      Aptidao,
      json<unknown>("/api/aptitude/probe", asPost({ model: modelo }))
    ),
};
