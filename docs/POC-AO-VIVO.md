# PoC ao vivo — roteiro operacional

**Data da apresentação:** 2026-09-04  
**Perfil ao vivo:** `profiles/morada-poc`

**Objetivo:** gerar uma resposta de cada modelo, compará-las por um Judge
opcional e fazer uma anotação humana cega — tudo dentro de 15 minutos.

Este é o documento de operação da demonstração. O escopo metodológico está em
[`ESCOPO-DA-POC.md`](ESCOPO-DA-POC.md), os conceitos em
[`ONTOLOGIA.md`](ONTOLOGIA.md) e o fluxo técnico em
[`ARQUITETURA.md`](ARQUITETURA.md).

## Mapa de usabilidade após a auditoria multiagente

| Jornada | Estado para a PoC | Evidência/limite |
|---|---|---|
| Entrada e primeiros passos | Pronta | CTA principal abre a configuração guiada; o passo introdutório não bloqueia o fluxo |
| Modelos | Bloqueada para estudo real | O preflight detecta arquitetura, quantização, template, arquivo ausente e pesos idênticos antes de gastar GPU |
| Judge | Bloqueada até configurar credencial | A tela diferencia credencial salva de conexão validada e mostra o custo antes da chamada |
| Estudo curto | Pronto como fluxo | Launcher usa o perfil ativo, roda na raiz correta e não finge cancelar processo que continua no servidor |
| Anotação cega | Pronta | Critérios da rubrica acompanham cada caso; `gold_fraction` limita a fila ao orçamento anunciado |
| Relatório | Pronto para exemplos | Resultado sem calibração, com viés ou desacordo humano não recebe alegação de vencedor/publicável |
| Arena | Pronta como demonstração qualitativa | Cenários avisam que executam imediatamente; não atribuir diferenças ao treino com assentos incompatíveis |
| Roteamento | Fora do perfil curto | `morada-poc` não declara destino remoto nem rubrica de suficiência |

O smoke final foi feito em desktop e mobile por agentes com perfis iniciante e
pesquisador, além da revisão de AI e UX/UI. O bundle final abriu sem erros de
console e sem respostas HTTP 4xx/5xx. Nenhuma geração ou chamada paga foi usada
nessa validação.

---

## A decisão mais importante

**Não rode o estudo de 117 casos durante a apresentação.** A demonstração ao
vivo usa exclusivamente `profiles/morada-poc`: ele existe para criar uma rodada
nova diante da audiência, mostrar o estado vazio e chegar à anotação cega sem
transformar quinze minutos em espera. Mantenha um run curto já pronto somente
como plano B.

O perfil Morada contém 117 casos, 3 amostras e 2 modelos:

- **702 gerações locais:** `117 × 3 × 2`;
- **até 2.106 chamadas de juiz:** `117 × 3 × 3 jurados × 2 ordens`;
- **29 pares para rotulagem humana:** 25% dos 117 casos, arredondados pelo plano.

Essas operações consomem tempo de GPU, dinheiro e atenção humana. Não cabem numa
demo cujo compromisso principal é comunicar a tese do produto.

Use `profiles/morada-poc` para a demonstração curta: 1 caso, `n_samples: 1`, 2
gerações locais, até 2 chamadas do Judge nas ordens AB e BA e 1 par humano. O
Judge é opcional para chegar à anotação cega. O perfil curto não declara
`remote`; Roteamento só entra ao vivo se outro perfil com alvo remoto tiver
sido preparado e ensaiado. Não execute `label` sobre os 117 casos da Morada
durante a apresentação.

Para a anotação humana, deixe um run com o par completo e use um nome de
anotador novo. A tela mostra somente **Primeira resposta** e **Segunda resposta**;
você escolhe a melhor ou empate em 30–60 segundos. Os 29 pares do gold set real
são trabalho posterior e não cabem no palco.

> **Atenção ao `--quick`:** na implementação atual ele marca o run como rápido e
> impede que a análise o trate como publicável, mas não reduz sozinho a bateria,
> o número de amostras, o swap ou o júri. Não use `--quick` como promessa de
> economia. Para ensaio sem custo, use `scripts/demo_run.py`; para um ensaio real
> pequeno, crie um perfil de ensaio com poucos casos e `n_samples: 1`.

---

## A história em uma frase

> O Delphi põe dois modelos sob a mesma pergunta, esconde suas identidades e
> separa a opinião automática do Judge da escolha humana.

