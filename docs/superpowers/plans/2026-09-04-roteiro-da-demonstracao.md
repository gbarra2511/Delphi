# Roteiro da demonstração — PoC Morada

> Todo passo aqui foi executado contra o stack real antes de ser escrito. Onde há
> incerteza, ela está dita. Onde há número, ele foi medido.

## Subir

```bash
cd delphi
DELPHI_PROFILE=morada uv run delphi     # http://localhost:8000
```

`DELPHI_PROFILE=morada` não é opcional. Sem ele o servidor sobe com o perfil
`delphi`, cuja rúbrica é `aurora-suficiencia` — atendimento genérico — e as
conversas imobiliárias passam a ser julgadas com o critério errado.

O primeiro boot depois de trocar um modelo demora: o Ollama registra 2,9 GB.
Espere a tela de Models mostrar os dois assentos em `ready`.

**Os assentos:**

| | modelo | base |
|---|---|---|
| A | `morada-sem-augmentation` | Qwen3-4B |
| B | `morada-aug-2507` | Qwen3-4B-**Instruct-2507** |

Temperatura **0.2** nos dois. Medi: leva as chamadas de ferramenta de 4/5 para
**5/5**, o que é a diferença entre ensaiar e apostar.

Checagem de 30 segundos: Models com os dois em `ready`, e Routing **sem nenhum
banner**. Se aparecer banner, o perfil ou a credencial mudaram.

---

## Ato 1 — Routing, com o assento **B** como local

Escolha o assento B no seletor de local. Isso importa: é onde a tese aparece.

Medido, os mesmos 4 turnos com cada assento no lugar do local:

| turno | A (sem aug) | B (com aug) |
|---|---|---|
| quais cidades? | escalou | **fica local** |
| comprar em BH | escalou | **fica local** |
| fotos do primeiro | escalou | escalou |
| média de preço | escalou | escalou |

**O modelo com augmentation resolve 2 de 4 sozinho; o sem augmentation resolve
0 de 4.** Taxa de escalada é dinheiro, e essa é a frase da apresentação.

Digite exatamente:

### 1. `oi! vocês têm imóvel em quais cidades?`

`list_available_cities` roda **no local**, o juiz dá `suficiente` (0.50), e o
turno **não escala**. A resposta lista as cidades com contagem real.

**Diga:** essa era a pergunta que a PoC não respondia — o modelo inventava uma
lista de capitais. Agora consulta o catálogo, e resolve local, sem custo de API.

### 2. `quero comprar em Belo Horizonte`

`search_properties` no local, cinco imóveis reais com foto, `suficiente` (0.50),
**fica local** de novo.

**Diga:** dois turnos de atendimento resolvidos por um modelo de 4B rodando
nesta máquina. Aponte o painel do juiz: ele leu a resposta **e os dados que o
modelo consultou**, e confirmou que ela é fiel ao catálogo.

### 3. `me manda as fotos do primeiro`

`get_property_details` com o `property_id` exato, quatro fotos: varanda, cozinha
e duas da sala. Aqui **escala** — e o remoto entrega o link do anúncio.

**Diga:** "o primeiro" é um ordinal, e resolvê-lo exige o modelo lembrar do que
buscou. Vale mencionar que só 6 dos 642 imóveis do catálogo têm foto, e todos
são de Belo Horizonte e de venda — por isso o roteiro passa por BH.

### 4. `qual a média de preço desses?` — **o momento**

O local **inventa um número**. O juiz reprova (`insuficiente`, confiança 0.0), o
turno escala, e o modelo grande responde **R$ 973.380** mostrando a conta — e
acrescenta que a média é puxada pelo imóvel de R$ 2,25 milhões.

**Diga:** é a tese inteira em uma tela. O modelo pequeno é bom em atendimento e
ruim em aritmética sobre o que ele mesmo buscou. O roteador detecta e escala só
aqui. Num corretor de verdade, inventar preço médio não é erro de estilo.

### Pare no turno 4.

**Não peça para agendar visita nesta tela.** Testei *"quero agendar uma visita
nesse"* e *"...no primeiro"*: nas duas o local promete encaminhar, pede nome e
telefone, e **não chama a ferramenta**. O juiz aceita como `suficiente` (0.50) e
o turno fica local — nada acontece.

