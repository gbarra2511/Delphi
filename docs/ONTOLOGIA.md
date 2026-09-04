# Ontologia do Delphi

Este documento é a **base terminológica** da plataforma. Ele define as entidades,
o que cada uma significa, como se relacionam, e onde vivem no código. Serve a
três leitores:

1. **Quem decide escopo** — para saber o que existe antes de cortar.
2. **Quem opera** — para usar as palavras que a interface e o CLI usam.
3. **Agentes** — para construir sem reinventar conceito já nomeado.

**Regra de ouro deste documento:** ele descreve o que **existe no código**, não o
que foi planejado. Onde algo é plano e não implementação, está marcado
`[NÃO IMPLEMENTADO]`. Onde algo existe mas não é alcançável pela interface, está
marcado `[ÓRFÃO]`.

---

## 0. A tese

> O Delphi é uma **plataforma de oráculo de LLM**. Ela testa modelos gerais —
> locais ou remotos —, e serve para **avaliar, comparar, testar e aprimorar**
> esses modelos de forma dinâmica.

**LLM-as-a-judge é o pontapé, não o produto.** Saber a taxa de vitória com barra
de erro é a primeira pergunta respondida, não a última.

### O ciclo, e não o pipeline

```
    testar ──► avaliar ──► decidir ──► aprimorar ──┐
      ▲                                            │
      └────────────────────────────────────────────┘
```

A distinção governa o resto deste documento. Um **instrumento** tem um fim
natural: a medida. Um **ciclo** não — o relatório existe para produzir uma
decisão, e a decisão alimenta a volta seguinte.

O que separa o Delphi de uma ferramenta de teste continua sendo *quanto o
instrumento erra*, respondido antes de a medida ser reportada. O que ele
acrescenta é que a medida **volta** para o modelo.

### As duas metades, e o estado de cada uma

| Metade | Do que se trata | Estado |
|---|---|---|
| **Avaliar** | Bateria, júri, anotação, correção, intervalo | construída |
| **Aprimorar** | Exportar preferência para treino; rotear para melhorar o sistema | construída |

> A plataforma produz **dois** conjuntos de dados de preferência —
> `Annotation` (humano) e `Verdict` (sintético) — **com o erro do juiz medido
> entre eles**. É o que a entidade `Dataset` (§2.10) exporta, e é a coisa que
> só esta plataforma tem a oferecer: um par sintético que carrega o quanto o
> gerador dele erra.

---

## 1. As três camadas, e a fronteira entre elas

| Camada | Diretório | Sabe o quê | Não pode |
|---|---|---|---|
| **Núcleo** | `src/delphi/` | O método: estatística, protocolos, artefato | importar `delphi_app`, `psycopg`, FastAPI |
| **Aplicação** | `src/delphi_app/` | Runtime, HTTP, credenciais, armazenamento | — |
| **Interface** | `frontend/src/` | Apresentação e idioma | falar direto com Ollama |

A fronteira é **testada** (`tests/test_delphi_boundary.py`). Ela é o que torna o
núcleo reusável fora deste servidor: um perfil declara dado; quem materializa é
a aplicação.

---

## 2. Entidades do estudo

O ramo central da ontologia. A ordem abaixo é a de dependência.

### 2.1 `Profile` — o estudo, descrito por completo

> **Um estudo não é código: é uma pasta.**

`src/delphi/profile.py`

Um diretório contendo `profile.yaml`, `bateria.json`, `rubrica.yaml` e o
contexto. Trocar de estudo é trocar de pasta — o núcleo não sabe o que é imóvel,
fibra óptica ou qualquer domínio.

| Campo | Significado |
|---|---|
| `name` | Identidade do estudo |
| `design` | `comparison` ou `identity_control`; declara se pesos diferentes são exigidos ou proibidos |
| `model_keys` | As chaves comparadas, na ordem dos assentos (`["a", "b"]`) |
| `rubric` | A `Rubric` pareada — "qual das duas é melhor?" |
| `sufficiency_rubric` | A `Rubric` pontual — "esta resposta basta?". `None` se o estudo não roteia |
| `jurors` | Os assentos do júri |
| `remote` | Destino remoto do roteamento. `None` se não roteia |
| `n_samples` | Amostras por modelo, por caso |
| `swap` | Julga cada par nas duas ordens. **Dobra o custo do juiz** |
| `gold_fraction` | Fração dos casos que vai para anotação humana |
| `base_seed` | Semente-base, para reprodutibilidade |
| `duplicate_threshold` | Limiar de quase-duplicata da contaminação |