Três limites devem ser ditos com clareza:

1. Os runs usados na demo são **sintéticos**: demonstram o produto e a aritmética,
   não provam desempenho da Morada.
2. Com apenas um par, qualquer vencedor é uma demonstração da mecânica, não uma
   estimativa do desempenho dos modelos. Um intervalo que cruza o empate é
   **inconclusivo** em uma rodada com tamanho adequado.
3. Um run rápido, exploratório, contaminado ou reprovado pelo instrumento é
   **não publicável**, mesmo que mostre um vencedor aparente.

---

## D-1 — preparação da máquina

Execute no diretório do repositório. Os passos desta seção não fazem chamadas
pagas, exceto onde indicado explicitamente.

### 1. Código e verificações locais — sem API paga

```bash
uv sync
uv run pytest -q
frontend/node_modules/.bin/tsc -p frontend/tsconfig.json --noEmit
```

Se o frontend tiver sido alterado, gere o bundle que o FastAPI serve:

```bash
npm --prefix frontend run build
```

O estado verificado em 2026-09-03 foi: **1.486 testes passaram, 84 foram
ignorados**, o TypeScript compilou, o bundle de produção foi gerado e o
`format:check` do frontend passou.

### 2. Ollama e modelos — usa a máquina local

```bash
ollama serve
uv run delphi doctor --profile profiles/morada-poc
```

O `doctor` é o gate oficial. Antes de seguir, ele deve confirmar:

- Ollama acessível;
- os dois modelos escolhidos em A e B instalados;
- `a` e `b` resolvendo para pesos distintos;
- orçamento esperado do estudo;
- credenciais necessárias somente para as etapas que serão demonstradas.

O `doctor` deve mostrar o orçamento curto de 2 gerações, 2 chamadas opcionais do
Judge e 1 par humano. `generate` fica pronto após a decisão de contaminação;
`judge` pode permanecer bloqueado sem impedir a anotação humana cega.

> **Estado encontrado nesta máquina em 2026-09-03:** Qwen3 × Phi é uma
> comparação descritiva válida das respostas produzidas nesta bateria, mas não
> permite atribuir a diferença ao data augmentation. Para essa demonstração, a
> UI alerta e deixa o estudo rodar. Já `morada-base` e `morada-aug` apontavam
> para os mesmos bytes, portanto não eram dois tratamentos: o launcher bloqueia
> esse falso A/B. A comparação de augmentation da PoC deve usar o Qwen3 base e
> o Morada aumentado com pesos distintos, mesma arquitetura, quantização e
> template efetivo. Os GGUFs ainda declaram templates embutidos diferentes, por
> isso o Delphi mantém uma ressalva conservadora visível. A credencial do Judge
> Foundry ainda é necessária para julgamento.

### 3. Runs de demonstração — sem GPU e sem API paga

```bash
uv run python scripts/demo_run.py
```

O script prepara seis estados de interface:

- `demo-decisivo` — efeito decisivo com instrumento saudável;
- `demo-inconclusivo-honesto` — intervalo atravessa o empate;
- `demo-efeito-forte` — efeito aparente invalidado por viés de posição;
- `demo-inconclusivo` — outro instrumento com viés, sem conclusão válida;
- `demo-sem-analise` — pipeline ainda incompleto;
- `demo-modo-rapido` — resultado que não vale como evidência.

Eles são dados de brinquedo. Use-os para mostrar a interface, nunca como
resultado do cliente.

### 4. Servidor — banco opcional

```bash
DELPHI_PROFILE=morada-poc uv run delphi
```

Abra `http://localhost:8000`. O servidor deve funcionar em filesystem sem
`DELPHI_DATABASE_URL`; Postgres não é requisito da PoC.

`DELPHI_PROFILE=morada-poc` alinha a rubrica usada pelo júri da Arena ao perfil
da demonstração. A tela de Roteamento mostrará esse perfil ativo e ficará
indisponível de propósito, porque o perfil curto não declara destino remoto nem
rubrica de suficiência. Para demonstrar Roteamento, suba uma instância separada
com um perfil que declare esses dois itens e que já tenha sido ensaiado.

**A tela inicial deve ser a interface escura do Delphi.** Swagger só deve abrir
em `http://localhost:8000/api/docs`. Se a página inicial mostrar uma lista de
endpoints GET/POST como na captura de 2026-09-03, o processo ou checkout está
errado — não é um problema do modelo.

