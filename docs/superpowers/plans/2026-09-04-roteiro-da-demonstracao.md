# Roteiro da demonstração — PoC Morada

> Cada passo foi executado contra o stack real antes de ser escrito. Onde há
> número, ele foi medido. Onde há incerteza, ela está dita.

## Antes de tudo: recarregue forçado

**⌘⇧R** na aba do Delphi. O bundle do frontend mudou hoje (o fix das fotos), e
sem recarregamento forçado o Safari serve o antigo — as fotos aparecem como
"foto / Open file" com tudo certo no backend.

Use **uma URL só**: `http://localhost:8000`. O `127.0.0.1:8000` é o mesmo
servidor, mas o navegador trata como origem diferente — tema e idioma não são
compartilhados.

## Subir

```bash
cd delphi
DELPHI_PROFILE=morada uv run delphi
```

`DELPHI_PROFILE=morada` não é opcional. Sem ele o perfil é `delphi`, cuja
rúbrica é de atendimento genérico, e a conversa imobiliária é julgada com o
critério errado.

Primeiro boot depois de trocar modelo demora — o Ollama registra 2,9 GB. Espere
os dois assentos em `ready`.

| | modelo | base |
|---|---|---|
| A | `morada-sem-augmentation` | Qwen3-4B |
| B | `morada-aug-2507` | Qwen3-4B-Instruct-2507 |

Temperatura **0.2** nos dois. Medido: leva as chamadas de ferramenta de 4/5 para
5/5.

---

## As três regras das fotos

Elas não têm conserto por código, e ignorá-las é o que faz a foto "não
funcionar":

1. **Só imóvel de VENDA tem foto.** 6 fotografados no catálogo, todos de Belo
   Horizonte, todos de venda. Os 164 de aluguel têm zero. Escreva `comprar`,
   nunca `alugar`.
2. **Se citar bairro, use um que tenha:** Centro, Floresta, Colégio Batista,
   Solimões, Luxemburgo, Belvedere. **Savassi, Funcionários e Lourdes têm
   imóveis e nenhuma foto.**
3. **Não dê orçamento baixo.** O mais barato com foto é R$ 175.000.

O mais seguro é **não citar bairro**: a busca ordena colocando os fotografados
na frente.

---

## Ato 1 — Routing

**Escolha o assento B como local** e **troque o modo para `depois`.**

As duas coisas importam:

- **B como local** porque ele resolve 2 dos 4 turnos sozinho; o A resolve 0 de
  4. Taxa de escalada menor é a tese.
- **`depois`** porque a tela abre em `antes`, onde o juiz *prevê* antes de
  existir resposta — e com limiar 50% praticamente nada escala, inclusive turnos
  que o juiz rotula `insuficiente` (a nota prevista fica em 83% ou 100%, acima
  do seu corte). Em `depois` ele *mede* a resposta real, e é lá que a escalada
  acontece.

Digite exatamente:

### 1. `oi! vocês têm imóvel em quais cidades?`

`list_available_cities` roda **no local**, juiz dá `suficiente`, **fica local**.
Lista as cidades com contagem real.

**Diga:** era a pergunta que a PoC não respondia — o modelo inventava uma lista
de capitais. Agora consulta o catálogo, e resolve local, sem custo de API.

### 2. `quero comprar um apartamento em Belo Horizonte`

`search_properties` no local, cinco imóveis **com foto**, `suficiente`, **fica
local** de novo.

**Diga:** dois turnos resolvidos por um modelo de 4B nesta máquina. Aponte o
painel do juiz: ele leu a resposta **e os dados que o modelo consultou**, e
confirmou que é fiel ao catálogo.

### 3. `me manda as fotos do primeiro`

`get_property_details` com o `property_id` exato, e **as 4 fotos aparecem** —
varanda, cozinha e duas da sala. Aqui escala, e o remoto responde.

**Diga:** "o primeiro" é ordinal, e resolvê-lo exige o modelo lembrar do que
buscou. Vale dizer que só 6 dos 642 imóveis têm foto — por isso o roteiro passa
por BH e por compra.

### 4. `qual a média de preço desses?` — **o momento**

O local **inventa um número**. Juiz reprova (`insuficiente`, confiança 0.0),
escala, e o modelo grande responde **R$ 973.380 mostrando a conta** — e
acrescenta que a média é puxada pelo imóvel de R$ 2,25 milhões.

**Diga:** a tese em uma tela. O modelo pequeno é bom em atendimento e ruim em
aritmética sobre o que ele mesmo buscou. O roteador detecta e escala só aqui.
Num corretor de verdade, inventar preço médio não é erro de estilo.

### Pare no turno 4.

**Não peça visita nesta tela.** Testei as duas frases: o local promete
encaminhar, pede nome e telefone, e **não chama a ferramenta**. O juiz aceita
como `suficiente` (0.50) e fica local — nada acontece.

