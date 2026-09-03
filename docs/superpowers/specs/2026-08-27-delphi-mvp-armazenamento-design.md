# Spec — Armazenamento do MVP do Delphi

**Status:** implementada · **Data:** 2026-08-27 · **Atualizada:** 2026-09-03

## Estado da implementação

| Parte | Estado |
|---|---|
| I — Fundação (§3–§7) | **feita.** Pool assíncrono, migrations sob advisory lock com checksum, `delphi db status`/`migrate`, bloco `store` em `/api/health`, `compose.yaml`. Verificada contra PostgreSQL 14.20 real. |
| II — Conversas (§8–§12) | **feita** nos dois backends, com suíte de contrato parametrizada. Rotas HTTP prontas em `store/conversations/api.py`. |
| III — Ativos (§13–§19) | **feita** nos dois backends. Rotas prontas em `store/assets/api.py`. |
| IV — Superfície (§20–§22) | **feita.** `/api/store`, os routers montados, o manifesto, o README e as três telas — roteadas, na navegação e anunciadas na entrada. |

**O critério 15 foi exercido de verdade**, e não por inferência: de um clone
limpo, sem variável de ambiente nenhuma, clicando apenas na tela de
Armazenamento, o Delphi sai do modo disco, aplica as duas migrations e chega a
`ready` — sete tabelas criadas, versão 2/2, URL exibida mascarada.

Rodar a aplicação encontrou um defeito que a suíte não podia encontrar: a
validação aceitava PNG **só com cabeçalho**, porque as próprias fixtures dos
testes eram só cabeçalho. Ver `esta_completo` em `assets/imagem.py`.

O que os números escondem e vale dizer: a suíte de contrato **encontrou dois
defeitos reais** que os dois backends teriam divergido em silêncio — o
`tool_calls` sem a chave `result` em disco (§9) e o cursor que só carregava o
instante (`CONV-019`). Ela pagou o próprio custo antes de a Parte IV começar.

**Escopo:** fundação de persistência, conversas, ativos endereçados por conteúdo
e a superfície mínima que os alcança.

## 0. O que este documento é

Esta spec unifica dois documentos que se contradiziam:

| Documento | Destino |
|---|---|
| `docs/superpowers/plans/2026-08-26-armazenamento-de-conversas-e-ativos.md` | **superado como spec.** Os corpos de task das Fases A e B viram material do plano de implementação, convertidos para async e com três defeitos corrigidos (§0.1). Fases C (parcial), D e E saem de escopo. |
| `2026-08-27-delphi-postgres-foundation-spec.md` | **absorvido** como a Parte I. |
| `docs/superpowers/plans/2026-08-27-arena-relay-funcionais.md`, Task 7 | **absorvida.** O `relay_store.py` que ela criaria é o backend em disco desta spec (§11). A task já está marcada como superada. |

Em qualquer divergência com esses três, este documento ganha.

O que ele **não** substitui: o núcleo `src/delphi/`, o formato da bateria, a
rubrica, o relatório, a anotação em JSONL dentro da rodada, e a promessa de que
`runs/` é artefato autossuficiente. Nada disso muda.

## 0.1 Três defeitos no material de origem

Os corpos de task de 26/08 contêm código que não roda. Quem converter precisa
saber disto, porque nenhum dos três aparece como erro de tipo — os três só
falham em execução:

1. **O `INSERT` de `criar()` tem cinco colunas e quatro placeholders.**
   `(id, kind, created_at, updated_at, profile)` contra
   `(%s, COALESCE(%s, now()), COALESCE(%s, now()), %s)`, com cinco parâmetros
   passados. Falta o `%s` de `kind`.
2. **`obter()` e `listar()` chamam `self._db.conn.execute`**, e `Database` não
   expõe `.conn` — expõe `conexao()` e `transacao()`, que são context managers.
3. **`Conversa.created_at` é declarado `str`, mas o Postgres devolve
   `datetime`.** O teste `assert de_novo.updated_at == T1` compara com
   `"2026-08-26T10:05:00Z"` e falharia. Pior: os dois backends divergiriam no
   tipo, e a suíte de contrato quebraria só no `pg`. A correção é decisão, não
   conserto, e está no §10.

## 1. Objetivo e critério

O Delphi é um instrumento de medida com erro conhecido. Reprodutibilidade é o
valor central, e é ele que decide cada escolha abaixo.

**O MVP está fechado quando:** uma conversa de Arena ou Relay sobrevive a um
F5; uma imagem mostrada por uma ferramenta pode ser provada idêntica entre duas
rodadas; e nada disso exige Docker para quem só quer rodar.

O último terço não é conveniência. O README promete `uv sync && uv run delphi`,
e o servidor já sobe com ambiente incompleto por decisão registrada. Uma
fundação que exigisse banco para abrir a Arena revogaria as duas coisas.

## 2. Restrições herdadas

- Python 3.12+, `from __future__ import annotations` em todo módulo novo.
- `src/delphi/` não importa `delphi_app`, Psycopg, FastAPI ou infraestrutura.
  Verificado por AST.
- Uma dependência nova, e uma só: `psycopg[binary,pool]>=3.2,<4`. Sem ORM, sem
  Alembic. O extra `pool` instala `psycopg_pool`; a entrada é uma, os pacotes
  são dois.
- Nenhuma credencial atravessa HTTP, SSE, log ou mensagem de erro. A senha do
  banco é credencial.
- `data/` de uma rodada nunca é servido. Só contagens.
- Testes não tocam GPU, rede nem relógio. Postgres é a exceção nomeada:
  `DELPHI_TEST_DATABASE_URL` ausente faz skip com razão, nunca falha silenciosa.
- Mensagens de interface e erro em inglês; comentários e nomes internos em
  português.
- A suíte anterior permanece verde.

**Verificado neste repositório, e é o que torna async obrigatório:**
`/api/chat`, `/api/relay` e `/api/eval/run` são `async def` devolvendo
`StreamingResponse` com `yield`, e `relay.rodar_turno` é `async`. Psycopg
síncrono dentro desses geradores bloquearia o event loop durante o streaming.

---

# Parte I — Fundação

## 3. A escolha de backend

O armazenamento tem dois backends por trás de um `Protocol`. O backend é
escolhido pela **configuração**, nunca pela **saúde**:

| `DELPHI_DATABASE_URL` | Postgres responde | Backend | Estado |
|---|---|---|---|
| ausente | — | filesystem | `filesystem` |
| presente | sim | Postgres | `ready` |
| presente | não | **nenhum** | `unavailable` / `migration_failed` / `incompatible_schema` |

A terceira linha é a decisão que evita split-brain. Cair para disco quando o
banco configurado está fora deixaria metade do histórico em cada lugar e ninguém
sabendo qual metade. Quem configurou Postgres pediu Postgres: se ele não
responde, a capability fica indisponível e a tela diz o comando — não degrada em
silêncio.

```python
StoreState = Literal[
    "filesystem",                                     # URL ausente, tudo operante
    "connecting", "migrating", "ready",               # Postgres
    "unavailable", "migration_failed", "incompatible_schema",
]

@dataclass(frozen=True)
class StoreStatus:
    state: StoreState
    reason: str | None = None
    current_version: int | None = None
    latest_version: int | None = None
```