**Perfis versionados hoje:** `profiles/delphi` (referência, Aurora Fibra),
`profiles/morada` (estudo completo da PoC fictícia) e
`profiles/morada-controle` (controle de identidade de três casos). Só perfil
**fictício de ponta a ponta** entra no git — a regra está no `.gitignore` e é
guardada por `tests/test_repo_hygiene.py`.

### 2.2 `Rubric` — os critérios, versionados por hash

`src/delphi/rubric.py`

Instruções + lista ordenada de critérios. **A ordem entra no hash**, porque ela
chega ao prompt do juiz. O `sha256` da rubrica vai para o manifesto: mudar a
rubrica muda o instrumento, e um run que não registra qual rubrica usou não é
comparável com outro.

São **duas rubricas separadas de propósito**: editar a pareada não invalida o
cache da pontual.

### 2.3 `Case` e `Expectation` — a unidade de avaliação

`src/delphi/battery.py`

```
Case { id, title, message, axis, history, expect }
Expectation { tool, fields, refuse, criteria }
```

**`axis` é vocabulário fechado: `objective` | `conversational`.** A distinção
governa quem pontua:

| Eixo | Quem julga | Como |
|---|---|---|
| `objective` | Ninguém — `src/delphi/objective.py` | Determinístico, local, sem custo. Checa `tool`, `fields`, `refuse` |
| `conversational` | O júri | Comparação pareada contra a rubrica |

`refuse: true` significa que **a resposta correta é recusar** — pergunta fora do
domínio declarado. É onde modelo pequeno alucina em vez de admitir que não sabe.

### 2.4 `Battery` — o conjunto de casos

`bateria.json` dentro do perfil. Não é uma classe: é uma lista de `Case`
carregada por `load_battery`. Cada caso exige `id`, `title` e `message`.

### 2.5 `Sample` — uma resposta gerada

`src/delphi/run/schema.py`

```
Sample { case_id, model_key, index, seed, text, tool_calls, error, timings }
```

Uma resposta de **um** modelo a **um** caso, na **n-ésima** amostra. `error`
preenchido é dado: geração interrompida conta, resposta pela metade não.

### 2.6 `Verdict` — o julgamento de um par

`src/delphi/protocols/base.py`

```
Verdict { winner, scores, position_consistent, juror_agreement,
          juror_votes, abstentions, excluded_jurors, replies }
```

`winner` ∈ `{a, b, empate}`.

Três campos merecem atenção porque carregam a honestidade do instrumento:

- **`position_consistent`** — o júri deu o mesmo veredito nas duas ordens? Se
  não, o par é contraditório e sai do voto.
- **`juror_agreement`** — fração dos jurados consistentes que votou no vencedor,
  **neste par**. Sozinho **não** diz se os jurados são independentes.
- **`juror_votes`** — o voto de cada jurado. Existe porque a correlação entre
  jurados só é calculável ao longo da **bateria**, não por par.

### 2.7 `Annotation` e `Assignment` — o rótulo humano

`src/delphi/annotation.py`

**`Assignment` é o que a pessoa vê. `Annotation` é o que ela produziu.**

O `Assignment` omite, deliberadamente: chave de modelo, veredito do juiz e marca
de reteste. Os três contaminariam o rótulo — o modelo por preferência prévia, o
veredito por ancoragem, o reteste por memória.

```
Annotation { case_id, sample_index, annotator, winner, scores,
             confidence, presented_order, is_retest, note }
```

`confidence` ∈ `{baixa, media, alta}` · `presented_order` ∈ `{ab, ba}`.

**Este é o objeto que transforma o juiz em instrumento com erro conhecido.** Sem
anotação humana não há calibração, e sem calibração a taxa de vitória é crua.

### 2.8 `Run` — o artefato

`src/delphi/run/store.py`

Um **diretório imutável** com:

| Arquivo | Conteúdo |
|---|---|
| `manifest.json` | A procedência. Publicável |
| `report.json` | O resultado. Publicável |
| `data/cases.jsonl` | A bateria congelada |
| `data/samples.jsonl` | As respostas geradas |
| `data/verdicts.jsonl` | Os julgamentos |
| `data/annotations.jsonl` | Os rótulos humanos |
| `data/decisions.jsonl` | As decisões de roteamento |

**A bateria é congelada na criação** (`freeze_cases`) e re-congelar é recusado.
Um run cuja bateria pode mudar depois não sustenta afirmação nenhuma.

