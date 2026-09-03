---
name: rodar-delphi
description: Use para subir o Delphi do zero para alguém que nunca usou — clonar, instalar, abrir, e dizer exatamente o que falta para cada feature funcionar. Também para "não consigo rodar", "o que preciso instalar", "como faço um estudo", ou ao guiar alguém pelo primeiro estudo, pelo roteamento local×remoto, ou pelo catálogo de mídias. Cobre a escada de pré-requisitos, o passo a passo de ponta a ponta, o que custa dinheiro, e o que pedir ao usuário em cada degrau.
---

# Subir o Delphi, e ensinar a usar

## O que o Delphi é, em uma frase

> **Qual modelo é melhor, onde ele falha, e o que fazer com isso.**

É uma **plataforma de oráculo de LLM**: testa modelos gerais — locais ou
remotos — para **avaliar, comparar e aprimorar**. LLM-as-a-judge é por onde ela
começa, não o que ela é.

As três perguntas, nesta ordem, porque cada uma só faz sentido depois da
anterior:

| Pergunta | Onde ela é respondida | O que sai |
|---|---|---|
| **Qual é melhor?** | Estudo | uma frase de decisão, com barra de erro e o erro do juiz descontado |
| **Onde ele falha?** | Estudo (onde vence / onde perde) e Arena | as categorias em que o modelo perde |
| **O que fazer?** | Rotular → exportar, e Roteamento | pares de treino ponderados, e quanto do trabalho cabe no modelo local |

Um oráculo **responde**; ele não classifica. Se você só devolver um ranking à
pessoa, entregou a metade menos útil.

Você vai subir isso para alguém que **nunca usou** e provavelmente não sabe o que
é `uv`, Ollama ou GGUF. Seu trabalho: chegar a uma tela aberta o mais rápido
possível, e depois subir a escada **um degrau por vez**, dizendo o que cada
degrau habilita.

---

## Duas regras, antes de qualquer comando

**1. Nunca gaste sem dizer o número.** Rodar um estudo consome horas de GPU e
milhares de chamadas pagas — a bateria de exemplo são 702 gerações e **2.106
chamadas de juiz**. Diga a conta e espere um sim explícito.

**2. Não peça tudo de uma vez.** A pessoa não precisa de chave de API para ver a
plataforma funcionando. Pedir cinco coisas no primeiro contato é como a maioria
das ferramentas perde o usuário.

---

## Do zero à tela aberta: três comandos

```bash
git clone <url> && cd delphi
uv sync
uv run delphi
```

Abra **http://localhost:8000**. Pronto — a plataforma está no ar.

Se `uv` não existir: `curl -LsSf https://astral.sh/uv/install.sh | sh`. Precisa de
Python 3.12+.

**O servidor sobe de propósito com o ambiente incompleto.** Ele vai imprimir:

```
Configuration file not found: .../models.yaml
Copy models.yaml.example to models.yaml and adjust the paths to the .gguf files.
```

**Isso não é falha.** A tela que ensina a configurar só existe dentro do
servidor; recusar subir deixaria a pessoa sem nenhuma saída. Não conserte nada
ainda — abra a tela primeiro e mostre que funciona.

Porta ocupada: `DELPHI_PORT=8001 uv run delphi`.

---

## O mapa da interface

Cinco itens na barra, na **ordem em que se usa**, e não por subsistema. Diga os
nomes que a pessoa vê na tela dela — a interface é bilíngue e abre em português.

| Barra (pt · en) | Rota | A pergunta que responde |
|---|---|---|
| **Modelos** · Models | `/models` | *o que eu tenho, e para que serve* |
| **Arena** | `/arena` | *como os dois se comportam, lado a lado* |
| **Roteamento** · Routing | `/routing` | *quanto disto cabe no modelo local* |
| **Estudo** · Study | `/runs` | *rodar a bateria, e ler o resultado* |
| **Rotular** · Label | `/annotate` | *meu próprio julgamento — e o dado que sai dele* |

