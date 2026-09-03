/**
 * Formatação de número — as regras do `DESIGN.md` §4, em um lugar só.
 *
 * Número mal formatado mente com precisão falsa, e o modo de falha não é
 * visível: `62,5%` parece mais cuidadoso que `62%`, e é justamente o contrário
 * quando o denominador tem 24 casos.
 *
 * Convenção de ausência, válida para todas as funções aqui: `null` e
 * `undefined` viram `—`. Nunca `0`. A distinção percorre a plataforma inteira
 * — `null` é "não medido", `0` é "medido e deu zero" — e é ela que decide, em
 * `analyze.py`, se a latência é suprimida e por qual razão.
 */

export const AUSENTE = "—";

/*
 * O separador decimal é o PONTO, e isto foi uma troca.
 *
 * A aplicação era toda em português e imprimia `61,7%`. Com a interface em
 * inglês, a vírgula passa a ler como separador de milhar — `61,7` num texto em
 * inglês é ambíguo entre "sessenta e um vírgula sete" e um agrupamento
 * quebrado. Formatar número é parte da língua, não detalhe de estilo.
 *
 * A função sumiu em vez de virar identidade: `toFixed` já devolve ponto, e
 * manter um passe de tradução que não traduz nada é convite a alguém
 * reintroduzir a vírgula "para ficar consistente".
 */

/**
 * Proporção como percentual, com a **precisão que o n sustenta**.
 *
 * Uma taxa calculada sobre 24 pares não sustenta `62,5%`: a casa decimal é
 * ruído de amostragem tipografado como se fosse medida. O limiar em 100 é
 * convencional, mas ter QUALQUER limiar é o que impede a interface de sugerir
 * resolução que o experimento não tem.
 */
export function percentual(
  valor: number | null | undefined,
  n?: number
): string {
  if (valor === null || valor === undefined || Number.isNaN(valor))
    return AUSENTE;
  const casas = n !== undefined && n < 100 ? 0 : 1;
  return (valor * 100).toFixed(casas) + "%";
}

/**
 * Coeficiente (α, κ, τ_b, δ de Cliff, lift): duas casas, sinal explícito.
 *
 * Não são proporções e não viram percentual. Um κ de 0,71 não é "71% de
 * alguma coisa" — mostrá-lo como percentual convida exatamente essa leitura.
 * O sinal explícito importa em τ_b e no lift, onde a direção é o resultado.
 */
export function coeficiente(valor: number | null | undefined): string {
  if (valor === null || valor === undefined || Number.isNaN(valor))
    return AUSENTE;
  const texto = Math.abs(valor).toFixed(2);
  if (valor > 0) return texto;
  if (valor < 0) return `−${texto}`; // typographic minus, not a hyphen
  return texto;
}

/**
 * Distância em PONTOS percentuais, com sinal explícito: `+18`, `−6`.
 *
 * Não é `percentual`, e a diferença é de significado. `18%` é uma taxa; `+18` é
 * o quanto uma taxa está acima do empate — e escrever a segunda com o símbolo
 * da primeira faz o recorte por categoria parecer nove taxas soltas em vez de
 * nove desvios do mesmo nulo.
 *
 * O sinal é o SEGUNDO canal da direção, além da coluna em que a linha caiu:
 * cor sozinha não bastaria, e posição sozinha some quando alguém copia a linha
 * para outro lugar.
 *
 * A precisão segue o n, pela mesma razão de `percentual` — uma categoria com 30
 * pares decididos não sustenta a casa decimal.
 */
export function pontos(valor: number | null | undefined, n?: number): string {
  if (valor === null || valor === undefined || Number.isNaN(valor))
    return AUSENTE;
  const casas = n !== undefined && n < 100 ? 0 : 1;
  const texto = (Math.abs(valor) * 100).toFixed(casas);
  if (valor > 0) return `+${texto}`;
  if (valor < 0) return `−${texto}`; // typographic minus, not a hyphen
  return texto;
}

/** Valor-p: 3 casas, e um piso — abaixo dele o número não é interpretável. */
export function valorP(valor: number | null | undefined): string {
  if (valor === null || valor === undefined || Number.isNaN(valor))
    return AUSENTE;
  if (valor < 0.001) return "p < 0.001";
  return `p = ${valor.toFixed(3)}`;
}

/**
 * Uma fração de contagens, como percentual. `—` quando o total é zero.
 *
 * Zero de zero NÃO é 0%: "nada escalou" numa conversa que não aconteceu é uma
 * afirmação sobre turnos que não existem. A mesma distinção que
 * `routing/live.py:taxa_de_escalacao` faz no servidor, e ela existe nos dois
 * lados porque a tela também calcula a taxa enquanto o turno corre.
 */
