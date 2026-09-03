# A marca do Delphi

Um **conclave**, e a medida em que ele converge: cinco jurados em arco sobre a
régua. É literalmente a arquitetura de júri da plataforma — jurados de famílias
diferentes julgam sem se ver, os vereditos são agregados, e a concordância entre
eles é *medida* em vez de suposta.

Todos os arquivos são SVG, `viewBox` de 24 (marca) ou 32 (selo), com
`width`/`height` de 256 px só para o slide importar num tamanho usável. Vetor
escala sem perda — pode esticar à vontade.

## Qual usar

O nome diz **o fundo**, e não a cor do traço. É a convenção que evita usar o
arquivo errado, que é o único jeito de uma marca de uma cor dar errado.

| Arquivo | Cor | Onde |
|---|---|---|
| `delphi-tinta.svg` | `#0E131F` | fundo claro — **o padrão** |
| `delphi-branco.svg` | `#FFFFFF` | fundo escuro |
| `delphi-azure.svg` | `#3170CF` | fundo claro, quando o slide pede cor |
| `delphi-azure-claro.svg` | `#97B6E8` | fundo escuro, quando o slide pede cor |
| `delphi-cinza.svg` | `#6B7280` | uso secundário: rodapé, marca d'água |
| `delphi-selo-tinta.svg` | círculo tinta, marca branca | canto de slide claro |
| `delphi-selo-branco.svg` | círculo branco, marca tinta | sobre foto ou fundo escuro |
| `delphi-selo-azure.svg` | círculo azure, marca branca | capa do deck |

Os selos existem porque a marca solta some sobre foto: o círculo cheio dá a ela
um fundo próprio sem precisar de caixa branca em volta.

## As cores são as do produto

`#0E131F` é o preto da marca, `#3170CF` é o acento da interface — a mesma matiz
da tinta com croma, e não uma cor trazida de fora. Todas saem de
`frontend/src/styles/ds/colors.css`.

## Uma ressalva, e ela é do design system

**Dentro do produto a marca é de uma cor só, e isso é regra:** cor ali é estado
epistêmico, nunca identidade. Um favicon de duas cores dizia qual modelo era
qual, na aba do navegador, antes de o experimento dizer qualquer coisa — e
valência aplicada a identidade é exatamente o viés que a plataforma existe para
medir.

Slide é outro contexto: o fundo muda, e a marca precisa acompanhar. As variantes
coloridas daqui servem a isso. **Não as leve para dentro da interface**, e não
use duas cores na mesma marca.

## Se precisar de outro formato

PNG a partir de qualquer um destes:

```bash
# 1024 px, fundo transparente
rsvg-convert -w 1024 brand/delphi-tinta.svg -o delphi-tinta.png
```

Keynote e PowerPoint importam SVG direto — só arraste o arquivo.
