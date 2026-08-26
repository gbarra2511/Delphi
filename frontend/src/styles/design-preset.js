/**
 * Preset de tema do Delphi — design system `gustavo-frontend`.
 *
 * PRETO E BRANCO. Não há cor de marca: a hierarquia sai de peso, tamanho e
 * densidade de cinza. `#0E131F` é o preto; o branco é o fundo.
 *
 * A escala continua chamando `accent` de propósito — é o nome que todo
 * componente do sistema usa em ação primária, foco e destaque. Trocar o
 * conteúdo da escala repinta a aplicação inteira sem tocar em uma tela.
 */

/* ──────────────────────────────────────────────────────────────
 * PALETA — troque pelos hexes do projeto.
 *
 * Só três escalas são exigidas pelo sistema:
 *   accent   → ação primária, foco, link, seleção
 *   dark     → superfícies do tema escuro (base → elevated → hover → border)
 *   skeleton → lê as CSS vars do base.css; não precisa mexer
 *
 * As cores semânticas (red, yellow, orange, blue, green) usam os padrões do
 * Tailwind de propósito: são convenção universal, não identidade de marca.
 * ────────────────────────────────────────────────────────────── */
const palette = {
  /**
   * Escala neutra da marca. O `#0E131F` fica no 600.
   *
   * Chamava-se `accent` e virou `ink` quando o violeta entrou. A renomeacao
   * foi deliberada e nao mecanica: `accent` agora e o violeta, e deixar o
   * nome antigo apontando para o preto faria `focus:ring-accent-500` (que
   * DEVE ser violeta) e `bg-accent-600` (que deve continuar preto) resolverem
   * para a mesma cor em silencio. Renomear forcou cada uso a se declarar.
   */
  ink: {
    50: '#f7f8f9',
    100: '#eceef1',
    200: '#d8dce1',
    300: '#b4bcc6',
    400: '#7b8798',
    500: '#3f4856',
    600: '#0E131F',
    700: '#0a0e17',
    800: '#070a10',
    900: '#04060a',
    950: '#020305',
  },

  /**
   * Cinza da segunda série. Em preto e branco duas séries não podem ser
   * distinguidas por matiz — não há matiz. Quem diferencia é a FORMA: a
   * coluna A leva ponto sólido e filete cheio; a B, ponto vazado e filete
   * tracejado (ver `base.css`). O cinza sozinho não bastaria.
   */
  sky: {
    50: '#f7f8f9',
    100: '#eceef1',
    200: '#d8dce1',
    300: '#b4bcc6',
    400: '#8b95a3',
    500: '#6b7685',
    600: '#525b68',
    700: '#3f4650',
    800: '#2c313a',
    900: '#1a1e26',
    950: '#0E131F',
  },


  /**
   * Superfícies do tema escuro. É elevação, não decoração: cada degrau tem um
   * papel fixo, e é isso que mantém a hierarquia legível no escuro.
   */
  /**
   * Superfícies do tema escuro, ancoradas no `#0E131F` da marca. O padrão da
   * aplicação agora é CLARO — isto continua definido para quem alternar.
   */
  dark: {
    DEFAULT: '#0E131F',
    elevated: '#171D2B',
    hover: '#212838',
    border: '#2C3446',
    50: '#e9eaec',
    100: '#d2d4d8',
    200: '#a5a9b1',
    300: '#777d8a',
    400: '#4a5263',
    500: '#0E131F',
    600: '#0b0f18',
    700: '#080b12',
    800: '#06070c',
    900: '#030406',
  },

  /**
   * O preto da marca entra COMO `gray-900`, em vez de virar um token novo.
   *
   * `text-gray-900` já é a classe de texto primário em todo componente do
   * sistema; sobrescrever o degrau faz o `#0E131F` valer em toda a aplicação
   * sem tocar em nenhum arquivo de tela. O `extend` faz merge, então o resto
   * da escala cinza do Tailwind continua igual.
   */
  gray: {
    900: '#0E131F',
  },

  /**
   * Violeta — o ACENTO DE INTERFACE, e a unica cor de marca que existe.
   *
   * Cinco lugares, e nenhum a mais: anel de foco, filete do item ativo da
   * navegacao, link e selecao, cursor de streaming, e UM botao agentico por
   * tela. Violeta ao lado de um numero e bug — cor aqui carrega estado
   * epistemico, e o acento nao e estado epistemico nenhum.
   *
   * Note que `accent` NAO aponta para ca. A acao primaria continua preta.
   */
  violet: {
    50: '#f6f4ff',
    100: '#ece7ff',
    200: '#dbd2ff',
    300: '#bfaeff',
    400: '#9d84ff',
    500: '#7c56ff',
    600: '#6a3df0',
    700: '#5729cc',
    800: '#431f9e',
    900: '#2f1670',
  },

  skeleton: {
    DEFAULT: 'rgb(var(--skeleton-base) / <alpha-value>)',
    dark: 'rgb(var(--skeleton-base) / <alpha-value>)',
  },
};