Não existe `disabled`. Ele seria mentira: com backend em disco a capability
funciona. `reason` é acionável e sanitizado — nunca URL completa, senha, SQL com
parâmetros ou resultado de modelo. Migrations, checksum e
`incompatible_schema` só existem no caminho Postgres; disco não tem schema, e
não há equivalente a procurar.

- **DB-BACK-001:** URL ausente seleciona o backend em disco e nunca é erro.
- **DB-BACK-002:** URL presente e banco inalcançável **não** cai para disco.
- **DB-BACK-003:** o call site não sabe qual backend o atende.

## 4. Estrutura

```text
compose.yaml
compose-init/01-create-test-database.sql
.env.example
AGENTS.md                                            §22.4

src/delphi_app/store/
  __init__.py
  settings.py     StoreSettings — leitura do ambiente, URL mascarada
  status.py       StoreState, StoreStatus
  pool.py         Database — AsyncConnectionPool, connection(), transaction()
  migrations.py   discovery, checksum, advisory lock, aplicação
  runtime.py      StoreRuntime — escolhe o backend, publica status
  tempo.py        normalização ISO-8601 UTC na fronteira (§10)
  cursor.py       cursor composto de paginação (CONV-019)
  api.py          /api/store — conectar, migrar, desconectar (§22.1)
  migrations/
    README.md
    0001_conversations.sql
    0002_assets.sql
  conversations/
    models.py protocol.py postgres.py filesystem.py api.py
  assets/
    models.py protocol.py imagem.py conteudo.py postgres.py filesystem.py api.py
```

`store/` e não `database/`: com dois backends o pacote não é sobre um banco.
Domínio em subpacote, como o contrato de módulos já mandava — com um arquivo a
mais por domínio porque há dois backends. Domínio futuro (`searchProperties`,
ciclo de vida de ferramentas) é um diretório novo, e nada acima muda.

## 5. Configuração

| Variável | Obrigatória | Default | Regra |
|---|---:|---:|---|
| `DELPHI_DATABASE_URL` | não | ausente | esquema `postgresql://` apenas; ausência seleciona disco |
| `DELPHI_ASSETS_DIR` | não | `assets/` | vale nos **dois** backends |
| `DELPHI_CONVERSATIONS_DIR` | não | `conversations/` | só no backend em disco |
| `DELPHI_ASSET_MAX_BYTES` | não | `10485760` | teto do upload |
| `DELPHI_DATABASE_POOL_MIN` | não | `1` | `0 <= min <= max` |
| `DELPHI_DATABASE_POOL_MAX` | não | `10` | `>= 1` |
| `DELPHI_DATABASE_CONNECT_TIMEOUT_SECONDS` | não | `5` | positivo |
| `DELPHI_DATABASE_STATEMENT_TIMEOUT_MS` | não | `5000` | positivo |
| `DELPHI_DATABASE_MIGRATE_ON_STARTUP` | não | `true` | booleano estrito |
| `DELPHI_TEST_DATABASE_URL` | só integração | ausente | banco exclusivo de testes |

`DELPHI_DATABASE_URL` é a única fonte de verdade. `DATABASE_URL` e
`MORADA_DATABASE_URL` **não** são aliases: três nomes permitem configurações
divergentes, e o sintoma é alguém migrando um banco e consultando outro. A
aplicação lê o ambiente do processo; `.env.example` documenta, mas a fundação
não carrega `.env` automaticamente.

`DELPHI_ASSETS_DIR` vale nos dois backends porque os bytes vivem em disco em
ambos — é o §7 inteiro.

- **DB-CONF-001:** URL ausente produz configuração válida com backend em disco.
- **DB-CONF-002:** URL presente aceita somente `postgresql://`.
- **DB-CONF-003:** número ou booleano inválido levanta `ConfiguracaoInvalida`
  com o nome da variável, nunca seu valor.
- **DB-CONF-004:** `repr`, `str`, log e exceção nunca contêm a senha.
- **DB-CONF-005:** configuração não é enviada ao frontend nem ao SLM.

## 6. Lifecycle e interface

O pool pertence ao processo e é criado uma única vez pelo `lifespan`. Nenhuma
rota, store ou tool cria pool próprio.

Startup, quando há URL:

1. ler e validar `StoreSettings`;
2. criar `AsyncConnectionPool(..., open=False)`, com `dict_row` e limites
   configurados;
3. publicar `connecting` e `await pool.open()`;
4. configurar cada conexão com `autocommit=True`, `dict_row` e
   `statement_timeout`;
5. `SELECT 1`;
6. verificar migrations; se habilitado, publicar `migrating` e aplicar;
7. publicar `ready` só depois de nova verificação completa;
8. em falha, fechar o pool, publicar o estado e **continuar o startup** sem a
   capability.

Sem URL, o runtime instancia os backends em disco e publica `filesystem`.

```python
class StoreRuntime:
    status: StoreStatus
    async def start(self) -> StoreStatus: ...
    async def stop(self) -> None: ...
    def conversations(self) -> ConversationStore | None: ...
    def assets(self) -> AssetStore | None: ...
```

Devolve o `Protocol`, nunca o pool. `None` só nos três estados quebrados —
nunca quando a URL está ausente.

`open=False` é **explícito e obrigatório**, não estilo. Abrir pool assíncrono no
construtor está deprecado no `psycopg_pool`, emite `RuntimeWarning`, e o default
do parâmetro vai virar `False` numa versão futura — o padrão documentado para
ASGI é construir fechado e abrir no `lifespan`. O código do plano de 26/08 usa
`open=True` no construtor, o que era correto para o pool **síncrono** e deixa de
ser ao converter.

- **DB-LIFE-001:** URL ausente nunca impede `uv run delphi` de iniciar.
- **DB-LIFE-002:** pool único por processo, aberto e fechado no `lifespan`.
- **DB-LIFE-003:** falha do banco não derruba rotas independentes.
- **DB-LIFE-004:** startup tem timeout finito e nunca espera indefinidamente.
- **DB-LIFE-005:** migrations não são disparadas no caminho de uma request.
  Falha no startup exige reinício explícito.
- **DB-MOD-001:** nenhum módulo cria ou fecha o pool.
- **DB-MOD-002:** SQL vive no `postgres.py` do domínio, nunca em rota,
  executor, `ToolRegistry` ou orquestrador.
- **DB-MOD-003:** valores externos são sempre parâmetros; nome de coluna,
  tabela e fragmento de SQL nunca vêm do usuário ou do SLM.
- **DB-MOD-004:** referência entre domínios é digest ou ID estável, e só cria
  foreign key quando o ciclo de vida é realmente compartilhado (§16).

`serve()` lê o ambiente e injeta um `StoreRuntime` em `create_app`.
`create_app` não lê o ambiente e não abre conexão na construção síncrona;
`store_runtime=None` significa runtime explicitamente desabilitado, o que
preserva os testes existentes. O objeto fica em `app.state.store_runtime`.

`/api/health` ganha um bloco `store` com `state`, `reason`, `current_version` e
`latest_version` — e nunca host, usuário, senha, nome do banco ou URL mascarada.
A mascarada aparece somente no log local de startup.

## 7. Migrations

