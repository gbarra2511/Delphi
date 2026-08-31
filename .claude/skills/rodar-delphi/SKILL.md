---
name: rodar-delphi
description: Use para subir o Delphi do zero para alguém que nunca usou — clonar, instalar, abrir, e dizer exatamente o que falta para cada feature funcionar. Também para "não consigo rodar", "o que preciso instalar", ou ao guiar alguém pelo primeiro estudo. Cobre a escada de pré-requisitos, o que custa dinheiro, e o que pedir ao usuário em cada degrau.
---

# Subir o Delphi

O Delphi é uma **plataforma de oráculo de LLM**: testa modelos gerais — locais ou
remotos — para avaliar, comparar e aprimorar. Ele responde *"qual modelo é
melhor"* com **barra de erro**, e mede o erro do próprio juiz antes de acreditar
no número.

Você vai subi-lo para alguém que **nunca o usou** e provavelmente não sabe o que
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

## A escada: o que funciona agora, e o que cada degrau habilita

Verificado num clone virgem. Suba **um degrau por vez**, e pare em cada um para
mostrar o resultado.

### Degrau 0 — só clonar e subir

**Já funciona, sem configurar nada:**

- O servidor e **todas as cinco telas** abrem
- **Armazenamento em disco** (`state: filesystem`) — conversas e imagens
  persistem. Banco de dados é opcional e **não é pré-requisito de nada**
- **As 5 ferramentas** já vêm registradas (elas se auto-semeiam; não existe
  `tools.json` num clone novo e não precisa existir)
- **Dois perfis de estudo** versionados: `delphi` (referência) e `morada`
- **Assets**: dá para subir imagem e ver o endereçamento por conteúdo funcionando

**Ainda não funciona:** qualquer coisa que precise de modelo.

### Degrau 1 — Ollama no ar

```bash
ollama serve      # em OUTRO terminal, e deixe aberto
```

**Habilita:** a tela **Models** passa a poder baixar modelo. É o passo zero da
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
> baixar um pela tela de Models?

**Habilita:** **Arena** (conversar com os modelos, lado a lado) e **Bench**.

Isto é o suficiente para a pessoa *ver a plataforma fazendo algo*. Pare aqui e
mostre.

### Degrau 3 — uma credencial paga

Em **Settings › Keys**, ou por variável de ambiente
(`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`).

**Habilita:** **Routing** — a conversa com o roteador decidindo turno a turno se
a resposta local basta ou se escala para o modelo grande. É a feature que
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

### Degrau 4 — duas credenciais, de **famílias diferentes**

**Habilita:** **Study** — a bateria completa com júri.

Por que duas: um jurado só é **recusado por construção** (o veredito sairia
`inconsistente` em todo par). E precisam ser de fabricantes diferentes — três da
mesma família é *um jurado contado três vezes*, e a concordância sairia alta por
construção em vez de por acordo.

### Degrau 5 — anotação humana

A pessoa julga pares às cegas em **Label**.

**Habilita:** a **correção do erro do juiz** (o número deixa de ser cru) e o peso
nos dados exportados. É o degrau que transforma o juiz em instrumento com erro
conhecido — e o único que custa hora de gente em vez de dinheiro.

---

## O comando que responde "o que falta"

```bash
uv run delphi doctor --profile profiles/<estudo>
```

Diga a resposta dele ao usuário em vez de investigar sozinho. Leia a gravidade:

| Símbolo | Significa | O que fazer |
|---|---|---|
| `x` | ambiente **quebrado** | conserte; não há escolha |
| `?` | **decisão** pendente | **pergunte**; não escolha sozinho |
| `!` | aviso | vai rodar e medir outra coisa; avise |

Ele também imprime o **tamanho do estudo** — use isso para dizer a conta antes de
qualquer coisa que gaste.

---

## Rodar o primeiro estudo

