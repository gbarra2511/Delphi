# Morada Arena

Compara dois SLMs locais em GGUF lado a lado, numa conversa ao vivo.

Construido para avaliar o efeito de *data augmentation* no fine-tune de um
Qwen3-4B-Instruct: dois modelos, o mesmo prompt, os mesmos parametros, duas
colunas.

## Pre-requisitos

- [Ollama](https://ollama.com/download) instalado e rodando (`ollama serve`).
  Ele resolve a aceleracao por plataforma: Metal no Apple Silicon, CUDA no
  Windows e no Linux com GPU NVIDIA.
- [uv](https://docs.astral.sh/uv/)
- Python 3.12+
- Seus arquivos `.gguf` — eles nao acompanham este repositorio.

## Instalacao

```bash
git clone <url-do-repo>
cd morada-arena
uv sync
cp models.yaml.example models.yaml
# edite models.yaml apontando para os seus .gguf
uv run morada-arena
```

Abra <http://localhost:8000>.

Funciona com **um modelo so** — `models.yaml` e declarativo, entao adicionar o
segundo modelo depois e uma entrada nova no arquivo, sem mexer no codigo.

## Como funciona

```
UI web  →  FastAPI (paridade + fan-out + metricas)  →  Ollama  →  GPU
```

O servidor monta **um** payload e o replica sem alteracao para cada modelo. Essa
e a garantia central do projeto: toda diferenca visivel entre as colunas vem do
treino, nunca da configuracao. O teste
`test_parity_both_models_receive_identical_payload` existe para proteger
exatamente isso.

## Modos

- **Modelo A** / **Modelo B** — um por vez, velocidade maxima.
- **Ambos** — os dois em paralelo, dividindo a GPU.

Medido em Apple M4 Pro / 24 GB com um Qwen3-4B Q4_K_M:

| Cenario | tok/s por modelo |
|---|---|
| Solo | 73,0 |
| Dual concorrente | 42,9 / 42,4 |

O modo dual custa ~42 % da velocidade individual — a geracao e limitada por
banda de memoria e cada modelo le 2,32 GiB de pesos por token. Os dois casos
ficam acima da velocidade de leitura humana (~10 tok/s).

Para o modo dual, exporte antes de subir o Ollama:

```bash
export OLLAMA_MAX_LOADED_MODELS=2
ollama serve
```

## Modo dual e determinismo — leia antes de concluir qualquer coisa

Medido nesta maquina, com o **mesmo** modelo carregado nas duas colunas:

- **Modo single, sequencial, mesma seed** → saida identica byte a byte. Deterministico.
- **Modo dual, mesma seed** → as colunas podem divergir.

A divergencia no modo dual nao vem da seed nem da configuracao: vem da
concorrencia na GPU. Com dois modelos disputando os mesmos kernels, a ordem de
reducao em ponto flutuante muda entre execucoes, e a diferenca minuscula se
amplifica ao longo da amostragem. Respostas curtas quase sempre coincidem;
respostas longas e loops de ferramenta divergem com mais frequencia.

O que isso significa na pratica:

- **Para a demo ao vivo**, o modo dual esta certo. A diferenca causada pelo
  treino e muito maior que o ruido numerico, e ver as duas colunas correndo
  lado a lado e o que comunica.
- **Para afirmar que "o modelo B e melhor"**, use o modo single, uma coluna por
  vez, com a mesma seed, e repita algumas vezes. So assim a diferenca observada
  e atribuivel ao treino.

Nao ha como eliminar isso sem serializar a execucao — o que anularia o proprio
modo dual.

## Contexto

O contexto e fixado em **8192** tokens. Os GGUFs deste projeto declaram
`context_length = 262144`; honrar esse valor faria o runtime tentar alocar cerca
de 36 GiB de KV cache **por modelo** (144 KiB por token). A aba Orquestracao
mostra o custo estimado ao mexer nesse valor.

## Abas

- **Arena** — o chat comparativo, com cenarios prontos e metricas por resposta
  (tokens/s, latencia ate o primeiro token, total de tokens).
- **Tools** — define ferramentas, ativa/desativa e observa qual delas cada modelo
  chama, com quais argumentos. Os executores sao mockados e deterministicos:
  resultado variavel invalidaria a comparacao. Argumento malformado aparece cru
  no trace, porque isso e dado de comparacao, nao bug da plataforma.
- **Orquestracao** — system prompt e parametros de sampling. Aplicar aos dois e o
  unico caminho; qualquer desvio do padrao acende um indicador visivel.

## Aviso de CPU

Se o Ollama cair para CPU (sem GPU disponivel, ou offload parcial), a interface
mostra um banner destacado. Isso importa: em CPU o throughput cai em ordens de
grandeza, e qualquer numero de tokens/s exibido deixa de representar o
desempenho real.

## O que nao esta aqui

Nem os pesos dos modelos, nem os dados de treino. O dataset Morada/UFMG nao e
distribuido com este projeto.

## Testes

```bash
uv run pytest
```

## Licenca

MIT — veja [`LICENSE`](LICENSE).