Arquivos `NNNN_slug_em_snake_case.sql`, numeração global à aplicação. Toda
migration é UTF-8, forward-only, roda dentro de uma transação, não usa
`CREATE INDEX CONCURRENTLY`, não é editada depois de aplicada, e descreve no
comentário inicial o domínio proprietário e a razão.

```sql
CREATE TABLE IF NOT EXISTS delphi_schema_migrations (
    version     INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    checksum    CHAR(64) NOT NULL,
    applied_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

Checksum é SHA-256 dos bytes exatos. Alterar whitespace de uma migration
aplicada é alteração, e produz `incompatible_schema`. Correção é migration
nova; downgrade é restauração de backup, nunca SQL reverso automático.

Algoritmo: descobrir e ordenar; recusar versão ou nome duplicado antes de
conectar; conexão dedicada; advisory lock de sessão com chave constante; criar a
tabela de registro em transação própria; comparar versão, nome e checksum;
recusar aplicada ausente ou divergente; se `migrate_on_startup=false`, recusar
pendências como `incompatible_schema`; por pendência, abrir transação, executar
e registrar na **mesma** transação; em falha, reverter a atual e parar;
verificar novamente; liberar o lock em `finally`.

- **DB-MIG-001:** duas instâncias migrando não executam a mesma migration duas
  vezes.
- **DB-MIG-002:** migration aplicada e modificada é recusada.
- **DB-MIG-003:** DDL e registro da versão são atômicos.
- **DB-MIG-004:** falha nunca registra a migration como aplicada.
- **DB-MIG-005:** executar sem pendências é no-op.
- **DB-MIG-006:** a migration usa **uma conexão dedicada**, tomada fora do fluxo
  normal, e libera o lock em `finally` nela mesma.

O `DB-MIG-006` tem uma razão que só aparece em produção: advisory lock de sessão
precisa ser liberado **na mesma conexão** que o adquiriu. Um PgBouncer em modo
transação devolve outra conexão a cada transação, e o `pg_advisory_unlock`
executa numa sessão que nunca teve o lock — que fica preso até a conexão morrer,
e a próxima subida pendura sem dizer por quê. É a armadilha documentada do
Flyway. A spec adia pooler externo (§27), mas um usuário de projeto aberto pode
pôr um na frente sem avisar ninguém, então: **conexão dedicada, e o
`.env.example` avisa que pooler em modo transação quebra a migration.**

CLI: `delphi db status` (read-only) e `delphi db migrate` (idempotente, sob o
mesmo lock, código diferente de zero em qualquer divergência). Não existem
`db reset`, `db seed` ou `db drop` — destrutivos ou dependentes de domínio.

---

# Parte II — Conversas

## 8. Schema

`0001_conversations.sql` cria `conversation`, `turn`, `answer` e `tool_call`
como escritas no plano de 26/08: `CHECK (kind IN ('arena','relay'))`,
`TIMESTAMPTZ NOT NULL DEFAULT now()`, `JSONB` em `route`, `timings`,
`arguments` e `result`, `BIGINT GENERATED ALWAYS AS IDENTITY`,
`ON DELETE CASCADE`, `UNIQUE (conversation_id, ordinal)` e
`UNIQUE (turn_id, role)`.

Os índices entram junto e não em passo posterior:

```sql
CREATE INDEX idx_conversation_ativas
  ON conversation (kind, updated_at DESC) WHERE archived_at IS NULL;
CREATE INDEX idx_turn_conversa   ON turn (conversation_id, ordinal);
CREATE INDEX idx_tool_call_tool  ON tool_call (tool);
```

O índice parcial existe porque a consulta da tela é sempre "não arquivadas,
mais recentes primeiro"; um índice cheio carregaria as arquivadas, que a tela
nunca pede.

**`tool_call` fica; a definição de ferramenta não entra.** Uma linha de
`tool_call` registra o que aconteceu numa conversa — é dado de conversa.
Persistir o *schema* de uma ferramenta é outra responsabilidade, e ela está
fora de escopo. Não existe `ToolStore`.

## 9. Contrato

```python
class ConversationStore(Protocol):
    async def criar(self, kind, *, profile=None, agora=None) -> Conversa: ...
    async def obter(self, id) -> Conversa | None: ...
    async def listar(self, *, kind=None, incluir_arquivadas=False,
                     limite=50, desde=None) -> list[Conversa]: ...
    async def renomear(self, id, titulo, *, agora=None) -> None: ...
    async def arquivar(self, id, *, agora=None) -> None: ...
    async def desarquivar(self, id, *, agora=None) -> None: ...
    async def apagar(self, id) -> None: ...
    async def gravar_turno(self, id, *, question, answers, route=None,
                           delivered_by=None, seed=None, agora=None) -> int: ...
    async def turnos(self, id) -> list[TurnoGravado]: ...
    async def historico_entregue(self, id) -> list[dict]: ...
```

`Conversa` carrega `id, kind, created_at, updated_at, title, profile,
archived_at, turns`. `turns` vem da consulta, não de contador guardado —
contador desincroniza e a lista mostraria "3 turnos" numa conversa de 4.
`RespostaGravada` carrega `role, model, text, timings, error, tool_calls,
assets`.

Regras de comportamento, afirmadas uma vez e verificadas nos dois backends:

- **CONV-001:** conversa nova tem `title is None`. A tela mostra a primeira
  pergunta como título provisório e não persiste esse provisório.
- **CONV-002:** `obter` de inexistente devolve `None`, não levanta — ausência é
  resposta, e o endpoint traduz para 404.
- **CONV-003:** a listagem ordena por `updated_at DESC`, não por criação. A
  conversa que se retoma é a que se mexeu por último.
- **CONV-004:** arquivada sai da listagem padrão e volta com
  `incluir_arquivadas=True`.
- **CONV-005:** `renomear` com string vazia ou só espaços **limpa** o título.
  Guardar `""` faria a tela desenhar cabeçalho vazio em vez de cair no
  provisório.
- **CONV-006:** renomear, arquivar ou apagar inexistente levanta `KeyError`.
- **CONV-007:** paginação por cursor, estritamente menor. Offset repetiria e
  sumiria com itens, e nesta tela a inserção acontece enquanto se rola.
- **CONV-019:** o cursor é a **tupla** `(instante, chave)`, comparada
  lexicograficamente — nunca só o instante.

O `CONV-019` foi aprendido caro, e vale registrar por quê. A primeira
implementação paginava só por `updated_at`. A ordenação já desempatava por `id`,
então a *ordem* estava correta — mas o cursor não carregava o desempate. Com
granularidade de um segundo (§10), quatro conversas criadas no mesmo segundo
compartilham o `updated_at`, e pedir a página seguinte com esse instante e filtro
estritamente menor **descartava as quatro**.

Perder item em silêncio é o pior modo de falha de uma listagem: ninguém percebe
que faltou. Aumentar a precisão do relógio não resolveria — só tornaria o
encontro mais raro, e bug raro custa mais que bug frequente.

A forma correta é keyset pagination sobre a mesma tupla que a ordenação usa,
para que cursor e ordem sejam a mesma coisa por construção. No Postgres,
`(a, b) < (%s, %s)` é comparação de linha nativa e usa o índice composto.

- **CONV-020:** o cursor é **opaco** na resposta HTTP. Foi por presumir que ele
  era só o instante que a primeira versão errou; a tela não deve poder repetir
  essa suposição.
- **CONV-021:** cursor malformado é recusado **antes** de qualquer atalho de
  "não há dado". Do contrário a recusa depende de estado: `?since=ontem` daria
  422 num acervo com conversas e 200 vazio num acervo novo.
- **CONV-008:** `kind` separa Arena de Relay; uma tela nunca lista a outra.
- **CONV-009:** `profile` viaja com a conversa. Sem ele, uma promoção futura a
  caso de bateria não sabe contra que rubrica.
- **CONV-010:** arquivar é soft; `apagar` é verbo separado.
- **CONV-011:** um turno grava tudo ou nada. Turno pela metade desenharia na
  tela um modelo que ignorou a mensagem.

## 10. Normalização de tempo

`Conversa.created_at` e `updated_at` são **string ISO-8601 UTC com `Z`**, nos
dois backends, normalizada na fronteira do store.

Isso é decisão, não conserto de estilo. O Postgres devolve `datetime` com
`dict_row`; passar adiante faria os dois backends divergirem no tipo e a suíte
de contrato quebraria só no `pg`. A API serializa para JSON de qualquer forma.

A convenção `agora: str | None = None` fica: `None` deixa o banco carimbar. Em
disco não existe `now()`, então `FsConversationStore` recebe um relógio por
construtor (`Callable[[], str]`, default real). O argumento original era
Postgres-específico — `now()` é o instante de início da transação, e duas
conversas criadas na mesma transação recebem o mesmo carimbo, o que tornaria
"mais recente primeiro" não determinístico. O override serve aos dois, e os
testes sempre passam `agora` explícito.

- **CONV-012:** todo campo de tempo que sai do store é string ISO-8601 com `Z`.

## 11. Backend em disco

```text
conversations/<conv_id>/
  meta.json     id, kind, created_at, updated_at, title, profile, archived_at
  turns.jsonl   um turno por linha, com answers, tool_calls e assets embutidos