> ⚠️ **Nota de precisão:** o `--run` do CLI é um **caminho** (`runs/<id>`), não
> um id, apesar de o plano na tela imprimir `<run-id>`.

### 2.9 `RunManifest` — a procedência

`src/delphi/run/schema.py`

Carimba tudo que torna o número interpretável seis meses depois: `run_id`,
`models` (com `ModelFingerprint`: arquitetura, quantização, hash do GGUF),
`generation`, `contamination`, `git_sha`, `git_dirty`, `platform`,
`acceleration`, `study_design`, `rubric_sha256`, `jurors`, `judge_selection`.

`study_design: identity_control` torna a intenção auditável no artefato. Nesse
desenho, o `doctor` confirma que os dois assentos resolvem para o mesmo peso e
impede a geração se forem diferentes. Em `comparison`, pesos iguais continuam
sendo aviso: o run executaria, mas não mediria diferença entre tratamentos.

`quick: true` marca um run que **não sustenta tabela de artigo**.

### 2.10 `Dataset` — a preferência exportada

A entidade que fecha a metade "aprimorar" da tese.

`src/delphi/export.py` · `delphi export --run <caminho> --as preference|sft|kto`

`Annotation` já tem a forma exata de um par de preferência: mensagem, duas
respostas, vencedor, notas, confiança. `Verdict` tem a mesma forma, sintética e
barata. **E o Delphi sabe o quanto o segundo discorda do primeiro** — é o
`judge_kappa` / a matriz de confusão do gold set.

Um `Dataset` seria: par de preferência + origem (`humano` | `juri`) + **peso
derivado do erro medido do juiz**. Pares contraditórios no swap ficam de fora, e
a contagem dos excluídos vai junto.

Três formatos, que são o padrão de fato da biblioteca TRL: `preference`
(`prompt`/`chosen`/`rejected`), `sft` (`messages`) e `kto` (`prompt`/
`completion`/`label`, para rótulo sem par). Mais um campo próprio: **`weight`**.

Peso humano é `1.0`. Peso do júri é o **κ de Cohen do juiz contra o consenso
humano adjudicado** — o mesmo `judge_kappa` do relatório, de propósito: dois
números para a mesma pergunta divergiriam algum dia, e a divergência apareceria
como peso errado dentro de um dataset. Sem gold set o peso sai `null` e **nunca**
um default — `0.5` gravado vira indistinguível de medida, e `None` falha alto no
consumidor em vez de passar calado por um filtro.

**Exclusão é contada, nunca silenciosa:** empate, reteste, desacordo entre
anotadores e veredito inconsistente no swap saem, cada um com contagem e motivo.
Quem exporta 200 pares e recebe 40 sem saber por quê treina achando que tem 200.

> O volume não vem do Label. A Morada tem 29 pares anotados, muito abaixo do
> limiar de DPO. Vem do **roteamento**: cada escalada deixa a mensagem, a
> resposta local, a remota e o julgamento que reprovou a local — destilação
> **on-policy**, de graça. Ver o plano de reorganização §7.

---

## 3. O júri

### 3.1 `Juror` — um assento

```
Juror { key, backend, model }
```

`backend` é o provedor (`anthropic`, `openai`, `gemini`, …), não o modelo. A
**credencial nunca vem do arquivo** — vem do ambiente. É o que permite versionar
o perfil sem versionar segredo.

### 3.2 A regra do painel: famílias disjuntas

`src/delphi/familias.py`

> **Três jurados da mesma família são um jurado contado três vezes.**

A concordância sai alta por **construção** em vez de por acordo, e o relatório
reportaria isso como evidência.

**Família é sempre declarada, nunca inferida:**

| Fonte | Como |
|---|---|
| Provedor remoto | A tabela de `delphi/provedores.py` |
| Modelo local | O próprio Ollama, via `/api/tags → details.family` |
| Agregador | `None`, e essa recusa **não é sobrescrivível** |

`None` significa "não dá para afirmar", **não** "pode passar". O painel exige a
afirmação positiva de que as famílias diferem.

### 3.3 Protocolos de julgamento

`src/delphi/protocols/`

| Protocolo | Pergunta | Aridade |
|---|---|---|
| `PairwiseProtocol` | "Qual das duas é melhor?" | 2 |
| `PointwiseProtocol` | "Esta resposta basta?" | 1 |
| `JuryProtocol` | Envelopa os dois sobre N jurados | herda |

