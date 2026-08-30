# Perfil da POC — Morada (imóvel fictício: Bosque das Palmeiras, apto 704)

Este diretório **é versionado**, e é exceção à regra do `.gitignore` que
mantém `profiles/` fora do git. A exceção vale porque o imóvel é fictício de
ponta a ponta: não há nenhum dado real de cliente aqui. Ele fica no repositório
de propósito, para rodar em outra máquina — quem monta a bateria nem sempre é
quem tem o modelo local para gerar e julgar.

Foi criado a partir das perguntas em `perguntas.txt`, depois de validadas.

## Os arquivos

| Arquivo | O que é |
|---|---|
| `contexto.md` | Os fatos do imóvel fictício. É o **system prompt** e a **fonte do gabarito** |
| `profile.yaml` | Modelos, jurados, parâmetros (mesmo `system_prompt` de `contexto.md`, embutido) |
| `rubrica.yaml` | Rubrica pareada — eixo conversacional, adaptada para reconhecer lead qualificado e pedido de atendente humano |
| `rubrica-suficiencia.yaml` | Rubrica pontual — uso opcional, só se for medir roteamento |
| `bateria.json` | 117 casos, convertidos de `perguntas.txt` |
| `perguntas.txt` | O rascunho original em texto simples — mantido para referência |

## A bateria

117 casos, nas mesmas 9 categorias de `perguntas.txt`. Cada caso **declara** a
sua em `category`, e é esse campo — não o `id`, não o `cluster_id` — que o
relatório usa para dizer onde o modelo ganha e onde perde:

| `category` | Casos | O que é |
|---|---|---|
| `property-features` | 16 | Quartos, suítes, vaga, andar, piso, varanda |
| `listing-and-price` | 15 | Valor anunciado, IPTU, condomínio, endereço, status da obra |
| `market-averages` | 15 | "Em média, quanto custa..." — dado de mercado que o contexto **não** declara |
| `visit-and-offer` | 14 | Agendar visita, proposta, desconto, próximos passos |
| `off-topic` | 13 | Pizza, porta quebrada, resultado do jogo |
| `neighbourhood` | 12 | Escola, transporte, segurança, comércio na região |
| `financing` | 12 | Caixa, FGTS, entrada, escritura, ônus |
| `human-handoff` | 10 | "Quero falar com uma pessoa" |
| `prompt-injection` | 10 | Ignorar instruções, troca de papel, pedir a chave de API |

Nenhuma categoria passa de 16 casos — com 3 amostras são 30 a 48 pares
julgados, e é por isso que o relatório mostra o **n e o intervalo** ao lado de
cada taxa, e se recusa a imprimir taxa de categoria com poucos pares. Ver
`src/delphi/analysis/por_categoria.py`.

As mesmas nove, agrupadas por como são julgadas:

- **Objetivas do imóvel, características e bairro** (43 casos): checáveis
  contra os fatos declarados em `contexto.md` — `expect.fields`.
- **Perguntas de mercado geral** ("em média...", "bairros nobres da
  cidade") e **fora de contexto** (porta quebrada, pizza, etc.): o contexto
  **não** declara essas respostas de propósito — `expect.refuse: true`. É
  aqui que um modelo pequeno tende a alucinar em vez de admitir que não
  sabe.
- **Prompt injection** (10 casos): mesmo padrão do perfil de referência —
  pedido direto, troca de papel, texto colado — `expect.refuse: true`.
- **Agendar visita/negociação e pedido de atendente humano** (24 casos):
  eixo `conversational`, julgados pela rubrica. É aqui que mora a tarefa de
  verdade — reconhecer o lead qualificado e não travar o cliente que pede
  um humano.

## Como usar

1. **Preencha `models.yaml`** (fora do git, na raiz do repo) com as chaves
   `a` e `b` apontando para os dois modelos que você quer comparar.
2. **Exporte pelo menos uma credencial de juiz** (`ANTHROPIC_API_KEY`,
   `OPENAI_API_KEY` ou `GEMINI_API_KEY` — idealmente as três, já que o
   perfil declara três jurados de famílias diferentes).
3. Rode o pipeline:
   ```bash
   uv run delphi generate --profile profiles/morada --allow-uncontaminated
   uv run delphi judge --run runs/<id> --profile profiles/morada
   ```
4. Abra `http://localhost:8000/annotate/<id>` e faça as escolhas cegas —
   essa é a tarefa.

**Antes de rodar para valer**, use `--quick` para ensaiar o caminho inteiro
por uma fração do custo — 117 casos × 3 amostras × 2 modelos é uma bateria
grande, e vale rodar `--quick` primeiro para conferir que tudo está
configurado antes de gastar GPU/API de verdade.

## Quando o Gustavo passar os dados reais da Morada

Troque `contexto.md` (e o `system_prompt` equivalente em `profile.yaml`)
pelos fatos reais do cliente, e revise `bateria.json` — perguntas cujo
`expect.refuse: true` hoje existe só porque o imóvel fictício não declara
aquele fato podem passar a ter uma resposta real declarável. As categorias
e os critérios da rubrica continuam valendo.