```

Append-only no turno; regravação só do `meta.json`, que é pequeno e muda em
renomear e arquivar. `turns` é contagem de linhas. `conv_id` passa pela mesma
guarda de travessia de `run_lookup`.

### 11.1 A atomicidade que o disco não tem de graça

`CONV-011` exige que um turno grave tudo ou nada. No Postgres isso é uma
transação. Em disco são **duas escritas** — `append` no `turns.jsonl` e
regravação do `meta.json` —, e nenhuma transação as une. Falhar entre as duas
deixa o turno gravado com `updated_at` velho, e `CONV-011` seria violado no
backend em disco e não no outro. É exatamente a costura que a crítica ao padrão
repositório prevê: a interface colapsa para a interseção das capacidades, e
transação é a capacidade que só um lado tem.

A solução não é simular transação; é tornar a ordem irrelevante:

- **CONV-015:** o turno é gravado **primeiro**, e o `meta.json` depois. O turno é
  o dado; o `meta.json` é índice derivável.
- **CONV-016:** na leitura, se o último turno for mais novo que
  `meta.updated_at`, o turno ganha. O backend se autocorrige em vez de exigir
  reparo manual, e a janela de falha deixa de produzir estado inconsistente.
- **CONV-017:** `flush` + `fsync` por linha. O contrato do JSONL é "no máximo uma
  linha corrompida", nunca "zero" — e ele só vale se a linha estiver no disco
  antes de a requisição seguir. Sem isso, o buffer do SO perde turnos inteiros
  numa queda.
- **CONV-018:** o leitor tolera linha truncada: registra e segue. Uma linha
  parcial de um processo morto no meio não pode derrubar a leitura da conversa
  inteira — é o modo de falha documentado de quem grava JSONL sem isso.

`meta.json` é reescrito por arquivo temporário e `rename`, nunca no lugar: ele é
lido inteiro, e um `meta.json` truncado perderia título e perfil de uma conversa
cujos turnos estão intactos.

Este backend é `sessions.py` reescrito, não código novo: 37 linhas com um único
call site (`api.py:178`), que regravavam o JSON inteiro a cada turno. Ele
absorve também a Task 7 do plano de Arena/Relay, que criaria um
`relay_store.py` paralelo com a mesma responsabilidade.

**O limite, escrito de propósito:** paginação por cursor no disco lê todos os
`meta.json`, ordena em memória e corta. É O(n) onde o Postgres é indexado. Para
dezenas ou centenas de conversas é irrelevante; para dezenas de milhares não é,
e a saída é configurar o banco — que é o que a variável existe para fazer.

**Fora de escopo:** os arquivos hoje em `sessions/` não migram para o formato
novo. São detritos de exploração, não artefato de estudo. Um
`delphi store import-sessions` é escopo a acrescentar, não lacuna desta spec.

## 12. HTTP e os streams

```text
GET    /api/conversations?kind=&include_archived=&limit=&since=
POST   /api/conversations
GET    /api/conversations/{id}
PATCH  /api/conversations/{id}                    renomear
POST   /api/conversations/{id}/archive
POST   /api/conversations/{id}/unarchive
DELETE /api/conversations/{id}
GET    /api/conversations/{id}/turns
```

`/api/chat` e `/api/relay` gravam o turno **depois** do stream terminar, numa
transação só. Stream interrompido no meio grava o que o modelo produziu com
`error` preenchido na resposta: geração interrompida é dado, mas turno pela
metade não é.

O Relay passa a ler `historico_entregue` do store em vez da memória do
navegador. É isso que faz o limiar retroativo existir: a nota fica gravada em
`turn.route`, e mover o limiar vira `nota < limiar` — sem chamada, sem custo, e
sobre a mesma conversa. Guardar só a decisão obrigaria a gerar de novo, o que
custa dinheiro e muda a resposta, porque o modelo não é determinístico.

- **CONV-013:** o turno é gravado uma vez, ao fim do stream, e nunca
  parcialmente.
- **CONV-014:** `sessions.py` é removido e o call site pede
  `runtime.conversations()`.

---

# Parte III — Ativos

## 13. Por que fora do banco

Postgres tem `BYTEA` e Large Object, e nenhum dos dois responde ao requisito. O
requisito é reprodutibilidade: a rodada N tem de poder provar que mostrou a
mesma imagem que a rodada M. É o mesmo requisito que a impressão digital do
GGUF resolve, e a resposta é a mesma — endereçamento por conteúdo.

| | `BYTEA` | endereçado por conteúdo |
|---|---|---|
| dedupe de foto repetida | não, N cópias | sim, por construção |
| "é a mesma imagem?" | comparar bytes | comparar 64 caracteres |
| listar o catálogo | `SELECT *` puxa MB por engano | lê só metadado |
| `pg_dump` | gigabytes | kilobytes |
| servir com cache | ETag inventado | o SHA **é** o ETag, e `immutable` é verdade |
| mover para S3 | migração de dados | trocar o backend; o digest não muda |

A última linha decide, e ela também é o que faz esta parte funcionar com dois
backends: **o digest não depende de onde os bytes estão.**

## 14. Os bytes têm uma implementação só

Endereçamento por conteúdo *é* filesystem. Então os bytes são idênticos nos dois
backends e `conteudo.py` é compartilhado:

```python
class ArmazemDeBytes:
    def __init__(self, raiz: Path) -> None: ...
    def guardar(self, dados: bytes) -> str: ...   # devolve o sha256
    def caminho(self, sha: str) -> Path: ...
    def ler(self, sha: str) -> bytes: ...
    def existe(self, sha: str) -> bool: ...