```bash
uv run delphi generate --profile profiles/<estudo>   # GPU — tempo
uv run delphi judge --run runs/<id> --profile ...    # DINHEIRO
#   … a pessoa rotula em /annotate                    # horas dela
uv run delphi analyze --run runs/<id>                # nada
```

**`--run` é um CAMINHO, não um id** — `runs/2026-08-25T09-14-02--demo`. A tela
imprime `<run-id>` e isso engana.

**Rode `--quick` primeiro, sempre.** Percorre o caminho inteiro por uma fração do
custo. Um run `--quick` fica marcado e **não sustenta afirmação**.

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

## Exportar o dado para treinar

```bash
uv run delphi export --run runs/<id> --as preference > pares.jsonl
```

`preference`, `sft` ou `kto` — formato do TRL do HuggingFace, mais um campo
`weight`.

Duas coisas que valem dizer:

- **Peso `null` = sem gold set.** Ninguém rotulou, então não há como saber o
  quanto o juiz erra. É ausência de medida, não zero.
- **O volume não vem do Label.** Vem do **Routing**: cada escalada deixa a
  resposta local, a remota e o julgamento — pares de treino de graça, sem hora
  humana.

---

## Quando perguntar, e quando decidir

**Pergunte:**

- Antes de qualquer coisa que gaste GPU ou dinheiro — com o número na frente
- Nos dois portões acima, e sempre que o `doctor` mostrar `?`
- Se há mais de um perfil e nenhum foi indicado (escolher em ordem alfabética
  gastaria GPU no estudo errado)
- Antes de apagar run, conversa, ativo ou sessão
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
- `health` responde e a tela está estranha → `cd frontend && npm run build`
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
"ql". Ou configure em **Settings › Storage**; o que a pessoa salva ali ganha do
`export` do shell, e a tela reporta o sombreamento.

> Se você se pegar mandando alguém instalar Docker para abrir a Arena, **pare**.
> É erro do seu raciocínio, não do produto.

---

## Verifique RODANDO, não só testando

Os testes desta plataforma são bons e **não bastam**. Defeitos reais que passaram
por centenas de testes e apareceram abrindo a tela: uma imagem só-cabeçalho com
miniatura quebrada; a Arena caindo quando uma ferramenta devolvia texto; a linha
de referência de um gráfico renderizando transparente.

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

---

## Nunca

- **Gastar sem dizer o número antes.**
- **Passar `--allow-uncontaminated` ou `--exploratory` por conta própria.**
- **Chamar run exploratório de resultado.** Se saiu com `--quick` ou
  `--exploratory`, diga junto do número, sempre.
- **Exigir banco para subir.**
- **Apagar run, conversa ou ativo sem perguntar.**
- **ESCREVER nos dados da pessoa para verificar algo.** Mandar uma mensagem na
  Arena "só para testar" grava um turno na conversa dela; renomear uma conversa
  muda o `updated_at` e reordena a lista. Verificar é obrigação sua — fazê-lo
  **em dados de trabalho de alguém** não é. Suba um servidor com
  `DELPHI_DATABASE_URL` apontando para um banco descartável, ou pergunte antes.
- **Inventar leitura estatística.** Se o relatório diz `inconclusive`, é
  inconclusivo. Se diz `untrustworthy`, **não anuncie vencedor** — o instrumento
  está degradado, e a frase é o que fica na memória de quem leu.

---

## Onde estão as respostas que não estão aqui

| Documento | Para quê |
|---|---|
| `docs/ONTOLOGIA.md` | os termos e entidades — o que existe e o que não |
| `docs/ESCOPO-DA-POC.md` | o que roda agora e o que falta configurar |
| `AGENTS.md` | regras para **construir** o Delphi (outro trabalho) |
| `README.md` | o caminho de quem chega |

**O código ganha de qualquer documento.** Se este arquivo divergir do que o
código faz, o código está certo — diga isso ao usuário em vez de forçar o
comportamento descrito aqui.