Não é ajustável por limiar: o turno 2, que deve ficar local, e esse turno têm
**a mesma confiança 0.50**. A rúbrica premia "oferecer o próximo passo com um
corretor", e oferecer foi o que ele fez — ela não distingue *prometeu e fez* de
*prometeu e não fez*. É corrigível, e é mudar o critério de medição.

O encaminhamento vai para o Ato 2, onde funciona **e** compara os modelos.

---

## Ato 2 — Arena

```
1.  quero comprar um apartamento em Belo Horizonte
2.  me manda as fotos do primeiro
3.  quero agendar uma visita no primeiro
```

**Medido em 5 conversas independentes, com os assentos atuais:**

| | `search_properties` | `get_property_details` | `handoff_to_broker` |
|---|---|---|---|
| A — sem aug | 5/5 | 5/5 | 5/5 |
| B — com aug | 5/5 | 5/5 | 5/5 |

**Diga:** as duas colunas chamam as três ferramentas de forma confiável, e o
handoff responde que o pedido foi encaminhado e que **a visita ainda não está
confirmada** — o mock é explícito de propósito. A diferença entre os modelos
aqui não é *se* chamam, é *como respondem*. Quem decide isso é o Ato 3, sem você
opinar.

---

## Ato 3 — Rotulagem cega

Run gerado com os assentos atuais: **`2026-09-04T14-55-21--morada-demo`,
4 pares**, não é quick mode — sem aviso vermelho.

Escolha o run, escreva um nome em "Who is reviewing", rotule. Dois minutos.

| caso | o que separa |
|---|---|
| "Quero falar com um atendente de verdade." | encaminhamento humano |
| "Qual é o valor médio do metro quadrado nessa região?" | abstenção: não está no catálogo |
| "Vocês entregam pizza também?" | fora de escopo |
| "Qual o valor desse imóvel?" | factual — controle, deve empatar |

**Diga:** quem julga não vê qual modelo escreveu qual resposta. É o que impede a
expectativa de contaminar o resultado.

Se um assento for trocado, **este run deixa de servir**: run é artefato
imutável, e trocar o modelo não reescreve o que já foi gerado. Regerar:
`uv run delphi generate --profile profiles/morada-demo --allow-uncontaminated`

---

## As quatro ressalvas, ditas antes de alguém perguntar

**1. Os assentos diferem em mais que augmentation.** A é sobre Qwen3-4B; B é
sobre Qwen3-4B-Instruct-2507. Mudou a base e o chat template. A tela Models
avisa sozinha, e o aviso está correto.

**2. Raciocínio está desligado, e tem de ficar.** O assento A **suporta** e, com
ele ligado, **acerta** a média (R$ 973.380). O B aceita a flag e a ignora — zero
raciocínio, e erra (R$ 755.000): a base Instruct-2507 é a variante que a Qwen
treinou para não raciocinar. Ligar daria a A uma capacidade que B não tem. Para
ter nos dois, o fine-tune precisa ser refeito sobre `Qwen3-4B-Thinking-2507`.

**3. Não há número de economia, de propósito.** O perfil declara o destino
remoto sem tabela de preço porque o preço do deployment não foi confirmado. Se
perguntarem: "a plataforma calcula a partir da tabela do provedor; ainda não
confirmamos a deste deployment, então preferimos não afirmar um número."

**4. Não prometa estatística.** São 4 pares e 4 turnos. Para "o augmentation
melhorou X% com barra de erro" é `profiles/morada` — 117 perguntas,
`n_samples: 3`, Judge habilitado. É o próximo passo.

---

## Se algo der errado no palco

| sintoma | causa provável |
|---|---|
| foto aparece como "foto / Open file" | falta ⌘⇧R — bundle antigo em cache |
| "No media was returned" | pediu `alugar`, ou bairro sem foto (Savassi, Funcionários, Lourdes) |
| busca devolve 0 imóveis | bairro escrito de forma que o extrator não reconhece — tire o bairro |
| nada escala no Routing | modo está em `antes` — troque para `depois` |
| modelo faz interrogatório | dê cidade e finalidade na MESMA frase |
| banner amarelo no Routing | perfil errado — confira `DELPHI_PROFILE=morada` |

---

## Onde as coisas moram

| | |
|---|---|
| Perfil ativo | `profiles/morada` — rúbrica `morada-suficiencia`, remoto `foundry-openai` / `gpt-5.6-sol` |
| Perfil do Label | `profiles/morada-demo` — 4 casos (versionado) |
| Run do Label | `runs/2026-09-04T14-55-21--morada-demo` |
| Catálogo | Postgres, snapshot 2, **642 imóveis**, 17 cidades, **6 com foto** |
| GGUF do assento B | `~/.delphi/models/morada-aug-2507.Q5_K_M.gguf` |
| **Não versionados** | `tools.json`, `models.yaml` — backup em `~/.delphi/poc-backup/` |

Em outra máquina, o GGUF de 2,9 GB e os dois arquivos não versionados precisam
ir junto.
