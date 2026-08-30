# Limpeza e reorganização da PoC

**Estado:** proposta · **Data:** 2026-08-30

Este plano parte de uma **correção de tese** e usa oito problemas concretos
levantados sobre a plataforma. Ele não é uma lista de melhorias: é uma
reorganização, e por isso começa pelo que mudou de premissa.

---

## 1. A tese, corrigida

**Antes (o que os documentos dizem hoje):**

> O Delphi compara dois modelos e devolve uma taxa de vitória com barra de erro,
> corrigida pelo erro do juiz.

**Agora:**

> O Delphi é uma **plataforma de oráculo de LLM**. Ela testa modelos gerais —
> locais ou remotos —, e serve para **avaliar, comparar, testar e aprimorar**
> esses modelos de forma dinâmica.
>
> LLM-as-a-judge é o **pontapé**, não o produto.

### O que essa troca muda, e não é cosmético

A tese antiga descreve um **instrumento**: você aponta, ele mede, você anota o
número. Um instrumento tem um fim natural — a medida.

A tese nova descreve um **ciclo**:

```
    testar ──► avaliar ──► decidir ──► aprimorar ──┐
      ▲                                            │
      └────────────────────────────────────────────┘
```

Cinco consequências diretas:

1. **O relatório deixa de ser o fim e vira o meio.** Ele existe para produzir uma
   decisão, e a decisão alimenta a volta seguinte.
2. **A anotação humana deixa de ser só calibração.** Ela é o dado mais caro que a
   plataforma produz, e hoje é usada como estatística e descartada como dado.
3. **O roteamento deixa de ser periférico.** Ele é uma forma de *aprimorar o
   sistema* sem retreinar modelo, e portanto está no núcleo da tese nova.
4. **"Comparar dois modelos" vira um caso, não o escopo.** Testar um modelo
   sozinho, medir um modelo remoto, checar se um modelo serve de jurado — tudo
   isso passa a caber.
5. **A plataforma precisa de saída, não só de tela.** Se o intuito é aprimorar,
   os dados têm que sair num formato que alimente treino.

### A oportunidade que ninguém mais tem

O Delphi já produz **dois** conjuntos de dados de preferência:

| Origem | O que é | Volume | Ruído |
|---|---|---|---|
| `Annotation` | Preferência **humana**: mensagem, duas respostas, vencedor, notas, confiança, nota livre | caro, ~29 pares na PoC da Morada | baixo |
| `Verdict` | Preferência **sintética** do júri | barato, 2.106 chamadas na mesma bateria | **medido** |

O segundo é comum. O primeiro é comum. **O que não é comum é ter os dois com o
erro do juiz medido entre eles** — a plataforma sabe o quanto o `Verdict`
discorda do humano, então sabe o quanto pesar cada par sintético.

Hoje os dois morrem dentro de `runs/<id>/data/*.jsonl` e viram uma porcentagem.

---

## 2. Os oito pontos, um a um

### 2.1 Label é riquíssimo, e o rótulo tem que servir para aprimorar

**Diagnóstico.** `Annotation` já tem exatamente a forma de um par de
preferência: `{case_id, sample_index, annotator, winner, scores, confidence,
presented_order, is_retest, note}`. Verificado: **não existe nenhuma exportação**
— `run/store.py` não tem `export`, `dataset` nem nada equivalente.

O `Assignment` (o que a pessoa vê na tela) esconde de propósito qual resposta é
de qual modelo. Isso é correto para não contaminar o rótulo, **e** significa que
o servidor guarda o mapeamento — então desinverter para o espaço dos modelos é
trivial e já é feito na análise.

**Proposta.** Uma entidade nova: **`Dataset`** — a exportação de preferência.

- `delphi export --run <caminho> --format dpo|jsonl|hf`
- Cada par carrega: mensagem, resposta escolhida, resposta rejeitada, origem
  (`humano` | `juri`), e **peso** derivado do erro medido do juiz.
- Pares humanos entram com peso 1. Pares do júri entram com peso proporcional à
  concordância medida com o humano naquele run.
- Pares **contraditórios no swap** ficam de fora, e o export diz quantos foram.

Isso fecha a metade "aprimorar" da tese com o que já existe no disco.

**Segunda peça:** a anotação hoje vive dentro de um run. Rótulo é caro demais
para morrer com o run — precisa **acumular entre runs**. É a primeira
justificativa de domínio para o Postgres (as anteriores eram de escala).

---

### 2.2 Routing e Relay são a mesma coisa em dois tempos

**Diagnóstico.** Isto está afirmado no próprio código.
`src/delphi/routing/live.py` abre dizendo:

> "A diferença para `policy.py` é o **tempo**, não a regra. (…) **A REGRA É A
> MESMA, e isso é um requisito.**"

`SlmConfidencePolicy` compara a confiança do modelo local com um limiar; o módulo
ao vivo faz o mesmo cálculo sobre o mesmo sinal. São duas telas para uma decisão
só — a separação é acidente de construção, não desenho.

**Proposta.** Uma superfície, dois modos:

| Modo | Pergunta | Vem de |
|---|---|---|
| **Experimentar** | "o que acontece nesta conversa?" | Relay |
| **Medir** | "o que acontece na bateria inteira, para cada orçamento?" | Routing |

O limiar é o **mesmo controle** nos dois modos. Mexer nele ao vivo e mexer nele
na curva passam a ser visivelmente a mesma coisa.

**Sobre "deferral": a palavra sai.** Ela é jargão de literatura e não diz nada a
quem opera. O que a curva mostra é:

> **Se eu deixar escalar X% das mensagens para o modelo grande, quanta qualidade
> eu ganho e quanto custa?**

Nome proposto: **Escalonamento** (PT) / **Escalation** (EN). A curva vira
"qualidade por orçamento de escalada". `deferral_curve` continua com o nome
técnico **dentro do código** — é o termo da literatura e o artigo vai usá-lo —,
mas ele nunca aparece na tela.

**Nota:** você levantou usar um **modelo classificador** para decidir. Isso cabe
sem quebrar nada: `RoutingPolicy` é um `Protocol`, e uma política nova entra ao
lado de `SlmConfidencePolicy`. Vale registrar o custo honesto que o código já
documenta — hoje **a resposta local é sempre gerada**, porque o sinal de
confiança *é* um julgamento dela. Um classificador de verdade decide *antes*, e
é a única forma de economizar as duas chamadas. É uma mudança de mecanismo, não
de tela.

---

### 2.3 Probe/Bench é estranho — e é uma segunda implementação

**Diagnóstico.** O Bench não é uma tela ruim: é um **pipeline paralelo**.

| | Pipeline | Bench |
|---|---|---|
| Código | `src/delphi/stages/` | `src/delphi_app/eval/` |
| Swap, júri, bootstrap | sim | **não** |
| Produz `Run` | **sim** | **não** |
| Publicável | sim | explicitamente não |

São duas implementações de "rodar a bateria". Quando a bateria ou a rubrica
mudarem, elas divergem — e a que ninguém roda é a que quebra em silêncio.

**Proposta: separar em duas coisas honestas, e nenhuma delas é um pipeline.**

1. **Aptidão** — *este modelo serve para o quê?* Ele produz o schema de veredito
   (então pode ser jurado)? Cabe no contexto? Faz tool call? Recusa quando deve?
   Isto é a Task 18 do plano antigo (`sonda_de_juiz`), **nunca construída**, e é
   o que a tese nova pede: "testar modelos".
2. **Ensaio rápido** — deixa de ser código próprio e vira `--quick` no pipeline
   de verdade, com a tela mostrando o mesmo run marcado como não-publicável.

Resultado: some uma implementação inteira, e entra a checagem que faltava.

---

### 2.4 Conversations está órfão, e não deveria

**Diagnóstico.** Confirmado no código: a Arena escreve em `SessionStore`
(`sessions/*.json`, o sistema antigo, `api.py:379`), o Relay **não persiste**, e
a tela lê o store novo. Nada liga os dois.

A própria spec de armazenamento define o critério de MVP como *"uma conversa de
Arena ou Relay sobrevive a um F5"* — e descreve o backend novo como
*"`sessions.py` reescrito, 37 linhas com um único call site"*. O destino foi
construído inteiro; **o call site nunca foi trocado**.

**Proposta.** Trocar o call site e aposentar `sessions.py`. É a menor mudança
deste plano e a que fecha o buraco mais visível.

Sob a tese nova ela ganha peso: conversa gravada é matéria-prima de avaliação —
dá para promover uma conversa real a caso de bateria, que é como o estudo deixa
de depender de bateria escrita à mão.

---

### 2.5 Assets: o produtor é a tool call

**Diagnóstico.** Você matou a charada. Verifiquei:

- Os **dois** backends já **leem** `assets` por resposta
  (`RespostaGravada.assets`).
- **Nada escreve.** Não há produtor.
- O contrato de ferramenta é `execute(...) -> dict | str`. **Não há como uma
  ferramenta devolver imagem.**

Por isso a tela parece funcionar e não fazer sentido: é uma galeria sem produtor.
O upload manual existe só porque foi o único jeito de ver a tela de pé.

**Proposta.** Fechar o circuito no lugar certo:

```
tool call  ──►  devolve mídia  ──►  ingestão por conteúdo (sha256)
                                          │
                                          ▼
                             RespostaGravada.assets  ──► já é lido
```

- O resultado de ferramenta passa a poder carregar mídia.
- O orquestrador ingere no armazém de bytes (que já existe, endereçado por
  conteúdo) e liga ao turno.
- A tela de Assets deixa de ser galeria e vira **evidência**: "esta foto foi
  mostrada nestas conversas, nestes runs".

E aí o endereçamento por conteúdo passa a servir ao que a spec prometeu: **provar
que duas rodadas mostraram a mesma imagem**. Hoje ele é uma propriedade elegante
sem consumidor.

---

### 2.6 Runs como primeira aba é maluco

**Diagnóstico.** Você cai em resultados antes de ter feito qualquer coisa. Para
quem chega, a primeira tela é uma lista vazia — ou pior, cheia de demos.

A ordem da barra hoje não é a ordem de nada: `Runs · Label · Routing` em
"Estudo", `Arena · Relay · Bench · Conversations · Assets` em "Explorar".

**Proposta.** A navegação segue **o ciclo da tese**:

```
  MODELOS       o passo zero — instalar, escolher, checar aptidão
  CONVERSAR     Arena e Relay unificados: comparar lado a lado ou rotear
  ESTUDO        rodar a bateria, acompanhar, e o resultado
  ROTULAR       anotação cega — o dado caro
  DECIDIR       o relatório acionável + escalonamento + exportar
  DADOS         conversas e mídias (o substrato)
  AJUSTES       chaves, ferramentas, parâmetros, armazenamento
```

Cada bloco é um verbo do ciclo. **"Estudo" antes de "Decidir"**, e nenhum dos
dois primeiro.

---

### 2.7 O relatório é confuso e não indica decisão

**Este é o ponto mais importante do plano.**

**Diagnóstico.** Contei as chaves do `report.json`: são mais de trinta, e **todas
são medição**. `observed`, `bootstrap`, `confusion_matrix`, `positional_bias`,
`verbosity`, `alpha`, `judge_kappa`, `order_table`, `n_ab`, `n_ba`…

Não existe: uma decisão, uma recomendação, um próximo passo, ou um recorte por
categoria. O relatório publica um instrumento; ele não responde a pergunta que
fez alguém abrir a tela.

Sob a tese antiga isso quase se defendia — instrumento reporta medida. Sob a tese
nova é uma falha central: **um oráculo responde**.

**Proposta. Quatro blocos, nesta ordem:**

**1. A decisão — uma frase, no topo**

Um de três estados, e nada mais:

| Estado | Quando | O que diz |
|---|---|---|
| **Adote B** | o intervalo exclui o nulo **e** o instrumento está saudável | "B vence. A diferença é de X pontos." |
| **Inconclusivo** | o intervalo cruza o nulo | "Não dá para afirmar. Faltam ~N casos para decidir." |
| **Não confie neste run** | modo rápido, viés significativo, κ baixo, manifesto incompleto | "O instrumento está degradado: <motivo>." |

O terceiro estado é o que hoje está espalhado em cinco números e não é lido.

**2. Por quê** — as evidências que sustentam a frase, e **só** elas.

**3. Onde B ganha e onde perde** — por categoria e por eixo. **Não existe hoje**,
e é o bloco que a tese nova exige: é o que diz *o que aprimorar*. Uma taxa
agregada de 77,7% não diz se o modelo melhorou em agendamento e piorou em
recusa.

**4. O próximo passo** — concreto e acionável:
- "rotule mais N pares — o gold set atual não sustenta a correção"
- "o jurado `j3` descarta 30% dos pares; troque-o"
- "o viés de posição é significativo; aumente as amostras"
- "exporte os N pares de preferência para treino"

O resto — matriz de confusão, tabela de ordens, α — continua existindo, **abaixo
e recolhido**. É auditoria, e auditoria não abre a tela.

---

### 2.8 O roteamento está coerente

Registrado, e **muda o mapa de escopo**: a ontologia que escrevi ontem
classificava `routing/` como "a candidata natural a corte". **Isso estava errado
sob a tese nova** — roteamento é aprimoramento do sistema sem retreino, e
portanto é núcleo. Vou corrigir a §12 da ontologia.

---

## 3. As fases

Ordenadas por **coerência entregue por hora gasta**, não por tamanho.

### Fase 0 — A tese, nos documentos (meio dia)

Sem isto, todo o resto é reescrito duas vezes.

- `docs/ONTOLOGIA.md` — §0 (tese), §12 (mapa de escopo: roteamento sai do corte),
  entidade `Dataset`, Bench reclassificado.