/**
 * A camada SEMANTICA, como utilitarios que apontam para as vars de `ds/`.
 *
 * As escalas acima sao primitivas e ficam em hex, porque o modificador de alfa
 * do Tailwind (`bg-red-900/20`) nao funciona sobre `var(--x)` quando a
 * variavel guarda um hex — e ha dezenas desses usos no codigo.
 *
 * Separado POR EIXO, e nao num mapa unico de `colors`, de proposito: uma
 * chave `primary` em `colors` geraria `bg-primary` valendo a cor de TEXTO
 * primaria. Utilitario que existe e nao quer dizer nada e pior que utilitario
 * que falta — alguem vai usa-lo.
 */

/** Texto. `muted` e o `—` de uma medida ausente: le como buraco, nao valor. */
const textoSemantico = {
  primary: 'var(--text-primary)',
  secondary: 'var(--text-secondary)',
  tertiary: 'var(--text-tertiary)',
  muted: 'var(--text-muted)',
  inverse: 'var(--text-inverse)',
  /* Sobre a caixa escura. Existe porque `text-tertiary` ali dava 3,4:1. */
  'inverse-muted': 'var(--text-inverse-muted)',
  link: 'var(--text-link)',
};

/** Superficies. Numa pagina branca a elevacao vem de borda + sombra. */
const superficieSemantica = {
  page: 'var(--surface-page)',
  card: 'var(--surface-card)',
  sunken: 'var(--surface-sunken)',
  raised: 'var(--surface-hover)',
  pressed: 'var(--surface-active)',
  inverse: 'var(--surface-inverse)',
};

const bordaSemantica = {
  subtle: 'var(--border-subtle)',
  default: 'var(--border-default)',
  strong: 'var(--border-strong)',
  accent: 'var(--border-accent)',
};

/**
 * O que atravessa os tres eixos: estado epistemico, identidade de modelo, e o
 * acento de interface. Esses sim entram em `colors`, porque um veredito
 * decisivo precisa de fundo, texto e borda da mesma familia.
 *
 * `accent` aqui e o VIOLETA. A acao primaria continua preta e sai de
 * `--action-primary-bg` — sao tokens separados de proposito, e confundi-los
 * pintaria de violeta todo botao da aplicacao.
 */