```

Layout `assets/sha256/ab/cd/<sha256>`, com os dois primeiros pares de hex como
diretórios para não pôr dezenas de milhares de arquivos num nível só.

- **AST-001:** `guardar` é idempotente — os mesmos bytes produzem o mesmo
  caminho e não duplicam.
- **AST-002:** a escrita é atômica (temporário + `rename`). Sem isso, um upload
  interrompido deixaria arquivo truncado sob um digest que afirma estar
  completo — e um digest que mente é pior que um ausente.
- **AST-003:** `sha` é validado contra `^[0-9a-f]{64}$` antes de virar caminho.
  Esta é uma família de rotas que **escreve**.

A parte perigosa — hash, dedupe, atomicidade, travessia — tem uma
implementação e um teste. A diferença entre os backends é só onde mora a linha
de metadado.

`ArmazemDeBytes` é **síncrono** enquanto `AssetStore` é assíncrono, e isso é
escolha e não descuido: é I/O de arquivo local limitado a
`DELPHI_ASSET_MAX_BYTES`, na ordem de milissegundos, e não uma ida à rede. O
motivo que tornou async obrigatório no resto (§2) não se aplica aqui. Se o teto
subir muito, a saída é `run_in_executor` no `AssetStore`, não espalhar async
pela aritmética de caminho.

## 15. Tipo e dimensão sem dependência

`imagem.py` é puro, sem backend e sem Pillow:

```python
TIPOS_ACEITOS = ("image/jpeg", "image/png")
def tipo_de_midia(dados: bytes) -> str | None: ...
def dimensoes(dados: bytes) -> tuple[int, int] | None: ...
```

Lê a assinatura e o `IHDR` do PNG, e os marcadores `SOF` do JPEG. O
repositório já lê cabeçalho binário à mão em `delphi/gguf.py`, pelo mesmo
motivo, e a restrição de uma dependência só proíbe Pillow.

- **AST-004:** o tipo é decidido pelo **conteúdo**, nunca pelo nome do arquivo
  ou pelo `Content-Type` da request.
- **AST-005:** formato fora de `TIPOS_ACEITOS` é recusado explicitamente.
  Aceitar um formato cuja dimensão não sabemos ler produziria linha com `width`
  nulo, e a tela desenharia buraco onde deveria haver dado.

## 16. Schema e contrato

`0002_assets.sql`:

```sql
CREATE TABLE asset (
  sha256      CHAR(64) PRIMARY KEY,
  media_type  TEXT NOT NULL CHECK (media_type IN ('image/jpeg', 'image/png')),
  bytes       BIGINT  NOT NULL CHECK (bytes > 0),
  width       INTEGER NOT NULL CHECK (width > 0),
  height      INTEGER NOT NULL CHECK (height > 0),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  source      TEXT
);

CREATE TABLE property_media (
  property_id TEXT    NOT NULL,
  ordem       INTEGER NOT NULL CHECK (ordem >= 1),
  tipo        TEXT    NOT NULL,
  categoria   TEXT    NOT NULL,
  asset_sha   CHAR(64) NOT NULL,
  PRIMARY KEY (property_id, ordem)
);

CREATE TABLE answer_asset (
  answer_id BIGINT   NOT NULL REFERENCES answer(id) ON DELETE CASCADE,
  asset_sha CHAR(64) NOT NULL,
  PRIMARY KEY (answer_id, asset_sha)
);
```

**Uma única foreign key, e é deliberado.** `answer_id` cascateia porque
resposta e link têm o mesmo ciclo de vida. `asset_sha` é digest e **não** FK,
nos dois lugares — aplicando `DB-MOD-004`. O digest identifica os bytes para
sempre, onde eles estiverem; uma trilha de auditoria que quebrasse quando
alguém poda a tabela `asset` não é trilha de auditoria. É a mesma razão pela
qual o manifesto guarda `battery_sha256` como string e não como referência.

```python
class AssetStore(Protocol):
    async def guardar(self, dados: bytes, *, source=None, agora=None) -> Ativo: ...
    async def obter(self, sha: str) -> Ativo | None: ...
    async def listar(self, *, limite=100, desde=None) -> list[Ativo]: ...
    async def ler(self, sha: str) -> bytes: ...
    def caminho(self, sha: str) -> Path: ...     # aritmética de caminho, sem I/O
```

`Ativo` carrega `sha256, media_type, bytes, width, height, created_at, source`.
No backend em disco o metadado é um sidecar `<sha256>.json` ao lado dos bytes, e
`answer_asset` não existe como tabela: os digests ficam embutidos na resposta
dentro de `turns.jsonl`. O contrato é o mesmo; a realização difere.

- **AST-006:** `guardar` do mesmo conteúdo duas vezes devolve o mesmo `Ativo` e
  não cria linha nova.
- **AST-007:** upload acima de `DELPHI_ASSET_MAX_BYTES` é recusado antes de ler
  o corpo inteiro.

## 17. O catálogo é um snapshot

```python
class Catalogo(Protocol):
    def midias(self, property_id: str) -> list[dict]: ...
