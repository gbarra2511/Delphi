import { lazy, Suspense, type ReactNode } from "react";
import { ThinkingOrb, type OrbState } from "thinking-orbs";
import { BorderBeam, type BorderBeamSize } from "border-beam";
import type { MetalFxPreset, MetalFxVariant } from "metal-fx";
import { useEscuroNoDocumento } from "../lib/tema";
import { useMovimentoReduzido } from "../lib/movimento";

/*
  O METAL CHEGA DEPOIS, e é o único dos quatro que espera.

  Ele é o mais pesado com folga — traz o shader de metal líquido e o motor de
  WebGL —, e nenhuma tela precisa dele para ser lida: o anel decora um botão que
  já funciona, e o título já está escrito. Carregá-lo junto do resto atrasaria a
  primeira pintura de toda a aplicação por causa de um enfeite.

  Enquanto não chega, o `fallback` é o próprio filho: o botão real, clicável, no
  mesmo lugar. Não há buraco nem salto de layout — só o anel que aparece um
  instante depois.
*/
const MetalFx = lazy(() =>
  import("metal-fx").then((m) => ({ default: m.MetalFx }))
);
const MetalText = lazy(() =>
  import("metal-fx").then((m) => ({ default: m.MetalText }))
);

/**
 * Os efeitos de movimento, presos ao tema do Delphi.
 *
 * ## Por que um invólucro, e não a biblioteca direto na tela
 *
 * As três bibliotecas têm um `theme="auto"`, e as três erram aqui de jeitos
 * diferentes. O metal e o feixe leem só `prefers-color-scheme` — o sistema
 * operacional —, e o Delphi tem o próprio seletor: com o SO claro e o Delphi
 * escuro, o efeito desenha para o fundo errado. O orbe lê a classe `dark`, e
 * acerta sobre a página; erra sobre a superfície INVERTIDA — o compositor, a
 * ação preta, o passo que está correndo —, onde o fundo é o oposto do tema.
 *
 * Então o tema não é escolhido pela biblioteca: é derivado de duas perguntas
 * que só a tela sabe responder — o documento está escuro? o efeito está sobre a
 * página ou sobre uma superfície invertida?
 *
 * ## Movimento reduzido
 *
 * O orbe já congela sozinho. O feixe e o metal animam por `requestAnimationFrame`
 * e WebGL, que o `base.css` não alcança, e são parados aqui.
 */

/**
 * Sobre que superfície o efeito desenha.
 *
 * - `pagina` acompanha o tema.
 * - `invertido` é `bg-action`/`bg-inverse`, que troca de lado com o tema.
 * - `escuro` é escuro nos dois temas — o azul da ação agêntica.
 */
export type Fundo = "pagina" | "invertido" | "escuro";

function temaDoFundo(escuro: boolean, fundo: Fundo): "dark" | "light" {
  const fundoEscuro =
    fundo === "escuro" ? true : fundo === "pagina" ? escuro : !escuro;
  return fundoEscuro ? "dark" : "light";
}

/**
 * O orbe de pontos: um processo acontecendo agora.
 *
 * O `estado` é o VERBO do processo, e cada tela escolhe o que está fazendo —
 * `composing` para texto sendo gerado, `solving` para o juiz, `connecting`
 * para a chamada remota. Dois tamanhos só, e são desenhos diferentes: 20 para
 * caber numa linha de texto, 64 para ocupar o lugar de um avatar.
 *
 * Sem `rotulo` ele é decorativo e some da árvore de acessibilidade: quase
 * sempre há um texto ou um `aria-label` ao lado dizendo o mesmo.
 */
export function Orbe({
  estado,
  tamanho = 20,
  fundo = "pagina",
  rotulo,
  className = "",
}: {
  estado: OrbState;
  tamanho?: 20 | 64;
  fundo?: Fundo;
  rotulo?: string;
  className?: string;
}) {
  const escuro = useEscuroNoDocumento();
  return (
    <ThinkingOrb
      state={estado}
      size={tamanho}
      theme={temaDoFundo(escuro, fundo)}
      aria-label={rotulo}
      aria-hidden={rotulo ? undefined : true}
      className={`flex-none ${className}`.trim()}
    />
  );
}

/**
 * O feixe que corre pela borda: esta caixa está trabalhando.
 *
 * **Monocromático, sempre.** A biblioteca nasce arco-íris, e no Delphi matiz é
 * estado epistêmico — um compositor com borda colorida diria alguma coisa sobre
 * a resposta que ainda nem chegou. O feixe diz só "em andamento", e isso cabe
 * em tinta.
 *
 * `ativo` liga e desliga com o próprio esmaecimento da biblioteca, então a
 * caixa não pisca quando o turno termina.
 */