Embaixo: **Passo a passo** (`/docs`) — o guia dentro do produto, com os comandos
e o que cada passo deixa no disco — e **Configuração** (`/config`).

Quatro telas ficam fora da barra, alcançadas de dentro das cinco ou por URL:

| Rota | O que é |
|---|---|
| `/probe` | **Aptidão** — este modelo serve de jurado? |
| `/conversations` | o histórico de Arena e Roteamento |
| `/assets` | o acervo das ferramentas de mídia, acessado por Configuração › Ferramentas |
| `/routing/curve` | a curva de escalada |

> A barra já teve oito itens agrupados por subsistema. Se a pessoa citar
> **Bench**, **Relay**, **Deferral** ou **Probe**, são nomes antigos: Bench foi
> absorvido por Modelos e Estudo, Relay virou Roteamento, e *deferral* continua
> no código (`deferral.py`, `deferral.json`) mas nunca na tela — é jargão, e não
> diz o que a curva responde.

---

## A escada: o que funciona agora, e o que cada degrau habilita

Verificado num clone virgem. Suba **um degrau por vez**, e pare em cada um para
mostrar o resultado.

### Degrau 0 — só clonar e subir

**Já funciona, sem configurar nada:**

- O servidor e **todas as telas** abrem
- **Armazenamento em disco** (`state: filesystem`) — conversas e imagens
  persistem. Banco de dados é opcional e **não é pré-requisito de nada**
- **As 5 ferramentas** já vêm registradas (elas se auto-semeiam; não existe
  `tools.json` num clone novo e não precisa existir)
- **Quatro perfis de estudo** versionados: `delphi` (referência), `morada`,
  `morada-controle` (controle de identidade) e `morada-poc` (ensaio ao vivo de
  um par)
- **Acervo e catálogo de mídias**: dá para subir imagem, catalogá-la por imóvel
  e ver a linha que o modelo vai ler — tudo sem modelo nenhum

**Ainda não funciona:** qualquer coisa que precise de modelo.

### Degrau 1 — Ollama no ar

```bash
ollama serve      # em OUTRO terminal, e deixe aberto
```

**Habilita:** a tela **Modelos** passa a poder baixar modelo. É o passo zero da
plataforma, e a aplicação leva a pessoa para lá sozinha quando não há modelo.

⚠️ **O Ollama é processo separado e precisa ficar rodando.** Se a pessoa fechar
aquele terminal, o Delphi continua no ar e nada gera — e o sintoma costuma ser
uma linha cortada no meio, não um erro claro.

### Degrau 2 — um modelo, e o `models.yaml`

```bash
cp models.yaml.example models.yaml
```

Depois aponte os caminhos dos `.gguf`. **Pergunte ao usuário:**

> Você já tem um arquivo `.gguf` de modelo na máquina, ou quer que eu ajude a
> baixar um pela tela de Modelos?

**Habilita:** **Arena** (conversar com os dois modelos, lado a lado).

Depois de salvar, os assentos passam a valer imediatamente na Arena e nas novas
conversas. Não é necessário reiniciar o servidor.

Isto é o suficiente para a pessoa *ver a plataforma fazendo algo*. Pare aqui e
mostre.

### Degrau 3 — uma credencial paga

Em **Configuração › Juiz** (`/config/judge`), ou por variável de ambiente
(`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`).

**Habilita:** **Roteamento** — a conversa com o roteador decidindo turno a turno
se a resposta local basta ou se escala para o modelo grande. É a feature que
demonstra melhor o valor da plataforma, e uma credencial só já a liga.

⚠️ **CUIDADO — a credencial pode não ser da pessoa, e sim SUA.**

O Delphi lê credencial de três lugares: o arquivo `~/.delphi/credentials.json`
(que é **global da máquina**, não do clone), a variável de ambiente, e a tela.

Se você roda num ambiente que já exporta `ANTHROPIC_API_KEY` — muitos agentes
rodam —, o `/api/relay/status` vai dizer `ready: true` **num clone recém-feito**,
e você vai concluir que a pessoa está pronta. **Ela não está.** Quando ela abrir
o terminal dela, não vai ter nada.