const transversal = {
  accent: {
    DEFAULT: 'var(--accent)',
    strong: 'var(--accent-strong)',
    soft: 'var(--accent-soft)',
    on: 'var(--accent-on-soft)',
  },
  action: {
    DEFAULT: 'var(--action-primary-bg)',
    hover: 'var(--action-primary-bg-hover)',
    active: 'var(--action-primary-bg-active)',
    fg: 'var(--action-primary-fg)',
  },
  decisive: {
    fg: 'var(--state-decisive-fg)',
    bg: 'var(--state-decisive-bg)',
    border: 'var(--state-decisive-border)',
    dot: 'var(--state-decisive-dot)',
  },
  inconclusive: {
    fg: 'var(--state-inconclusive-fg)',
    bg: 'var(--state-inconclusive-bg)',
    border: 'var(--state-inconclusive-border)',
    dot: 'var(--state-inconclusive-dot)',
  },
  degraded: {
    fg: 'var(--state-degraded-fg)',
    bg: 'var(--state-degraded-bg)',
    border: 'var(--state-degraded-border)',
    dot: 'var(--state-degraded-dot)',
  },
  invalid: {
    fg: 'var(--state-invalid-fg)',
    bg: 'var(--state-invalid-bg)',
    border: 'var(--state-invalid-border)',
    dot: 'var(--state-invalid-dot)',
  },
  datum: {
    fg: 'var(--state-data-fg)',
    bg: 'var(--state-data-bg)',
    border: 'var(--state-data-border)',
    dot: 'var(--state-data-dot)',
  },
  model: {
    a: 'var(--model-a)',
    b: 'var(--model-b)',
  },
};

/* ──────────────────────────────────────────────────────────────
 * ESTRUTURA — o design system propriamente dito.
 * ────────────────────────────────────────────────────────────── */