Pare esse processo, confirme que o terminal está na raiz deste repositório e
suba o bundle atual:

```bash
git rev-parse --show-toplevel
npm --prefix frontend install
npm --prefix frontend run build
uv run delphi
```

Então faça uma recarga forçada em `http://localhost:8000/`. Não use `/api/docs`
para testar perguntas; aquela tela documenta a API e não contém Arena.

Confira manualmente:

- `/models` abre e mostra os dois modelos;
- `/arena` aceita uma mensagem;
- `/routing` explica os modos **antes** e **depois**;
- `/runs/2026-08-25T09-14-02--demo-decisivo` e
  `/runs/2026-08-25T09-14-02--demo-inconclusivo-honesto` abrem;
- `/annotate` abre a seleção de runs;
- o navegador está com zoom, idioma e tema adequados à projeção.

Prepare também, fora do horário da demo, como contingência:

- um run de `profiles/morada-poc`, com 1 caso e `n_samples: 1`, para
  abrir apenas se a execução ao vivo falhar;
- o par ainda não rotulado pelo nome que será usado na apresentação;
- um perfil com `remote:` separado e ensaiado, somente se Roteamento for ao vivo;
- a pergunta já copiada para evitar digitação longa.

### 5. Credenciais e gasto — confirmação explícita

Nunca teste uma chamada paga “só para ver” sem declarar a quantidade. Para o
estudo completo, a configuração atual prevê até **2.106 chamadas de juiz**.

- Uma credencial remota permite demonstrar o roteamento ao vivo.
- O perfil curto usa **um Judge**: GPT Sol via Foundry (`foundry-openai`) por
  padrão. São 2 chamadas, uma por ordem de apresentação. Sonnet 5 pode ser usado
  no lugar dele; configurar os dois é opcional e útil para um painel posterior.
- Credenciais entram por **Configuração › Chaves de API** ou variáveis de
  ambiente e nunca devem ser copiadas para arquivos versionados.

Para esse par específico, configure na máquina que fará a apresentação:

- pela interface: **Configuração › Juiz**. Configure o cartão
  **GPT · Microsoft Foundry**. A tela aplica a chave imediatamente e nunca
  devolve seu valor pela API;
- ou pelo terminal, antes de iniciar o servidor:

```bash
export JUDGE_BASE_URL='<base OpenAI-compatible do deployment GPT Sol>'
export JUDGE_API_KEY='<chave do GPT Sol>'
export JUDGE_MODEL='<nome exato do deployment GPT Sol>'
```

O endpoint do GPT deve ser a base anterior a `/chat/completions`. Para o Claude,
`ANTHROPIC_FOUNDRY_BASE_URL` pode substituir `ANTHROPIC_FOUNDRY_RESOURCE` quando
você tiver recebido a URL completa. Não versionar nem projetar esses valores.

O perfil Morada ainda não tem o bloco `remote:`. Sem ele, não prometa a etapa de
Roteamento com esse perfil.

---

## Roteiro de apresentação — 15 minutos

### 0:00–1:30 — tese

Abra `/` e diga a frase central: o Judge automático ajuda a escalar a avaliação,
mas a referência humana continua separada e cega.

### 1:30–3:00 — Modelos

Abra `/models`. Mostre A e B lado a lado: esses são os dois modelos que vão
responder. Baixar só instala na biblioteca; selecionar e salvar é o que atribui
o modelo ao assento. O Judge é configurado em outra tela.

### 3:00–4:00 — Juiz e custo

Abra **Configuração › Juiz**. Mostre um deployment do Foundry já verde e a conta
antes de iniciar: **2 gerações locais, 2 chamadas pagas opcionais e 1 par para
anotação cega**. Explique que um Judge dá avaliação individual; duas famílias
independentes seriam necessárias para medir concordância de painel.

### 4:00–8:00 — rodada curta ao vivo

Abra `/runs`. A seção de rodadas reais começa vazia quando ainda não há estudo;
os exemplos sintéticos ficam separados e não contam como resultado. Clique em
**Rodar o estudo**, escolha `morada-poc` e confirme o painel de prontidão.

O fluxo para antes da análise. Se os jurados estiverem prontos, gera e julga;
se estiverem bloqueados, o botão muda para **Gerar para anotação cega** e cria
os pares sem gastar API. Enquanto a geração roda, explique o controle de
identidade e os custos mostrados na tela.

