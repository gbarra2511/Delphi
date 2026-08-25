# Linguagem visual

O par deste documento é [`ARCHITECTURE.md`](ARCHITECTURE.md), que responde
*onde eu ponho isto*. Aqui a pergunta é **com que aparência**, e a resposta
nunca é "o que ficou bonito": é uma regra que se pode citar numa revisão.

A base é o design system `gustavo-frontend` — escalas de tipografia, espaço,
elevação, os arquétipos de tela e as armadilhas de mobile. Este arquivo
registra o que é **específico do Delphi**, e onde ele diverge do sistema de
propósito.

---

## 1. A premissa

Esta interface serve para ler medições **das quais é preciso poder
desconfiar**. Isso não é uma figura de linguagem: metade do que a plataforma
reporta é sobre o próprio instrumento — o juiz erra, e o quanto ele erra é um
número na tela ao lado do resultado.

Uma tela que apresenta "62% de vitória" com a mesma confiança visual com que
apresenta "o juiz concorda com humanos em 71% dos casos" está mentindo pela
diagramação. A hierarquia visual precisa carregar a hierarquia epistêmica.

Daí saem as duas leis abaixo. Elas não são estilo; são a tradução do método
para pixels.

---

## 2. Primeira lei — cor é estado epistêmico, nunca identidade

> **O acromático diz o que foi medido. O cromático diz o quanto se pode
> confiar na medição.**

O Delphi é preto e branco por decisão, e a decisão tem motivo. Se o modelo A
fosse azul e o B laranja, a interface teria dito qual é o bom antes de o
experimento dizer — cor carrega valência, e valência aplicada a *identidade* é
exatamente o viés que a plataforma existe para medir. Um leitor que já viu o
verde não lê mais o intervalo de confiança.

Então a cor é reservada, e o que ela significa é fixo:

| Cor | Significa | Onde aparece |
|---|---|---|
| **acromático** (preto, branco, cinza) | **dado** — modelos, runs, contagens, texto, hashes | tudo, por padrão |
| **âmbar** | o **instrumento está degradado** — mas o run vale | inconsistência alta, viés posicional significativo, correlação com verbosidade, α abaixo do limiar, árvore de git suja |
| **vermelho** | o run **não sustenta afirmação** | modo rápido, rodou em CPU, manifesto incompleto, juiz indisponível |
| **verde** | o desfecho é **decisivo** — o IC exclui o nulo | e em nenhum outro lugar |
| **cinza** | **inconclusivo** — o padrão honesto | IC que atravessa o nulo, métrica não estimável |

Três consequências que valem escrever:

**Verde é raro e caro.** Ele aparece quando o intervalo de confiança não
contém 0,5, e em nenhuma outra situação. Não existe verde de "deu tudo certo",
não existe verde de sucesso de operação. Gastar verde em "salvo com sucesso"
gasta o significado que ele precisa ter na única tela que importa.

**Nunca só cor.** Toda marca cromática acompanha um rótulo em texto. Um IC
decisivo diz "decisivo"; um run em CPU diz "CPU". A cor acelera a leitura de
quem já sabe o que procura — ela não é o canal.

**O acento é quase preto.** `accent-600` = `#0E131F`. Marca, ação primária,
anel de foco e item ativo de navegação usam a escala `accent` como qualquer
projeto do design system usaria; aqui ela simplesmente não tem matiz. A regra
"onde a cor aparece" do sistema continua valendo — o que muda é que, no
Delphi, aparecer significa aparecer em preto.

---

## 3. Segunda lei — forma é identidade

Sem matiz para separar duas séries, quem separa é a **forma**. O mecanismo já
existe em `base.css` e toda tela nova deve usá-lo em vez de inventar outro:

```html
<div data-model="a"> … </div>
```

O elemento publica `--m`, `--m-soft`, `--m-line` e `--m-dash`, e os filhos
consomem:

| Elemento | Modelo A | Modelo B |
|---|---|---|
| selo | preenchido | contornado |
| ponto (`.dot-model`) | sólido | vazado, anel de 2px |
| filete (`.rail-model`) | contínuo | tracejado |

Amarrar ponto, filete, cursor e realce à **mesma** variável é o que impede que
a coluna B seja sólida num componente e tracejada em outro. Se um componente
novo precisa distinguir A de B, ele lê `--m`; não escolhe um cinza.

E o motivo de não bastar cinza-contra-preto: a 375px, com as colunas
empilhadas, cinza lê como "texto secundário", não como "modelo B". A forma
sobrevive ao empilhamento; a densidade de cinza não.

---

## 4. Números

Metade desta interface é número, e número mal formatado mente com precisão
falsa. As regras:

| Grandeza | Formato | Exemplo |
|---|---|---|
| Proporção (taxa de vitória, cobertura) | percentual; **a precisão segue o n** | `62%` com n<100, `61,7%` com n≥100 |
| Coeficiente (α, κ, τ_b, δ de Cliff, lift) | 2 casas, com sinal explícito quando pode ser negativo | `−0,08`, `0,71` |
| Valor-p | 3 casas; abaixo disso, `p < 0,001` | `p = 0,034` |
| Contagem | inteiro | `24` |
| SHA de git | 7 caracteres, mono, completo no `title` | `abc1234` |
| SHA-256 | 12 caracteres, mono, completo no `title` | `9f2a1b3c4d5e` |