export function Feixe({
  children,
  tipo = "md",
  ativo = true,
  fundo = "pagina",
  forca = 1,
  className,
}: {
  children: ReactNode;
  tipo?: BorderBeamSize;
  ativo?: boolean;
  fundo?: Fundo;
  forca?: number;
  className?: string;
}) {
  const escuro = useEscuroNoDocumento();
  const reduzido = useMovimentoReduzido();
  return (
    <BorderBeam
      size={tipo}
      colorVariant="mono"
      staticColors
      theme={temaDoFundo(escuro, fundo)}
      active={ativo && !reduzido}
      strength={forca}
      className={className}
    >
      {children}
    </BorderBeam>
  );
}

/**
 * O anel de metal líquido em volta de UMA ação.
 *
 * Um por região, no máximo: o metal é a coisa mais chamativa que existe nesta
 * interface, e dois lado a lado brigam pelo mesmo olhar. Prata por padrão — o
 * material da biblioteca é o mesmo nos três presets, e prata é o único que não
 * acrescenta matiz.
 *
 * `brilho` desliga o halo que a biblioteca desenha em volta do anel. Ele vaza
 * para fora do botão por definição, e num botão colado noutra superfície — o de
 * convocar o júri, logo acima do compositor — a mancha cai sobre a caixa de
 * texto e parece sujeira na tela, não luz no botão.
 *
 * Sem WebGL2 a biblioteca devolve o filho puro; não há estado quebrado.
 */
export function Metal({
  children,
  variante = "button",
  fundo = "pagina",
  preset = "silver",
  forca = 1,
  brilho = true,
  className,
}: {
  children: ReactNode;
  variante?: MetalFxVariant;
  fundo?: Fundo;
  preset?: MetalFxPreset;
  forca?: number;
  brilho?: boolean;
  className?: string;
}) {
  const escuro = useEscuroNoDocumento();
  const reduzido = useMovimentoReduzido();
  return (
    <Suspense fallback={children}>
      <MetalFx
        variant={variante}
        preset={preset}
        theme={temaDoFundo(escuro, fundo)}
        paused={reduzido}
        strength={forca}
        disableGlow={!brilho}
        className={className}
      >
        {children}
      </MetalFx>
    </Suspense>
  );
}

/**
 * Texto com metal dentro das letras. Só para TÍTULO curto.
 *
 * A biblioteca desenha a linha sem quebra (`white-space: nowrap`), então uma
 * frase longa estoura a coluna no celular. `fonte` é um token de tipografia —
 * `var(--type-page-title)` —, e não um tamanho escrito à mão: a máscara do metal
 * lê a fonte calculada do DOM, e o token resolve ali como em qualquer outro
 * lugar.
 *
 * Com movimento reduzido fica o texto puro, na mesma fonte e na mesma cor.
 *
 * ## O espaçamento entre letras é zerado AQUI, e isso não é estilo
 *
 * A máscara do metal é o texto desenhado num `<canvas>`, e o Chrome aplica ao
 * texto do canvas o `letter-spacing` HERDADO pelo elemento. A biblioteca zera o
 * espaçamento no `span` que ela renderiza, mas o canvas é irmão dele, não filho
 * — ele herda do título em volta. Com `tracking-tight` (−0,5px) no `h1`, o metal
 * saía 12px mais estreito que as letras do DOM numa frase de 24 caracteres, e a
 * tela mostrava o título duas vezes, uma por cima da outra. Nada errava: só o
 * screenshot contou.
 */
export function TextoMetalico({
  children,
  fonte,
  className,
}: {
  children: string;
  fonte: string;
  className?: string;
}) {
  const escuro = useEscuroNoDocumento();
  const reduzido = useMovimentoReduzido();
  const puro = (
    <span
      className={className}
      style={{ font: fonte, color: "var(--text-primary)" }}
    >
      {children}
    </span>
  );
  if (reduzido) return puro;
  return (
    <span style={{ letterSpacing: "normal" }}>
      <Suspense fallback={puro}>
        <MetalText
          font={fonte}
          color="var(--text-primary)"
          theme={temaDoFundo(escuro, "pagina")}
          className={className}
        >
          {children}
        </MetalText>
      </Suspense>
    </span>
  );
}