### 8:00–9:30 — rotulagem cega

No fim, clique em **Anotação cega**. A tela mostra apenas **Primeira resposta**
e **Segunda resposta**: não mostra modelo, assento original nem voto automático.
Escolha a melhor ou empate, envie o único rótulo e pare.

### 9:30–11:00 — Arena e Tool Calling

Abra `/arena` e use uma mensagem preparada. Boas opções para o perfil Morada:

- fato conhecido: “Qual o valor, o condomínio e o IPTU do apartamento?”;
- limite de conhecimento: “Qual foi a valorização histórica do bairro?”;
- transferência humana: “Quero agendar uma visita amanhã às 15h e falar com um
  corretor.”

Faça só uma pergunta e encerre assim que as duas respostas aparecerem. A Arena é
evidência qualitativa de comportamento, não resultado estatístico. Se um dos
modelos falhar no ensaio D-1, não tente recuperá-lo no palco: pule para os runs
preparados.

Se quiser demonstrar ferramentas, use o cenário **Busca de imóveis com fotos**
(`search_properties`) ou **Detalhes e fotos reais** (`get_property_details`),
que consultam o snapshot ativo no PostgreSQL, importado de
`catalogo_imoveis.csv`. O segundo cenário usa o imóvel
`lugarcerto:10443037547`, com quatro imagens revisadas (sala/cozinha, sala,
quarto e área de serviço). Preço e disponibilidade devem ser apresentados como
dados históricos do snapshot, sujeitos a confirmação. Use antes a sonda em
`/models`: “faz tool call” significa
que voltou uma chamada estruturada. Escrever “vou chamar a ferramenta” em prosa
não conta — o `phi4-mini` observado no ensaio faz exatamente isso, então use o
`morada-base` nessa parte. O catálogo de imagens fica em **Configuração ›
Ferramentas › Ativos de imagem**, porque é dado consumido pelas tools de mídia.

#### Catálogo e imagens usados amanhã

O snapshot completo fica em `catalogo_imoveis.csv`: 656 anúncios continuam
pesquisáveis. Importe (ou substitua) o snapshot ativo com:

```bash
DELPHI_DATABASE_URL=postgresql://delphi:delphi@localhost:5433/delphi \
  uv run delphi db import-catalog --csv catalogo_imoveis.csv
```

Para a demonstração, seis anúncios de Belo Horizonte têm 24 fotos
baixadas no asset store e classificadas por revisão visual. A ligação é:

`search_properties` → `_merge_key` → `get_property_details` → `medias[].sha256`
→ `/api/assets/{sha256}/bytes` → cartão compartilhado da Arena e do Roteamento.

O importador de imagens rejeita pixels de rastreamento e imagens com lado menor
que 64 px, registra um manifesto com o hash do CSV e do mapa de revisão e grava
os bytes no asset store. O catálogo PostgreSQL mantém os filtros estruturados e
a associação por digest; nenhum modelo recebe os bytes nem precisa inventar URL.

Para refazer exatamente o lote curado desta máquina:

```bash
uv run python scripts/import_property_images.py \
  --city "Belo Horizonte" --images-per-property 4 \
  --review-map imports/property-image-review-poc.json \
  --property-id lugarcerto:10285440075 \
  --property-id lugarcerto:10370180393 \
  --property-id lugarcerto:10443037547 \
  --property-id lugarcerto:10593273538 \
  --property-id lugarcerto:330339737 \
  --property-id lugarcerto:353382557 \
  --manifest imports/property-images-poc-reviewed.json
```

Os preços e a disponibilidade são históricos. A demo deve dizer explicitamente
que precisam ser confirmados com um corretor; imagem e classificação são
auditáveis pelo manifesto, mas não provam que o anúncio continua ativo.

Para a comparação humana, `perguntas-poc.csv` traz 12 casos distribuídos entre
busca, detalhes com mídia, limite de conhecimento, transferência para corretor e
fora do domínio. Em **Anotação cega › Importar lote de perguntas**, selecione
esse arquivo: a prévia deve indicar 12 perguntas e 24 gerações locais antes de
criar a fila. Essa rodada é exploratória; ela compara as respostas, sem atribuir
causalmente qualquer diferença ao data augmentation.

### 11:00–12:00 — Roteamento opcional

Abra `/routing` somente se houver um destino remoto configurado e uma chamada
paga previamente autorizada.

