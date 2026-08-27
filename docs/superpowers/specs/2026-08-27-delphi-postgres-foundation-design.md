# Spec — Fundação PostgreSQL modular do Delphi

**Status:** proposta para revisão

**Escopo:** infraestrutura compartilhada de PostgreSQL, sem tabelas de domínio

**Plano-base:** `docs/superpowers/plans/2026-08-26-armazenamento-de-conversas-e-ativos.md`

**Spec de domínio já existente:** `docs/superpowers/specs/2026-08-26-morada-postgres-tool-calling-design.md`

## 1. Objetivo

Criar uma fundação PostgreSQL única, assíncrona e opcional para o Delphi. Ela
deve oferecer configuração, pool, lifecycle, migrations, diagnóstico, testes e
contratos de extensão que possam ser reutilizados por catálogo de imóveis,
conversas, ativos e futuras tools sem acoplar esses domínios entre si.

A fundação não transforma PostgreSQL em requisito para abrir o Delphi. Sem uma
URL configurada, ou quando o banco estiver indisponível, a aplicação continua
subindo e preserva tudo que não depende de banco. Cada capability dependente de
PostgreSQL fica indisponível de forma explícita e não é anunciada ao modelo.

## 2. Origem e autoridade

Esta spec extrai e revisa a infraestrutura transversal do plano-base. São
preservadas as decisões que continuam adequadas:

- PostgreSQL como único banco relacional suportado;
- SQL explícito e parametrizado;
- pool único por processo;
- migrations numeradas e executadas sob advisory lock;
- testes de integração contra PostgreSQL real;
- senha ausente de logs, erros, HTTP e mensagens do SLM;
- nenhuma dependência de banco dentro de `src/delphi/`.

Esta spec substitui as decisões de fundação do plano-base quando houver
divergência. Ela não substitui specs de domínio. Em particular, o contrato e o
schema de `searchProperties` continuam pertencendo à spec Morada citada no
cabeçalho.

## 3. Escopo

### 3.1 Incluído

- stack e dependências do acesso PostgreSQL;
- variáveis de ambiente e sua validação;
- abertura e encerramento assíncronos do pool;
- estados operacionais da integração;
- migration runner forward-only com checksum e advisory lock;
- comandos de status e migration;
- convenções para migrations e repositories de domínio;
- health report sanitizado;
- Compose opcional para desenvolvimento e CI;
- testes unitários, de integração e de fronteira arquitetural;
- requisitos de segurança e observabilidade da fundação.

### 3.2 Fora do escopo

- tabelas de catálogo, imóveis ou snapshots;
- persistência de conversas, turnos, respostas ou tool calls;
- ativos, imagens, catálogos de mídia ou object storage;
- persistência e versionamento das definições de tools;
- implementação de qualquer executor de tool;
- autenticação, autorização, PII, backup e retenção;
- ORM, SQLAlchemy, Alembic, Redis, vetores ou múltiplos bancos;
- substituição imediata de `SessionStore` ou `ToolRegistry`;
- migrations reversíveis ou downgrade automático.

Cada item de domínio exige spec e plano próprios. A primeira consumidora
prevista é a POC `searchProperties`.

## 4. Restrições do repositório

- Python 3.12+.
- O servidor FastAPI, o runtime Ollama e o orquestrador já operam de forma
  assíncrona; operações de banco no caminho HTTP e de tool calling também devem
  ser assíncronas.
- `src/delphi/` é o núcleo reutilizável e não pode importar `delphi_app`,
  Psycopg, FastAPI ou outra infraestrutura da aplicação.
- `models.yaml` continua contendo somente modelos e parâmetros de geração.
- A aplicação deve continuar iniciando quando modelos, Ollama ou PostgreSQL não
  estiverem prontos; indisponibilidade é estado observável, não falha global de
  bootstrap.
- Testes comuns não acessam rede, GPU nem relógio real. Testes de integração
  PostgreSQL constituem exceção nomeada e isolada.
- Docker é conveniência de desenvolvimento e CI, não requisito da aplicação.

## 5. Stack canônica

| Componente | Escolha | Responsabilidade |
|---|---|---|
| Banco | PostgreSQL 16+ | armazenamento relacional e transacional |
| Driver | Psycopg 3 | protocolo PostgreSQL assíncrono e adaptação de tipos |
| Pool | `psycopg_pool.AsyncConnectionPool` | reuso e limite de conexões |
| Validação | Pydantic v2 e tipos Python | configuração e contratos das bordas |
| API | FastAPI | lifecycle e exposição de diagnóstico |
| Migrations | SQL forward-only + runner do Delphi | evolução explícita e auditável do schema |
| Desenvolvimento | Docker Compose opcional | PostgreSQL local reproduzível |

