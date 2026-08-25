# Delphi - LLM Oracle

Plataforma de avaliação de modelos de linguagem por julgamento — locais ou
remotos.

O que a distingue de um framework de testes: **Delphi trata o juiz como
instrumento de medida com erro conhecido.** Toda afirmação sai com intervalo de
confiança, o viés do próprio juiz é medido e reportado, e a taxa observada é
corrigida pela acurácia dele contra julgamento humano. Ferramentas de QA
devolvem um número; esta devolve um número com barra de erro e o tamanho do erro
que o instrumento estava introduzindo.

Nasceu para medir o efeito de *data augmentation* no fine-tune de um Qwen3-4B —
dois modelos, o mesmo prompt, os mesmos parâmetros, duas colunas — e o núcleo
não sabe nada desse estudo: domínio, rubrica, casos e jurados vivem num perfil
declarativo.

## O nome

**Delphi** carrega dois significados, e os dois descrevem o que a plataforma faz.

O primeiro é de engenharia de software. Um **test oracle** é o mecanismo que
decide se um resultado está certo ou errado — a peça que dá o veredito quando
não existe resposta óbvia para comparar. Um LLM-as-a-judge é exatamente isso: um
oráculo de teste para saídas em linguagem natural, onde não há igualdade de
string que resolva. O Oráculo de Delfos é a origem da palavra.

O segundo é de metodologia de pesquisa. O **método Delphi** é uma técnica real
de agregação de julgamento: um painel de especialistas emite avaliações
independentes, que são combinadas em rodadas sucessivas até convergirem. É
literalmente a arquitetura do júri desta plataforma — jurados de famílias
diferentes julgam sem se ver, os vereditos são agregados, e a concordância entre
eles é medida em vez de presumida.

Um nome, as duas metades do problema: **quem dá o veredito**, e **como vários
vereditos viram um só**.

---

## Como funciona

Três estágios, três comandos separados. A separação não é organizacional — é
econômica: **os custos são diferentes**, e um comando único obrigaria a pagar os
três para refazer o terceiro.

```
delphi generate  →  GPU local, caro em tempo      →  samples.jsonl
delphi judge     →  API, caro em dinheiro         →  verdicts.jsonl
delphi analyze   →  não custa nada, recomputável  →  report.json
```

Cada execução produz um **run**: um diretório imutável com proveniência
completa, a bateria congelada, as amostras cruas e os vereditos.

```
runs/2026-08-24T14-03-11--meu-estudo/
  manifest.json     hashes dos GGUF, rubrica, jurados, git SHA, plataforma   ┐ publicável
  report.json       os números, sempre recomputável                          ┘
  data/
    cases.jsonl     a bateria, copiada — não referenciada
    samples.jsonl   n gerações por (caso, modelo)
    verdicts.jsonl  os vereditos, com as respostas cruas do juiz
```

A divisão é estrutural, não convencional: **publicar é copiar a raiz**. `data/`
nunca sai, porque carrega texto derivado do seu dataset.

E como a análise só lê disco, refazer um corte estatístico custa segundos e zero
dólares — meses depois, sem GPU e sem API.

## Início rápido