**Um protocolo tem duas funções, não uma:** montar as requisições e agregar as
respostas. A divisão é o que faz swap e júri serem inspecionáveis sem custar uma
chamada.

**Aritmética do custo:** júri de 3 com swap = **6 requisições por unidade**.
Unidades = `casos × n_samples`.

### 3.4 `piso_de_juiz` — o juiz distingue lixo de não-lixo?

`src/delphi/piso_de_juiz.py`

Testa o juiz contra pares **degenerados** (uma resposta obviamente ruim) antes de
confiar nele em pares difíceis. Um juiz que não passa no piso não tem por que ser
levado a sério no resto.

### 3.5 `selecao_de_juiz` — seleção e calibração são disjuntas

`src/delphi/selecao_de_juiz.py`

> Os pares que **escolhem** o juiz nunca podem ser os que **reportam** o κ dele.

Escolher o juiz que melhor concorda com os humanos e depois reportar essa
concordância como qualidade do instrumento é medir o próprio ajuste. `Divisao`
separa os dois conjuntos, e o manifesto registra em `judge_selection`.

### 3.6 `diagnostico_da_rubrica` — o que fazer com o α e o reteste

`src/delphi/diagnostico_da_rubrica.py`

Transforma dois números em **decisão**. Quatro estados:

|  | reteste alto | reteste baixo |
|---|---|---|
| **α alto** | critério-escrito | **âncora-compartilhada** |
| **α baixo** | rubrica-ambígua | tarefa-sem-teto |

O alarme com número bom é **âncora-compartilhada**: duas pessoas concordam entre
si e cada uma discorda de si mesma. Leram a mesma rubrica, caíram no mesmo
atalho, e o atalho não é estável.

---

## 4. A análise

`src/delphi/analysis/`

| Módulo | O que produz |
|---|---|
| `agreement.py` | κ entre anotadores, reteste intra-anotador, juiz × humano, **independência entre jurados** |
| `bias.py` | `OrderTable` — viés de posição a partir da auditoria de swap |
| `bootstrap.py` | Intervalo de confiança **hierárquico** (reamostra conversas, não mensagens) |
| `correction.py` | Correção do erro do juiz (família Rogan-Gladen) |
| `deferral.py` | A curva de deferral: qualidade contra fração escalada, com AUC |
| `preregistration.py` | O plano de análise fixado **antes** do resultado |

### 4.1 Correção do erro do juiz

> Reportar a taxa crua como qualidade do modelo é erro metodológico com correção
> conhecida.

Mede-se a acurácia do juiz no gold set, monta-se a matriz de confusão, corrige-se
a estimativa. **Cru e corrigido saem lado a lado** — a distância entre os dois é
o tamanho do erro que o juiz introduzia, e isso é informação.

A correção implementada é **binária** ("B venceu" × "B não venceu"). A matriz 3×3
completa não é sustentada por um gold set de ~100 pares.

### 4.2 Bootstrap hierárquico

Reamostra **conversas**, não mensagens. Mensagens da mesma conversa não são
independentes, e tratá-las como se fossem produz banda estreita demais — um
intervalo que mente para menos.

### 4.3 Pré-registro

O endpoint primário é declarado **antes** de ver o resultado. Sem
`--preregistration`, o `analyze` **recusa emitir relatório**; `--exploratory`
produz um corte marcado como não-publicável.

---

### 4.4 `goldset` — quais pares vão para o humano

`src/delphi/goldset.py`

> **O orçamento de anotação humana é o recurso escasso do projeto inteiro. Custo
> de API não é.**

Sorteio aleatório puro não serve, por três razões independentes:

1. **Cluster** — vários casos saem da mesma conversa. Sortear irmãos infla a
   informação aparente sem acrescentar informação real.
2. **Pares quase idênticos** — consomem orçamento sem informar. Mas **excluí-los
   enviesa a matriz de confusão**, porque o juiz precisa ser medido também na
   região fácil, que é onde ele acerta. A saída é estratificar por
   dissimilaridade e **registrar os pesos**, para reponderar na análise.
3. **Eixo** — só o conversacional entra. O objetivo já tem gabarito local e
   gratuito.

`Stratum` é a entidade que carrega essa estratificação.

---

## 5. Contaminação

`src/delphi/contamination.py`

> Se o modelo foi treinado nos casos da bateria, ele não está respondendo — está
> lembrando.

Duas exclusões, e as duas são necessárias:

- **`excluded_by_id`** — exato, pela lista de `conversation_id` de treino.
- **`excluded_by_similarity`** — semântico, porque paráfrase e tradução escapam
  de n-grama.