A stack acrescenta uma única entrada ao `pyproject.toml`:

```toml
"psycopg[binary,pool]>=3.2,<4"
```

O extra `binary` evita exigir toolchain e `pg_config` na máquina local. O extra
`pool` instala o pacote separado `psycopg_pool` usado pelo pool assíncrono; a
entrada é única, mas os dois pacotes instalados são dependências reais.

SQLAlchemy e Alembic não entram. O projeto aceita o custo controlado de um
runner pequeno porque suporta um único dialeto, exige SQL legível e já usa
repositories como fronteira do domínio.

## 6. Estrutura de arquivos

```text
compose.yaml
compose-init/
  01-create-test-database.sql
.env.example

src/delphi_app/database/
  __init__.py
  settings.py            configuração opcional e URL mascarada
  status.py              estados e diagnóstico sanitizado
  pool.py                Database e AsyncConnectionPool
  migrations.py          discovery, checksum, lock e aplicação
  runtime.py             startup e shutdown da capability
  migrations/
    README.md             contrato de autoria das migrations de domínio

tests/database/
  test_settings.py
  test_status.py
  test_pool.py
  test_migrations.py
  test_runtime.py

tests/integration/database/
  test_pool_postgres.py
  test_migrations_postgres.py
  test_runtime_postgres.py
```

`database/` contém somente infraestrutura. Módulos de domínio mantêm seus
modelos, repositories e executores em pacotes próprios, mas registram suas
migrations no diretório global ordenado.

## 7. Configuração

### 7.1 Variáveis

| Variável | Obrigatória | Default | Regra |
|---|---:|---:|---|
| `DELPHI_DATABASE_URL` | não | ausente | URL `postgresql://`; ausência desabilita a capability |
| `DELPHI_DATABASE_POOL_MIN` | não | `1` | inteiro entre 0 e o máximo |
| `DELPHI_DATABASE_POOL_MAX` | não | `10` | inteiro positivo |
| `DELPHI_DATABASE_CONNECT_TIMEOUT_SECONDS` | não | `5` | número positivo |
| `DELPHI_DATABASE_STATEMENT_TIMEOUT_MS` | não | `5000` | inteiro positivo |
| `DELPHI_DATABASE_MIGRATE_ON_STARTUP` | não | `true` | booleano estrito |
| `DELPHI_TEST_DATABASE_URL` | somente testes de integração | ausente | banco exclusivo de testes |

`DELPHI_DATABASE_URL` é a única fonte de verdade. Ela não entra em
`models.yaml`, argumentos HTTP, perfil de estudo nem schema de tools.
`DATABASE_URL` e `MORADA_DATABASE_URL` não são aliases implícitos: aceitar três
nomes permitiria configurações divergentes. Uma eventual migração de nome deve
ser explícita e temporária em plano próprio.

A aplicação lê o ambiente do processo. `.env.example` documenta as variáveis,
mas a fundação não adiciona carregamento automático de `.env`.

### 7.2 Contrato de `DatabaseSettings`

```python
@dataclass(frozen=True)
class DatabaseSettings:
    url: str | None
    pool_min: int = 1
    pool_max: int = 10
    connect_timeout_seconds: float = 5.0
    statement_timeout_ms: int = 5000
    migrate_on_startup: bool = True

    @classmethod
    def from_env(cls, environment: Mapping[str, str]) -> DatabaseSettings: ...

    @property
    def enabled(self) -> bool: ...

    @property
    def masked_url(self) -> str | None: ...
```

Requisitos:

- **DB-CONF-001:** URL ausente produz configuração válida com `enabled=False`.
- **DB-CONF-002:** URL presente aceita somente o esquema `postgresql://`.
- **DB-CONF-003:** números e booleanos inválidos produzem
  `DatabaseConfigurationError` com o nome da variável, nunca seu valor secreto.
- **DB-CONF-004:** `0 <= pool_min <= pool_max` e `pool_max >= 1`.
- **DB-CONF-005:** `repr`, `str`, logs e exceções nunca contêm a senha.
- **DB-CONF-006:** configuração não é enviada ao frontend ou ao SLM.

