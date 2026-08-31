# Handoff — catálogo Morada e tool calling real

**Status:** implementação concluída no checkout; a validação com PostgreSQL e
Ollama reais ainda depende de configuração local. Este documento descreve o
contrato efetivo, as fronteiras e o procedimento operacional para evolução.

## Resultado entregue

O caminho da Arena agora suporta uma consulta real ao catálogo sem alterar a
mecânica SSE já existente:

```text
POST /api/chat
  -> Orchestrator.run_turn()
  -> ToolRegistry.active_schemas(catalog_ready=...)
  -> OllamaRuntime.chat_stream()
  -> ToolCallEvent
  -> ToolExecutionRouter.execute()             # assíncrono
  -> SearchPropertiesExecutor                  # validação + serialização
  -> PgCatalogRepository.search()              # SQL parametrizado
  -> ToolResultEvent
  -> role=tool reinserido no histórico
  -> próxima geração do Ollama (máximo de 3 iterações)
```

`ToolCallEvent`, `ToolResultEvent`, os frames SSE e o teto de três iterações
foram preservados. Uma falha da ferramenta é convertida em payload estruturado;
ela não encerra o stream.

## Arquitetura e responsabilidades

| Camada | Arquivo | Responsabilidade |
| --- | --- | --- |
| Registro | `src/delphi_app/tools/registry.py` | Materializa schemas, toggle e disponibilidade; não conhece SQL. |
| Router | `src/delphi_app/tools/execution.py` | Resolve definição genérica; delega apenas ferramentas dependentes de catálogo. |
| Executor | `src/delphi_app/tools/search_properties.py` | Valida argumento fechado, normaliza filtros e limita o payload público. |
| Domínio | `src/delphi_app/store/catalog/models.py` e `protocol.py` | Tipos puros e `CatalogRepository`; sem FastAPI ou driver. |
| CSV | `src/delphi_app/store/catalog/importer.py` | Hash, validação, normalização e quarentena antes de I/O de banco. |
| PostgreSQL | `src/delphi_app/store/catalog/postgres.py` | Importação por snapshots e leitura parametrizada do snapshot ativo. |
| Composição | `src/delphi_app/api.py` | Monta repositório/executor somente após `StoreRuntime.start()` disponibilizar `Database`. |

`src/delphi/` continua sem importar `delphi_app`, FastAPI ou Psycopg. Somente
`src/delphi_app/store/` conhece `Database` e o driver; executores, rotas e
registry não abrem conexão nem montam SQL.

## Disponibilidade e perfis

`DELPHI_DATABASE_URL` é opcional. Sem URL, o backend filesystem continua um
modo suportado, mas uma definição marcada `requires_catalog` não entra em:

- `ToolRegistry.active_schemas()` enviado ao Ollama;
- `GET /api/tools` exibido pela Arena.

Não existe fallback de catálogo para mock. Com banco não pronto, uma chamada
que já estivesse em curso recebe `catalog_unavailable` em vez de dados
fictícios.

### Compatibilidade assíncrona no Windows

Psycopg assíncrono não suporta o `ProactorEventLoop` padrão do Windows. Por
isso `src/delphi_app/asyncio_runtime.py` fornece uma fábrica explícita de
`SelectorEventLoop(SelectSelector())` para os comandos de banco da CLI e para
o Uvicorn que executa o lifespan da API. A escolha ocorre no entrypoint, antes
de qualquer pool; `pool.py`, `StoreRuntime` e os repositórios permanecem
independentes de plataforma. Não há configuração manual para o operador.

A declaração operacional Morada em
`profiles/morada/ferramentas.json` é **local e ignorada pelo Git**. A política
de higiene do repositório proíbe superfície de API de cliente em `src/`,
`tests/` e `profiles/` rastreados. O código versionado usa apenas a capacidade
genérica `requires_catalog`; por isso um clone sem essa configuração local sobe
com registro Morada vazio, nunca com a seed fictícia Aurora.

## Contrato público do catálogo

O objeto de argumentos é fechado. Aceita:

| Campo | Regra |
| --- | --- |
| `mode` | obrigatório: `sale` ou `rent` |
| `query` | texto opcional, até 200 caracteres |
| `locations` | lista opcional de 1 a 5 strings não vazias |
| `propertyTypes` | lista opcional de 1 a 4 entre `apartamento`, `casa`, `cobertura`, `outro` |
| `minBedrooms` | inteiro simples de 1 a 20 |
| `maxPrice` | inteiro simples positivo em BRL; convertido para centavos apenas no repositório |