```

Síncrono, e resolvido para um **snapshot em memória** no início da rodada (ou
quando o store fica pronto). `CatalogoEmMemoria` é construído do `tools.json` de
hoje ou lido uma vez do store.

**Divergência deliberada do plano de 26/08.** A Task 9 original faria os mocks
lerem o catálogo direto do banco, o que exigiria tornar `mocks.py` e o executor
de `registry.py` assíncronos — território da Fase E, fora de escopo. O snapshot
é menor e é *mais* correto para o propósito: uma rodada fixa uma visão do
catálogo em vez de ler um que muda no meio da medição. `snapshot` já era o
vocabulário da spec de fundação ao falar de readiness de domínio.

- **AST-008:** `_MEDIA_LINE = "- T: {tipo}, O: {ordem}, C: {categoria};"`
  permanece **byte a byte idêntico**, e há teste afirmando isso. Os modelos
  foram fine-tunados lendo esse formato; trocá-lo mediria a capacidade deles de
  ler um formato novo em vez do efeito do augmentation. Trocar a *fonte* dos
  dados é permitido; trocar o formato não.
- **AST-009:** os mocks recebem um `Catalogo`; eles não alcançam o store nem o
  pool.

## 18. A trilha de auditoria

`gravar_turno` aceita `assets: list[str]` por resposta, e
`RespostaGravada.assets` devolve.

Sem isso, imagem em ferramenta é decoração. A pergunta que a plataforma tem de
responder é *"o modelo escolheu a ordem 3, e a ordem 3 era qual arquivo?"*. Se a
resposta guardar só a ordem, trocar a foto de um imóvel **reescreve
retroativamente** o que toda conversa passada mostrou, e uma rodada que afirmou
"o modelo apresentou a fachada" passa a ser inverificável.

- **AST-010:** o que uma resposta mostrou é gravado por digest, nunca por
  ordem ou caminho.

## 19. HTTP

```text
POST   /api/assets                 corpo CRU; 201 novo, 200 se já existia
GET    /api/assets?limit=&since=
GET    /api/assets/{sha}           metadado
GET    /api/assets/{sha}/bytes     ETag = sha, Cache-Control: immutable
GET    /api/catalog/{property_id}
```

**O upload recebe o corpo cru, e não multipart.** `UploadFile` do FastAPI exige
`python-multipart`, e a única dependência nova permitida já foi gasta no Psycopg.
Corpo cru resolve sem custo — e aqui é melhor: o tipo é decidido pelo conteúdo
(`AST-004`), então o nome de arquivo e o `Content-Type` que o multipart
carregaria nunca foram confiáveis. No navegador,
`fetch(url, {method: "POST", body: file})` envia os bytes crus. O nome original,
quando interessa, vem por `?source=`.

- **AST-012:** o teto é imposto **enquanto** o corpo é lido, num laço que para em
  `teto + 1` bytes, e a resposta é **413**. `await request.body()` bufferizaria o
  corpo inteiro antes de qualquer checagem, e um POST de 2 GB derrubaria o
  processo por memória antes de a validação rodar. `Content-Length` serve de
  atalho e não é confiado: ele vem do cliente.
- **AST-013:** 413 e 422 são estados diferentes. 413 é "grande demais" — o
  conteúdo poderia servir. 422 é "esse conteúdo não serve".

Os cabeçalhos, exatos:

```http
ETag: "<sha256>"
Cache-Control: public, max-age=31536000, immutable
```

`immutable` é verdade aqui, e é o único lugar da aplicação onde é — o conteúdo
sob um digest não pode mudar por definição, então a revalidação no reload é
trabalho puro. As aspas **fazem parte** do valor do `ETag` e voltam idênticas no
`If-None-Match`; omiti-las é o erro comum que faz o cache nunca casar. Não há
`Last-Modified`: em armazenamento endereçado por conteúdo, o mesmo byte
reescrito em máquinas diferentes tem datas diferentes e conteúdo idêntico, e o
digest é o validador forte que não tem esse problema.

- **AST-011:** a rota de bytes responde `304` a `If-None-Match` com o digest.

---

# Parte IV — Superfície

## 20. As telas

Seguindo a convenção do frontend (`features/<nome>/<Nome>Page.tsx`, com
compartilhado em `shared/`, que o teste de dependência verifica):

- `features/conversations/ConversationsPage.tsx` — lista com `kind`, título
  provisório quando `title is None`, renomear, arquivar, apagar, abrir.
- `features/assets/AssetsPage.tsx` — grade, upload, digest visível e copiável,
  dimensões, `source`.
- `features/store/StorePage.tsx` — modo atual, conectar, migrar, desconectar.
  Detalhada no §22.1, porque é a superfície de onboarding e não uma tela de
  domínio.

As duas primeiras, nos três estados quebrados, mostram o estado e **o caminho**
para a tela de Armazenamento. Em `filesystem` não mostram aviso nenhum: é modo
suportado, não degradação.

- **SUP-001:** a senha nunca aparece em tela nenhuma, em estado nenhum.

Sobre o resto da URL, as duas superfícies têm regras diferentes, e a distinção
é deliberada:

| | `/api/health` e as telas de domínio | `/api/store` e a tela de Armazenamento |
|---|---|---|
| senha | nunca | nunca |
| host, porta, usuário, nome do banco | **nunca** | **sim**, na forma mascarada |

`/api/health` é diagnóstico de leitura ampla e devolve só estado e versões. A
tela de Armazenamento é a do operador que acabou de configurar, e esconder dele
*qual* banco está conectado tornaria impossível descobrir o erro mais comum de
todos — ter apontado para o banco errado. Mascarar a senha resolve o risco;
esconder o host só esconde a informação de quem precisa dela.

## 21. O manifesto registra os ativos

`RunManifest` (em `src/delphi/run/schema.py`) ganha um campo, e
`build_manifest` (em `src/delphi/run/provenance.py`) o parâmetro
correspondente:

```python
# schema.py
assets: list[str] = field(default_factory=list)

# provenance.py
def build_manifest(*, ..., assets: list[str] | None = None) -> RunManifest
```

Três detalhes que a implementação precisa acertar, e nenhum é óbvio:

- `to_dict()` e `from_dict()` enumeram campos à mão; os dois precisam da
  entrada nova. Como `from_dict` usa `d.get`, manifesto já escrito continua
  legível sem migração de formato.
- **`assets` não entra em `REQUIRED_FOR_GENERATE` nem em
  `REQUIRED_FOR_JUDGE`.** `_require` trata `[]` como vazio, então incluí-lo
  faria toda rodada sem imagem ser recusada como manifesto incompleto — e
  rodada sem imagem é o caso comum.
- `RunManifest` é `@dataclass` simples, não `frozen`; o campo segue a convenção
  dos que já existem.

Lista de digests, ordenada. **Dado puro** — e isso não é detalhe:
`build_manifest` vive em `src/delphi/run/provenance.py`, dentro do núcleo, que
não pode importar `delphi_app` nem psycopg. Quem coleta os digests do snapshot é
o chamador em `delphi_app`. É o mesmo padrão que `contamination` já usa, tipado
de forma frouxa exatamente para que a dependência útil seja a inversa.

O manifesto já fala digest nativamente — `battery_sha256`, `profile_sha256`,
`chat_template_sha256`, `models[].sha256` — então `assets` entra como irmã e não
como conceito novo.

- **SUP-002:** `src/delphi/` continua livre de `delphi_app`, `psycopg` e
  `psycopg_pool`. Verificado por AST.
- **SUP-003:** a rodada registra os digests que usou, e o relatório pode
  afirmar qual imagem foi mostrada.

## 22. Onboarding do usuário externo

O Delphi é aberto, e o usuário que vai ligar um banco não é quem escreveu o
schema — é alguém preparando teste massivo numa máquina que talvez ele nem
administre. A configuração precisa existir em **três superfícies**, porque
pessoas diferentes chegam por caminhos diferentes.

### 22.1 A tela, e ela é a superfície principal

O README do projeto já registra a lição: o servidor passou a subir com ambiente
incompleto porque *"a tela que ensina a configurar só existe dentro do
servidor"* — a ferramenta exigia o problema resolvido antes de ajudar a
resolvê-lo. Um banco configurável só por variável de ambiente repetiria
exatamente esse erro.

`features/store/StorePage.tsx` mostra o modo atual e conduz a troca:

```text
GET    /api/store               estado, versão atual, versão disponível, URL MASCARADA
POST   /api/store/connection    recebe a URL, testa, conecta
DELETE /api/store/connection    esquece e volta ao modo disco
POST   /api/store/migrate       aplica as pendências
```

**A credencial entra e nunca sai**, seguindo o precedente já implementado em
`credenciais.py` para chaves de API — que registra a razão da mudança e a
metade que não mudou. Guarda em `os.environ` do processo, e opcionalmente em
`~/.delphi/credentials.json` a 0600, fora do repositório de propósito: dentro
dele um `git add -A` distraído publica a senha, e não há como despublicar.

**O que a pessoa salvou pela tela ganha do `export` do shell**, e o `export`
perdido é reportado. Esta versão da spec dizia o contrário — que variável já
presente no ambiente não é sobrescrita, porque quem exportou fez a escolha mais
explícita. Estava errada, e o motivo vale registrar em vez de apagar:
`credenciais.py` já havia invertido essa precedência para chaves de API, com o
argumento de que quem configura pela tela espera que aquilo valha, e que um
`export` esquecido semanas atrás vencendo em silêncio deixa a tela mostrando um
valor fora de uso. O comentário lá diz, em letras: *uma regra de precedência,
não duas.*

Duas regras contrárias na mesma plataforma seria o pior dos mundos — a pessoa
salva na tela, a chave passa a valer e a URL do banco não, e nada explica a
diferença. A spec foi corrigida contra si mesma porque o código já tinha
decidido melhor.

- **SUP-004:** nenhuma rota devolve a senha. `GET /api/store` devolve a URL
  mascarada, o estado e as versões — nunca o valor.
- **SUP-010:** o `export` que a URL salva substituiu é reportado como
  `shadowing`. Inverter a precedência sem isso trocaria um silêncio por outro. É
  sobre **divergência**, não coincidência: quem salvou e depois exportou o mesmo
  valor não precisa de aviso, e avisar ali treinaria a pessoa a ignorar avisos.
- **SUP-005:** a tela **não** executa `docker compose`. Um servidor que roda
  comando de shell a pedido do navegador é outra classe de problema. Ela
  mostra o comando para copiar, e verifica o resultado.

### 22.2 Conectar em execução, e o que isso custa

Conectar pela tela contradiz o `DB-LIFE-005` como escrito, que exige reinício.
A emenda é precisa: **os quatro endpoints acima são ação explícita de operador,
não caminho de request.** Migration continua proibida como efeito colateral de
`/api/chat`, `/api/relay` ou qualquer rota de domínio. É a mesma distinção que
`credenciais.py` já faz.

Trocar de modo em execução tem uma consequência que a tela precisa dizer em voz
alta: **as conversas que estão em disco não migram sozinhas.** Ligar o banco com
40 conversas gravadas deixa as 40 invisíveis — elas continuam lá, intactas, mas
a tela passa a ler do banco.

- **SUP-006:** antes de conectar, a tela conta o que existe no modo disco e
  avisa quantos itens sairão de vista. Trocar em silêncio seria a mesma
  split-brain do `DB-BACK-002`, só que causada pela interface.

A importação é o `delphi store import-sessions` já adiado no §27. Enquanto ele
não existe, o aviso é a contenção honesta.

### 22.3 O README

`.gitignore` já cobre `.env`; faltam `assets/` e `conversations/`.

**O README continua verdadeiro, e isso é ganho da escolha de dois backends.** O
plano de 26/08 previa no §0 que a promessa `uv sync && uv run delphi` "deixa de
ser verdade" e viraria três passos. Com backend em disco ela permanece exata, e
os pré-requisitos passam a ser escritos por caminho:

```text
# Experimentar — nada além do que já era preciso
uv sync && uv run delphi