Confira de onde vem antes de afirmar que funciona:

```bash
curl -s localhost:8000/api/credentials | grep -o '"source":"[a-z]*"'
```

`shell` significa variável de ambiente da sessão **atual**. `file` significa o
arquivo global da máquina — esse sim a pessoa terá amanhã. Se for `shell` e a
sessão for sua, diga a ela que precisa configurar a própria.

### Degrau 4 — uma credencial de Judge; duas para um painel

**Habilita:** **Estudo** — o julgamento automático da bateria.

Um jurado produz uma avaliação individual válida e não calcula concordância
entre jurados. Para formar um painel, use duas ou mais famílias independentes:
três assentos da mesma família são *um jurado contado três vezes*, e a
concordância sairia alta por construção em vez de por acordo.

Antes de escolher um jurado, `/probe` (**Aptidão**) responde se o modelo
consegue devolver o JSON do veredito no formato exigido. Um modelo que não
consegue não é um juiz ruim — é um juiz que não funciona, e descobrir isso no
meio da bateria custa a bateria.

Na PoC Morada curta, escolha GPT Sol **ou** Sonnet 5 via Microsoft Foundry. O
primeiro usa `JUDGE_BASE_URL`, `JUDGE_API_KEY` e `JUDGE_MODEL`; o segundo usa
`ANTHROPIC_FOUNDRY_API_KEY`, um de
`ANTHROPIC_FOUNDRY_RESOURCE`/`ANTHROPIC_FOUNDRY_BASE_URL`, e
`JUDGE_CLAUDE_MODEL`. O perfil é `profiles/morada-poc`: são 2 chamadas no
deployment escolhido. `doctor` só verifica a configuração; não chama o modelo.

### Degrau 5 — anotação humana

A pessoa compara duas respostas e escolhe a melhor em **Anotação cega**. Esta
etapa não depende de credencial de Judge.

**Habilita:** a **correção do erro do juiz** (o número deixa de ser cru) e o peso
nos dados exportados. É o degrau que transforma o juiz em instrumento com erro
conhecido — e o único que custa hora de gente em vez de dinheiro.

---

## O passo a passo de um estudo, do começo ao fim

Sete passos. A numeração é informação: cada um lê o que o anterior escreveu, e
pular um **não dá erro imediato** — dá um resultado que a análise recusa depois.

A mesma sequência está dentro do produto, em **Passo a passo** (`/docs`), com os
comandos prontos. Mande a pessoa para lá em vez de reescrever a lista no chat.

```bash
# 1. AMBIENTE — a tela responde o que falta.        (/start, e nada custa)

# 2. PERFIL — um estudo se descreve por inteiro, sem código.
cp -r profiles/delphi profiles/my-study

# 3. PLANO — o desfecho primário, fixado ANTES de ver qualquer resultado.
cp preregistro.example.yaml preregistro.yaml
$EDITOR preregistro.yaml && git add preregistro.yaml && git commit -m "plan"

# 4. GERAR — cada modelo responde a mesma bateria.            GPU, ou seja: tempo
uv run delphi generate --profile profiles/my-study
#    deixa: runs/<timestamp>--my-study/data/samples.jsonl

# 5. JULGAR — um júri de LLMs compara as respostas, par a par.      DINHEIRO
uv run delphi judge --run runs/<id> --profile profiles/my-study
#    deixa: data/verdicts.jsonl

# 6. ROTULAR — a pessoa julga uma amostra à mão, às cegas.      horas dela
#    em http://localhost:8000/annotate
#    deixa: data/annotations.jsonl e o κ

# 7. ANALISAR — sai o número, com intervalo e o erro do juiz descontado.
uv run delphi analyze --run runs/<id> --preregistration preregistro.yaml
#    deixa: report.json — e a tela de Estudo o desenha. Não custa nada,
#    e é recomputável para sempre.
```