- `README.md` — hoje abre com "You have two language models and want to know
  which one is better". Passa a abrir pela plataforma de oráculo.
- `AGENTS.md` — uma linha de tese.

### Fase 1 — Fechar os órfãos (1–2 dias)

O que já foi construído e não está ligado. Custo baixo, visibilidade alta.

1. **Conversations ganha escritor.** Arena e Relay passam a gravar no store novo;
   `sessions.py` sai. *Critério: uma conversa sobrevive a um F5.*
2. **Assets ganha produtor.** O resultado de ferramenta passa a carregar mídia; o
   orquestrador ingere e liga ao turno. *Critério: uma foto devolvida por
   ferramenta aparece na conversa e no catálogo, com o mesmo sha256.*
3. **`jury_independence` ganha tela.** Está no `report.json` desde ontem e nenhum
   lugar mostra.

### Fase 2 — O relatório que decide (2–3 dias)

O maior ganho isolado deste plano.

1. `analyze` passa a emitir `decision` (`adote_b` | `inconclusivo` |
   `nao_confie`), com o motivo.
2. **Recorte por categoria e eixo** no relatório. Entidade nova no `report.json`.
3. `next_steps`: lista de ações concretas derivadas dos números.
4. A tela de run reordenada: decisão → por quê → onde ganha/perde → próximo
   passo → auditoria (recolhida).

### Fase 3 — A navegação e a fusão (3–4 dias)

1. Barra reorganizada pelo ciclo (§2.6).
2. **Routing + Relay** viram uma superfície com dois modos e um limiar
   compartilhado.
3. "Deferral" some da interface; entra **Escalonamento**.
4. **Bench** se divide: `Aptidão` (novo, a sonda) e `--quick` no pipeline real.
   `src/delphi_app/eval/` é removido.

### Fase 4 — A metade "aprimorar" (3–5 dias)

O que a tese nova acrescenta e hoje não existe.

1. `delphi export` — a entidade `Dataset`, com peso por origem.
2. Tela de exportação dentro de **Decidir**.
3. **Anotação acumulada entre runs** (a justificativa de domínio para o Postgres).

### Fase 5 — Arquitetura escrita (1 dia)

`docs/ARQUITETURA.md` — **não existe hoje**. A ontologia cobre *entidades*; falta
o *fluxo*: quem chama quem, onde o SSE entra, como o run é montado. Fica por
último de propósito: documentar antes das fases 1–4 seria documentar o que vai
mudar.

---

## 4. Os documentos, depois

| Arquivo | Papel | Estado |
|---|---|---|
| `README.md` | O que é, e como começar | reescrever a abertura |
| `AGENTS.md` | Regras duras para quem constrói | uma linha de tese |
| `docs/ONTOLOGIA.md` | **Terminologia e entidades** — a primeira leitura | corrigir tese e escopo |
| `docs/ARQUITETURA.md` | O fluxo de execução do backend | **criar (fase 5)** |
| `frontend/ARCHITECTURE.md` | Estrutura do frontend | atualizar com as telas novas |
| `docs/decisoes/` | Requisitos numerados (`DB-*`, `CONV-*`, `AST-*`) | mover de `superpowers/specs/` |
| `docs/planos/` | Planos ativos | arquivar os concluídos |

Regra que fica escrita: **o código ganha de qualquer documento**, e a ontologia
ganha dos planos.

---

## 5. O que este plano NÃO faz

Dito explicitamente, para não virar escopo por omissão:

- **Não corta o Postgres.** Ele está verde, e a fase 4 lhe dá a primeira
  justificativa de domínio.
- **Não corta a Arena.** Ela é metade da superfície "Conversar".
- **Não implementa o classificador de roteamento.** Cabe no `Protocol` existente,
  mas é mudança de mecanismo e merece decisão própria.
- **Não mexe em ECE / calibração** (achado §3 da literatura). Continua aberto, e
  continua sendo a perna acadêmica.
- **Não renomeia `deferral` no código.** Só na interface.

---

## 6. Aberto, e é decisão sua

1. **A Arena entra na fusão?** Você citou Routing+Relay. Arena (dois modelos lado
   a lado) e Relay (um, com roteador) também são "conversar com modelos" — a
   fusão dos três num só lugar com modos é possível, e é mais churn.
2. **O gold set acumulado entre runs muda o significado da calibração.** Rótulo
   de outro run foi feito sobre outros modelos; reusá-lo exige dizer sobre quais.
   Vale a pena, e não é de graça.
3. **A ordem das fases 2 e 3.** O relatório entrega mais; a navegação é mais
   visível. Recomendo relatório primeiro.