Sem `--training-ids`, o `generate` **recusa**: um run que se declara limpo sem
ter checado é pior que run nenhum. `--allow-uncontaminated` produz run
**exploratório**.

---

## 6. Roteamento

A segunda tese do projeto: **mandar o fácil para o modelo pequeno e local, e só o
difícil para o grande e pago.**

### 6.1 As entidades

```
RoutingUnit { case_id, sample_index, message, history, cluster_id }
Decision    { destination, confidence, reason }
```

`destination` ∈ `{local, remoto}`. `cluster_id` é a unidade de reamostragem do
bootstrap.

### 6.2 As políticas — `src/delphi/routing/policy.py`

| Política | Papel |
|---|---|
| `AlwaysLocal` | Baseline: piso de custo |
| `AlwaysRemote` | Baseline: teto de qualidade |
| `RandomPolicy` | Baseline: o que o acaso daria |
| `OraclePolicy` | Teto: o que um roteador perfeito daria |
| `SlmConfidencePolicy` | A política real: escala quando a confiança < limiar |

### 6.3 Os dois momentos

| Momento | Onde | Sobre |
|---|---|---|
| **Antes** | `routing/live.py` | O juiz prevê pela mensagem se o local dará conta; só o destino escolhido gera |
| **Depois** | `routing/live.py` e `routing/policy.py` | O local responde, o juiz mede a resposta e decide; a curva usa este sinal |

Nos dois casos a decisão compara confiança e limiar, mas o **sinal observado é
diferente**. `antes` é uma predição a partir da mensagem; `depois` é uma medição
da resposta local. Por isso uma sessão ao vivo em `antes` não pode ser validada
diretamente pela curva calculada em `depois`.

### 6.4 A honestidade sobre o mecanismo

No modo **depois**, a resposta local é sempre gerada: o sinal de confiança é um
julgamento dessa resposta, e o que se economiza ao não escalar é a chamada
remota.

No modo **antes**, o juiz lê a mensagem e prevê a suficiência. Se decidir pelo
remoto, o modelo local não roda; se decidir pelo local, o remoto não roda. Essa
economia vem com um custo epistemológico: o roteador pode errar sobre uma
resposta que ainda não existe.

### 6.5 Custo — `src/delphi/routing/cost.py`

Três requisitos que a implementação ingênua erra:

1. **Tokens reais, nunca estimados** — saem de `Sample.timings`. Sem timings,
   `None`.
2. **A tabela de preço carrega procedência** — preço muda; sem data e fonte o run
   fica ininterpretável.
3. **O custo da DECISÃO é separado do custo da RESPOSTA** — somar esconderia um
   roteador caro anulando a economia.

---

## 7. Armazenamento

`src/delphi_app/store/`

### 7.1 Dois backends, um contrato

| Backend | Quando | Onde |
|---|---|---|
| **Filesystem** | Padrão. Sem `DELPHI_DATABASE_URL` | `conversations/`, `assets/` |
| **Postgres** | Teste massivo, anotação concorrente | Tabelas por migration |

> **Sem banco não é degradação — é modo suportado.** O `README` promete
> `uv sync && uv run delphi`, e exigir Docker para abrir a Arena revogaria isso.

O backend é escolhido por **configuração, nunca por saúde** — escolher por saúde
produziria metade do histórico em cada lugar. A anti-divergência é uma **suíte de
contrato parametrizada**: a mesma propriedade, afirmada nos dois.

### 7.2 Estados — `store/status.py`

`filesystem` · `disabled` · `connecting` · `migrating` · `ready` ·
`unavailable` · `migration_failed` · `incompatible_schema`

**Servem:** `filesystem` e `ready`. Os três de falha **não caem para disco**.

### 7.3 Entidades

```
Conversa       { id, kind, created_at, updated_at, title, profile, archived_at, turns }
TurnoGravado   { ordinal, created_at, question, route, delivered_by, seed, answers }
RespostaGravada{ role, text, model, timings, error, tool_calls, assets }
Ativo          { sha256, media_type, bytes, width, height, created_at, source }
Lead           { id opaco, name?, email?, phone_number?, product_id?, version }
PropostaDeLead { id opaco, lead_context_id, turn_id, patch, status }
```

`kind` ∈ `{arena, relay}`.