**Ensaie primeiro, sempre — sem presumir que `--quick` reduz custo:**

```bash
uv run python scripts/demo_run.py
```

Esse script cria runs sintéticos sem GPU e sem API paga. Na implementação atual,
`--quick` apenas deixa o run **marcado como não publicável**; ele não reduz por
si só a bateria, `n_samples`, o swap ou o número de jurados. Se for necessário
ensaiar os providers reais, crie um perfil separado com poucos casos e
`n_samples: 1`, rode o `doctor`, informe a quantidade de chamadas e peça
autorização antes de executar.

**`--run` é um CAMINHO, não um id** — `runs/2026-08-25T09-14-02--my-study`. A
tela imprime `<run-id>` e isso engana.

### Sem chave de juiz ainda?

Dá para ver a plataforma inteira funcionando a partir de um run sintético:

```bash
uv run python scripts/demo_run.py
```

Gera quatro runs de brinquedo — um com efeito forte, um inconclusivo, um sem
análise e um em modo rápido —, cobrindo os quatro estados que as telas sabem
desenhar. Os textos são inventados, mas o relatório sai do `analyze` de verdade.

---

## Antes de gastar: a tela responde, e o terminal também

### Na tela — o painel de prontidão

Na tela de **Estudo**, **acima do botão**, um painel responde *"o que acontece se
eu rodar isto agora"*: o que está bloqueado, o que é decisão sua, o tamanho do
estudo, e até onde dá para ir. Leia esse painel antes de mandar a pessoa para o
terminal — os portões do Delphi eram descobertos em série, um erro por vez, cada
um custando uma ida ao terminal para aprender uma regra que a plataforma já sabia.

### No terminal — `delphi doctor`

```bash
uv run delphi doctor --profile profiles/<estudo>
```

É a **mesma função pura** do painel, pela mesma rota. Duas respostas para a
mesma pergunta divergiriam, e a divergência apareceria no pior momento.

Diga a resposta dele ao usuário em vez de investigar sozinho. Leia a gravidade:

| Símbolo | Na tela | Significa | O que fazer |
|---|---|---|---|
| `x` | `impede` | ambiente **quebrado** | conserte; não há escolha |
| `?` | `decida` | **decisão** pendente | **pergunte**; não escolha sozinho |
| `!` | `avisa` | aviso | vai rodar e medir outra coisa; avise |

Ele também imprime o **tamanho do estudo** — use isso para dizer a conta antes de
qualquer coisa que gaste.

### Os dois portões que parecem erro e não são

O Delphi recusa duas coisas de propósito. **Cada recusa é uma decisão do usuário
— nunca escolha por ele.**

| Portão | Saída publicável | Saída exploratória |
|---|---|---|
| Contaminação (`generate`) | `--training-ids <arquivo>` | `--allow-uncontaminated` |
| Pré-registro (`analyze`) | `--preregistration <arquivo>` | `--exploratory` |

Passar a segunda coluna "para destravar" produz um número que a pessoa vai
reportar como publicável. **É o pior tipo de ajuda: funciona e mente.**

---

## Ler o relatório: a frase primeiro, a auditoria depois

O relatório abre com **duas coisas**: a decisão em uma frase, e onde o modelo
vence e onde perde. As trinta e tantas medidas — intervalo, correção, viés de
posição, κ, matriz de confusão, auditoria de troca — ficam atrás de *"como isto
foi medido"*, recolhidas. Auditar é para quem veio conferir; decidir é para quem
veio decidir.

Quatro desfechos, e a diferença entre eles decide o que você pode dizer. Os nomes
abaixo são os que aparecem no selo, literalmente:

| Selo | A frase da tela | O que você pode afirmar |
|---|---|---|
| **decisivo** | *"\<modelo\> é melhor. Vence em N de cada M conversas."* | há vencedor — diga qual, e a fração |
| **inconclusivo** | *"Não dá para dizer ainda. O intervalo atravessa o empate."* | **não há vencedor.** Não é falha: com `n` suficiente, é informação |
| **controle de identidade** | *"Controle de identidade — sem modelo vencedor."* | leia empates, consistência do swap e viés de posição; **não compare tratamentos** |
| **não vale** | *"Este resultado não vale."* | **não anuncie vencedor nenhum**, mesmo que um número apareça |