O resultado de sucesso tem somente `results`, `has_more` e `total_shown`.
Cada resultado contém `id` (o `_merge_key` de origem), `title`, `price_brl`,
`city`, `neighborhood`, `property_type`, `area_m2` e `bedrooms`. O limite é
três; uma quarta linha determina `has_more`. `description`, payload bruto, URL
de banco e credenciais nunca são devolvidos. Preço ausente (`0` no banco) sai
como `price_brl: null`; demais preços são inteiros BRL por divisão inteira de
centavos.

Erros estáveis retornam `invalid_arguments`, `catalog_unavailable` ou
`unknown_tool`. Mensagens públicas são em inglês.

## Dados, migration e índices

O CSV externo atual fica em:

```text
C:\Users\pedro\Documents\Pedro\UFMG\IC\FUTURE_MORADA\Notebooks\dataset\data\catalogo_imoveis.csv
```

A inspeção em leitura confirmou 656 linhas: 481 `sale`, 175 `rent`, `_merge_key`
único, seis datas de origem entre 2026-06-04 e 2026-06-13 e quatro tipos vazios
normalizados para `outro`. O parser calcula SHA-256 dos bytes, conserva o
intervalo de origem e aceita o CSV sem mutá-lo.

`0003_catalog.sql` cria:

- `catalog_snapshots`, com `staging`, `active` e `retired`, hash, caminho,
  intervalo de data, contagens e uma única snapshot ativa via índice parcial
  legal `WHERE status = 'active'`;
- `catalog_properties`, com preço em `BIGINT` centavos, chave de origem única
  por snapshot e campos físicos relevantes;
- índices iniciados por `snapshot_id` para browse, cidade, bairro e
  tipo/quartos. Não há índice trigram nem extensão adicional para o catálogo
  inicial de 656 linhas.

Linhas com `_bad_flag_count > 0` e chaves duplicadas são quarentenadas e
contabilizadas; a importação mantém as outras linhas válidas. Campos de tipo
vazios viram `outro` com aviso; preço ausente da modalidade vira zero com aviso.

Há quatro divergências previamente observadas entre preço textual de
`description` e `price_sale_brl` que **não** são representadas por
`_bad_flag_count`. A implementação atual preserva o campo estruturado de preço
e não infere preço da descrição. Tratar essa divergência como quarentena exige
uma regra de qualidade adicional aprovada, não uma correção silenciosa.

## Importação operacional

Use um caminho absoluto e não use a ferramenta por HTTP:

```powershell
$env:DELPHI_DATABASE_URL = "postgresql://delphi:delphi@localhost:5433/delphi"
uv run delphi db migrate
uv run delphi catalog import --csv "C:\caminho\absoluto\catalogo_imoveis.csv"
```

O comando valida o CSV antes de abrir o runtime. Em seguida:

1. grava a proveniência como snapshot `staging`;
2. em uma segunda transação, insere lotes, atualiza contagem, retira o ativo
   anterior e promove o staging;
3. se a segunda transação falhar, o ativo anterior permanece ativo e o novo
   snapshot fica em staging para auditoria;
4. reimportar o mesmo hash é permitido e produz novo snapshot ativo.

## Verificação realizada e pendente

| Nível | Evidência atual |
| --- | --- |
| Domínio, parser, migration, import, query, executor/router, orquestração/API | Testes focados verdes; integrações PostgreSQL foram corretamente ignoradas sem `DELPHI_TEST_DATABASE_URL`. |
| Portabilidade Windows | Caminhos e temporários normalizados; CLI e lifespan usam `SelectorEventLoop` para Psycopg. |
| PostgreSQL real | Pendente: configurar `DELPHI_DATABASE_URL` e `DELPHI_TEST_DATABASE_URL`, migrar e importar o CSV. |
| Ollama real | Pendente: iniciar Arena e confirmar ordem SSE `tool_call -> tool_result -> resposta` com modelo configurado. |

Não confundir cobertura unitária com comportamento do modelo: o segundo exige
essa execução end-to-end separada.

## Próximos passos seguros

1. Configurar um PostgreSQL de desenvolvimento e rodar o comando de import.
2. Definir `DELPHI_TEST_DATABASE_URL` e executar os testes de integração que
   hoje são skip esperado.
3. Fazer uma conversa real no Ollama e guardar o traço SSE como evidência.
4. Se necessário, aprovar uma política para as quatro divergências
   preço/descrição antes de impor nova quarentena.