export default {
  darkMode: 'class',
  theme: {
    extend: {
      colors: { ...palette, ...transversal },
      textColor: textoSemantico,
      backgroundColor: superficieSemantica,
      borderColor: bordaSemantica,

      /** 375px: o iPhone mini/SE, onde as telas quebram primeiro. */
      screens: {
        xs: '375px',
      },

      /**
       * O degrau de 11px. E a linha de META do produto: titulo de grupo da
       * navegacao, id de run, tecla. Abaixo de `xs` do Tailwind, que e 12.
       */
      fontSize: {
        '2xs': ['0.6875rem', { lineHeight: '1.375' }],

        /*
         * OS DEGRAUS FLUIDOS DA ENTRADA.
         *
         * A tela inicial escala de 30px a 96px conforme a largura, e isso e
         * deliberado: um titulo cravado em 96px quebra a 375px, e um cravado em
         * 30px desperdicia um monitor. `clamp` resolve, mas cravar
         * `text-[clamp(...)]` na tela poria a escala DENTRO do componente — que
         * e exatamente o que `ds/typography.css` existe para impedir.
         *
         * Em `rem` e `vw`, sem `px`: a pessoa que aumenta o tamanho de fonte do
         * navegador continua sendo obedecida, o que um `clamp` em px ignora.
         */
        wordmark: ['clamp(2.875rem, 7vw, 6rem)', { lineHeight: '1', letterSpacing: '-0.045em' }],
        hero: ['clamp(1.875rem, 4.6vw, 3.75rem)', { lineHeight: '1', letterSpacing: '-0.036em' }],
        display: ['clamp(1.875rem, 4.2vw, 3.25rem)', { lineHeight: '1.02', letterSpacing: '-0.034em' }],
        section: ['clamp(1.375rem, 2.6vw, 1.875rem)', { lineHeight: '1.12', letterSpacing: '-0.024em' }],
      },

      /*
       * Espaco fluido, pela mesma razao dos degraus de tipo acima: a entrada
       * respira num monitor e encolhe num telefone, e o valor tem de vir da
       * escala e nao de um `p-[clamp(...)]` solto na tela.
       */
      spacing: {
        'fluid-sm': 'clamp(0.875rem, 2.4vw, 1.5rem)',
        'fluid-md': 'clamp(1rem, 3vw, 2rem)',
        'fluid-lg': 'clamp(2rem, 5vw, 4rem)',
        'fluid-xl': 'clamp(2.875rem, 6vw, 5.75rem)',
      },

      /**
       * `fluid` e a curva-assinatura: rapida na saida, longa no assentamento.
       * Nada ultrapassa e nada quica — uma ferramenta que reporta medicao nao
       * deve saltar.
       */
      transitionTimingFunction: {
        fluid: 'cubic-bezier(0.32, 0.72, 0, 1)',
      },

      fontFamily: {
        /*
         * SF Pro. A Apple não licencia webfont, então não existe pacote npm
         * legítimo: a pilha do sistema é o caminho certo, e num Mac ela
         * resolve para o SF Pro de verdade. `-apple-system` cobre Safari,
         * `BlinkMacSystemFont` cobre Chrome, e os nomes explícitos cobrem
         * quem tiver as famílias instaladas. Fora de macOS cai para
         * Segoe UI / Roboto, que é o comportamento desejado.
         */
        sans: [
          '-apple-system', 'BlinkMacSystemFont', '"SF Pro Text"', '"SF Pro Display"',
          'system-ui', '"Segoe UI"', 'Roboto', 'sans-serif',
        ],
        heading: [
          '-apple-system', 'BlinkMacSystemFont', '"SF Pro Display"', '"SF Pro Text"',
          'system-ui', '"Segoe UI"', 'Roboto', 'sans-serif',
        ],
        mono: ['"JetBrains Mono Variable"', 'ui-monospace', '"SF Mono"', 'monospace'],
      },

      /**
       * No escuro, sombra preta não aparece. A escala espelha a do Tailwind,
       * mas com a cor da borda (`dark.border`) e opacidade maior, de modo que
       * `dark:shadow-dark-md` seja substituição direta de `shadow-md`.
       */
      boxShadow: {
        /* O anel de foco duplo, e o halo suave do acento. Ficam como sombra
         * nomeada porque alfa sobre `var(--x)` em hex nao funciona no
         * Tailwind — e o violeta do foco precisa de alfa. */
        focus: 'var(--ring-focus)',
        'accent-soft': 'var(--ring-accent-soft)',
        'dark-sm': '0 1px 2px 0 rgba(42, 47, 63, 0.3)',
        'dark-DEFAULT': '0 1px 3px 0 rgba(42, 47, 63, 0.4), 0 1px 2px -1px rgba(42, 47, 63, 0.4)',
        'dark-md': '0 4px 6px -1px rgba(42, 47, 63, 0.4), 0 2px 4px -2px rgba(42, 47, 63, 0.4)',
        'dark-lg': '0 10px 15px -3px rgba(42, 47, 63, 0.4), 0 4px 6px -4px rgba(42, 47, 63, 0.4)',
        'dark-xl': '0 20px 25px -5px rgba(42, 47, 63, 0.5), 0 10px 10px -5px rgba(42, 47, 63, 0.4)',
        'dark-2xl': '0 25px 50px -12px rgba(42, 47, 63, 0.6)',
      },

      animation: {
        'bounce-slow': 'bounce 2s infinite',
        'fade-in': 'fadeIn 0.6s ease-out',
        'slide-up': 'slideUp 0.35s cubic-bezier(0.32, 0.72, 0, 1)',
        'fade-in-up': 'fadeInUp 0.8s ease-out',
        'fade-in-down': 'fadeInDown 0.8s ease-out',
        'blob': 'blob 7s infinite',
        'skeleton-wave': 'skeleton-wave 1.5s ease-in-out infinite',
        'pulse-logo': 'pulseLogo 2s ease-in-out infinite',
        'preloader-fade-in': 'preloaderFadeIn 0.3s ease-out forwards',
      },

      keyframes: {
        fadeIn: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        slideUp: {
          '0%': { opacity: '0', transform: 'translateY(24px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        fadeInUp: {
          '0%': { opacity: '0', transform: 'translateY(20px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        fadeInDown: {
          '0%': { opacity: '0', transform: 'translateY(-20px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        blob: {
          '0%': { transform: 'translate(0px, 0px) scale(1)' },
          '33%': { transform: 'translate(30px, -50px) scale(1.1)' },
          '66%': { transform: 'translate(-20px, 20px) scale(0.9)' },
          '100%': { transform: 'translate(0px, 0px) scale(1)' },
        },
        pulseLogo: {
          '0%, 100%': { transform: 'scale(1)', opacity: '0.7' },
          '50%': { transform: 'scale(1.08)', opacity: '1' },
        },
        preloaderFadeIn: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
      },
    },
  },
  plugins: [],
};
