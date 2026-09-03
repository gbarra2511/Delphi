# Limpeza e reorganização da PoC

**Estado:** histórico — reorganização executada; não usar como guia operacional
· **Data:** 2026-08-30 · **Atualizado:** 2026-09-03 · **Revisão 3**

> Este plano registra as decisões que levaram à interface atual. Bench foi
> removido, Relay foi absorvido por Routing e a navegação já foi reorganizada.
> Para a apresentação use `docs/POC-AO-VIVO.md`; para o estado conceitual atual,
> use `docs/ONTOLOGIA.md`.

---

## 0. A régua deste plano

> **De pouco importa mil técnicas se o usuário não entende o que é, não sabe
> usar, e não tem utilidade para ele.**

Toda decisão abaixo passa por três perguntas, nesta ordem:

1. **A pessoa entende o que isso é?**
2. **Ela sabe o que fazer com isso?**
3. **Isso serve para alguma coisa que ela quer?**

Rigor estatístico, reprodutibilidade e publicação **não são a régua**. Eles são
como o Delphi entrega utilidade — não o motivo de ele existir. Onde os dois
brigarem, ganha o propósito, e o rigor vira detalhe escondido atrás de "ver
detalhes".

### A tese

> O Delphi é uma **plataforma de oráculo de LLM**: testa modelos gerais, locais
> ou remotos, para **avaliar, comparar, testar e aprimorar**.

LLM-as-a-judge é o **pontapé**, não o produto.

---

## 1. O diagnóstico, na régua

Passei as oito telas de hoje pelas três perguntas:

| Tela | Entende o que é? | Sabe usar? | Serve para quê? |
|---|---|---|---|
| **Runs** | não — "corridas"? | não sabe criar uma | sim, mas **depois** de fazer algo |
| **Label** | não — rótulo de quê? | não | **muito**, e é invisível |
| **Routing** | não | não | sim |
| **Arena** | sim (metáfora boa) | sim | sim |
| **Relay** | não | não | sim |
| **Bench** | não | não | duvidosa |
| **Conversations** | sim | sim | **quebrada** (órfã) |
| **Assets** | não | não | **nenhuma hoje** |

**Cinco de oito falham na primeira pergunta.** E a causa é uma só:

> A barra está organizada pelo que o **sistema tem** — uma tela por subsistema —
> e não pelo que a **pessoa quer fazer**.

Oito itens em dois grupos cujos nomes ("Estudo", "Explorar") também não dizem o
que a pessoa vai fazer ali. O anti-padrão tem nome na literatura de UX:
**overloaded nav**. E a regra que ele quebra é `nav-hierarchy` — primário e
secundário têm de estar claramente separados.

---

## 2. A navegação nova

**Decidido (2026-08-30):** os rótulos da barra continuam em inglês nos dois
dicionários, como já são hoje. **Relay vira Routing.** A exportação mora em
**Label**.

Uma pessoa que chega a uma plataforma de oráculo de LLM quer três coisas, nesta
ordem:

1. *"Meus modelos funcionam?"*
2. *"Como eles se saem?"*
3. *"Qual é melhor, e o que eu faço com isso?"*

```
┌──────────────────────────────────────────────────────┐
│  Models      o que eu tenho, e serve para quê        │
│  Arena       dois modelos lado a lado                │
│  Routing     um modelo, com o roteador decidindo     │
│  Study       rodar a bateria e ver o resultado       │
│  Label       dar minha opinião — e exportar          │
├──────────────────────────────────────────────────────┤
│  Settings    chaves · ferramentas · dados · banco    │
└──────────────────────────────────────────────────────┘
```

**Oito viram seis**, e nenhum deles precisa de explicação.

### Para onde vai cada tela de hoje

| Hoje | Vai para | Por quê |
|---|---|---|
| Arena | **Arena** | Fica. O nome é bom e a metáfora funciona |
| Relay | **Routing** | Renomeado — é o esqueleto que fica |
| Routing (a curva) | **dentro de Routing** | É a mesma decisão, medida em vez de vivida |
| Runs | **Study** | Ver abaixo |
| Label | **Label** | Sobe de posição, e ganha a exportação |
| Bench | **Models** › aptidão | "serve para quê" é pergunta sobre o modelo |
| Conversations | **dentro de Arena e Routing** | É o histórico do que se faz ali |
| Assets | **dentro da conversa** | Imagem aparece na bolha, não numa galeria |

