# Delphi - LLM Oracle

Plataforma de avaliação de modelos de linguagem por julgamento — locais ou
remotos. Coloca dois modelos lado a lado numa conversa ao vivo, e submete as
respostas a um júri de modelos avaliadores com controle de viés e calibração
contra julgamento humano.

Nasceu para medir o efeito de *data augmentation* no fine-tune de um Qwen3-4B:
dois modelos, o mesmo prompt, os mesmos parâmetros, duas colunas.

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

## Pré-requisitos

- [Ollama](https://ollama.com/download) instalado e rodando (`ollama serve`).
  Ele resolve a aceleração por plataforma: Metal no Apple Silicon, CUDA no
  Windows e no Linux com GPU NVIDIA.
- [uv](https://docs.astral.sh/uv/)
- Python 3.12+
- Seus arquivos `.gguf` — eles não acompanham este repositório.

## Instalação

```bash
git clone <url-do-repo>
cd delphi
uv sync
cp models.yaml.example models.yaml
# edite models.yaml apontando para os seus .gguf
uv run delphi
```

Abra <http://localhost:8000>.

Funciona com **um modelo só** — `models.yaml` é declarativo, então adicionar o
segundo modelo depois é uma entrada nova no arquivo, sem mexer no código.

## Como funciona

```
UI web  →  FastAPI (paridade + fan-out + metricas)  →  Ollama  →  GPU
```

O servidor monta **um** payload e o replica sem alteração para cada modelo. Essa
é a garantia central do projeto: toda diferença visível entre as colunas vem do
treino, nunca da configuração. O teste
`test_parity_both_models_receive_identical_payload` existe para proteger
exatamente isso.

## Modos

- **Modelo A** / **Modelo B** — um por vez, velocidade máxima.
- **Ambos** — os dois em paralelo, dividindo a GPU.

Medido em Apple M4 Pro / 24 GB com um Qwen3-4B Q4_K_M:

| Cenário | tok/s por modelo |
|---|---|
| Solo | 73,0 |
| Dual concorrente | 42,9 / 42,4 |

O modo dual custa ~42 % da velocidade individual — a geração é limitada por
banda de memória e cada modelo lê 2,32 GiB de pesos por token. Os dois casos
ficam acima da velocidade de leitura humana (~10 tok/s).

Para o modo dual, exporte antes de subir o Ollama:

```bash
export OLLAMA_MAX_LOADED_MODELS=2
ollama serve
```

## Modo dual e determinismo — leia antes de concluir qualquer coisa

Medido nesta máquina, com o **mesmo** modelo carregado nas duas colunas:

- **Modo single, sequencial, mesma seed** → saída idêntica byte a byte. Determinístico.
- **Modo dual, mesma seed** → as colunas podem divergir.

A divergência no modo dual não vem da seed nem da configuração: vem da
concorrência na GPU. Com dois modelos disputando os mesmos kernels, a ordem de
redução em ponto flutuante muda entre execuções, e a diferença minúscula se
amplifica ao longo da amostragem. Respostas curtas quase sempre coincidem;
respostas longas e loops de ferramenta divergem com mais frequência.

O que isso significa na prática:

- **Para a demo ao vivo**, o modo dual está certo. A diferença causada pelo
  treino é muito maior que o ruído numérico, e ver as duas colunas correndo
  lado a lado é o que comunica.
- **Para afirmar que "o modelo B é melhor"**, use o modo single, uma coluna por
  vez, com a mesma seed, e repita algumas vezes. Só assim a diferença observada
  é atribuível ao treino.

Não há como eliminar isso sem serializar a execução — o que anularia o próprio
modo dual.

## Contexto

O contexto é fixado em **8192** tokens. Os GGUFs deste projeto declaram
`context_length = 262144`; honrar esse valor faria o runtime tentar alocar cerca
de 36 GiB de KV cache **por modelo** (144 KiB por token). A aba Orquestração
mostra o custo estimado ao mexer nesse valor.

## Abas

- **Arena** — o chat comparativo, com cenários prontos e métricas por resposta
  (tokens/s, latência até o primeiro token, total de tokens).
- **Tools** — define ferramentas, ativa/desativa e observa qual delas cada modelo
  chama, com quais argumentos. Os executores são mockados e determinísticos:
  resultado variável invalidaria a comparação. Argumento malformado aparece cru
  no trace, porque isso é dado de comparação, não bug da plataforma.
- **Orquestração** — system prompt e parâmetros de sampling. Aplicar aos dois é o
  único caminho; qualquer desvio do padrão acende um indicador visível.

## Aviso de CPU

Se o Ollama cair para CPU (sem GPU disponível, ou offload parcial), a interface
mostra um banner destacado. Isso importa: em CPU o throughput cai em ordens de
grandeza, e qualquer número de tokens/s exibido deixa de representar o
desempenho real.

## Roadmap

A v2 transforma a plataforma num framework de LLM-as-a-Judge de grau de
publicação — controle de viés de posição, júri de famílias diferentes,
calibração contra anotação humana e intervalo de confiança em toda afirmação.
Depois disso, um módulo de roteamento local↔remoto.

As specs e planos ficam fora deste repositório, em `.superpowers/`.

## O que não está aqui

Nem os pesos dos modelos, nem os dados de treino. O dataset Morada/UFMG não é
distribuído com este projeto.

## Testes

```bash
uv run pytest
```

## Licença

MIT — veja [`LICENSE`](LICENSE).