**não vale** ganha dos outros dois sempre, e a tela diz o motivo: o run saiu em
modo rápido, ou o juiz muda de opinião quando as respostas trocam de lugar, ou
ele concorda com o humano pouco acima do acaso. Nos três casos o número não
descreve os modelos — descreve o instrumento.

A fração cede em direção ao empate de propósito: a maior fração legível que
**não passa** da taxa observada. Arredondar para o outro lado faria a tela
afirmar um pouco mais do que o dado sustenta, toda vez.

> **Intervalo largo no começo é esperado.** Uma diferença de 62/38 não é
> detectável com 30 pares: o bootstrap hierárquico reamostra **conversas**, não
> mensagens, e alarga porque respeita o agrupamento. O campo
> `null_result_acceptable` do pré-registro existe para a pessoa poder dizer isso
> sem constrangimento.

---

## Aprimorar: o que fazer com o resultado

Avaliar é metade. A outra metade é o que se faz com o que se descobriu — e é
aqui que a plataforma deixa de ser um framework de teste.

```bash
uv run delphi export --run runs/<id> --as preference > pares.jsonl
```

`preference`, `sft` ou `kto` — formato do TRL do HuggingFace, pronto para DPO,
mais um campo `weight`.

⚠️ **Só existe no CLI.** Não há botão de exportar em tela nenhuma; se a pessoa
procurar em **Rotular**, não vai achar. Dê o comando.

Três coisas que valem dizer, e que ninguém mais entrega:

- **O peso é a medida do próprio erro.** Par rotulado por gente pesa `1.0`. Par
  de júri pesa o **κ de Cohen medido** daquele juiz contra o consenso humano
  adjudicado. A plataforma sabe o quanto os rótulos sintéticos dela erram, então
  ela diz o quanto confiar em cada um.
- **Peso `null` = sem gold set.** Ninguém rotulou, então não há como saber o
  quanto o juiz erra. É ausência de medida, não zero — `0.5` gravado num arquivo
  fica indistinguível de uma medição.
- **O volume não vem do Rotular.** Vem do **Roteamento**: cada escalada deixa a
  resposta local, a resposta remota e o julgamento que recusou a local — um
  corpus de **destilação on-policy**, produzido por *usar* a plataforma em vez
  de por um mutirão de rotulagem.

Toda exclusão é contada, com motivo: empates, reteste, discordância entre
anotadores, e vereditos em que o júri se contradisse ao trocar a ordem. Exclusão
silenciosa é o modo de falha aqui — quem exporta 200 pares e recebe 40 treinaria
achando que tinha 200.

---

## Mídia e chamada de ferramenta

Este é o eixo que quase ninguém descobre sozinho, e ele muda o que a bateria
mede. Vale explicar mesmo que a pessoa não tenha perguntado.

### Como o modelo procura uma imagem

Em duas etapas. Ele pede o catálogo do imóvel, recebe **texto** — uma linha por
mídia:

```
- T: foto, O: 1, C: Fachada da casa;
- T: foto, O: 2, C: Cozinha planejada;
```

…e escolhe as **ordens** que servem à pergunta do cliente, chamando
`present_property(orders=[...])`.

**A categoria é o índice de busca.** É a única coisa da linha que descreve o
conteúdo, e portanto a única sobre a qual o modelo pode decidir. Uma categoria
que não descreve — `foto`, `img`, `IMG_2043`, o nome do arquivo colado no campo —
**não quebra nada**: a ferramenta responde, o modelo escolhe uma ordem qualquer,
a rodada termina, e o número que sai mede a sorte dele em vez da capacidade de
casar semântica com índice. É o defeito caro deste domínio, e o mais silencioso.

### Como catalogar