**Nada é apagado.** Tudo continua alcançável por URL — `deep-linking` é regra, e
o app já faz isso bem. O que muda é o que ocupa a barra.

### Sugestão para o primeiro item: **Models**

Você pediu uma sugestão, e a minha é ficar com o óbvio.

"Models" é passivo, e isso é uma virtude aqui: **a barra lateral nomeia lugares,
não comandos.** Os outros cinco itens também são substantivos — Arena, Routing,
Study, Label, Settings. Um verbo no meio de cinco substantivos chamaria atenção
para o item errado.

Além disso é o nome que o app **já usa** (`/config/models`), o que evita ensinar
uma palavra nova para uma tela que a pessoa já vai encontrar sozinha: quando não
há modelo configurado, a aplicação leva para lá por conta própria.

Descartei três alternativas, e vale registrar por quê:

| Alternativa | Por que não |
|---|---|
| **Start** | Já existe `/start` (o passo a passo). Duas coisas com o mesmo nome |
| **Setup** | Sugere "faça uma vez e esqueça". A tela é usada sempre que se troca de modelo |
| **Bench** | É a palavra que você disse ser estranha. Reciclá-la carregaria a confusão |

### Runs vira Study

Não estava na sua lista, mas falha na mesma pergunta: **"Runs" não diz o que é.**
"Corridas" não significa nada para quem chega, e o item vinha em primeiro lugar
justamente por ser o nome do artefato — que é a lógica do sistema, não da pessoa.

**Study** é a palavra que o próprio produto já usa em toda parte: `/api/study/plan`,
o botão "Run the study", o componente `LancarEstudo`. A barra passa a falar a
mesma língua da tela.

`run` continua sendo o nome do **artefato** — na URL, no manifesto, no CLI. Um
estudo produz runs. A distinção fica correta e some da barra.

### Por que Label sobe e Study desce

Você disse que Runs como primeira aba é maluco, e o motivo é a régua: **resultado
não é ponto de partida.** Quem chega vê uma lista vazia — ou pior, cheia de demos
que não são dele.

Label sobe pelo motivo oposto: é a coisa **mais valiosa** que a plataforma pede
da pessoa, e hoje está escondida no meio de um grupo chamado "Estudo" que não
explica que é o rótulo humano que faz o resto valer.

---

## 3. Routing: o esqueleto do Relay, com a conta dentro

Você disse: *gosto do esqueleto do Relay; se der para colocar o deferral lá, tudo
bem, mas não polua as informações.*

O esqueleto fica inteiro. O que entra é a informação da outra tela — e entra em
camadas, não de uma vez. Isto é `progressive-disclosure`.

**Sempre visível, uma linha, embaixo da conversa:**

```
  9 de 12 mensagens o local resolveu · 3 foram para o Claude
```

Uma frase. Sem gráfico, sem eixo, sem a palavra "deferral".

**Um controle, quando a pessoa quiser mexer:**

```
  Quando escalar     ├────────●──────────┤     mais barato ↔ melhor
```

Mover o controle **re-etiqueta a conversa que já está na tela** — as mensagens
mudam de lado ao vivo, sem gastar nada, porque a nota já está gravada em
`turn.route`. É o efeito mais convincente da plataforma inteira, e hoje está
enterrado noutra aba.

**A curva, só se pedir** — um link "ver a conta" abre qualidade × orçamento, que
já existe como `deferral_curve`.

> **"Deferral" some da interface.** É jargão. O termo continua no código, porque
> é o nome na literatura; na tela a pergunta é *"quanto isso economiza, e quanto
> custa em qualidade?"*.

---

## 3b. Arena: fica, com a conexão que faltava

A Arena continua sendo o lugar de ver dois modelos lado a lado. O que muda é o
que chega até ela.

Hoje o contrato de ferramenta é `execute(...) -> dict | str` — **não há como uma
ferramenta devolver imagem**. Os dois backends já *leem* `RespostaGravada.assets`;
nada escreve. Por isso a conexão que deveria ser fácil simplesmente não existe.