## 8. Modelo operacional

### 8.1 Estados

```python
DatabaseState = Literal[
    "disabled",
    "connecting",
    "migrating",
    "ready",
    "unavailable",
    "migration_failed",
    "incompatible_schema",
]

@dataclass(frozen=True)
class DatabaseStatus:
    state: DatabaseState
    reason: str | None = None
    current_version: int | None = None
    latest_version: int | None = None
```

Semântica:

- `disabled`: URL ausente;
- `connecting`: pool em abertura e conexão ainda não confirmada;
- `migrating`: lock adquirido e migrations em execução;
- `ready`: conexão válida e nenhuma migration pendente ou divergente;
- `unavailable`: configuração válida, mas conexão/ping falhou;
- `migration_failed`: uma migration nova falhou e foi revertida;
- `incompatible_schema`: migration aplicada foi alterada, está ausente ou há
  migrations pendentes enquanto execução automática está desligada.

`reason` é acionável e sanitizado. Não inclui URL completa, senha, SQL com
parâmetros, argumentos de tool ou resultados de modelo.

### 8.2 Lifecycle FastAPI

O pool pertence ao processo e é criado uma única vez pelo `lifespan` do
FastAPI. Nenhuma rota, repository ou tool cria pool próprio.

Fluxo de startup:

1. ler e validar `DatabaseSettings`;
2. se a URL estiver ausente, publicar `disabled` e continuar;
3. criar `AsyncConnectionPool` fechado, com `dict_row` e limites configurados;
4. publicar `connecting` e abrir o pool explicitamente;
5. configurar cada conexão com `autocommit=True`, `dict_row` e
   `statement_timeout`;
6. executar `SELECT 1`;
7. verificar migrations;
8. se habilitado, publicar `migrating` e aplicar pendências;
9. publicar `ready` somente depois de nova verificação completa;
10. em falha, fechar o pool, publicar o estado correspondente e continuar o
    startup sem capabilities de banco.

Fluxo de shutdown:

1. impedir novas aquisições;
2. aguardar devolução das conexões dentro do timeout do pool;
3. fechar o pool;
4. manter o último status apenas para logging de encerramento.

Requisitos:

- **DB-LIFE-001:** URL ausente nunca impede `uv run delphi` de iniciar.
- **DB-LIFE-002:** pool é único por processo e aberto/fechado no `lifespan`.
- **DB-LIFE-003:** falha do banco não derruba rotas independentes.
- **DB-LIFE-004:** nenhum módulo recebe `Database` antes do estado `ready`.
- **DB-LIFE-005:** depois de alcançar `ready`, a reconexão automática do pool
  pode recuperar conexões transitórias, mas o runtime não executa migrations
  novamente durante requests. Falha no startup exige reinício explícito.
- **DB-LIFE-006:** startup tem timeout finito e nunca espera indefinidamente por
  PostgreSQL.

### 8.3 Interface da fundação

```python
class Database:
    status: DatabaseStatus

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[AsyncConnection]: ...

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncConnection]: ...

    async def ping(self) -> None: ...

    async def close(self) -> None: ...


class DatabaseRuntime:
    status: DatabaseStatus
    database: Database | None

    async def start(self) -> DatabaseStatus: ...
    async def stop(self) -> None: ...
    def ready_database(self) -> Database | None: ...
```

O pool usa `autocommit=True`. `transaction()` abre uma transação explícita, faz
commit somente na saída normal e rollback para qualquer exceção.
`connection()` serve operações isoladas sem deixar transação implícita aberta.
Conexões sempre retornam ao pool.

## 9. Migrations

### 9.1 Formato

Arquivos seguem:

```text
NNNN_slug_em_snake_case.sql
```

Exemplos futuros:

```text
0001_catalog_snapshots.sql
0002_catalog_properties.sql
0003_conversations.sql
```

O número é global para a aplicação, não reinicia por módulo. Conflitos entre
branches são resolvidos renumerando a migration ainda não publicada.

Toda migration:

- é UTF-8;
- contém SQL PostgreSQL explícito;
- é forward-only;
- executa dentro de uma transação;
- não usa `CREATE INDEX CONCURRENTLY`;
- não é editada depois de aplicada em qualquer ambiente compartilhado;
- descreve no comentário inicial o domínio proprietário e a razão da mudança.