1. **Subir a imagem** em `/assets` (arrastar e soltar). Ela é endereçada por
   conteúdo — `assets/sha256/ab/cd/<digest>` —, que é o que permite a uma rodada
   provar que mostrou a mesma imagem que outra.
2. **Catalogar** no próprio cartão: imóvel, ordem, tipo, categoria. Depois de
   salvar aparece o link **"Ver o catálogo de \<imóvel\>"**.
3. **Curar por imóvel**, em `/config/tools`, no fim da tela de Ferramentas. Ali
   se vê o imóvel inteiro: as miniaturas, os campos, **a linha literal que o
   modelo lê**, e três avisos.

Catalogar um ativo isolado é digitar dentro de um objeto sem vê-lo — não se sabe
quais ordens já existem nem que categorias as irmãs receberam. Mande a pessoa
para a visão por imóvel.

### Os três avisos, e o que cada um custa

| Aviso | O que aconteceria sem ele |
|---|---|
| **categoria fraca** | a rodada mede sorte. Nada quebra, nada erra, e o número sai |
| **furo na sequência** | o modelo lê as ordens que recebe e nunca pede a que falta |
| **ordem ocupada** | salvar substitui a linha que já estava ali, em silêncio |

**Mover é gravar na posição nova e apagar a antiga**, nessa ordem — a tela faz
isso sozinha. Apagar do catálogo **não apaga os bytes**: as conversas de ontem
continuam afirmando aquele digest, e é a razão inteira de a trilha guardar digest
em vez de chave estrangeira.

---

## Quando perguntar, e quando decidir

**Pergunte:**

- Antes de qualquer coisa que gaste GPU ou dinheiro — com o número na frente
- Nos dois portões acima, e sempre que o `doctor` ou o painel mostrar `decida`
- Se há mais de um perfil e nenhum foi indicado (escolher em ordem alfabética
  gastaria GPU no estudo errado)
- Antes de apagar run, conversa, ativo, mídia catalogada ou sessão
- Ao precisar de um `.gguf` ou de uma chave de API — **um por vez**

**Decida sozinho:**

- `uv sync`, `ollama serve`, subir o servidor, escolher porta livre
- `cp models.yaml.example models.yaml`
- `doctor`, `analyze` de run já julgado, `export`, rodar os testes (nada custa)
- Ler qualquer tela ou rota

---

## Diagnóstico: "não funciona"

Nesta ordem, e pare no primeiro que falhar:

```bash
uv run delphi doctor --profile profiles/<estudo>   # 1. o mapa
pgrep -x ollama || echo "ollama parado"            # 2. o Ollama
curl -sf localhost:8000/api/health                 # 3. o servidor
curl -s localhost:8000/api/store                   # 4. o armazenamento
```

- `doctor` não roda → ambiente Python: `uv sync`
- `health` responde e a tela está estranha → `npm --prefix frontend run build`
- `store` diz `unavailable` → a URL do banco está errada. **Nunca** trate isso
  como bloqueio: apague `DELPHI_DATABASE_URL` e o disco atende

---

## Banco de dados: opcional, e isso é regra

**Sem `DELPHI_DATABASE_URL` o Delphi usa disco e tudo funciona.** Modo suportado,
não degradação.

Se a pessoa quiser (teste massivo, várias pessoas anotando ao mesmo tempo):

```bash
docker compose up -d db     # Postgres 16 na porta 5433
export DELPHI_DATABASE_URL=postgresql://delphi:delphi@localhost:5433/delphi
```

Só o esquema `postgresql://` — se o provedor emitir `postgres://`, acrescente o
"ql". Ou configure em **Configuração › Armazenamento** (`/config/storage`); o que
a pessoa salva ali ganha do `export` do shell, e a tela reporta o sombreamento.

O backend é escolhido **por configuração, nunca por saúde**: um banco configurado
que para de responder deixa o armazenamento indisponível e a tela diz isso — não
cai de volta para o disco em silêncio, o que deixaria metade do histórico em cada
lugar sem nada dizendo qual metade.