Depois:

```
modelo pede a ferramenta  ──►  ferramenta devolve texto + fotos
                                        │
                                        ▼
                        as fotos aparecem NA BOLHA da resposta
                                        │
                                        ▼
                    guardadas por conteúdo (sha256), ligadas ao turno
```

Vale para Arena e Routing igualmente — é o mesmo componente de conversa.

**A galeria de Assets sai da barra.** Vira "as imagens que apareceram", dentro do
histórico, e ganha utilidade: clicar numa foto mostra em quais conversas ela
apareceu. É aí que o endereçamento por conteúdo passa a servir ao que a spec
prometeu — provar que duas rodadas mostraram a mesma imagem.

---

## 4. Modelos: onde o Bench faz sentido

**Diagnóstico.** O Bench não é uma tela ruim — é um **pipeline paralelo**:
`src/delphi_app/eval/` roda a bateria sem swap, sem júri, sem bootstrap e **sem
gravar artefato**. Duas implementações de "rodar a bateria"; quando a bateria
mudar, a que ninguém roda quebra em silêncio.

E na régua ele falha nas três perguntas: ninguém sabe o que "Bench" é, nem quando
usar, nem o que fazer com o resultado.

**Proposta.** Vira **"este modelo serve para quê?"**, dentro de Modelos:

```
  qwen3-4b-morada                                     ✓ instalado
    ✓ responde                       ✓ faz tool call
    ✓ pode ser candidato             ✗ não serve de jurado
                                       (não produz o formato de veredito)
```

Isso é útil de imediato: responde *antes* de você montar um estudo com um jurado
que não vai funcionar. É a sonda que o plano antigo chamava de Task 18 e **nunca
foi construída**.

O "rodar rápido para ver" vira `--quick` no pipeline de verdade. **Some uma
implementação inteira.**

---

## 5. O relatório: simplificar

Você disse: *é extremamente confuso e não indica nada de ação ou decisão.*

**Diagnóstico.** Contei: o `report.json` tem **mais de trinta chaves, e todas são
medição**. `observed`, `bootstrap`, `confusion_matrix`, `positional_bias`,
`verbosity`, `alpha`, `judge_kappa`, `order_table`, `n_ab`, `n_ba`…

A tela mostra quase tudo isso de uma vez. Não é que falte informação — **é que
não há hierarquia**, e sem hierarquia o olho não sabe onde pousar.

### A correção é tirar, não acrescentar

Minha proposta anterior tinha quatro blocos novos. Estava errada: acrescentar
estrutura a uma tela confusa deixa a tela mais confusa. **Duas coisas visíveis, e
o resto recolhido.**

```
┌──────────────────────────────────────────────────────────┐
│                                                          │
│   B é melhor.                                            │
│   Vence em 3 de cada 4 conversas.                        │
│                                                          │
│   ────────────────────────────────────────────────       │
│                                                          │
│   Onde ganha            Onde perde                       │
│   agendamento  +18      recusa      −6                   │
│   objeções     +11      preço       −2                   │
│                                                          │
│   ────────────────────────────────────────────────       │
│   ▸ Como isso foi medido                                 │
└──────────────────────────────────────────────────────────┘
```

**Bloco 1 — a resposta.** Uma frase. Um de três estados:

| Estado | Frase |
|---|---|
| decisivo | "B é melhor. Vence em 3 de cada 4 conversas." |
| inconclusivo | "Não dá para dizer ainda. Faltam ~40 casos." |
| não confiável | "Este resultado não vale: o juiz está viesado." |

Sem porcentagem com três casas, sem colchete de intervalo no topo. O intervalo
está **dentro** da frase — "3 de cada 4" já carrega a incerteza de forma que a
pessoa entende.

**Bloco 2 — onde ganha e onde perde.** É o único bloco que serve ao *aprimorar*:
77,7% agregado não conta que o modelo melhorou em agendamento e piorou em recusa.
**Não existe hoje**, e é o que diz o que consertar.

**Recolhido — "como isso foi medido".** Tudo o que hoje está na tela: intervalo,
correção, viés de posição, κ, matriz, auditoria de swap. Continua completo,
continua exportável, e **não abre a tela**.