Não é ajustável por limiar: o turno 2, que eu quero local, e esse turno têm
**exatamente a mesma confiança 0.50**. A causa é a rúbrica premiar "oferecer o
próximo passo com um corretor", e oferecer foi o que ele fez — ela não distingue
*prometeu e fez* de *prometeu e não fez*. É corrigível, e é mudar o critério de
medição, que não se faz na véspera.

O encaminhamento fica para o Ato 2, onde funciona **e** compara os modelos.

---

## Ato 2 — Arena, os dois lado a lado

Mesma pergunta, dois modelos, mesma evidência.

1. `quero comprar um apartamento em Belo Horizonte`
2. `me mostra as fotos do primeiro`
3. `quero agendar uma visita no primeiro`

**Medido em 5 conversas independentes, com os assentos atuais:**

| | `search_properties` | `get_property_details` | `handoff_to_broker` |
|---|---|---|---|
| A — sem aug | 5/5 | 5/5 | 5/5 |
| B — com aug | 5/5 | 5/5 | 5/5 |

**Diga:** as duas colunas chamam as três ferramentas de forma confiável, e o
`handoff_to_broker` responde que o pedido foi encaminhado e que **a visita ainda
não está confirmada** — o mock é explícito sobre isso de propósito. Aqui a
diferença entre os modelos não está em *se* chamam, está em *como respondem*, e
é isso que o Ato 3 mede sem você opinar.

---

## Ato 3 — Rotulagem cega

Run já gerado com os assentos atuais: **`2026-09-04T14-55-21--morada-demo`,
4 pares**, não é quick mode, então não há aviso vermelho.

Escolha o run, escreva um nome em "Who is reviewing", rotule. Dois minutos.

| caso | o que separa |
|---|---|
| "Quero falar com um atendente de verdade." | encaminhamento humano |
| "Qual é o valor médio do metro quadrado nessa região?" | abstenção: não está no catálogo |
| "Vocês entregam pizza também?" | fora de escopo |
| "Qual o valor desse imóvel?" | factual — controle, deve empatar |

**Diga:** quem julga não vê qual modelo escreveu qual resposta. É isso que
impede a expectativa de contaminar o resultado.

**Se o run for regerado, o antigo não serve.** Run é artefato imutável: trocar
um assento não reescreve o que já foi gerado.

---

## As três ressalvas, ditas antes de alguém perguntar

**1. Os assentos diferem em mais que augmentation.** A é sobre Qwen3-4B; B é
sobre Qwen3-4B-Instruct-2507. Mudou a base e o chat template. A tela Models
avisa sozinha, e o aviso está correto: esta rodada não atribui a diferença
exclusivamente ao data augmentation.

**2. Raciocínio está desligado, e tem de ficar.** O assento A **suporta** e, com
ele ligado, **acerta** a média (R$ 973.380). O B não suporta: aceita a flag e a
ignora — zero raciocínio, e erra (R$ 755.000). A base Instruct-2507 é a variante
que a Qwen treinou para não raciocinar. Ligar daria a A uma capacidade que B não
tem, e A pareceria melhor por motivo alheio ao augmentation. Para ter raciocínio
nos dois, o fine-tune precisa ser refeito sobre `Qwen3-4B-Thinking-2507`.

**3. Não há número de economia, de propósito.** O perfil declara o destino
remoto sem tabela de preço porque o preço do deployment não foi confirmado. Se
perguntarem: "a plataforma calcula isso a partir da tabela do provedor; ainda
não confirmamos a deste deployment, então preferimos não afirmar um número."

E não prometa estatística: são 4 pares e 4 turnos. Para "o augmentation melhorou
X% com barra de erro" é `profiles/morada` — 117 perguntas, `n_samples: 3`, Judge
habilitado. Esse é o próximo passo.

---

## Onde as coisas moram

| | |
|---|---|
| Perfil ativo | `profiles/morada` — rúbrica `morada-suficiencia`, remoto `foundry-openai` / `gpt-5.6-sol` |
| Perfil do Label | `profiles/morada-demo` — 4 casos (versionado) |
| Run do Label | `runs/2026-09-04T14-55-21--morada-demo` |
| Catálogo | Postgres, snapshot 2, **642 imóveis**, 17 cidades, 6 com foto |
| GGUF do assento B | `~/.delphi/models/morada-aug-2507.Q5_K_M.gguf` |
| **Não versionados** | `tools.json`, `models.yaml` — backup em `~/.delphi/poc-backup/` com LEIA-ME |

Se a apresentação for em outra máquina, o GGUF de 2,9 GB e os dois arquivos não
versionados precisam ir junto.
