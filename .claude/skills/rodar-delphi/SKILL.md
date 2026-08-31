---
name: rodar-delphi
description: Use ao ajudar alguém a subir, operar ou rodar um estudo no Delphi — instalar, ligar o Ollama, subir o servidor, rodar generate/judge/analyze, exportar dados de treino, ou quando a pessoa disser que algo "não funciona". Cobre os pré-requisitos, os portões que parecem erro e não são, o que custa dinheiro, e quando parar e perguntar.
---

# Rodar o Delphi

O Delphi é uma **plataforma de oráculo de LLM**: testa modelos gerais — locais ou
remotos — para avaliar, comparar e aprimorar. Ele responde *"qual modelo é
melhor"* com **barra de erro**, e mede o erro do próprio juiz antes de acreditar
no número.

Você vai operá-lo para alguém que provavelmente **não sabe subir a plataforma**.

---

## A REGRA QUE VEM ANTES DE TODAS

> **Diga o custo antes de gastar. Sempre. Em número.**

Rodar um estudo consome **horas de GPU** e **milhares de chamadas de API pagas**.
A bateria da Morada são 702 gerações locais e **2.106 chamadas de juiz**.

Um agente prestativo que roda a bateria "para ajudar" queima dinheiro de outra
pessoa. Nunca dispare `judge` nem `generate` sem ter dito a conta e recebido um
sim explícito.

`delphi doctor` imprime a conta. Use-o.

---

## Comece por aqui: um comando responde quase tudo

```bash
uv run delphi doctor --profile profiles/<estudo>
```

Ele lista, de uma vez: o que está **quebrado**, o que exige uma **decisão sua**,
o que é **aviso**, e o tamanho do estudo. Foi construído exatamente para você não
descobrir os problemas um por tentativa.

Leia a coluna de gravidade com cuidado — ela não é decorativa:

| Símbolo | Significa | O que fazer |
|---|---|---|
| `x` | ambiente **quebrado** | conserte; não há escolha |
| `?` | **decisão** pendente | **pergunte ao usuário**; não escolha sozinho |
| `!` | aviso | o estudo roda e mede outra coisa; avise |

---

## Subir a plataforma

Três passos, e o segundo é o que mais falha.

```bash
uv sync                # 1. dependências
ollama serve           # 2. em OUTRO terminal, e deixe aberto
uv run delphi          # 3. serve http://localhost:8000
```

**O Ollama é um processo separado e precisa ficar rodando.** Se a pessoa fechou o
terminal dele, o Delphi sobe e nada gera. O sintoma costuma ser uma linha cortada
no meio — não um erro claro.

O servidor **sobe de propósito com o ambiente incompleto**: a tela que ensina a
configurar só existe dentro dele. Falta de modelo não é motivo para não subir.

Porta ocupada? `DELPHI_PORT=8001 uv run delphi`. Não existe escolha automática de
porta — a URL é colada em chat, e um endereço diferente a cada subida não serve.

### Banco de dados é OPCIONAL

**Sem `DELPHI_DATABASE_URL`, o Delphi usa disco e tudo funciona.** Isso é modo
suportado, não degradação. **Nunca** trate banco como pré-requisito de subida.

Se a pessoa quiser (teste massivo, várias pessoas anotando):

```bash
docker compose up -d db     # Postgres 16 na porta 5433
export DELPHI_DATABASE_URL=postgresql://delphi:delphi@localhost:5433/delphi
```

Só o esquema `postgresql://`. Se o provedor emitir `postgres://`, acrescente o
"ql" — o Delphi recusa com essa mensagem exata.

Ou configure pela tela: **Settings › Storage**. O que a pessoa salva ali **ganha**
do `export` do shell, e a tela reporta quando há um `export` sendo sombreado.

---

## As cinco telas, e a pergunta que cada uma responde

```
Models      o que eu tenho, e serve para quê
Arena       como os dois se saem, lado a lado
Routing     quanto pode ficar no modelo local
Study       rodar a bateria, e o resultado
Label       minha opinião — e o dado que sai daqui
```