> Nada é removido do `report.json`. O que muda é a **hierarquia visual** —
> auditoria é para quem foi conferir, não para quem foi decidir.

---

## 6. Conversations não pode ficar órfão

**Diagnóstico.** A Arena grava em `sessions/*.json` (sistema antigo,
`api.py:379`), o Relay não persiste, e a tela lê o store novo. Nada liga os dois.

A spec de armazenamento define o MVP como *"uma conversa de Arena ou Relay
sobrevive a um F5"* e descreve o backend novo como *"`sessions.py` reescrito, 37
linhas com um único call site"*. O destino foi construído inteiro; **o call site
nunca foi trocado.**

### O que é "o escritor", concretamente

É literalmente **o código que grava**. Hoje ele existe e aponta para o lugar
errado.

**Hoje**, em `api.py:379`, dentro de `/api/chat`, depois que os dois modelos
respondem:

```python
if req.session_id:
    store.append_turn(req.session_id, {...})   # store = SessionStore
```

E o `SessionStore` inteiro são seis linhas: lê o JSON todo, acrescenta um turno,
reescreve o arquivo inteiro em `sessions/<id>.json`.

**O destino novo já oferece o que faria falta** — e ninguém chama:

```python
async def criar(kind, *, profile, agora) -> Conversa
async def gravar_turno(conversa_id, *, question, answers,
                       route, delivered_by, seed, agora) -> int
```

Fora das rotas de CRUD que a tela usa para renomear e arquivar, **esses dois
métodos não são chamados por ninguém**. É por isso que a tela fica vazia para
sempre.

**A troca:**

```
ANTES                              DEPOIS
─────                              ──────
store.append_turn(session_id, …)   conversa = await store.criar("arena")
        │                          await store.gravar_turno(
        ▼                              conversa.id,
sessions/<id>.json                     question=req.message,
(sistema antigo)                       answers=[...],
                                   )
                                           │
                                           ▼
                                   Postgres OU conversations/
                                   (o que a tela lê)
```

### Por que ~1 dia, e não uma hora

A troca de linha é rápida. O que gasta o dia:

- **A Arena tem duas respostas por turno** (modelo `a` e modelo `b`), e o formato
  novo é uma lista de `answers` com `role`, `model`, `timings`, `tool_calls`.
  Mapear um formato no outro é onde mora o cuidado.
- **O Relay não grava nada hoje** — não é trocar, é escrever do zero. E ele tem
  campos próprios: `route` (a decisão) e `delivered_by` (quem respondeu no fim),
  que são justamente o que faz o limiar retroativo funcionar depois.
- **`gravar_turno` é assíncrono** e a rota é um gerador de SSE. A gravação
  acontece no fim do stream, e errar isso grava turno pela metade — que o
  próprio contrato proíbe: *"tudo ou nada; um turno pela metade desenha na tela
  um modelo que ignorou a mensagem"*.
- **`sessions.py` sai**, e há sessões antigas no disco. Ou migra, ou aceita
  perder o histórico velho — decisão que vale registrar, não deixar acontecer.

### O que isso destrava

Hoje uma conversa da Arena sobrevive num JSON que só o servidor lê.

Depois: ela aparece na tela, dá para renomear e arquivar, e — o que interessa
para a tese — **vira caso de bateria com um clique**. É assim que o estudo deixa
de depender de alguém escrever 117 perguntas à mão, e passa a se alimentar do uso
real da plataforma.

---

## 7. Label: o dado que sai — e o que fazer com ele

**Decidido:** a exportação mora em **Label**, onde o dado nasce.

### A pergunta não é "qual formato". É "quanto dado você tem"

Pesquisei, e o número que já conhecemos decide tudo: **a Morada tem 29 pares
anotados**.

| Você tem | O que dá para fazer |
|---|---|
| **~30 pares** | **Nada de treino.** Corrigir prompt e rubrica |
| **300–1.000** | DPO/ORPO para um ajuste estreito de estilo ou formato |
| **5.000+** | Ajuste geral de instrução |

Abaixo de algumas centenas de pares, a preferência **não reescreve
comportamento** além do que o ajuste supervisionado já daria.