Pré-requisitos: [Ollama](https://ollama.com/download) rodando (`ollama serve`),
[uv](https://docs.astral.sh/uv/), Python 3.12+, e seus arquivos `.gguf` — eles
não acompanham este repositório.

```bash
git clone <url-do-repo> && cd delphi
uv sync
cp models.yaml.example models.yaml     # aponte para os seus .gguf

```

O bundle da interface **vem versionado** em `frontend/dist/`, de propósito:
quem só vai rodar a plataforma não precisa ter Node instalado. Para mexer no
frontend:

```bash
npm --prefix frontend install
npm --prefix frontend run dev     # Vite em :5173, com proxy de /api
npm --prefix frontend run build   # e recompile o bundle antes de commitar
```

Sem `dist/`, o servidor não tem plano B: ele responde dizendo qual comando
rodar. É deliberado — a versão anterior caía num frontend antigo e subia a
aplicação errada sem avisar.

Um estudo inteiro, do zero ao relatório:

```bash
cp -r profiles/delphi profiles/meu-estudo    # o molde
delphi generate --profile profiles/meu-estudo --training-ids treino.txt
delphi judge    --run runs/<id> --profile profiles/meu-estudo
delphi analyze  --run runs/<id> --preregistration plano.yaml
```

Ou a interface web, para ler os runs e anotar:

```bash
uv run delphi      # http://localhost:8000
```

## O perfil

Um estudo se descreve por completo **sem código**. Estudo novo é diretório novo,
não `if` novo.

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

`profiles/delphi/` é o perfil de referência — a **Aurora Fibra**, um provedor de
internet fictício. Ele é o único versionado; todo o resto de `profiles/` está no
`.gitignore`, de modo que um estudo com dado sensível fica fora do repositório
por construção, sem ninguém precisar lembrar.

## Controle de viés

**Toda bateria de resultado roda nas duas ordens de apresentação.** Não é
configurável para baixo, e a razão cabe num teste:

> Um juiz que sempre escolhe o primeiro apresentado produz `inconsistente` em
> todos os pares. **Sem swap, esse mesmo juiz daria 100% de vitória a quem
> calhasse de ocupar o primeiro assento** — um resultado limpo e completamente
> falso.

Do swap saem duas métricas que são diferentes e costumam ser confundidas: a
**taxa de inconsistência** (em que fração dos pares as ordens discordam) e o
**viés direcional** (se a primeira posição vence mais no agregado).

O **júri** agrega jurados de famílias diferentes. A regra de composição é dura —
nenhum jurado da mesma família dos candidatos, e famílias distintas entre si —
porque erros correlacionados esvaziam o painel: a literatura mede ~2 votos
efetivamente independentes num painel de nove.

Daí o suporte às **três famílias**, que não é conveniência de fornecedor: com um
provedor só, "júri" é o mesmo modelo respondendo N vezes, e a concordância entre
jurados sairia alta por construção em vez de por acordo genuíno.

| Provedor | Credencial | Trocar o modelo |
|---|---|---|
| Claude | `ANTHROPIC_API_KEY` | `JUDGE_CLAUDE_MODEL` |
| OpenAI | `OPENAI_API_KEY` | `JUDGE_OPENAI_MODEL` |
| Gemini | `GEMINI_API_KEY` | `JUDGE_GEMINI_MODEL` |

Cada assento do perfil declara o próprio provedor, e **falta de credencial num
assento é erro, não substituição silenciosa** — um jurado que pediu Gemini e
recebeu Claude julgaria igual e mentiria no manifesto. Também vai para o
manifesto o modelo **resolvido**, não o declarado: perfil que omite `model`
recebe o default do provedor, e gravar `null` deixaria o run dizendo "não sei
qual modelo julgou".

Com mais de uma chave no ambiente — o caso comum —, a precedência decide e
`JUDGE_PROVIDER` tem a palavra final. A alternativa disponível é **reportada**,
não silenciada: qual juiz rodou é dado do experimento, e não pode depender da
ordem de um `if` sem que ninguém veja. Também existe `JUDGE_BASE_URL` +
`JUDGE_API_KEY` + `JUDGE_MODEL` para qualquer endpoint que fale
`chat/completions`, incluindo um modelo local.

E o juiz vira objeto de medição, não só instrumento: correlação
verbosidade×vitória, invariância a troca de idioma e concordância entre jurados
entram no relatório.

## Calibração humana

Um gold set anotado às cegas responde três perguntas diferentes:

| Pergunta | Medida |
|---|---|
| A rubrica é operacionalizável? | α de Krippendorff entre anotadores |
| A tarefa tem teto? | confiabilidade intra-anotador, do reteste |
| Quanto o juiz erra? | matriz de confusão → taxa corrigida |

A tela de anotação é **cega duas vezes**. Quanto ao modelo, que é o óbvio. E
quanto à **posição** — a ordem de apresentação é sorteada por anotador —, que é o
esquecido: humano também tem viés de posição, e sem randomizar o κ herda esse
viés e a correção do juiz aponta na direção do erro.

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
registrada no run.

## Roteamento local↔remoto

Um módulo mede se vale mandar ao modelo remoto só as mensagens que precisam — e,
mais interessante para um estudo, **se o data augmentation muda a *roteabilidade*
do modelo**. Modelo melhor escala menos, e isso se traduz direto em dinheiro.

```bash
delphi label  --run <id> --profile <p>   # suficiência, por mensagem e por modelo
delphi remote --run <id> --profile <p>   # respostas do destino remoto
delphi route  --run <id> --profile <p>   # a curva de deferral
```

A saída é uma **curva de deferral** — qualidade contra fração escalada — com
banda de confiança, mais os baselines obrigatórios: sempre-local, sempre-remoto,
**aleatório na mesma taxa** e oráculo. O aleatório é o que quase todo mundo
esquece e o mais importante: se um roteador não bate o sorteio na mesma taxa de
escalação, ele não aprendeu nada sobre dificuldade — só descobriu que escalar
ajuda.

`route` não chama backend nenhum. Com respostas e rótulos em disco, toda política
é seleção sobre uma tabela — e é isso que permite varrer o orçamento à vontade.

## A interface

`uv run delphi` sobe uma aplicação web em `localhost:8000`. Ela é um **leitor
de artefatos**, não um painel de controle: os três estágios continuam na CLI,
porque é lá que a proveniência existe — um botão "Rodar" produziria um run cuja
origem ninguém reconstrói seis meses depois.

O que ela faz: **lê runs** (o relatório, a saúde do juiz, a calibração, a
proveniência, com a barra de intervalo de confiança sobre a linha do nulo),
**anota** o gold set às cegas, **conversa** com os modelos lado a lado, e
configura ferramentas e parâmetros. Cada run é uma URL — `/runs/<id>` se cola
no chat.

O desenho segue uma regra: **cor é estado epistêmico, nunca identidade.** Os
modelos são distinguidos por forma (selo cheio contra vazado, filete contínuo
contra tracejado), porque hue carrega valência e diria qual é o bom antes de o
experimento dizer. Verde aparece num lugar só — quando o intervalo exclui o
nulo. Está tudo em [`frontend/DESIGN.md`](frontend/DESIGN.md) e
[`frontend/ARCHITECTURE.md`](frontend/ARCHITECTURE.md).

### A arena

Dois modelos lado a lado, em streaming, com métricas por resposta. Três modos:
**Modelo A**, **Modelo B** ou **Ambos**.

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

### Modo dual e determinismo — leia antes de concluir qualquer coisa

Medido, com o **mesmo** modelo nas duas colunas:

- **Modo single, sequencial, mesma seed** → saída idêntica byte a byte.
- **Modo dual, mesma seed** → as colunas podem divergir.

A divergência não vem da seed nem da configuração: vem da concorrência na GPU.
Dois modelos disputando os mesmos kernels alteram a ordem de redução em ponto
flutuante, e a diferença minúscula se amplifica ao longo da amostragem.

Para a **demo ao vivo**, o modo dual está certo — o efeito do treino supera o
ruído numérico. Para **afirmar que um modelo é melhor**, use o pipeline: ele roda
em modo single com seed fixa por amostra, e a variância entre gerações vira barra
de erro em vez de problema escondido.

## Aviso de CPU

Se o Ollama cair para CPU, a interface mostra um banner e o manifesto registra.
Isso importa: em CPU o throughput cai ordens de grandeza, e **a análise se recusa
a reportar os desfechos de latência** de um run assim. O relatório distingue
"rodou em CPU" de "aceleração não determinada" — são razões diferentes para
suprimir, e confundi-las esconderia qual das duas aconteceu.

## Contexto

Fixado em **8192** tokens. Os GGUFs deste projeto declaram
`context_length = 262144`; honrar esse valor faria o runtime tentar alocar cerca
de 36 GiB de KV cache **por modelo** (144 KiB por token).

## O que não está aqui

Nem os pesos dos modelos, nem dados de treino, nem perfil de estudo real. Runs
também ficam fora do versionamento: eles contêm cópias de casos, texto gerado
sobre conversas reais e anotações humanas.

Também não estão: execução real de ferramentas (os mocks são determinísticos por
requisito, não por simplificação), autenticação, e deploy em nuvem — Delphi é
instrumento de estudo, não middleware de produção.

## Os dois pacotes

```
src/delphi/       o método   — schema, store, protocolos, estágios, estatística
src/delphi_app/   a máquina  — CLI, servidor HTTP, adaptador do Ollama, ferramentas
```

`delphi` não sabe que `delphi_app` existe, e um teste lê o AST de todo o núcleo
para garantir. É a fronteira que torna o núcleo reutilizável: um `import` na
direção errada faria o framework carregar servidor web e cliente de Ollama
junto, e o próximo projeto que tentasse usar só o método descobriria isso tarde.

Os dois são irmãos no topo de propósito. Aninhar a aplicação como `delphi.app`
namespacearia melhor, mas enfraqueceria a parede: `from delphi.app import x`
dentro do núcleo pareceria local e inocente numa revisão de código.

## Testes

```bash
uv run pytest
```

Nenhum teste toca GPU, rede ou relógio. Toda função estatística tem *golden
test* contra valor conhecido, com a aritmética escrita no próprio teste — código
estatístico sem isso é passivo: erra em silêncio e o erro vira resultado
publicado.

## Licença

MIT — veja [`LICENSE`](LICENSE).