Bench, histórico de conversas, mídias e a curva de escalonamento **existem** e
saíram da barra: chega-se por dentro das cinco, ou por URL (`/probe`,
`/conversations`, `/assets`, `/routing/curve`).

---

## Rodar um estudo: os quatro passos e o que cada um custa

```bash
uv run delphi generate --profile profiles/<estudo>   # GPU — tempo
uv run delphi judge --run runs/<id> --profile ...    # DINHEIRO
#   … a pessoa rotula à mão em /annotate              # HORAS DELA
uv run delphi analyze --run runs/<id>                # nada
```

**`--run` é um CAMINHO, não um id.** `runs/2026-08-25T09-14-02--demo`, não
`2026-08-25T09-14-02--demo`. A tela imprime `<run-id>` e isso engana — passar o
id dá `Run not found`.

**Rode `--quick` primeiro, sempre.** Ele percorre o caminho inteiro por uma
fração do custo. Um run `--quick` fica marcado e **não sustenta afirmação** — é
ensaio, não resultado.

---

## Os portões que parecem erro e NÃO são

O Delphi recusa duas coisas de propósito. **Cada recusa é uma decisão que
pertence ao usuário — nunca escolha por ele.**

### Contaminação, no `generate`

> *"Without --training-ids the contamination check does not run…"*

Duas saídas, e elas produzem coisas diferentes:

| Saída | Resultado |
|---|---|
| `--training-ids <arquivo>` | run **publicável**; a checagem roda |
| `--allow-uncontaminated` | run **exploratório**, marcado como tal |

### Pré-registro, no `analyze`

> *"Without --preregistration no report is produced…"*

| Saída | Resultado |
|---|---|
| `--preregistration <arquivo>` | run publicável |
| `--exploratory` | corte que **não vai para o artigo** |

**Não passe essas flags em silêncio.** Elas mudam o que o run *significa*.
Pergunte, com as duas opções na mesa.

---

## O júri: duas famílias, no mínimo

Um jurado só é **recusado por construção** — o veredito sairia `inconsistente`
em todo par, porque o quórum exige dois assentos consistentes.

E os jurados precisam ser de **famílias diferentes** (Anthropic, OpenAI,
Google…). Três da mesma família é *um jurado contado três vezes*: a concordância
sai alta por construção, e o relatório reportaria isso como evidência.

As chaves vão em **Settings › Keys** ou por variável de ambiente. **Credencial
entra e nunca volta** pela API — não tente ler uma chave de volta; nenhuma rota
devolve.

---

## Exportar o dado para treinar

```bash
uv run delphi export --run runs/<id> --as preference > pares.jsonl
```

`preference` (`prompt`/`chosen`/`rejected`), `sft` ou `kto`. Formato do TRL do
HuggingFace, um JSON por linha, mais um campo `weight`.

Duas coisas que valem dizer ao usuário:

- **Peso `null` significa "sem gold set"** — ninguém rotulou, então não há como
  saber o quanto o juiz erra. Não é zero; é ausência de medida.
- **O volume não vem do Label.** Vem do **roteamento**: cada escalada deixa a
  resposta local, a remota e o julgamento — pares de treino de graça, sem hora
  humana. Se a pessoa quer dados de treino, rodar o Routing rende mais que
  rotular.

---

## Quando PERGUNTAR, e quando decidir sozinho

**Pergunte:**

- Antes de qualquer coisa que gaste GPU ou dinheiro — com o número na frente
- Ao escolher entre `--training-ids` e `--allow-uncontaminated`
- Ao escolher entre `--preregistration` e `--exploratory`
- Quando o `doctor` mostrar `?`
- Se o estudo tem mais de um perfil e nenhum foi indicado — escolher por ordem
  alfabética gastaria GPU no estudo errado
- Se algo vai apagar dado: run, conversa, ativo, sessão