**Precisão segue o n** é a regra menos óbvia e a mais importante. Uma taxa de
vitória calculada sobre 24 pares não sustenta `62,5%` — a terceira casa é
ruído de amostragem tipografado como se fosse medida. Mostrar `62%` não é
imprecisão, é honestidade sobre a resolução do experimento.

**Todo número que se compara leva `tabular-nums`.** Coluna de tabela, pilha de
KPI, os dois lados de um intervalo. Sem isso os dígitos dançam linha a linha e
a comparação vertical, que é a razão de a tabela existir, para de funcionar.

**`—` para ausente, e nunca `0`.** A distinção percorre a plataforma inteira:
`null` é "não medido", `0` é "medido e deu zero", e `false` é "rodou em CPU".
Em `analyze.py` isso decide se a latência é suprimida e por qual razão. Um
componente que renderiza `null` como `0` apaga a diferença — e apaga
justamente no caso em que ela importa.

**Intervalo se escreve como intervalo**, nunca como três números soltos:
`62% [48–75]`. O ponto e os limites são um objeto; separá-los convida a citar
o ponto sem o intervalo, que é o hábito que a plataforma existe para combater.

---

## 5. Os componentes de assinatura

Três componentes carregam a tese da plataforma. Eles são a razão de esta
interface não ser um CRUD.

### `IntervalBar` — a barra de intervalo

O componente mais importante do produto. Desenha um IC sobre um trilho de
0…1, com a **linha do nulo em 0,5** marcada.

```
   0        0,25        0,5        0,75         1
   ├──────────┼──────────┼──────────┼──────────┤
                         ╎   ▐████●████▌
                         ╎   48%  62%   75%
                       nulo
```

O que ele torna imediato e nenhuma tabela torna: **o intervalo cruza a linha
do nulo?** Essa é a pergunta que decide se existe resultado, e ela vira uma
relação espacial em vez de uma comparação mental entre dois decimais.

Regras:

- **Domínio fixo em 0…1**, sempre. Escala automática comprimiria o eixo e faria
  um intervalo largo parecer estreito — o gráfico mentiria a favor do
  resultado.
- **Decisivo** (não cruza o nulo): barra sólida, marca verde, rótulo
  "decisivo".
- **Inconclusivo**: barra hachurada, cinza, rótulo "atravessa o nulo".
- **Observado e corrigido empilhados**, quando há gold set. A correção pelo
  erro do juiz aparece como deslocamento e alargamento — que é o argumento
  inteiro da plataforma, visível de relance.

### `StageRail` — até onde o run chegou

Quatro degraus — congelado, gerado, julgado, analisado — com o alcançado
preenchido. O estágio é derivado do disco, não de um campo de estado, e a
barra herda essa honestidade: um run parado no julgamento **parece** parado.

### `OrderTable` — a matriz 3×3 do swap

As duas ordens de apresentação cruzadas. A diagonal é acordo, o resto é
inconsistência. Sem esta tabela, "taxa de inconsistência: 12%" é um número que
ninguém consegue auditar; com ela, dá para ver de onde os 12% saíram.

---

## 6. Os três estados, escritos

Todo conteúdo assíncrono tem os três, e o tipo `Resource<T>` do
`useResource` obriga:

| Estado | Componente | Regra |
|---|---|---|
| carregando | `Skeleton` | com a **forma da caixa real** — nunca um spinner centralizado |
| vazio | `EmptyState` | com uma ação, e ícone em tile sólido; nunca cinza claro solto |
| erro | `ErrorState` | com a mensagem do servidor e o `retry` que o `Resource` carrega |

O estado vazio desta plataforma quase sempre tem uma ação de **linha de
comando**, não um botão — "rode `delphi analyze --run <id>`". Mostrá-la como
comando copiável é mais útil que um botão que a interface não pode honrar.

---

## 7. Antipadrões, com nome

Além dos da tabela do design system, estes são do Delphi:

| Erro | Correção |
|---|---|
| Matiz distinguindo modelo A de modelo B | forma: `data-model` + `.dot-model` / `.rail-model` |
| Verde em "salvo com sucesso" | verde é só IC decisivo; sucesso de operação é acromático |
| `null` renderizado como `0` ou como `0%` | `—`, e um `title` dizendo por que não foi medido |
| Ponto sem intervalo | `62% [48–75]`, sempre juntos |
| Casas decimais além do que o n sustenta | precisão segue o n |
| Eixo do gráfico com escala automática | domínio fixo 0…1 |
| Hash de 64 caracteres inteiro na tela | 12 caracteres + `title`, e `min-w-0` no contêiner |
| Classe de layout viajando como prop (`rail`) | `PageContainer` |
| `text-gray-500` como cor de "aviso" | âmbar tem significado; cinza é ausência de estado |
