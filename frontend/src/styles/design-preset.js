/**
 * Preset de tema do Morada Arena — design system `gustavo-frontend`.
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
   * Escala neutra. O `#0E131F` fica no 600 — degrau que a convenção usa em
   * ação primária —, então o botão principal é o preto exato. Os degraus
   * abaixo dele são pretos progressivamente mais densos; os acima são os
   * cinzas que carregam estado e superfície.
   */
  accent: {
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

  skeleton: {
    DEFAULT: 'rgb(var(--skeleton-base) / <alpha-value>)',
    dark: 'rgb(var(--skeleton-base) / <alpha-value>)',
  },
};

/* ──────────────────────────────────────────────────────────────
 * ESTRUTURA — o design system propriamente dito.
 * ────────────────────────────────────────────────────────────── */
export default {
  darkMode: 'class',
  theme: {
    extend: {
      colors: palette,

      /** 375px: o iPhone mini/SE, onde as telas quebram primeiro. */
      screens: {
        xs: '375px',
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
