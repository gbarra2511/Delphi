import { json, asPost, asPut } from "../../shared/lib/http";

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
  /**
   * Há um `export` ativo no shell que o arquivo está SOMBREANDO.
   *
   * A precedência virou: o que você salvou por aqui ganha no boot, porque numa
   * ferramenta local "o shell" e "a tela" são a mesma pessoa — e uma chave colada
   * na tela não pode ser calada por um `export` esquecido no `.zshrc`.
   *
   * Este campo é o que impede a inversão de ser silenciosa. Quem exportou precisa
   * poder ver que a variável dele não está em uso.
   */
  shadowing: boolean;
};

/**
 * Onde a chave NASCE — e se o provedor pode ocupar assento no júri.
 *
 * O catálogo não é a mesma coisa que a lista: `Provedor` diz se há chave, o
 * catálogo diz para onde ir buscá-la. Sem o `console`, "configure sua chave" é
 * uma instrução que não instrui — a chave da Gemini nasce no AI Studio e não no
 * Google Cloud, e o caminho errado leva a uma tela de faturamento.
 *
 * Não há campo de preço nem de limite de taxa, e a ausência é deliberada: eles
 * envelhecem em semanas, e estar errado sobre dinheiro é o pior tipo de errado.
 */
export type ProvedorDoCatalogo = {
  provider: string;
  label: string;
  /** `null` só no que é local — não há console para o Ollama. */
  console: string | null;
  base_url: string | null;
  openai_compatible: boolean;
  /** `null` em agregador: não se sabe qual provedor atendeu a chamada. */
  family: string | null;
  free_tier: boolean;
  /**
   * A tela usa isto para NÃO oferecer o assento de jurado.
   *
   * A lei do júri pede famílias distintas: jurados cujos erros se correlacionam
   * são um jurado contado três vezes, e a concordância que o relatório mede sai
   * alta por construção. Num agregador não se sabe quem atendeu.
   */
  can_be_juror: boolean;
};

export type Catalogo = {
  /** Quando os endereços foram conferidos. Console muda. */
  checked_at: string;
  providers: ProvedorDoCatalogo[];
};

/**
 * O slot compatível com OpenAI — um só, e a limitação é real.
 *
 * `JUDGE_BASE_URL`, `JUDGE_API_KEY` e `JUDGE_MODEL` são variáveis globais do
 * processo, então não existe "ligar OpenRouter e Groq ao mesmo tempo". E um júri
 * de três agregadores também não faria sentido. O slot serve para o ALVO REMOTO
 * do roteamento e para candidato na Arena.
 *
 * Sem campo de chave, como o resto deste arquivo.
 */
export type SlotCompat = {
  provider: string | null;
  label: string | null;
  base_url: string | null;
  model: string | null;
  configured: boolean;
};

/**
 * O slot do Foundry — chave E recurso.
 *
 * Ele não cabe no fluxo de uma chave só: `guardar(provedor, chave)` grava uma
 * variável, e o Foundry precisa de duas. Sem a segunda o SDK levanta na primeira
 * chamada, falando de variável de ambiente para quem acabou de preencher um
 * formulário.
 *
 * Sem campo de chave, como o resto deste arquivo.
 */
export type SlotFoundry = {
  configured: boolean;
  /** O nome do recurso da Azure AI, quando foi assim que se configurou. */
  resource: string | null;
  /** A URL completa, quando foi assim. Um dos dois, nunca os dois. */
  base_url: string | null;
  /** Deployment/model sent to the Anthropic Foundry client. */
  model: string;
  source: "shell" | "file" | null;
};

export const credentialsApi = {
  list: () => json<Provedor[]>("/api/credentials"),

  catalog: () => json<Catalogo>("/api/credentials/catalog"),

  compat: () => json<SlotCompat>("/api/credentials/compat"),

  /**
   * Liga um provedor compatível. A base URL NÃO é parâmetro: ela vem da tabela
   * do servidor, porque pedir para digitar seria pedir para copiar um dado que
   * o Delphi já possui.
   */
  ligarCompat: (
    provider: string,
    key: string,
    model: string,
    base_url?: string,
    persist = true
  ) =>
    json<SlotCompat>(
      "/api/credentials/compat",
      asPut({ provider, key, model, base_url, persist })
    ),

  foundry: () => json<SlotFoundry>("/api/credentials/foundry"),

  /**
   * `resource` aceita o NOME do recurso ou a URL completa do endpoint.
   *
   * O backend já lia as duas variáveis; exigir o nome de quem tem a URL faria a
   * pessoa desmontar um endereço para a plataforma remontar.
   */
  ligarFoundry: (key: string, resource: string, persist = true) =>
    json<SlotFoundry>(
      "/api/credentials/foundry",
      asPut({ key, resource, persist })
    ),

  desligarFoundry: () =>
    json<SlotFoundry>("/api/credentials/foundry", { method: "DELETE" }),

  desligarCompat: () =>
    json<SlotCompat>("/api/credentials/compat", { method: "DELETE" }),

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