Correções são migrations novas. Downgrade é restauração de backup ou plano
operacional específico, nunca execução automática de SQL reverso.

### 9.2 Registro

O runner cria e administra exclusivamente:

```sql
CREATE TABLE IF NOT EXISTS delphi_schema_migrations (
    version     INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    checksum    CHAR(64) NOT NULL,
    applied_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

O checksum é SHA-256 dos bytes exatos do arquivo. Alterar whitespace de uma
migration aplicada é alteração e deve produzir `incompatible_schema`.

### 9.3 Algoritmo

1. descobrir arquivos válidos e ordenar por versão;
2. recusar versões ou nomes duplicados antes de conectar;
3. adquirir uma conexão dedicada;
4. adquirir um advisory lock de sessão com chave constante do Delphi;
5. criar `delphi_schema_migrations` se necessário, em transação própria;
6. comparar versões, nomes e checksums locais com os registrados;
7. recusar migration aplicada ausente ou com checksum diferente;
8. se `migrate_on_startup=false`, recusar pendências como
   `incompatible_schema`;
9. para cada pendência, abrir transação, executar o arquivo e registrar sua
   versão na mesma transação;
10. em falha, reverter a migration atual e parar; migrations anteriores
    confirmadas permanecem aplicadas;
11. verificar novamente o estado completo;
12. liberar o advisory lock em `finally` e devolver a conexão.

Requisitos:

- **DB-MIG-001:** duas instâncias migrando simultaneamente não executam a mesma
  migration duas vezes.
- **DB-MIG-002:** migration aplicada e modificada é recusada.
- **DB-MIG-003:** DDL e registro da versão são atômicos.
- **DB-MIG-004:** falha nunca registra a migration como aplicada.
- **DB-MIG-005:** executar novamente sem pendências é no-op.
- **DB-MIG-006:** SQL de domínio não vive no código do runner.
- **DB-MIG-007:** migrations não são disparadas no caminho de uma request ou
  tool call.

## 10. Contrato para módulos

Cada domínio define sua própria fronteira:

```text
src/delphi_app/<domain>/
  models.py
  protocol.py
  postgres.py
```

- `models.py` contém tipos de domínio sem Psycopg.
- `protocol.py` define o repository consumido por serviços/executores.
- `postgres.py` implementa o protocolo e é a única unidade do domínio que
  conhece nomes de tabelas e SQL.
- A implementação PostgreSQL recebe `Database` por construtor.
- Serviços e executores recebem o protocolo do repository, não `Database`.
- O módulo acrescenta uma migration global e testes de integração próprios.

Exemplo:

```python
class CatalogRepository(Protocol):
    async def search(self, query: CatalogQuery) -> CatalogPage: ...


class PgCatalogRepository:
    def __init__(self, database: Database) -> None: ...
