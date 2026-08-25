# Tokens do Delphi Design System

**Estes arquivos são copiados, não escritos.** Vieram verbatim de
`Delphi Design System.zip → tokens/`. Editar um valor aqui à mão faz o código
divergir do design system na primeira atualização dele, e a divergência é
silenciosa — nada quebra, a tela só fica um pouco errada.

Para mudar um valor: mude no design system e recopie o arquivo.

## As três camadas

```
colors.css       primitivas — ink, grey, slate, violet, semânticas, dark
typography.css   famílias, tamanhos, pesos, e os papéis (--type-metric etc.)
spacing.css      grade de 4px + constantes de layout
radius.css       cantos
elevation.css    sombras + o anel de foco
motion.css       durações + curvas
        ↓
semantic.css     os APELIDOS que os componentes referenciam
```

A regra que faz isso valer a pena: **componente nunca lê a escala crua**. Um
card usa `--surface-card`, não `--white`; um veredito decisivo usa
`--state-decisive-fg`, não `--green-800`. Repintar a aplicação inteira vira
editar `semantic.css` e mais nada.

## Como isso convive com o Tailwind

O preset (`../design-preset.js`) mantém as escalas **primitivas** como hex,
porque o modificador de alfa do Tailwind (`bg-red-900/20`) não funciona sobre
`var(--x)` quando a variável guarda um hex — e há 56 usos desses no código.

A camada **semântica** entra como utilitários que apontam para as vars. Então:

```
bg-red-900/20        primitiva, hex, alfa funciona
text-primary         semântica, var(--text-primary)
```

## O que NÃO foi copiado

`tokens/base.css` e `tokens/components.css` do design system. O primeiro
duplica resets que o nosso `base.css` já faz; o segundo é uma camada de classes
`dx-*` para consumidores sem Tailwind. Aqui os componentes React já existem e
são tipados — a camada de classe seria um segundo jeito de fazer a mesma coisa.