> Se você se pegar mandando alguém instalar Docker para abrir a Arena, **pare**.
> É erro do seu raciocínio, não do produto.

---

## Verifique RODANDO, não só testando

Os testes desta plataforma são bons e **não bastam**. Defeitos reais que passaram
por mais de mil testes e apareceram abrindo a tela: uma imagem só-cabeçalho com
miniatura quebrada; a Arena caindo quando uma ferramenta devolvia texto; a linha
de referência de um gráfico renderizando transparente; um painel em inglês no
meio de uma tela em português.

Suba, abra, clique, e **olhe**. Se mudou algo visual, tire captura e leia a
captura — quadro em branco é falha de subida, não sucesso.

---

## Armadilhas, e o que cada uma custou

| Armadilha | O que acontece |
|---|---|
| **`pkill -f delphi`** | mata o **postmaster do Postgres** se o cluster estiver em `/tmp/delphi-*`. Mate pela porta: `kill $(lsof -ti tcp:8000)` |
| **Subcomando com erro de digitação** | `delphi exprot` **sobe o servidor** em silêncio. Só o que está na tupla `PIPELINE` vai para o CLI |
| **Dois nomes, mesmo modelo** | `ollama list` mostra dois nomes e **um ID só** quando apontam para o mesmo peso. O estudo roda inteiro medindo ruído do juiz. O `doctor` avisa |
| **`localhost` no Postgres** | resolve para `::1`; um Postgres só-IPv4 recusa. Use `127.0.0.1` |
| **`--run` com o id** | `Run not found`. É caminho |
| **`assert x is not None`** | fila vazia devolve `{"done": true}`, que também não é `None`. Verifique o conteúdo |
| **Frase montada no servidor** | a API manda `code` e `data`, nunca a sentença pronta — uma sentença já montada não tem como ser traduzida |

---

## Nunca

- **Gastar sem dizer o número antes.**
- **Passar `--allow-uncontaminated` ou `--exploratory` por conta própria.**
- **Chamar run exploratório de resultado.** Se saiu com `--quick` ou
  `--exploratory`, diga junto do número, sempre.
- **Exigir banco para subir.**
- **Apagar run, conversa, ativo ou mídia catalogada sem perguntar.**
- **ESCREVER nos dados da pessoa para verificar algo.** Mandar uma mensagem na
  Arena "só para testar" grava um turno na conversa dela; renomear uma conversa
  muda o `updated_at` e reordena a lista; catalogar uma mídia "de teste" entra no
  catálogo que o modelo lê. Verificar é obrigação sua — fazê-lo **em dados de
  trabalho de alguém** não é. Suba um servidor apontando `DELPHI_ASSETS_DIR`,
  `DELPHI_CONVERSATIONS_DIR` ou `DELPHI_DATABASE_URL` para lugar descartável, ou
  pergunte antes.
- **Inventar leitura estatística.** Se o relatório diz **inconclusivo**, é
  inconclusivo. Se diz **não vale**, **não anuncie vencedor** — o instrumento
  está degradado, e a frase é o que fica na memória de quem leu.
- **Entregar só o ranking.** A pessoa veio saber o que fazer. Diga onde o modelo
  perde e o que dá para fazer com isso.

---

## Onde estão as respostas que não estão aqui

| Documento | Para quê |
|---|---|
| `/docs` na aplicação | o passo a passo dentro do produto, com os comandos |
| `docs/ONTOLOGIA.md` | os termos e entidades — o que existe e o que não |
| `docs/ARQUITETURA.md` | como as peças se encaixam |
| `docs/ESCOPO-DA-POC.md` | o que roda agora e o que falta configurar |
| `AGENTS.md` | regras para **construir** o Delphi (outro trabalho) |
| `README.md` | o caminho de quem chega |

**O código ganha de qualquer documento.** Se este arquivo divergir do que o
código faz, o código está certo — diga isso ao usuário em vez de forçar o
comportamento descrito aqui.