**Decida sozinho:**

- Subir o Ollama, subir o servidor, escolher porta livre
- Rodar `doctor`, `analyze` de um run já julgado, `export` (não custam nada)
- Rodar a suíte de testes
- Ler qualquer tela ou rota

---

## Verifique RODANDO, não só testando

Os testes desta plataforma são bons e **não bastam**. Nesta ordem de defeitos
reais: uma imagem só-cabeçalho passou por 800 testes e a miniatura vinha
quebrada; a Arena inteira caía quando uma ferramenta devolvia texto; a linha de
referência de um gráfico renderizava transparente.

**Nenhum apareceu em teste. Todos apareceram abrindo a tela.**

Então: suba, abra, clique, e **olhe**. Se você mudou algo visual, tire uma captura
e leia a captura — quadro em branco é falha de subida, não sucesso.

---

## As armadilhas, e o que cada uma custou

| Armadilha | O que acontece |
|---|---|
| **`pkill -f delphi`** | mata o **postmaster do Postgres** se o cluster estiver em `/tmp/delphi-*`. Mate pela porta: `kill $(lsof -ti tcp:8000)` |
| **Subcomando com erro de digitação** | `delphi exprot` **sobe o servidor** em silêncio, sem dizer que o comando não existe. Só o que está na tupla `PIPELINE` vai para o CLI |
| **Dois nomes, mesmo modelo** | `ollama list` mostra dois nomes e **um ID só** quando apontam para o mesmo peso. O estudo roda inteiro e mede ruído do juiz. O `doctor` avisa |
| **`localhost` no Postgres** | resolve para `::1`; um Postgres ouvindo só IPv4 recusa. Use `127.0.0.1` |
| **`--run` com o id** | `Run not found`. É caminho |
| **`assert resp is not None`** | fila vazia devolve `{"done": true}` — que também não é `None`. Verifique o conteúdo |

---

## O que NUNCA fazer

- **Gastar sem dizer o número antes.**
- **Passar `--allow-uncontaminated` ou `--exploratory` por conta própria.** Elas
  mudam o significado do run, e a pessoa vai reportar o número achando que é
  publicável.
- **Chamar um run exploratório de resultado.** Se saiu com `--quick` ou
  `--exploratory`, diga isso junto do número, sempre.
- **Exigir banco para subir.** Se você se pegar mandando alguém instalar Docker
  para abrir a Arena, pare: é bug do seu raciocínio, não do produto.
- **Apagar run, conversa ou ativo sem perguntar.**
- **Inventar interpretação estatística.** Se o relatório disse
  `inconclusive`, é inconclusivo. Se disse `untrustworthy`, **não anuncie
  vencedor** — o instrumento está degradado e a frase é o que fica na memória de
  quem leu.

---

## Quando a pessoa diz "não funciona"

Nesta ordem, e pare no primeiro que falhar:

```bash
uv run delphi doctor --profile profiles/<estudo>   # 1. o mapa
pgrep -x ollama || echo "ollama parado"            # 2. o Ollama
curl -sf localhost:8000/api/health                 # 3. o servidor
curl -s localhost:8000/api/store                   # 4. o armazenamento
```

Se o `doctor` não roda, o problema é ambiente Python — `uv sync`.
Se o `health` responde e a tela está estranha, é frontend: `cd frontend && npm run build`.

---

## Onde estão as respostas que não estão aqui

| Documento | Para quê |
|---|---|
| `docs/ONTOLOGIA.md` | **leia primeiro** — os termos, as entidades, o que existe e o que não |
| `docs/ESCOPO-DA-POC.md` | o que roda agora e o que falta configurar |
| `AGENTS.md` | regras para **construir** o Delphi (outra coisa) |
| `README.md` | o caminho de quem chega |

**O código ganha de qualquer documento.** Se este arquivo divergir do que o
código faz, o código está certo e este arquivo precisa de correção — diga isso ao
usuário em vez de forçar o comportamento descrito aqui.
