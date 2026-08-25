# Delphi - LLM Oracle

Você tem dois modelos de linguagem e quer saber qual é melhor. O Delphi
responde isso com um número **que tem barra de erro** — e mede o quanto o
próprio juiz erra antes de acreditar nele.

A diferença para um framework de testes cabe numa frase: **aqui o juiz é um
instrumento de medida com erro conhecido.** Ferramentas de QA devolvem "o
modelo B ganhou 62%". Esta devolve "62% [48–75], corrigido por um juiz que
concorda com humanos em 87% dos casos e prefere a primeira posição em 5%
deles".

Nasceu para medir o efeito de *data augmentation* no fine-tune de um Qwen3-4B,
mas o núcleo não sabe nada desse estudo: domínio, rubrica, casos e jurados
vivem num perfil declarativo.

---

## Comece aqui

**Pré-requisitos:** [Ollama](https://ollama.com/download),
[uv](https://docs.astral.sh/uv/) e Python 3.12+. Você **não** precisa ter um
modelo ainda — a plataforma ajuda a baixar um.

```bash
git clone <url-do-repo> && cd delphi
uv sync

ollama serve      # num terminal, e deixe aberto
uv run delphi     # noutro terminal
```

Abra **http://localhost:8000**. Se ainda não há modelo configurado, ele leva
direto para a tela **Modelos**, que é o passo zero.

> O servidor sobe mesmo com o ambiente incompleto, e isso é deliberado. Antes
> ele recusava subir sem configuração válida — mas a tela que ensina a
> configurar só existe dentro do servidor. A ferramenta exigia que o problema
> já estivesse resolvido para poder ajudar a resolvê-lo.

### Colocando um modelo para rodar

A tela **Modelos** aceita três origens, e as três terminam no mesmo lugar: um
arquivo `.gguf` no disco.

| Origem | Quando usar |
|---|---|
| **Já no Ollama** | você já rodou `ollama pull` ou `ollama create` antes |
| **Baixar** | não tem modelo nenhum — escolha uma sugestão ou digite qualquer nome de [ollama.com/library](https://ollama.com/library) |
| **Arquivo `.gguf`** | você treinou o seu, ou baixou do Hugging Face |

A convergência não é detalhe: é o `.gguf` que dá a impressão digital
(SHA-256 + arquitetura + quantização + template) que torna o resultado
reproduzível. Um modelo baixado do registry resolve para o blob real dentro de
`~/.ollama`, então ele entra no estudo com a mesma proveniência de um arquivo
colocado à mão.

A tela lê o header **antes** de aceitar e avisa se os dois assentos divergem em
arquitetura ou quantização — descobrir isso aqui custa um clique, descobrir no
meio da geração custa a bateria inteira.

Depois de salvar, **reinicie o servidor**: ele lê os modelos no boot.

---

## O que você faz com isto

Quatro passos. Os dois primeiros produzem dado, o terceiro mede o instrumento,
e o quarto junta tudo.

```
  ①  GERAR      cada modelo responde a mesma bateria de casos
                └─ custa GPU e tempo

  ②  JULGAR     um júri de LLMs compara as respostas, aos pares
                └─ custa dinheiro de API

  ③  ANOTAR     você rotula uma amostra à mão, às cegas
                └─ custa a sua hora — e é o que torna ② confiável

  ④  ANALISAR   sai o número, com intervalo e corrigido pelo erro do juiz
                └─ não custa nada, e é recomputável para sempre
```

### Por que o passo ③ existe

É o que mais confunde, e é o coração da plataforma.

O passo ② produz um veredito, mas quem julgou foi um LLM — e LLM erra, prefere
resposta longa, e prefere quem aparece primeiro. Sem o passo ③, o resultado do
estudo é a opinião de um modelo sobre outro modelo, sem ninguém ter verificado
se essa opinião vale alguma coisa.

No passo ③ você rotula à mão **os mesmos pares**, sem saber qual modelo é qual.
Comparando o seu rótulo com o do juiz sai a taxa de erro dele, e o passo ④
**corrige o resultado por essa taxa**. É a diferença entre um número e uma
medição.

Você não anota tudo — uma amostra basta. A fração fica declarada no perfil.

### Por que são comandos separados

Os custos são diferentes, e um comando único obrigaria a pagar os três para
refazer o terceiro. Como a análise só lê disco, você pode refazer um corte
estatístico meses depois, sem GPU e sem API, de graça.

---

## Um estudo, do início ao fim

```bash
# 1. Um perfil descreve o estudo inteiro. Comece pelo de referência.
cp -r profiles/delphi profiles/meu-estudo

# 2. Um plano de análise, fixado ANTES de ver qualquer resultado.
cp preregistro.example.yaml preregistro.yaml
$EDITOR preregistro.yaml && git add preregistro.yaml && git commit -m "plano"

# 3. Gerar. Sai um diretório em runs/ com o carimbo de tempo no nome.
uv run delphi generate --profile profiles/meu-estudo --allow-uncontaminated

# 4. Julgar. Precisa de pelo menos uma chave de juiz no ambiente.
uv run delphi judge --run runs/<id> --profile profiles/meu-estudo

# 5. Anotar: abra http://localhost:8000/annotate e escolha o run.

# 6. Analisar.
uv run delphi analyze --run runs/<id> --preregistration preregistro.yaml
```

O relatório fica dentro do run, e a tela **Rodadas** o renderiza.

**Antes de rodar de verdade**, use `--quick` para ensaiar o caminho inteiro com
uma fração do custo. O run sai marcado como modo rápido e a análise **recusa**
produzir tabela de artigo a partir dele — de propósito.

`--allow-uncontaminated` pula a checagem de contaminação e marca o run como
exploratório. Num estudo de verdade, passe `--training-ids treino.txt` com os
identificadores das conversas que entraram no treino: um caso que o modelo já
viu não mede generalização, mede memorização.

### Sem uma chave de juiz ainda?

Dá para ver a plataforma inteira funcionando com um run sintético:

```bash
uv run python scripts/demo_run.py
```

Ele gera quatro runs de brinquedo — um com efeito forte, um inconclusivo, um
sem análise e um em modo rápido — que cobrem os quatro estados que as telas
sabem desenhar. Os textos são inventados, mas o relatório sai do `analyze`
real: os intervalos e a matriz de confusão são a matemática de produção.

---

## As telas

| Tela | Para que serve |
|---|---|
| **Rodadas** | os resultados. Qual modelo venceu, com intervalo, saúde do juiz e proveniência |
| **Anotação** | rotular à mão, às cegas, para medir o quanto o juiz erra |
| **Arena** | conversar com os dois modelos lado a lado, em streaming |
| **Sondagem** | rodada rápida na memória — **não** produz run, serve para tatear |
| **Modelos** | quais modelos entram na comparação |
| **Ferramentas** | o que os modelos podem chamar, com mocks determinísticos |
| **Parâmetros** | temperatura, contexto — idênticos para os dois modelos |

A barra lateral separa **Estudo** (Rodadas, Anotação) de **Explorar** (Arena,
Sondagem), e a divisão é literal: só o primeiro grupo produz artefato
publicável. A Sondagem roda sem swap, sem júri e sem bootstrap — ela existe
para você olhar respostas rápido, não para sustentar afirmação.

> **Cuidado com a palavra "bateria".** Ela nomeia duas coisas: o *arquivo* de
> casos do experimento, e a antiga tela de mesmo nome. A tela virou
> **Sondagem** justamente por causa dessa colisão.

A interface é um **leitor de artefatos**, não um painel de controle: os três
estágios continuam na CLI porque é lá que a proveniência existe. Um botão
"Rodar" produziria um run cuja origem ninguém reconstrói seis meses depois.

Cada run é uma URL — `/runs/<id>` se cola no chat.

---

## O run: o que fica no disco

```
runs/2026-08-24T14-03-11--meu-estudo/
  manifest.json     hashes dos GGUF, rubrica, jurados, git SHA, plataforma   ┐ publicável
  report.json       os números, sempre recomputável                          ┘
  data/
    cases.jsonl        a bateria, copiada — não referenciada
    samples.jsonl      n gerações por (caso, modelo)
    verdicts.jsonl     os vereditos, com as respostas cruas do juiz
    annotations.jsonl  os seus rótulos
```

A divisão é estrutural, não convencional: **publicar é copiar a raiz**. `data/`
nunca sai, porque carrega texto derivado do seu dataset — e a API de leitura
respeita a mesma regra, servindo de `data/` apenas contagens.

---

## O perfil

Um estudo se descreve por completo **sem código**. Estudo novo é diretório
novo, não `if` novo.

```
profiles/meu-estudo/
  profile.yaml               modelos, jurados, parâmetros, destino remoto
  contexto.md                o system prompt e a fonte do gabarito
  rubrica.yaml               critérios do julgamento pareado
  rubrica-suficiencia.yaml   critérios do julgamento pontual (roteamento)
  bateria.json               os casos
  ferramentas.json           ferramentas e os dados dos mocks
```

O hash do perfil entra no manifesto: editar um critério produz um run
**distinguível** do anterior, em vez de dois runs que se dizem iguais e não são.

`profiles/delphi/` é o perfil de referência — a **Aurora Fibra**, um provedor
de internet fictício, com 16 casos (8 objetivos, 8 conversacionais). Ele é o
único versionado; todo o resto de `profiles/` está no `.gitignore`, de modo que
um estudo com dado sensível fica fora do repositório por construção.

---

## O juiz

### As três famílias

Cada assento do júri declara o próprio provedor no perfil:

| Provedor | Credencial | Trocar o modelo |
|---|---|---|
| Claude | `ANTHROPIC_API_KEY` | `JUDGE_CLAUDE_MODEL` |
| OpenAI | `OPENAI_API_KEY` | `JUDGE_OPENAI_MODEL` |
| Gemini | `GEMINI_API_KEY` | `JUDGE_GEMINI_MODEL` |

Isso não é conveniência de fornecedor. Com um provedor só, "júri" é o mesmo
modelo respondendo N vezes: erros perfeitamente correlacionados, e a
concordância entre jurados sairia alta por construção em vez de por acordo
genuíno. A literatura mede ~2 votos efetivamente independentes num painel de
nove juízes parecidos.

**Falta de credencial num assento é erro, não substituição silenciosa** — um
jurado que pediu Gemini e recebeu Claude julgaria igual e mentiria no
manifesto. E o manifesto grava o modelo **resolvido**, não o declarado: perfil
que omite o modelo recebe o default do provedor, e gravar `null` deixaria o run
dizendo "não sei qual modelo julgou".

Com mais de uma chave no ambiente — o caso comum —, a precedência decide e
`JUDGE_PROVIDER` tem a palavra final. A alternativa disponível é **reportada**,
não silenciada. Também existe `JUDGE_BASE_URL` + `JUDGE_API_KEY` +
`JUDGE_MODEL` para qualquer endpoint que fale `chat/completions`, incluindo um
modelo local.

### Controle de viés

**Toda bateria de resultado roda nas duas ordens de apresentação.** Não é
configurável para baixo, e a razão cabe num teste:

> Um juiz que sempre escolhe o primeiro apresentado produz `inconsistente` em
> todos os pares. **Sem swap, esse mesmo juiz daria 100% de vitória a quem
> calhasse de ocupar o primeiro assento** — um resultado limpo e completamente
> falso.

Do swap saem duas métricas diferentes e frequentemente confundidas: a **taxa de
inconsistência** (em que fração dos pares as ordens discordam) e o **viés
direcional** (se a primeira posição vence mais no agregado).

O juiz vira objeto de medição, não só instrumento: correlação
verbosidade×vitória, invariância a troca de idioma e concordância entre
jurados entram no relatório.

---

## Calibração humana

Um gold set anotado às cegas responde três perguntas diferentes:

| Pergunta | Medida |
|---|---|
| A rubrica é operacionalizável? | α de Krippendorff entre anotadores |
| A tarefa tem teto? | confiabilidade intra-anotador, do reteste |
| Quanto o juiz erra? | matriz de confusão → taxa corrigida |

A tela de anotação é **cega duas vezes**. Quanto ao modelo, que é o óbvio. E
quanto à **posição** — a ordem de apresentação é sorteada por anotador —, que é
o esquecido: humano também tem viés de posição, e sem randomizar o κ herda esse
viés e a correção do juiz aponta na direção do erro.

Com dois anotadores, os desacordos vão para uma **sessão conjunta de
adjudicação**, depois de os dois terminarem as próprias filas — nunca durante.

---

## Estatística

Os dados têm três níveis de variação aninhados, e tratá-los como independentes
produz intervalo estreito e conclusão falsa:

1. **Cluster de conversa** — vários casos saem da mesma conversa
2. **Casos dentro do cluster**
3. **As `n` gerações dentro do caso**

Uma ferramenta só resolve os três: **bootstrap hierárquico**, reamostrando de
fora para dentro. A correção do erro do juiz entra **dentro do laço** — a cada
iteração o gold set também é reamostrado —, então o intervalo final carrega a
incerteza do instrumento junto com a do experimento, sem álgebra de propagação.

E como a reanálise é gratuita, ela exige **pré-registro**: o desfecho primário
fica fixado antes de alguém ver o resultado, e toda execução de análise fica
registrada no run. Comece por
[`preregistro.example.yaml`](preregistro.example.yaml), que explica cada campo.

> **Espere intervalos largos no começo.** Uma diferença de 62/38 não é
> detectável com 30 pares — o bootstrap hierárquico alarga porque respeita o
> agrupamento por conversa. Um intervalo que atravessa o nulo com `n`
> suficiente é informação, não fracasso, e o campo
> `null_result_acceptable` do pré-registro existe para você poder dizer isso
> sem constrangimento.

---

## Roteamento local↔remoto

Um módulo mede se vale mandar ao modelo remoto só as mensagens que precisam —
e, mais interessante para um estudo, **se o data augmentation muda a
*roteabilidade* do modelo**. Modelo melhor escala menos, e isso se traduz
direto em dinheiro.

```bash
uv run delphi label  --run <id> --profile <p>   # suficiência, por mensagem e por modelo
uv run delphi remote --run <id> --profile <p>   # respostas do destino remoto
uv run delphi route  --run <id> --profile <p>   # a curva de deferral
```

A saída é uma **curva de deferral** — qualidade contra fração escalada — com
banda de confiança, mais os baselines obrigatórios: sempre-local,
sempre-remoto, **aleatório na mesma taxa** e oráculo. O aleatório é o que quase
todo mundo esquece e o mais importante: se um roteador não bate o sorteio na
mesma taxa de escalação, ele não aprendeu nada sobre dificuldade — só descobriu
que escalar ajuda.

`route` não chama backend nenhum. Com respostas e rótulos em disco, toda
política é seleção sobre uma tabela, e é isso que permite varrer o orçamento à
vontade.

---

## Detalhes de execução

### Arena e determinismo — leia antes de concluir qualquer coisa

Medido em Apple M4 Pro / 24 GB com um Qwen3-4B Q4_K_M:

| Cenário | tok/s por modelo |
|---|---|
| Solo | 73,0 |
| Dual concorrente | 42,9 / 42,4 |

Para o modo dual, exporte antes de subir o Ollama:

```bash
export OLLAMA_MAX_LOADED_MODELS=2
ollama serve
```

Com o **mesmo** modelo nas duas colunas:

- **Modo single, sequencial, mesma seed** → saída idêntica byte a byte.
- **Modo dual, mesma seed** → as colunas podem divergir.

A divergência não vem da seed nem da configuração: vem da concorrência na GPU.
Dois modelos disputando os mesmos kernels alteram a ordem de redução em ponto
flutuante, e a diferença minúscula se amplifica ao longo da amostragem.

Para a **demo ao vivo**, o modo dual está certo. Para **afirmar que um modelo é
melhor**, use o pipeline: ele roda em modo single com seed fixa por amostra, e
a variância entre gerações vira barra de erro em vez de problema escondido.

### Aviso de CPU

Se o Ollama cair para CPU, a interface mostra um banner e o manifesto registra.
Em CPU o throughput cai ordens de grandeza, e **a análise se recusa a reportar
os desfechos de latência** de um run assim. O relatório distingue "rodou em
CPU" de "aceleração não determinada" — são razões diferentes para suprimir.

### Contexto

Fixado em **8192** tokens. Os GGUFs deste projeto declaram
`context_length = 262144`; honrar esse valor faria o runtime tentar alocar
cerca de 36 GiB de KV cache **por modelo** (144 KiB por token).

---

## Desenvolvimento

O bundle da interface **vem versionado** em `frontend/dist/`, de propósito:
quem só vai rodar a plataforma não precisa ter Node instalado. Para mexer no
frontend:

```bash
npm --prefix frontend install
npm --prefix frontend run dev     # Vite em :5173, com proxy de /api
npm --prefix frontend run build   # recompile o bundle antes de commitar
npm --prefix frontend run format  # prettier
```

Sem `dist/`, o servidor não tem plano B: ele responde dizendo qual comando
rodar. É deliberado — a versão anterior caía num frontend antigo e subia a
aplicação errada sem avisar.

O desenho da interface segue uma regra: **cor é estado epistêmico, nunca
identidade.** Os modelos são distinguidos por forma (selo cheio contra vazado,
filete contínuo contra tracejado), porque hue carrega valência e diria qual é o
bom antes de o experimento dizer. Verde aparece num lugar só — quando o
intervalo exclui o nulo. Está tudo em
[`frontend/DESIGN.md`](frontend/DESIGN.md) e
[`frontend/ARCHITECTURE.md`](frontend/ARCHITECTURE.md).

### Os dois pacotes

```
src/delphi/       o método   — schema, store, protocolos, estágios, estatística
src/delphi_app/   a máquina  — CLI, servidor HTTP, adaptador do Ollama, ferramentas
```

`delphi` não sabe que `delphi_app` existe, e um teste lê o AST de todo o núcleo
para garantir. É a fronteira que torna o núcleo reutilizável: um `import` na
direção errada faria o framework carregar servidor web e cliente de Ollama
junto, e o próximo projeto que tentasse usar só o método descobriria isso tarde.

Os dois são irmãos no topo de propósito. Aninhar a aplicação como `delphi.app`
namespacearia melhor, mas enfraqueceria a parede: um import assim dentro do
núcleo pareceria local e inocente numa revisão de código.

### Testes

```bash
uv run pytest
```

Nenhum teste toca GPU, rede ou relógio. Toda função estatística tem *golden
test* contra valor conhecido, com a aritmética escrita no próprio teste —
código estatístico sem isso é passivo: erra em silêncio e o erro vira resultado
publicado.

Além dos testes de comportamento, a suíte verifica **afirmações da
documentação**: que o núcleo não importa a aplicação, que as regras de
dependência do frontend valem, que nenhuma tela engole erro em silêncio, que
nenhum arquivo de código está sendo comido pelo `.gitignore`, e que todo
comando e arquivo citado neste README existe de verdade.

---

## O que não está aqui

Nem os pesos dos modelos, nem dados de treino, nem perfil de estudo real. Runs
também ficam fora do versionamento: eles contêm cópias de casos, texto gerado
sobre conversas reais e anotações humanas.

Também não estão: execução real de ferramentas (os mocks são determinísticos
por requisito, não por simplificação), autenticação, e deploy em nuvem — Delphi
é instrumento de estudo, não middleware de produção.

---

## O nome

**Delphi** carrega dois significados, e os dois descrevem o que a plataforma
faz.

O primeiro é de engenharia de software. Um **test oracle** é o mecanismo que
decide se um resultado está certo ou errado — a peça que dá o veredito quando
não existe resposta óbvia para comparar. Um LLM-as-a-judge é exatamente isso:
um oráculo de teste para saídas em linguagem natural, onde não há igualdade de
string que resolva. O Oráculo de Delfos é a origem da palavra.

O segundo é de metodologia de pesquisa. O **método Delphi** é uma técnica real
de agregação de julgamento: um painel de especialistas emite avaliações
independentes, que são combinadas em rodadas sucessivas até convergirem. É
literalmente a arquitetura do júri desta plataforma — jurados de famílias
diferentes julgam sem se ver, os vereditos são agregados, e a concordância
entre eles é medida em vez de presumida.

Um nome, as duas metades do problema: **quem dá o veredito**, e **como vários
vereditos viram um só**.

## Licença

MIT — veja [`LICENSE`](LICENSE).