# Teste massivo — Docker, e o resto a tela conduz
docker compose up -d db
uv run delphi        # e configurar o banco na tela de Armazenamento
```

O caminho por variável de ambiente continua documentado para quem automatiza,
mas deixa de ser o caminho ensinado.

- **SUP-007:** o README nomeia os dois limites conhecidos — a paginação O(n) no
  modo disco e a anotação concorrente — em vez de deixar alguém descobri-los.

### 22.4 As instruções para o agente

Um `AGENTS.md` na raiz, porque em projeto aberto boa parte de quem instala
chega com um agente de código junto, e um agente sem instrução inventa: cria
`docker-compose.yml` novo, tenta `pip install psycopg2`, ou põe a senha num
arquivo versionado.

**Ele é curto de propósito, e isso é achado de pesquisa e não estilo.** Um
estudo de 2026 sobre 138 repositórios reais mediu que arquivo de contexto
gerado por LLM **reduz** a taxa de sucesso do agente e aumenta o custo de
inferência em mais de 20%; escrito por humano rende cerca de +4%, e só quando
mínimo e preciso. Conteúdo duplicado do README mede pior que sua ausência, e
mapa de diretórios não acelera descoberta — agentes navegam sem ele.

Conteúdo, nessa ordem, em **20 a 30 linhas**: os comandos exatos de build e
teste primeiro, porque o agente volta neles durante a tarefa inteira; as
restrições duras de versão, porque sem elas o agente assume a convenção mais
representada no treino — que para Postgres em Python é `psycopg2` síncrono, o
oposto do que esta spec exige; e as fronteiras do que não se toca.

Cinco fatos que só ele pode dar, porque nenhum é inferível do código:

1. a aplicação sobe sem banco, e isso **não é falha a consertar**;
2. `psycopg` 3 assíncrono, nunca `psycopg2`, e o pool abre com `open=False`;
3. tabela se cria por migration numerada, nunca por SQL à mão; correção é
   migration nova e **nunca** editar uma aplicada;
4. teste de integração faz skip sem `DELPHI_TEST_DATABASE_URL`, e esse skip é
   esperado — não é bug a "consertar" removendo o skip;
5. `src/delphi/` não importa `delphi_app` nem `psycopg`, verificado por AST.

- **SUP-008:** `AGENTS.md` cita os requisitos desta spec por identificador em
  vez de reescrevê-los, e não repete o README. Duas fontes de verdade divergem;
  e a medição diz que a duplicação piora o agente em vez de ajudá-lo.

`compose.yaml` sobe PostgreSQL 16 em `localhost:5433` — não `5432`, para não
colidir com instalação local —, cria `delphi` e `delphi_test`, tem healthcheck e
volume nomeado.

**Piso de versão: PostgreSQL 14, e o critério é compatibilidade de schema.** O
`compose.yaml` entrega 16 para quem usa o caminho pronto, mas o Delphi aceita
14. Nada no schema exige 16: o recurso mais novo em uso é
`GENERATED ALWAYS AS IDENTITY`, de 2017 (PG 10); `JSONB`, índice parcial,
`CHECK` e `pg_advisory_lock` são bem mais antigos.

O critério é deliberadamente **o que o schema precisa**, não o que a comunidade
ainda suporta. PG 14 chega a EOL em 12/11/2026 — poucas semanas depois desta
spec —, então justificar o piso por suporte seria justificá-lo com um fato que
expira. E não caberia ao Delphi decidir: ele não distribui o banco, o usuário
distribui; patch de segurança é responsabilidade de quem administra o servidor.
Exigir 16 seria uma barreira sem motivo técnico contra quem tem um Postgres de
laboratório ou de universidade que não administra, e este é um projeto aberto —
o usuário não é quem escreveu o schema.

O piso desce até 14 e não até 10 por prudência de teste: o CI verifica duas
versões, e declarar um piso que ninguém exercita seria declarar o que não se
sabe. Se aparecer usuário com 13, a decisão é medir e baixar — não presumir.

- **SUP-009:** a versão do servidor é verificada na conexão. Abaixo de 14, o
  estado é `unavailable` com a versão encontrada e a exigida — não um erro de
  sintaxe SQL na primeira consulta, que não aponta para a causa.

---

## 23. Segurança

- **DB-SEC-001:** credencial nunca atravessa HTTP, SSE, mensagem do SLM,
  manifesto, exceção pública ou log.
- **DB-SEC-002:** exceções Psycopg são convertidas em categorias sanitizadas na
  borda da capability; `reason` nunca carrega SQL com parâmetros.
- **DB-SEC-003:** SQL usa parâmetros; valor externo nunca é interpolado.
- **DB-SEC-004:** `statement_timeout` limita consulta presa.
- **DB-SEC-005:** `.env`, dumps, volumes, `assets/` e `conversations/`
  permanecem fora do Git.
- **DB-SEC-006:** `.env.example` contém somente credencial local fictícia e diz
  que ela não serve a ambiente compartilhado.
- **DB-SEC-007:** tools nunca recebem conexão, credencial ou capacidade de
  executar SQL arbitrário.
- **DB-SEC-008:** antes de implantação compartilhada, migration e API devem
  usar usuários distintos com privilégio mínimo. Não é exigido na POC local, e
  está nomeado para não ser esquecido.

Observabilidade: log estruturado registra mudança de estado, duração de conexão
e ping, versão antes e depois da migration, nome e duração de cada migration,
tamanho do pool e categoria da falha. Não registra URL completa, SQL com
valores, argumento ou resultado de tool.

## 24. Testes

**Suíte de contrato, parametrizada.** Uma fixture sobre `["pg", "fs"]`; o
parâmetro `pg` faz skip nomeado sem `DELPHI_TEST_DATABASE_URL`. Cobre todo
requisito `CONV-*` e `AST-*` que descreve comportamento observável do store —
cada um escrito uma vez e afirmado duas. Sem Docker você tem metade verde; no
CI, as duas. **Este é o mecanismo que impede os dois backends de divergirem** —
não é cerimônia.

Os testes falam do `Protocol`, nunca de psycopg. Teste acoplado à consulta vira
resistência a otimizar.

**Sem backend nenhum:** `imagem.py` e `conteudo.py`; parsing e recusa de
configuração; mascaramento com e sem senha; discovery, ordenação, duplicata e
checksum de migrations; transições de `StoreStatus`; health sem campo sensível;
app sobe e rotas atuais funcionam sem banco.

**Integração Postgres:** pool abre, entrega e devolve; `statement_timeout`
aplicado; transação confirma no sucesso e reverte na exceção; migration aplica
uma vez e depois é no-op; DDL e versão atômicos; checksum alterado recusado;
migration aplicada ausente recusada; duas instâncias concorrentes não colidem;
falha não deixa alteração parcial; pool fecha no shutdown; banco indisponível
não impede o startup. Cada teste de store roda em transação externa revertida,
com conexão dedicada injetada, para que o commit do código sob teste caia num
savepoint.

**Fronteiras (AST):** `src/delphi/` sem `psycopg`, `psycopg_pool` ou
`delphi_app`; `AsyncConnectionPool` só dentro de `store/`.

`tests/test_sessions.py` é reescrito como parte da suíte de contrato.

## 25. Critérios de aceite

1. `uv run delphi` inicia sem `DELPHI_DATABASE_URL` e reporta `filesystem`;
   Arena, Relay, conversas e ativos funcionam.
2. Com URL válida, um único pool assíncrono abre no `lifespan` e fecha no
   shutdown, e o estado é `ready`.
3. Com URL válida e banco fora, o app sobe, o estado é `unavailable`, a tela diz
   o comando, e **nada** é gravado em disco.
4. URL inválida ou banco offline não expõe credencial em log, HTTP ou exceção.
5. A suíte de contrato passa idêntica nos dois backends.
6. Uma conversa criada, renomeada, arquivada, desarquivada e apagada se comporta
   igual nos dois; a listagem pagina por cursor sem repetir nem sumir com item.
   Inclui o caso que a primeira versão errava: **quatro itens que compartilham o
   mesmo segundo são todos devolvidos** ao paginar de dois em dois.
7. Um turno gravado ao fim de um stream de `/api/relay` é lido de volta com a
   nota em `turn.route`, e o limiar retroativo funciona sem nova chamada.
8. Migrations concorrentes são serializadas pelo advisory lock; migration
   modificada é detectada por checksum; migration falha é revertida e não
   registrada.
9. `delphi db status` distingue os sete estados; `delphi db migrate` é
   idempotente.
10. O mesmo arquivo enviado duas vezes produz um digest, um caminho e uma linha.
11. `_MEDIA_LINE` é byte a byte idêntico ao de hoje, afirmado por teste.
12. Uma resposta que mostrou imagens é lida de volta com os digests, e o
    `manifest.json` da rodada os registra.
13. `src/delphi/` permanece livre de dependência de banco, verificado por AST.
14. CI executa a suíte de integração contra PostgreSQL real, na versão do piso
    (14) e na do `compose.yaml` (16). Testar só a mais nova deixaria o piso
    declarado sem verificação, e ele existe justamente para o usuário externo.
15. Partindo de um clone limpo e sem variável de ambiente nenhuma, é possível
    sair do modo disco e chegar a `ready` **usando apenas a tela** — subir o
    Postgres pelo comando que ela mostra, colar a URL, e ver a estrutura ser
    criada.
16. Nenhuma resposta HTTP contém a senha, em nenhum dos sete estados. Afirmado
    por teste, estendendo `test_no_credential_ever_crosses_the_api`.
17. Conectar um banco com conversas gravadas em disco avisa quantas sairão de
    vista antes de trocar.
18. Um Postgres 13 é recusado com a versão encontrada e a exigida, não com erro
    de sintaxe SQL.
19. Os 848 testes anteriores permanecem verdes.

## 26. Riscos

| Risco | Contenção |
|---|---|
| dois backends divergirem | suíte de contrato parametrizada; propriedade escrita uma vez, afirmada duas |
| split-brain de dados | backend escolhido por configuração, nunca por saúde (`DB-BACK-002`) |
| runner de migration próprio | escopo pequeno, checksum, lock, transação e teste de concorrência obrigatórios |
| editar migration aplicada | checksum bloqueia a capability; correção é migration nova |
| digest mentir sobre bytes truncados | escrita atômica (`AST-002`) |
| async arrastar para o executor de tool | catálogo é snapshot síncrono (§17) |
| Docker virar requisito implícito | backend em disco é primeira classe, e os dois fluxos são testados |
| paginação em disco não escalar | limite nomeado no README; a saída é configurar o banco |
| conversas sumirem ao ligar o banco | a tela conta e avisa antes de trocar (`SUP-006`) |
| senha vazar pela tela de configuração | entra e nunca sai, no precedente de `credenciais.py`; teste de não vazamento estendido |
| usuário externo barrado por versão | piso em 14, verificado na conexão com mensagem que diz a versão (`SUP-009`) |
| agente de quem instala inventar setup | `AGENTS.md` na raiz, citando requisitos por identificador (`SUP-008`) |

## 27. Adiado deliberadamente

Não são lacunas: promover conversa a caso de bateria; `delphi assets`;
`db seed` e `db reset`; export e import do estudo inteiro; ciclo de vida de
ferramentas (criar, executar seco, versionar, exportar pacote);
`searchProperties` e catálogo de imóveis; migração dos `sessions/*.json`
antigos; backup e retenção; pooler externo; réplica de leitura; autenticação e
tenancy; object storage.

Cada um entra quando uma necessidade concreta definir seus requisitos e
critérios de aceite.