`Lead` existe apenas no backend PostgreSQL e nasce de uma ferramenta com efeito
de escrita. Seu id pertence ao servidor e nunca é argumento do modelo.
`PropostaDeLead` é a fronteira do modo com confirmação: guarda exatamente o
patch já validado, para que confirmar não aceite valores diferentes dos que a
Arena mostrou. Um turno aceita no máximo uma proposta ou escrita por operação.

### 7.4 Ativos: endereçados por conteúdo

O nome do arquivo **é** o SHA-256. Os mesmos bytes recebem o mesmo nome em
qualquer máquina — é isso que permite provar que dois runs mostraram a mesma
imagem. Bytes em disco nos **dois** backends; o banco guarda só metadado.

Aceita `image/jpeg` e `image/png`, **decidido pelo conteúdo**, nunca pelo nome ou
pelo `Content-Type`. E o arquivo precisa **terminar** onde o formato diz que
termina — cabeçalho válido não prova que há imagem.

> ✅ **Fechado em 2026-08-30.** A Arena e o Roteamento gravam neste store, e
> `sessions.py` saiu. O critério de MVP da spec — *"uma conversa de Arena ou
> Relay sobrevive a um F5"* — **está cumprido**, verificado com o servidor no ar.
>
> O servidor é dono do id: o cliente adota o que `criar()` gera. E gravação que
> falha **não derruba a conversa** — vira log mais um quadro `storage` no
> stream, porque perder a resposta que já está na tela seria trocar um problema
> pequeno por um grande.

> ✅ **Fechado em 2026-08-30.** O produtor é a **tool call**, e o circuito está
> completo:
>
> ```
> discoverAvailableMedias(id)   → texto: "- T: foto, O: 1, C: Fachada;"
> present_property(id, orders)  → medias[].sha256
>          ↓
> RespostaGravada.assets  +  answer_asset (a trilha de auditoria)
>          ↓
> as fotos aparecem na bolha da resposta
> ```
>
> **O formato de fio não mudou um byte.** Catalogar escreve um campo só —
> `asset_sha` —; `tipo`, `categoria` e `ordem` continuam vindo do perfil. Os
> modelos foram fine-tunados lendo aquele texto, e trocar o formato mediria a
> capacidade deles de ler formato novo. Há teste fixando a linha e o bloco.
>
> A auditoria guarda **digest, não ordem**: se a resposta guardasse a ordem,
> trocar a foto de um imóvel reescreveria a história. É isso que faz o
> endereçamento por conteúdo servir ao que a spec prometeu — provar que duas
> rodadas mostraram a mesma imagem.

---

## 8. Prontidão

`src/delphi_app/prontidao.py` · `delphi doctor` · `GET /api/study/preflight`

Responde **antes de gastar**: *o que acontece se eu rodar este estudo agora?*

### 8.1 Três severidades

| Severidade | Significa | Exemplo |
|---|---|---|
| `impede` | Ambiente **quebrado**. Há o que consertar | Ollama parado |
| `decida` | **Bifurcação**. Nada está quebrado | Contaminação não checada |
| `avisa` | Não trava; muda o **significado** do resultado | Modelos idênticos |

Confundir `decida` com `impede` faz a pessoa procurar defeito onde não há.

### 8.2 A gravidade é por **etapa**

Falta de credencial trava `judge` e **não** trava `generate` — que leva horas e
não usa chave nenhuma.

### 8.3 `Orcamento`

`casos` · `geracoes` · `chamadas_de_juiz` · `pares_para_anotar`.

Nunca somados num total único: GPU é tempo e tempo se recupera; chamada paga não.

---

## 9. Os estágios — o verbo da ontologia

| Estágio | Custa | Produz | Comando |
|---|---|---|---|
| `generate` | **GPU** (tempo) | `samples.jsonl` | `delphi generate --profile <dir>` |
| `judge` | **Dinheiro** | `verdicts.jsonl` | `delphi judge --run <caminho> --profile <dir>` |
| *anotar* | **Seu tempo** | `annotations.jsonl` | tela `/annotate` |
| `analyze` | Nada | `report.json` | `delphi analyze --run <caminho>` |

**Cada estágio é um comando separado** porque os custos são de naturezas
diferentes. Um comando único obrigaria a pagar os três para refazer o terceiro.

Estágios auxiliares: `remote` (respostas remotas), `route` (a curva), `label`
(suficiência por mensagem), `doctor`, `db status|migrate`.

### 9.1 Há um pipeline de estudo e uma sonda de aptidão