export function taxa(
  parte: number | null | undefined,
  total: number | null | undefined
): string {
  if (!total || total <= 0) return AUSENTE;
  if (parte === null || parte === undefined) return AUSENTE;
  return percentual(parte / total, total);
}

/** Contagem inteira. Zero é um valor legítimo e aparece como `0`. */
export function contagem(valor: number | null | undefined): string {
  if (valor === null || valor === undefined || Number.isNaN(valor))
    return AUSENTE;
  return new Intl.NumberFormat("en-US").format(Math.round(valor));
}

/**
 * Intervalo escrito COMO intervalo: `62% [48–75]`.
 *
 * Ponto e limites são um objeto. Separá-los na tela convida a citar o ponto
 * sem o intervalo, que é precisamente o hábito que a plataforma existe para
 * combater.
 */
export function intervalo(
  ponto: number | null | undefined,
  baixo: number | null | undefined,
  alto: number | null | undefined,
  n?: number
): string {
  const p = percentual(ponto, n);
  if (
    baixo === null ||
    baixo === undefined ||
    alto === null ||
    alto === undefined
  )
    return p;
  return `${p} [${percentual(baixo, n)}–${percentual(alto, n)}]`;
}

/** SHA de git: 7 caracteres é a convenção do próprio git. */
export function shaCurto(sha: string | null | undefined, tamanho = 7): string {
  if (!sha) return AUSENTE;
  return sha.slice(0, tamanho);
}

/** SHA-256 de conteúdo: 12 caracteres. Colisão acidental é irrelevante aqui. */
export function hashCurto(sha: string | null | undefined): string {
  return shaCurto(sha, 12);
}

/**
 * Carimbo ISO como data legível. Devolve o cru se não parsear — melhor um
 * texto estranho na tela que `Invalid Date`.
 */
export function dataHora(iso: string | null | undefined): string {
  if (!iso) return AUSENTE;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const idioma =
    typeof document === "undefined" ? "en-GB" : document.documentElement.lang;
  return new Intl.DateTimeFormat(idioma || "en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(d);
}

/**
 * Duração a partir de um total em MILISSEGUNDOS.
 *
 * Existe porque três telas tinham o número em ms na mão e nenhuma função aqui
 * aceitava isso: `duracao()` pedia dois carimbos ISO. As três escreveram
 * `(ms / 1000).toFixed(1) + "s"` inline — o `PipelineRail`, o `RelayPage` e a
 * `Arena` —, e a régua de corte passou a existir em três lugares. Quando o
 * primeiro passo de pipeline passar de um minuto, dois deles vão continuar
 * imprimindo `73.4s`.
 *
 * ## A casa decimal aparece e desaparece, e isso é a regra
 *
 * Abaixo de 10s a casa decimal é informação: um turno de 0,6s e um de 1,2s são
 * decisões diferentes do roteador, e arredondar os dois para "1s" apaga
 * justamente o que a tela existe para mostrar. De 10s em diante ela é falsa
 * precisão — ninguém decide nada com o décimo de segundo de um lote de 43s.
 *
 * É a mesma ideia de `percentual`, onde a precisão segue o `n`: o formato
 * relata quanto o instrumento consegue afirmar, e não o quanto sabe escrever.
 */
export function duracaoMs(ms: number | null | undefined): string {
  if (ms === null || ms === undefined || !Number.isFinite(ms) || ms < 0)
    return AUSENTE;
  if (ms < 10_000) return `${(ms / 1000).toFixed(1)}s`;
  if (ms < 60_000) return `${Math.round(ms / 1000)}s`;
  const minutos = Math.floor(ms / 60_000);
  if (minutos < 60) return `${minutos}min`;
  return `${Math.floor(minutos / 60)}h${String(minutos % 60).padStart(2, "0")}`;
}

/**
 * Duração entre dois carimbos, para runs que registraram o fim.
 *
 * Delega em `duracaoMs`: a régua de corte mora num lugar só, senão um run de
 * 90 minutos e um turno de 90 minutos se escrevem diferente.
 */
export function duracao(
  inicio: string | null | undefined,
  fim: string | null | undefined
): string {
  if (!inicio || !fim) return AUSENTE;
  return duracaoMs(new Date(fim).getTime() - new Date(inicio).getTime());
}

/**
 * O intervalo exclui o nulo?
 *
 * A pergunta que decide se existe resultado. Fica aqui, e não numa tela, para
 * que o rótulo textual e a forma da barra nunca possam discordar.
 */
export function excluiONulo(
  baixo: number | null | undefined,
  alto: number | null | undefined,
  nulo = 0.5
): boolean {
  if (
    baixo === null ||
    baixo === undefined ||
    alto === null ||
    alto === undefined
  )
    return false;
  return baixo > nulo || alto < nulo;
}