E há um detalhe contraintuitivo: **diversidade de prompt importa mais que número
de pares.** Um estudo achou que 325 pares sobre 65 prompts únicos treinou pior
que 97 pares — repetir o mesmo prompt com rejeições parecidas super-reforça uma
faixa estreita. A bateria da Morada tem **117 prompts únicos**, o que é boa
diversidade com volume baixo.

### O achado que muda o plano: o roteamento já produz o dado

Cada vez que o roteador escala uma mensagem, o Delphi fica com **quatro coisas
sobre a mesma pergunta**:

```
  a mensagem
  a resposta do modelo LOCAL      ← o aluno
  a resposta do modelo REMOTO     ← o professor
  o julgamento que disse que a local não bastava
```

Isso é um par de preferência pronto: `{prompt, chosen: remota, rejected: local}`.

E é melhor do que parece. A literatura chama isso de **destilação on-policy** —
treinar o aluno nos erros que **ele** comete, e não nos exemplos que o professor
escolheria. É a variante mais eficaz, porque o modelo pequeno erra em contextos
que a destilação de dataset fixo nunca visita.

**O volume não depende de hora humana.** Depende de *usar* o Routing. A bateria
da Morada são 351 mensagens; as escaladas viram pares. Rodar a bateria pelo
roteador produz centenas de pares sem ninguém rotular nada.

> **Consequência para o plano:** a exportação mais valiosa **não é a do Label**
> (29 pares). É a do **roteamento** (centenas). O Label continua indispensável —
> ele é o que dá o **peso** e valida se o julgamento sintético merece confiança.

### A ressalva honesta

Um estudo de completação de código encontrou que as falhas do modelo pequeno são
**lacunas de conhecimento**, não de amostragem — é por isso que roteamento
funciona onde retrieval e votação falham. Se a lacuna é de conhecimento,
destilar ensina os casos vistos e os parecidos; **não conserta universalmente.**

Ou seja: o roteamento continua necessário depois da destilação. Ele não é uma
muleta até o modelo melhorar.

### O formato: o padrão de fato, e nada inventado

`prompt` + `chosen` + `rejected`, um JSON por linha. É o que a biblioteca TRL do
HuggingFace espera, e é o que todo tutorial de DPO consome.

```
delphi export --run <caminho> --as preference   {prompt, chosen, rejected}
delphi export --run <caminho> --as sft          {messages: [...]}
delphi export --run <caminho> --as kto          {prompt, completion, label}
```

`kto` existe porque nem todo rótulo é um par: uma resposta marcada só como "boa"
ou "ruim" não tem par, e jogar fora seria perder rótulo pago.

**O Delphi acrescenta um campo só:** `weight`. Par humano vale 1; par do júri
vale conforme a concordância medida com o humano naquele run. Não é campo do
padrão — serve para **filtrar antes de treinar**, e é a coisa que só esta
plataforma tem para oferecer.

### A ordem de utilidade, do barato ao caro

1. **Corrigir o prompt.** De graça, hoje. Os casos onde o modelo perde viram
   exemplos no system prompt. Com 29 rótulos é a única coisa que funciona.
2. **Destilar do roteamento.** Centenas de pares, sem hora humana.
3. **DPO.** Só depois de ~300 pares diversos, e medindo antes e depois — com
   N nessa faixa, quase todo "ganho" cabe dentro do ruído.

O passo 3 é o único que precisa de GPU. Os dois primeiros o Delphi já sustenta.

---

## 8. As fases

Ordenadas por **utilidade entregue por hora gasta**.

### Fase 1 — Tirar o que confunde — ✅ FEITA (2026-08-30)

Só reorganização. Nenhuma feature nova.

1. Barra de 8 → 6 itens (§2): Models · Arena · Routing · Study · Label · Settings.
2. Relatório: uma frase no topo, o resto recolhido (§5, sem o bloco de
   categorias ainda).
3. `Relay` vira `Routing`; a antiga tela de Routing vira uma aba dentro dela.
4. "Deferral" some da interface; entra a linha de uma frase.

**Critério:** alguém que nunca viu a plataforma sabe dizer o que cada item da
barra faz, sem abrir.

### Fase 2 — Ligar o que está solto — ✅ FEITA (2026-08-30)