```

Requisitos:

- **DB-MOD-001:** nenhum módulo cria ou fecha o pool.
- **DB-MOD-002:** SQL permanece no repository PostgreSQL, nunca em
  `ToolRegistry`, executor, rota ou orquestrador.
- **DB-MOD-003:** entrada externa é validada antes de alcançar o repository.
- **DB-MOD-004:** valores externos são sempre parâmetros; nomes de coluna,
  tabela e fragmentos SQL não vêm do usuário ou do SLM.
- **DB-MOD-005:** módulo indisponível não anuncia sua tool/capability.
- **DB-MOD-006:** mocks existentes continuam operando sem PostgreSQL.
- **DB-MOD-007:** uma tool com banco possui executor próprio e assíncrono; o
  `ToolExecutionRouter` escolhe entre executor real e fallback mockado.
- **DB-MOD-008:** referências entre domínios usam IDs estáveis ou digests e só
  criam foreign key quando os ciclos de vida são realmente compartilhados.

Não existe `ToolStore` universal responsável por executar tools. Persistir a
definição de uma tool e executar sua regra são responsabilidades distintas.

## 11. Integração com a aplicação atual

### 11.1 `create_app`

`serve()` lê o ambiente, constrói `DatabaseSettings` e injeta um
`DatabaseRuntime` em `create_app`. `create_app` não lê o ambiente e não abre
conexão durante sua construção síncrona. Para preservar os testes existentes,
`database_runtime=None` significa runtime explicitamente desabilitado. O
lifecycle efetivo ocorre no `lifespan`.

O objeto fica em `app.state.database_runtime`. Routers de domínio recebem
dependências por factory; não procuram globais nem releem o ambiente.

### 11.2 Health

`GET /api/health` mantém os campos atuais e acrescenta:

```json
{
  "database": {
    "state": "disabled",
    "reason": "DELPHI_DATABASE_URL is not configured",
    "current_version": null,
    "latest_version": null
  }
}
```

O endpoint nunca inclui host, usuário, senha, database name ou URL mascarada.
A URL mascarada pode aparecer somente no log local de startup.

### 11.3 Tools

`ToolRegistry` continua responsável por definição, schema, toggle e mocks. A
fundação apenas permite que specs de domínio introduzam um
`ToolExecutionRouter` assíncrono. A disponibilidade de uma tool real depende de:

1. `DatabaseState == "ready"`;
2. repository do domínio inicializado;
3. healthcheck específico do domínio aprovado, como existência de snapshot
   ativa.

O banco pronto não implica automaticamente que qualquer tool esteja pronta.

### 11.4 Compatibilidade

- `SessionStore` permanece no filesystem até uma spec de conversas substituí-lo.
- `tools.json` e ferramentas de perfil permanecem intactos.
- runs e anotações continuam em diretórios autossuficientes.
- `models.yaml`, bootstrap do Ollama e frontend continuam funcionando sem banco.
- nenhuma rota atual passa a exigir PostgreSQL pela introdução da fundação.

## 12. Operação

### 12.1 CLI

A fundação acrescenta somente:

```text
delphi db status
delphi db migrate
```

`status` é read-only e informa estado, versão atual, versão local mais recente e
quantidade de pendências. `migrate` exige URL configurada, aplica migrations
sob o mesmo lock do startup e retorna código diferente de zero em qualquer
divergência ou falha.

Não existem `db reset`, `db seed` ou `db drop` na fundação. Esses comandos são
destrutivos ou dependem de domínio e exigem decisões próprias.

### 12.2 Compose opcional

`compose.yaml` sobe PostgreSQL 16 em `localhost:5433` para evitar colisão comum
com instalações locais em `5432`. Ele cria bancos separados `delphi` e
`delphi_test`, possui healthcheck e usa volume nomeado.

Fluxo local com banco:

```powershell
docker compose up -d db
$env:DELPHI_DATABASE_URL = "postgresql://delphi:delphi@localhost:5433/delphi"
$env:DELPHI_TEST_DATABASE_URL = "postgresql://delphi:delphi@localhost:5433/delphi_test"
uv run delphi db migrate
uv run delphi
```

Fluxo local sem banco permanece:

```powershell
uv run delphi
```

PostgreSQL local, WSL, container e serviço gerenciado são equivalentes para a
aplicação desde que forneçam uma URL compatível e PostgreSQL 16+.

## 13. Segurança

- **DB-SEC-001:** credenciais nunca atravessam HTTP, SSE, mensagens do SLM,
  manifestos, exceções públicas ou logs.
- **DB-SEC-002:** exceções Psycopg são convertidas em categorias sanitizadas na
  borda da capability.
- **DB-SEC-003:** SQL usa parâmetros; valores externos nunca são interpolados.
- **DB-SEC-004:** `statement_timeout` limita consultas presas.
- **DB-SEC-005:** `.env`, dumps, volumes e credenciais permanecem fora do Git.
- **DB-SEC-006:** `.env.example` contém apenas credenciais locais fictícias e
  explica que não são adequadas a ambiente compartilhado.
- **DB-SEC-007:** antes de implantação compartilhada, migration/import e API
  devem usar usuários distintos e privilégio mínimo; isso não é exigido na POC
  local.
- **DB-SEC-008:** tools nunca recebem conexão, credencial ou capacidade de
  executar SQL arbitrário.

## 14. Observabilidade

Logs estruturados registram:

- mudança de estado do banco;
- duração de conexão e ping;
- versão antes e depois da migration;
- nome, versão e duração de cada migration;
- tamanho configurado do pool;
- categoria da falha.

Logs não registram URL completa, SQL com valores, argumentos ou resultados de
tools. Métricas de consulta pertencem ao módulo de domínio; a fundação oferece
somente o contexto comum de conexão e transação.

## 15. Testes

### 15.1 Unitários sem PostgreSQL

- URL ausente produz `disabled`;
- parsing de todos os defaults e overrides;
- recusa de URL, booleano, timeout e limites inválidos;
- mascaramento com e sem usuário/senha;
- discovery e ordenação de migrations;
- recusa de número/nome duplicado;
- checksum determinístico;
- transições válidas de `DatabaseStatus`;
- health report sem campos sensíveis;
- app inicia e rotas atuais funcionam com banco desabilitado.

### 15.2 Integração PostgreSQL

Os testes usam exclusivamente `DELPHI_TEST_DATABASE_URL`. Se ausente, são
marcados como skip com razão e comando de configuração. CI sempre fornece a
variável, portanto skip de integração no CI é falha de configuração do job.

Cobertura obrigatória:

- pool abre, entrega e devolve conexões;
- `statement_timeout` foi aplicado;
- transação confirma no sucesso e reverte na exceção;
- migration aplica uma vez e depois é no-op;
- DDL e registro da versão são atômicos;
- checksum alterado é recusado;
- migration ausente é recusada;
- duas instâncias concorrentes não colidem;
- migration falha sem deixar alteração parcial;
- pool fecha no shutdown;
- banco indisponível não impede startup da aplicação;
- banco pronto publica `ready` e versões corretas.

Cada teste de repository de domínio roda em transação externa revertida. A
fixture injeta uma conexão dedicada na implementação de teste para que commits
do código sob teste ocorram em savepoints, sem vazar estado entre casos.

### 15.3 Fronteiras

Um teste AST estende a proteção existente e recusa imports de `psycopg` ou
`psycopg_pool` dentro de `src/delphi/`. Outro teste recusa criação de
`AsyncConnectionPool` fora de `src/delphi_app/database/`.

## 16. Critérios de aceite

A fundação está aceita quando:

1. `uv run delphi` inicia sem `DELPHI_DATABASE_URL` e reporta banco
   `disabled`;
2. todas as rotas existentes continuam funcionais sem PostgreSQL;
3. com URL válida, um único pool assíncrono é aberto no lifespan e fechado no
   shutdown;
4. URL inválida ou banco offline não expõe credencial nem derruba a aplicação;
5. migrations concorrentes são serializadas pelo advisory lock;
6. migration modificada depois de aplicada é detectada por checksum;
7. migration falha é revertida e não registrada;
8. `delphi db status` distingue desabilitado, indisponível, pendente,
   incompatível e pronto;
9. `delphi db migrate` é idempotente;
10. CI executa os testes de integração contra PostgreSQL 16 real;
11. `src/delphi/` permanece livre de dependências de banco;
12. um módulo demonstrativo consegue receber `Database`, implementar um
    repository assíncrono e ser omitido quando o banco não está pronto;
13. nenhuma tabela de domínio é criada pela fundação;
14. a suíte anterior permanece verde.

## 17. Ordem de adoção

1. implementar esta fundação sem migrar dados existentes;
2. adaptar a spec `searchProperties` para consumir `Database` e
   `DELPHI_DATABASE_URL`, preservando seu schema e contrato funcional;
3. implementar catálogo e a primeira tool real;
4. escrever specs independentes para conversas, ativos e ciclo de vida de
   ferramentas;
5. decompor o plano-base em planos menores derivados dessas specs.

Essa ordem produz uma fundação testável sem tornar o banco obrigatório e sem
adiantar tabelas cuja semântica ainda pertence a decisões de domínio.

## 18. Riscos e decisões de contenção

| Risco | Decisão |
|---|---|
| manter runner próprio | escopo pequeno, checksum, lock, transação e testes de concorrência obrigatórios |
| editar migration aplicada | checksum bloqueia startup da capability; correção é migration nova |
| banco offline atrasar o servidor | timeout finito e falha isolada no `DatabaseRuntime` |
| cada tool abrir seu pool | teste de fronteira e injeção obrigatória do `Database` |
| banco pronto mas domínio vazio | readiness de domínio separada da readiness da fundação |
| Docker virar requisito implícito | fluxos com e sem Compose documentados e testados |
| credencial aparecer em diagnóstico | status sanitizado e testes independentes de não vazamento |
| plano monolítico voltar a misturar domínios | specs e planos separados por capability |

## 19. Decisões deliberadamente adiadas

Não são lacunas desta spec:

- schema de cada domínio;
- política de backup e restauração;
- pooler externo;
- réplica de leitura;
- execução de migrations não transacionais;
- autenticação e tenancy;
- object storage;
- retenção e anonimização de conversas.

Esses itens só entram quando uma necessidade concreta definir seus requisitos e
critérios de aceite.