| | **Estudo** | **Aptidão** |
|---|---|---|
| Entrada | `delphi generate/judge/analyze` | `/probe` |
| Código | `src/delphi/stages/` | `src/delphi_app/aptidao_api.py` e `sonda.py` |
| Pergunta | qual modelo é melhor, com qual erro? | este modelo cumpre o contrato de juiz? |
| Produz `Run` | **sim** | **não** |
| Publicável | depende dos gates | **não se aplica** |

O antigo Bench e `src/delphi_app/eval/` foram removidos. Aptidão não é um segundo
pipeline de avaliação: é um diagnóstico anterior ao gasto que verifica se o
modelo consegue devolver o JSON exigido pelo papel de juiz.

---

## 10. Superfícies da interface

A barra tem **cinco itens**, e cada um é um verbo do ciclo. Eram oito, agrupados
pelo que o sistema tem — e cinco dos oito falhavam na pergunta mais básica: a
pessoa não entende o que aquilo é.

| Barra | Rota | Responde a |
|---|---|---|
| **Models** | `/models` | *o que eu tenho, e serve para quê* |
| **Arena** | `/arena` | *como os dois se saem, lado a lado* |
| **Routing** | `/routing` | *quanto pode ficar no modelo local* |
| **Study** | `/runs` | *rodar a bateria, e o resultado* |
| **Label** | `/annotate` | *minha opinião — e o dado que sai daqui* |
| Settings | `/config/*` | chaves · ferramentas · parâmetros · armazenamento |

**Nada foi apagado.** Quatro telas saíram da barra e ganharam entrada no lugar
natural — `deep-linking` continua valendo, e toda rota antiga redireciona:

| Fora da barra | Rota | Chega-se por |
|---|---|---|
| Aptidão | `/probe` | Models |
| Histórico de conversas | `/conversations` | Arena e Routing |
| Mídias | `/assets` | Conversations |
| A curva de escalonamento | `/routing/curve` | Routing |

O relatório de um run (`/runs/:id`) abre com **duas coisas**: a decisão em uma
frase e o recorte por categoria. As trinta medições ficam atrás de *"como isso
foi medido"*, recolhido — auditoria é para quem foi conferir, não para quem foi
decidir.

> **"Deferral" não aparece na interface.** É jargão de literatura; o termo
> continua no código (`deferral_curve`), e na tela a pergunta é *quanto isso
> economiza e quanto custa em qualidade*.

## 11. Invariantes — as leis que não se negociam

Cada uma tem teste. Quebrar qualquer uma invalida o produto, não só o código.

1. **O núcleo não importa a aplicação.** `src/delphi/` sem `delphi_app`,
   `psycopg` ou FastAPI.
2. **O app sobe sem banco.** Nunca fazer armazenamento requisito de boot.
3. **Tabela vem de migration numerada.** Correção é migration **nova**; editar
   aplicada é recusada por checksum.
4. **Credencial entra e não volta.** Nenhuma rota devolve valor de chave.
   Nenhuma credencial atravessa HTTP, SSE, log ou mensagem de erro.
5. **A bateria congela.** Re-congelar um run é recusado.
6. **`None` nunca é palpite.** Dimensão ilegível, família desconhecida e
   confiança ausente devolvem `None`, e quem chama recusa.
7. **Família declarada, nunca inferida.**
8. **Seleção e calibração são disjuntas.**
9. **Sem pré-registro não há relatório.**
10. **Sem checagem de contaminação não há run publicável.**
11. **Texto de usuário passa pelo dicionário.** Prosa vinda do servidor não
    traduz — a API manda `code` + `data`.
12. **O CLI é a única implementação do pipeline.** A rota `/api/study/run` é um
    **lançador**, não um segundo pipeline.

---

## 12. Mapa de escopo — para a redução

Agrupado por **quanto sustenta a tese**. Esta seção existe para a decisão de
corte; ela não recomenda, ela classifica.

### Núcleo da tese — sem isto o Delphi não é o Delphi

`Profile` · `Rubric` · `Case`/`Battery` · `Sample` · `Verdict` · `Run` ·
`RunManifest` · `generate` · `judge` · `analyze` · anotação humana ·
`correction` · `bootstrap` · `bias` · `agreement` · `preregistration` ·
protocolos pareado e júri · famílias disjuntas.

### Rigor que diferencia — barato de manter, caro de reconquistar

`contamination` · `goldset` · `piso_de_juiz` · `selecao_de_juiz` ·
`diagnostico_da_rubrica` · `objective` · `provenance`/GGUF fingerprint ·
`prontidao`.

