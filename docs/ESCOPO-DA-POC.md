# Escopo fechado da PoC

**Data:** 2026-08-30

---

## A pergunta

> **O modelo local da Morada dá conta do atendimento? Onde não dá, quanto custa
> completar com um modelo grande?**

Uma pergunta. É isso que a PoC responde.

---

## Por que esta, e não "A contra B"

A PoC estava desenhada como *"o data augmentation melhorou o modelo?"* — e ela
está **bloqueada por um artefato que não existe**:

```
morada-base:latest   d6663faacaed
morada-aug:latest    d6663faacaed     ← mesmo digest
```

`models.yaml` aponta `a` e `b` para o **mesmo GGUF**, com `b` rotulado
"placeholder". O modelo aumentado não foi treinado ainda. Esperar por ele trava
a PoC por tempo indeterminado.

**Local contra remoto é respondível hoje**, é mais útil para a Morada — que quer
saber se pode rodar barato — e **uma rodada responde três coisas**:

| | O que sai |
|---|---|
| **Qualidade** | Quão longe o modelo local está do modelo grande |
| **Roteamento** | Quanto pode ficar local, e o que custa deixar escalar |
| **Treino** | Os pares de destilação, de graça, como subproduto |

Quando o modelo aumentado existir, a mesma bateria roda de novo e aí sim compara
A contra B. **Nada do que for feito agora é jogado fora.**

---

## O que falta para rodar

Curto, e a maior parte não é código:

| Falta | Onde | Quem |
|---|---|---|
| `remote:` no perfil | `profiles/morada/profile.yaml` — **não configurado** | 15 min |
| 2 credenciais de jurado | Settings › Keys | você |
| — | o pipeline em si já roda | — |

Júri de **um** jurado é recusado por construção (`profile.py:309`): o veredito
sairia `inconsistente` em todo par. Duas credenciais é o mínimo real, não três.

---

## Passo 0 — o controle nulo, de graça

A configuração quebrada de hoje (`a` e `b` iguais) é, sem querer, um **controle
nulo**. Antes de gastar:

```
uv run delphi doctor   --profile profiles/morada
uv run delphi generate --profile profiles/morada --allow-uncontaminated --quick
```

Dois modelos idênticos **devem** dar ~50% com o intervalo cruzando o nulo. Se
derem 70%, o instrumento está viesado e você descobriu isso antes de confiar
nele — pelo preço de um `--quick`.

É o teste de credibilidade mais barato que existe, e ele valida o caminho inteiro
de ponta a ponta.

---

## O trabalho de código: três coisas

Nesta ordem, e nada além disso.

### 1. O relatório legível — 2 dias

Sem isto o resultado da PoC é ilegível, e o esforço todo vira um `report.json`.

Duas coisas visíveis, o resto recolhido:

```
O modelo local resolve 3 de cada 4 conversas.

Onde falha              
recusa fora do escopo   −18
negociação de preço      −9

▸ Como isso foi medido
```

As trinta medições continuam no arquivo e na tela, **abaixo e recolhidas**.

### 2. A navegação de seis itens — 1 dia

```
Models · Arena · Routing · Study · Label · Settings
```

Só renomear e reagrupar. `Relay → Routing` (absorvendo a curva), `Runs → Study`,
`Bench`/`Conversations`/`Assets` saem da barra e continuam por URL.

### 3. Exportar para treino — meio dia

```
delphi export --run <caminho> --as preference
```

`{prompt, chosen, rejected, weight}`, um JSON por linha. É o padrão do TRL, e é
o que transforma a PoC de "um número" em "um número **e** o material para
melhorar".

**Total: ~3,5 dias de código.**

---

## Fora do escopo, explicitamente

Cada um destes é uma decisão consciente de **não fazer agora** — não um
esquecimento.

| Fora | Por quê |
|---|---|
| **Postgres** | O backend em disco atende uma pessoa numa máquina. Está pronto e verde; fica para quando houver anotação concorrente |
| **Assets e tool call** | O perfil da Morada **não declara ferramenta nenhuma**. Não há foto para aparecer |
| **Ligar Conversations** | A PoC roda pelo CLI, não pela Arena. O órfão continua órfão, e está registrado |
| **Bench / aptidão** | Útil, e não bloqueia nada |
| **Arena** | A bateria não passa por ela |
| **`docs/ARQUITETURA.md`** | Escrever antes da reorganização seria documentar o que vai mudar |
| **ECE / calibração** | Perna acadêmica. Não muda a resposta da pergunta acima |
| **Fundir a curva no Routing** | A curva existe e é alcançável. Fundir é polimento |

---

## O que a PoC entrega no fim

1. **Um número com barra de erro**, corrigido pelo erro do juiz, sobre 117 casos
   de atendimento imobiliário.
2. **Onde o modelo local falha** — por categoria, que é o que diz o que
   consertar.
3. **A conta do roteamento**: quanto do atendimento fica local, e quanto custa o
   resto.
4. **Um arquivo de treino** com os pares que o roteamento produziu.

Os quatro saem da **mesma rodada**.

---

## Riscos, ditos antes

- **Custo.** 117 casos × 3 amostras × 2 modelos = 702 gerações e ~2.100 chamadas
  de juiz. Rode `--quick` primeiro. O `delphi doctor` mostra a conta antes.
- **`--allow-uncontaminated`.** A bateria foi escrita à mão sobre um imóvel
  fictício, então o risco real é baixo — mas o run sai marcado como
  exploratório, e isso é honesto. Para um run publicável, é preciso o arquivo de
  ids de treino.
- **Modelo local vs remoto não é comparação "justa"**, e não deve ser vendida
  como tal. É uma medida de **distância até o teto**, que é exatamente o que
  informa a decisão de roteamento.