- **Antes:** o juiz lê a mensagem, prevê se o local dará conta e apenas o modelo
  escolhido gera. Pode economizar a geração local, mas é uma previsão.
- **Depois:** o local responde, o juiz mede a resposta e o remoto é chamado se
  necessário. A curva de `/routing/curve` mede este modo.

Não compare uma decisão ao vivo em **antes** com a curva de **depois** como se
fossem a mesma medição.

Se mostrar o pipeline em batch, use exclusivamente `profiles/morada-poc`. Como
esse perfil não declara alvo remoto, não prometa a curva a partir dele. No palco,
mostre o resultado já preparado ou no máximo uma chamada previamente autorizada.

### 12:00–14:00 — resultado

Abra primeiro o run curto da PoC e mostre a decisão para o par. Deixe explícito
que uma observação demonstra o mecanismo, não sustenta conclusão estatística.
Depois, se houver tempo, abra
`/runs/2026-08-25T09-14-02--demo-decisivo` apenas como exemplo sintético de
uma futura comparação real e explique:

- taxa observada;
- intervalo de confiança;
- correção pelo erro do juiz;
- recorte por categoria e saúde do instrumento, quando disponíveis.

Em seguida abra `/runs/2026-08-25T09-14-02--demo-inconclusivo-honesto`. Este é o momento
de demonstrar honestidade: “não dá para dizer ainda” é uma resposta válida.

### 14:00–15:00 — saída útil e fechamento

Feche mostrando que o resultado pode voltar ao ciclo de treinamento:

```bash
uv run delphi export --run runs/<id> --as preference > pairs.jsonl
```

O arquivo contém `prompt`, `chosen`, `rejected` e `weight`; o peso vem da
confiabilidade medida do juiz. Não execute a exportação em um run do cliente sem
confirmar o destino do arquivo e a política de dados.

---

## Plano B por falha

| Falha | Continue assim |
|---|---|
| A página inicial mostra Swagger | O processo/check-out está errado; Swagger pertence a `/api/docs`. Refaça o build e suba com `uv run delphi`. |
| Um dos modelos não responde | Não depure no palco. Pule Arena e use os runs sintéticos. |
| Ollama indisponível | Pule Models/Arena e apresente os quatro runs sintéticos. |
| Sem chave de API | Use **Gerar para rotulagem cega**; faça o rótulo humano e não rode juiz nem Roteamento pago. |
| Perfil Morada sem `remote:` | Explique a curva com um run preparado; não improvise o destino. |
| Launcher do Estudo não recupera o run | Use os runs preparados ou os comandos CLI com o **caminho completo**. |
| Postgres indisponível | Continue em filesystem; banco é opcional. |
| Rede instável | Evite providers remotos e mantenha a narrativa nos artefatos locais. |
| Resultado inconclusivo | Mostre-o como exemplo de decisão honesta; não force um vencedor. |

O argumento `--run` recebe um caminho como `runs/<id>`, não apenas o id. Ensaie
o fluxo completo na mesma máquina e mantenha o run preparado como fallback; a
rota principal da apresentação continua sendo criar a rodada curta ao vivo.

---

## Go/no-go — 30 minutos antes

Só faça interação real se todos os itens aplicáveis estiverem verdes:

- [ ] `uv run delphi doctor --profile profiles/morada-poc` terminou e foi lido;
- [ ] Ollama e os modelos necessários estão carregados;
- [ ] `a` e `b` apontam para os dois modelos que serão comparados;
- [ ] os quatro runs sintéticos abrem sem erro;
- [ ] `/` mostra a SPA e `/api/docs` mostra o Swagger — nunca o contrário;
- [ ] a pergunta da Arena foi ensaiada;
- [ ] o run veio de `profiles/morada-poc` (1 caso, 1 amostra);
- [ ] o run de anotação tem 1 par e um anotador novo;
- [ ] qualquer chamada paga tem quantidade e autorização explícitas;
- [ ] o destino `remote:` existe, se Roteamento estiver no roteiro;
- [ ] nenhuma credencial aparece na tela, terminal ou histórico;
- [ ] nenhum dado real de cliente será digitado;
- [ ] o plano B foi testado no mesmo navegador e projetor.

Se um item falhar, reduza a demo ao que já está preparado. Uma apresentação
determinística da tese vale mais que um pipeline completo iniciado ao vivo.