1. Arena e Routing gravam no store de conversas; `sessions.py` sai.
2. Tool call passa a devolver mídia; as imagens aparecem na bolha.
3. Assets sai da barra e vira aba do histórico da conversa.

**Critério:** uma conversa com foto sobrevive a um F5, e a foto tem procedência.

### Fase 3 — Fazer o roteamento se explicar sozinho — 🟡 EM PARTE (2026-08-30)

1. O controle de limiar re-etiqueta a conversa ao vivo.
2. A curva atrás de "ver a conta".
3. Bench vira aptidão dentro de **Models**; `delphi_app/eval/` é removido.
   ❌ **NÃO FEITO** — o segundo pipeline continua lá.

### Fase 4 — O que torna a plataforma útil de verdade — ✅ FEITA (2026-08-30)

1. **Onde ganha / onde perde** no relatório (§5, bloco 2).
2. **Export for training** (§7): `preference`, `sft`, `kto`, com `weight`.
3. O par de destilação do roteamento — o volume real está aí.

### Fase 5 — Documentos (1 dia, no fim)

`docs/ARQUITETURA.md` não existe. Fica por último: escrever antes seria
documentar o que vai mudar.

| Arquivo | Papel |
|---|---|
| `README.md` | O que é e como começar — reescrever a abertura |
| `docs/ONTOLOGIA.md` | Termos e entidades — a primeira leitura |
| `docs/ARQUITETURA.md` | O fluxo do backend — **criar** |
| `frontend/ARCHITECTURE.md` | Estrutura do frontend — atualizar |
| `docs/decisoes/` | Requisitos numerados — mover de `superpowers/specs/` |

---

## 9. O que este plano NÃO faz

- **Não apaga tela nenhuma.** Assets, a curva e o Bench continuam alcançáveis por
  URL; saem da barra.
- **Não corta o Postgres.** A fase 4 lhe dá a primeira justificativa de domínio
  (rótulo acumulado entre runs).
- **Não implementa o classificador de roteamento.** Cabe no `Protocol` que já
  existe, e merece decisão própria.
- **Não mexe em ECE / calibração.** Continua aberto.
- **Não renomeia `deferral` no código** — só na interface.

---

## 10. Decidido, e o que sobra

**Decidido em 2026-08-30:**

| Questão | Decisão |
|---|---|
| Nome do primeiro item | **Models** — a barra nomeia lugares, e o app já usa a palavra |
| Onde a exportação mora | **Label** — onde o dado nasce |
| Idioma dos rótulos | Fica como está: inglês nos dois dicionários |
| Relay | Vira **Routing**, e absorve a tela da curva |

**Sugestão adicional, sua para aceitar ou recusar:** `Runs` vira `Study` na
barra. Não estava na sua lista, mas falha na mesma pergunta que os outros, e o
produto já usa a palavra em toda parte.

**Ainda aberto:**

1. **Gold set acumulado entre runs.** Rótulo é caro demais para morrer com o run,
   mas rótulo de outro run foi feito sobre outros modelos — reusá-lo exige dizer
   sobre quais. Vale a pena e não é de graça.
2. **Formato da exportação.** JSONL de pares é o mínimo. Formato de preferência
   pronto para treino é mais útil e amarra a plataforma a uma convenção.

---

## 11. O que sobrou (2026-08-31)

Quatro coisas, e nenhuma bloqueia a PoC.

| Peça | Por quê ainda importa |
|---|---|
| **Bench → aptidão** | `delphi_app/eval/` é um segundo pipeline: sem swap, sem júri, sem artefato. Quando a bateria mudar, a versão que ninguém roda quebra em silêncio |
| **Retomar conversa ao dar F5** | Os dados sobrevivem e a tela não. Achado ao verificar, não estava em fase nenhuma |
| **"Rodar os três" com etapa bloqueada** | Gera por horas e falha ao julgar — a mesma família de problema que o `doctor` atacou |
| **`docs/ARQUITETURA.md`** | Não existe. A ontologia cobre entidades; falta o fluxo |

E o que não é código, que é o que de fato trava a PoC:

```
ollama create morada-aug ...
models.yaml: b → aug
profiles/morada: remote:
2 chaves de jurado          (Claude via Foundry já está; falta a 2ª família)
uv run delphi doctor --profile profiles/morada
```