### Roteamento — a metade "aprimorar" que já existe

Todo o `routing/` · `stages/remote.py` · rubrica de suficiência ·
`RemoteTarget` · tela Routing ao vivo e sua curva em `/routing/curve`.

> **Correção registrada (2026-08-30).** A primeira versão deste documento
> classificava o roteamento como "a candidata natural a corte", sob a tese antiga
> de que o Delphi mede e para. **Estava errado.** Roteamento é aprimoramento do
> *sistema* sem retreinar modelo — é a única metade "aprimorar" que já está
> construída, e portanto é núcleo.

A antiga tela Relay foi absorvida por Routing. A superfície ao vivo expõe os
momentos **antes** e **depois**, enquanto `/routing/curve` mostra a medição em
batch do modo depois.

### Infraestrutura de escala — vale pelo uso, não pela tese

Backend Postgres · migrations · pool · cursor de paginação · tela de Storage.

O backend em disco entrega a mesma capability. Isto existe para **teste massivo e
anotação concorrente** — se a PoC é de uma pessoa numa máquina, não é o núcleo.

### Conveniência — o que some sem doer na tese

`hub`/`hub_api` (busca no Hugging Face) · `scenarios` · `tools/seeds` · Arena.

### Diagnóstico anterior ao estudo

`/probe` é Aptidão, não um caminho paralelo. Ele verifica formato e capacidade
do candidato a juiz sem produzir `Run`, comparação ou conclusão estatística.

### Órfão — existe e não é alcançável

`jury_independence` é calculado no relatório, mas ainda não tem superfície na
interface.

---

## 13. Débitos conhecidos

| Débito | Onde |
|---|---|
### Pagos em 2026-08-30

| Era | Como estava |
|---|---|
| ~~Relatório publica 30+ medições e nenhuma decisão~~ | `decision` no relatório; a tela abre com uma frase |
| ~~Sem recorte por categoria~~ | `by_category`, com `category` **declarada** na bateria |
| ~~Não existe exportação de preferência~~ | `delphi export`, três formatos, com `weight` |
| ~~Relay e Routing em duas telas~~ | uma superfície; a curva em `/routing/curve` |
| ~~"Deferral" na interface~~ | **escalonamento** na tela; o termo fica no código |
| ~~Barra de oito itens~~ | cinco, pelo que a pessoa faz |

**E três defeitos que ninguém tinha visto**, achados no caminho:

| Defeito | Efeito |
|---|---|
| `cluster_id` não chegava ao bootstrap | **o intervalo publicado era mais estreito do que o dado sustenta** — 117 clusters onde havia 53 |
| Veredito pontual se passando por vencedor de par | κ do juiz colapsava em run que rodou `judge` **e** `label`, e o relatório dizia que o juiz é péssimo |
| `["a","b"]` cravado em três níveis | gold set humano inalcançável fora das chaves `a`/`b`; com fila vazia a tela dizia **"você terminou"** |

### Abertos

| Débito | Onde |
|---|---|
| `jury_independence` no `report.json` sem tela | `stages/analyze.py` |
| A recuperação automática do caminho do run precisa de ensaio ponta a ponta antes da PoC | `study_api.py` e `LancarEstudo.tsx` |
| `load_battery` levanta `KeyError('title')` cru | `battery.py` |
| Subcomando inexistente sobe o servidor | `__main__.py` |
| ECE / diagrama de confiabilidade não existem | achado §3 da literatura |

---

## 14. Para agentes

**Antes de criar conceito, procure aqui.** Se a coisa já tem nome neste
documento, use o nome — inclusive em português, que é a língua dos nomes internos
do repositório.

- **Texto de usuário em inglês**, e passando pelo dicionário se for tela.
- **Comentário e nome interno em português.**
- **Comentário explica POR QUÊ**, e registra o defeito que motivou a linha.
- **Requisito tem identificador** (`DB-*`, `CONV-*`, `AST-*`) em
  `docs/superpowers/specs/`. Cite o identificador; não repita o texto.
- **Nada de dependência nova sem perguntar.**
- **`uv run pytest` verde antes de todo commit.**

O par deste documento é `docs/ARQUITETURA.md`: aqui estão as **entidades**, lá
está o **fluxo**. Se você procura *o que uma coisa é*, é aqui; se procura *quem
chama quem*, é lá.

Fontes de verdade, nesta ordem: o **código** > este documento >
`docs/superpowers/specs/` > `frontend/ARCHITECTURE.md` > `AGENTS.md`.
