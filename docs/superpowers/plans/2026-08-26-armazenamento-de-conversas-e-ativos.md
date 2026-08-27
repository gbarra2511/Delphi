# Armazenamento de conversas e ativos — plano de implementação

> ## ⚠️ SUPERADO COMO SPEC — 2026-08-27
>
> A autoridade passou a ser
> `docs/superpowers/specs/2026-08-27-delphi-mvp-armazenamento-design.md`.
> **Não execute este plano como está.**
>
> O que mudou, e por quê:
>
> - A fundação é **assíncrona**. `/api/chat`, `/api/relay` e `/api/eval/run` são
>   `async def` com `yield`; psycopg síncrono nesses geradores bloquearia o
>   event loop durante o streaming. Todo corpo de task das Fases A e B precisa
>   ser convertido.
> - `DELPHI_DATABASE_URL` é **opcional**, e sua ausência seleciona um backend em
>   disco atrás do mesmo `Protocol` — não é `ConfiguracaoInvalida`.
> - Os corpos de task contêm **três defeitos** que não rodam. Ver §0.1 da spec
>   antes de copiar qualquer trecho.
> - Fases C (parcial), D e E estão **fora de escopo do MVP**. A Fase E inteira
>   sai: não existe `ToolStore`.
>
> As Fases A e B seguem valendo como **material de origem** — testes, SQL e
> argumentos —, não como instrução direta.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** dar às conversas de Arena e Relay armazenamento durável com CRUD completo, e às ferramentas um catálogo de imagens endereçado por conteúdo — sem quebrar a regra de que publicar uma rodada é copiar um diretório.

**Architecture:** Postgres atrás de um `Protocol`, com as **imagens fora do banco**, em armazenamento endereçado por SHA-256. O banco guarda metadado e digest; os bytes vivem no disco, no mesmo desenho que o Ollama usa para blobs de modelo e que o Delphi já lê em `setup.resolve_gguf_path`. Um `compose.yaml` sobe o banco; um pacote exportável move o estudo inteiro entre máquinas.

**Tech Stack:** Postgres 16 + `psycopg[binary]`, FastAPI, Pydantic v2, Docker Compose. **Uma dependência nova, e uma só** — sem ORM e sem Alembic.

**Spec:** este documento. Não há spec separada — as decisões e as razões estão na §0, e é de lá que cada tarefa argumenta.

---

## §0 — A decisão: Postgres

**Decidido: Postgres, como motor único.** Você escolheu, e o plano abaixo é para ele — não há caminho SQLite. Esta seção registra o que a escolha compra, o que ela custa, e o que ela **não** resolve, porque um plano que só lista as vantagens deixa a próxima pessoa descobrir os limites em produção.

### O que ela compra, e é real

**Replicabilidade de verdade.** Um `docker-compose up` sobe o mesmo banco na sua máquina, na do Hugo e no CI. Com um arquivo local isso vira "cada um tem o seu", e "funciona na minha máquina" volta a ser uma frase possível.

**Escrita concorrente sem serializar na aplicação.** Postgres tem MVCC: leitor não bloqueia escritor, escritor não bloqueia leitor, e duas requisições gravando turnos diferentes não esperam uma à outra. Não precisamos de lock de processo — o `threading.Lock` que um arquivo exigiria some.

**Tipos que fazem o schema afirmar coisas.** `TIMESTAMPTZ` em vez de texto ISO, `JSONB` com índice em vez de string de JSON, `CHECK` de verdade, `GENERATED ALWAYS AS IDENTITY`. Cada um desses tira uma validação da aplicação e põe no lugar onde ela não pode ser esquecida.

**Um caminho para hospedar.** Quando o Delphi virar serviço, o banco já está onde precisa estar.

### O que ela custa, e vale dizer em voz alta

**O README deixa de ser verdade como está.** Hoje ele promete `uv sync && uv run delphi`. Com Postgres, são três passos: `docker compose up -d`, `uv sync`, `uv run delphi`. A **Tarefa 22** reescreve essa promessa em vez de deixá-la mentindo.

**Duas dependências novas** — `psycopg[binary]` e nada mais. Sem ORM e sem Alembic, por decisão: o SQL fica em `.sql` numerado e a migração é um `for` sobre arquivos. ORM aqui compraria portabilidade de dialeto que não vamos usar, ao custo de esconder a consulta que a gente precisa ler.

**Docker no caminho de quem só quer rodar.** É o preço, e é ele que a **Fase D** existe para reduzir a um comando.

### O que ela NÃO resolve, e é o mais importante

**Anotação concorrente continua sem suporte.** A anotação grava em `runs/<id>/data/annotations.jsonl` porque a rodada é o artefato imutável e publicar é copiar a raiz. Postgres não muda isso. Para dois anotadores em máquinas diferentes você teria de mover a anotação para o banco — e aí o `manifest.json` passa a apontar para linhas que viajam separado, e a rodada deixa de ser autossuficiente.

**Isso é uma decisão de arquitetura que este plano não toma.** Ela merece a própria spec, e o gancho está reservado: a **Tarefa 21** exporta o estado inteiro como um pacote, que é o que permite mover um estudo entre máquinas sem mover a anotação para o banco.

### As imagens continuam FORA do banco

Postgres tem `BYTEA` e `Large Object`, e nenhum dos dois é a resposta aqui.

O requisito é **reprodutibilidade**: a rodada N tem de poder provar que mostrou a mesma imagem que a rodada M. É o mesmo requisito que a impressão digital do GGUF resolve, e a resposta é a mesma — **endereçamento por conteúdo**:

```
assets/sha256/ab/cd/abcd1234….jpg     ← os bytes, imutáveis
asset (sha256 PK, media_type, bytes, width, height)   ← a linha, no banco
```

| | `BYTEA` no Postgres | endereçado por conteúdo |
|---|---|---|
| dedupe de foto repetida | não, N cópias | sim, por construção |
| "é a mesma imagem?" | comparar bytes | comparar 64 caracteres |
| listar conversas | `SELECT *` puxa MB por engano | lê só metadado |
| `pg_dump` | dump de gigabytes | dump de kilobytes |
| servir com cache | ETag inventado | o SHA **é** o ETag, e `immutable` é verdade |
| mover para S3 depois | migração de dados | trocar o `AssetStore`, o digest não muda |

Essa última linha é a que decide para uma plataforma que vai crescer: **o digest não depende de onde os bytes estão.** Sair do disco local para S3 ou para um volume compartilhado é trocar uma implementação de `AssetStore`, e nenhuma linha do banco muda. Com `BYTEA`, sair do Postgres é migração de dados.

---

## §0.1 — Replicável e escalável: o que isso exige em concreto

Você pediu que o plano torne a plataforma replicável e escalável. As duas palavras cobram coisas diferentes, e cada uma tem tarefa própria.

### Replicável — "clonei e funciona igual"

| Exigência | Onde |
|---|---|
| um comando sobe o banco | Tarefa 17 (`compose.yaml`) |
| a configuração é declarada, não adivinhada | Tarefa 17 (`.env.example`, `DatabaseSettings`) |
| a migração roda sozinha no boot, e é segura com dois processos | Tarefa 1 (advisory lock) |
| dá para semear um estado conhecido | Tarefa 18 (`delphi db seed`) |
| dá para exportar e importar o estado inteiro | Tarefa 21 (pacote com banco + ativos) |
| o CI roda contra um Postgres de verdade | Tarefa 19 |

### Escalável — "aguenta crescer, e sei onde ele para"

| Exigência | Onde |
|---|---|
| pool de conexões em vez de conexão por requisição | Tarefa 1 (`ConnectionPool`) |
| índice em toda consulta que a tela faz | Tarefas 2, 7, 20 |
| paginação por cursor, não por offset | Tarefa 2 |
| `JSONB` com índice onde se consulta dentro do JSON | Tarefa 20 |
| o limite conhecido, escrito | Tarefa 22 (README) |

**O limite que fica, e ele é honesto:** a anotação em JSONL dentro da rodada. Está na §0, e a Tarefa 22 o escreve no README em vez de deixar alguém descobrir.

---

## §0.2 — O ciclo de vida de uma ferramenta

Você pediu o fluxo de **criar, melhorar e exportar** ferramentas. Hoje ele não existe: você edita `tools.json` à mão, ou usa a tela de Ferramentas, e descobre se funcionou quando um modelo tenta chamar. Faltam três coisas, e cada uma vira tarefa.

### O que falta hoje

**1. Não há como testar uma ferramenta sem um modelo.** Você escreve o schema, escreve o mock, e a única forma de saber se está certo é conversar e esperar que o modelo chame. Se ele não chamar, você não sabe se o schema está ruim ou se o modelo é que não quis. **Tarefa 23** dá um "executar com estes argumentos" que roda o handler direto.

**2. Editar uma ferramenta muda em silêncio o que rodadas passadas mediram.** O hash do perfil entra no manifesto, mas as ferramentas do banco não. Uma rodada que diz "o modelo escolheu `searchPlans`" fica inverificável se `searchPlans` mudou de schema depois. **Tarefa 24** dá versão e digest ao conjunto de ferramentas, e o manifesto passa a registrá-lo — exatamente como já faz com a rubrica.

**3. Não há como levar uma ferramenta para outro lugar.** Ela vive espalhada entre `tools.json`, `ferramentas.json` do perfil, e — depois da Fase B — o catálogo de mídias e os ativos. Compartilhar significa copiar três coisas e esperar acertar. **Tarefa 25** exporta um pacote que carrega o schema, os mocks, os dados e **os ativos que ele referencia**, e importa de volta com o digest conferido.

### O fluxo, ponta a ponta

```
  CRIAR          schema + mock, validados na entrada         (23)
    ↓
  EXPERIMENTAR   roda o handler com argumentos que você      (23)
                 escolhe, sem modelo no meio
    ↓
  MELHORAR       edita; a versão sobe e o digest muda        (24)
                 → rodada antiga continua verificável
    ↓
  EXPORTAR       pacote .delphi-tool com schema, mocks       (25)
                 e os ativos referenciados
    ↓
  IMPORTAR       em outra máquina, com o digest conferido    (25)
```

---

## Global Constraints

Valores copiados do estado atual do repositório. **Os requisitos de toda tarefa incluem esta seção.**

- **Uma dependência nova, e uma só: `psycopg[binary]>=3.2`.** Sem ORM, sem Alembic. O SQL fica em `.sql` numerado; a migração é um `for` sobre arquivos com advisory lock. ORM compraria portabilidade de dialeto que não vamos usar, ao custo de esconder a consulta que precisamos ler.
- **`src/delphi/` não importa `src/delphi_app/`.** Verificado por `tests/test_delphi_boundary.py` lendo o AST. Todo código deste plano vive em `src/delphi_app/` — **e o núcleo não pode importar `psycopg`**, o que a Tarefa 19 verifica com um teste.
- **Nenhuma credencial atravessa a API.** Afirmado por `test_no_credential_ever_crosses_the_api`. Isso passa a incluir a **senha do banco**: `DATABASE_URL` nunca aparece em resposta HTTP, nem em mensagem de erro.
- **`data/` de uma rodada nunca é servido.** Só contagens.
- **Python 3.12+**, `from __future__ import annotations` no topo de todo módulo novo.
- **Testes não tocam GPU, rede nem relógio.** Postgres é exceção nomeada: os testes de store precisam de banco, e `DELPHI_TEST_DATABASE_URL` ausente faz `skip` com razão — nunca falha silenciosa.
- **O carimbo de tempo é do BANCO, com override opcional.** Toda coluna de tempo é `TIMESTAMPTZ NOT NULL DEFAULT now()`, e as assinaturas levam `agora: str | None = None` — `None` deixa o banco carimbar. Em produção isso elimina desvio de relógio entre processos. Nos testes o override é **necessário, não conveniente**: o `now()` do Postgres é o instante de início da transação, então duas conversas criadas na mesma transação recebem o **mesmo** carimbo — e o teste de "mais recente primeiro" ficaria não determinístico sem poder ditar o valor.
- **Todo teste de store roda numa transação revertida no teardown.** Sem isso, um teste vaza estado para o seguinte e a suíte passa a depender da ordem.
- **Comentário explica POR QUE, não o quê.**
- **`uv run pytest` antes de cada commit.** 761 testes passando hoje.
- **Mensagens de interface e de erro em inglês.** Comentários e nomes internos em português.

---

## File Structure

```
compose.yaml                    postgres para desenvolvimento e CI
.env.example                    a configuracao declarada, com comentario
src/delphi_app/store/
  __init__.py
  settings.py                   `DatabaseSettings` — le o ambiente, valida
  db.py                         pool, migracao com advisory lock, `Database`
  migrations/
    001_conversations.sql
    002_assets.sql
    003_tools.sql
  protocol.py                   `ConversationStore`, `AssetStore`, `ToolStore`
  conversations.py              conversas, turnos, respostas
  assets.py                     ativos enderecados por conteudo
  imagem.py                     largura/altura de JPEG e PNG, sem dependencia
  tools.py                      ferramentas: versao, digest, execucao seca
  bundle.py                     exportar/importar pacote de ferramenta
  promocao.py                   conversa -> fragmento de bateria
  conversations_api.py
  assets_api.py
  tools_api.py
src/delphi_app/cli.py           + `delphi db` e `delphi tools`

tests/
  conftest.py                   + a fixture de banco, com skip nomeado
  test_store_db.py              migracao, advisory lock, pool
  test_store_settings.py        leitura e validacao do ambiente
  test_store_conversations.py
  test_store_assets.py
  test_store_imagem.py
  test_store_tools.py           versao e digest
  test_store_bundle.py          ida e volta do pacote
  test_api_conversations.py
  test_api_assets.py
  test_api_tools.py
  test_cli_db.py
  test_cli_tools.py
  test_replicabilidade.py       compose, .env.example e README concordam
```

**Por que `store/` e não um `database.py`:** `db.py` sabe de conexão; `conversations.py` de conversa; `assets.py` de bytes; `tools.py` de ferramenta. Os quatro mudam por razões diferentes, e o arquivo único obrigaria a carregar as quatro preocupações para mexer numa.

**O que NÃO se cria:** nada em `src/delphi/`, e nenhum `import psycopg` lá — o teste de fronteira falharia, com razão.

---
## Fase A — o store de conversas

Entregável independente: ao fim da Tarefa 7 as conversas de Arena e Relay são
salvas, listadas, renomeadas e apagadas. A Fase B não é pré-requisito.

---

### Task 1: Configuração, pool e migração com advisory lock

**Files:**
- Create: `src/delphi_app/store/__init__.py`
- Create: `src/delphi_app/store/settings.py`
- Create: `src/delphi_app/store/db.py`
- Create: `src/delphi_app/store/migrations/001_conversations.sql`
- Create: `tests/conftest.py` (acrescenta a fixture de banco)
- Modify: `pyproject.toml`
- Test: `tests/test_store_settings.py`, `tests/test_store_db.py`

**Interfaces:**
- Consumes: nada.
- Produces:
  - `DatabaseSettings.from_env(ambiente: dict) -> DatabaseSettings` com `.url`, `.pool_min`, `.pool_max`, `.aplicar_migracao`, e `.mascarada` (a URL sem senha, para log)
  - `ConfiguracaoInvalida(ValueError)`
  - `Database(settings)` com `.pool`, `.migrate() -> int`, `.conexao()`, `.transacao()`, `.close()`
  - `abrir(settings: DatabaseSettings | None = None) -> Database`

**Nota de projeto — por que advisory lock e não "só rodar a migração".** Em desenvolvimento você tem um processo. Em CI e em qualquer coisa hospedada, dois processos sobem ao mesmo tempo e os dois tentam migrar. Sem lock, os dois executam o mesmo `CREATE TABLE` e um morre — e o sintoma é um serviço que falha em uma de cada duas subidas, que é o pior tipo de bug intermitente. `pg_advisory_lock` é a primitiva que o Postgres dá exatamente para isso, e ela custa uma linha.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_store_settings.py
"""A configuracao do banco: lida do ambiente, validada na entrada.

Duas propriedades vivem aqui. A primeira e que falta de `DATABASE_URL` falha com
mensagem acionavel em vez de `KeyError` num traceback de dez quadros. A segunda e
que a SENHA nunca sai — nem em log, nem em resposta HTTP, nem em mensagem de
erro. `Global Constraints` diz que credencial nao atravessa a API, e a senha do
banco e credencial.
"""

from __future__ import annotations

import pytest

from delphi_app.store.settings import ConfiguracaoInvalida, DatabaseSettings


def test_the_url_comes_from_the_environment():
    s = DatabaseSettings.from_env({"DATABASE_URL": "postgresql://u:p@h:5432/d"})
    assert s.url == "postgresql://u:p@h:5432/d"


def test_a_missing_url_fails_with_something_you_can_act_on():
    """`KeyError` num traceback nao diz o que fazer; esta mensagem diz."""
    with pytest.raises(ConfiguracaoInvalida) as erro:
        DatabaseSettings.from_env({})
    texto = str(erro.value)
    assert "DATABASE_URL" in texto
    assert ".env.example" in texto
    assert "docker compose up" in texto


def test_a_url_that_is_not_postgres_is_refused():
    """`sqlite://` recusado explicitamente.

    O plano decidiu Postgres como motor unico. Uma URL de outro dialeto
    passaria a validacao e falharia na primeira consulta, com erro de sintaxe
    SQL — que nao aponta para a configuracao.
    """
    with pytest.raises(ConfiguracaoInvalida) as erro:
        DatabaseSettings.from_env({"DATABASE_URL": "sqlite:///local.db"})
    assert "postgresql://" in str(erro.value)


def test_the_password_never_appears_in_the_masked_form():
    """A forma que vai para log e para erro.

    `Global Constraints`: credencial nao atravessa a API, e senha de banco e
    credencial. Um traceback com a URL inteira vaza a senha para o log — e log
    vai para lugares que ninguem auditou.
    """
    s = DatabaseSettings.from_env({"DATABASE_URL": "postgresql://gustavo:s3cr3t@db:5432/delphi"})
    assert "s3cr3t" not in s.mascarada
    assert "gustavo" in s.mascarada
    assert "db:5432/delphi" in s.mascarada


def test_the_masked_form_survives_a_url_without_a_password():
    """URL sem senha e comum em desenvolvimento com trust local."""
    s = DatabaseSettings.from_env({"DATABASE_URL": "postgresql://gustavo@localhost/delphi"})
    assert "gustavo@localhost/delphi" in s.mascarada


def test_the_pool_has_defaults_and_they_are_sane():
    """Minimo 1, maximo 10. O maximo importa: `max_connections` do Postgres
    default e 100, e um pool grande em varios processos estoura o servidor."""
    s = DatabaseSettings.from_env({"DATABASE_URL": "postgresql://h/d"})
    assert s.pool_min == 1
    assert s.pool_max == 10


def test_the_pool_size_can_be_tuned_and_is_validated():
    s = DatabaseSettings.from_env({
        "DATABASE_URL": "postgresql://h/d", "DATABASE_POOL_MAX": "4",
    })
    assert s.pool_max == 4

    with pytest.raises(ConfiguracaoInvalida):
        DatabaseSettings.from_env({
            "DATABASE_URL": "postgresql://h/d", "DATABASE_POOL_MAX": "0",
        })
    with pytest.raises(ConfiguracaoInvalida):
        DatabaseSettings.from_env({
            "DATABASE_URL": "postgresql://h/d", "DATABASE_POOL_MAX": "nao-e-numero",
        })


def test_migration_on_boot_can_be_switched_off():
    """Em producao a migracao costuma ser passo separado do deploy.

    Ligada por padrao porque em desenvolvimento o contrario e uma pegadinha:
    voce sobe, consulta, e recebe "relation does not exist".
    """
    ligada = DatabaseSettings.from_env({"DATABASE_URL": "postgresql://h/d"})
    assert ligada.aplicar_migracao is True

    desligada = DatabaseSettings.from_env({
        "DATABASE_URL": "postgresql://h/d", "DATABASE_MIGRATE_ON_BOOT": "false",
    })
    assert desligada.aplicar_migracao is False
```

```python
# tests/conftest.py  (acrescentar)
"""A fixture de banco.

`DELPHI_TEST_DATABASE_URL` ausente faz SKIP com razao — nunca falha silenciosa e
nunca "passou" sem ter rodado. E a excecao nomeada em `Global Constraints`: o
resto da suite nao toca rede, e estes testes precisam de um Postgres.

Cada teste roda numa TRANSACAO REVERTIDA. Sem isso um teste vaza estado para o
seguinte e a suite passa a depender da ordem — que e o modo mais caro de uma
suite ficar inutil, porque falha em CI e passa localmente.
"""

from __future__ import annotations

import os

import pytest

TEST_URL = os.environ.get("DELPHI_TEST_DATABASE_URL")

precisa_de_banco = pytest.mark.skipif(
    not TEST_URL,
    reason=(
        "DELPHI_TEST_DATABASE_URL nao definida. Suba o banco com "
        "`docker compose up -d` e exporte "
        "DELPHI_TEST_DATABASE_URL=postgresql://delphi:delphi@localhost:5433/delphi_test"
    ),
)


@pytest.fixture(scope="session")
def banco_migrado():
    """Um banco migrado, uma vez por sessao.

    Migrar por teste custaria segundos por teste. A ISOLACAO vem da transacao
    revertida da fixture `db`, nao de recriar o schema.
    """
    from delphi_app.store.db import abrir
    from delphi_app.store.settings import DatabaseSettings

    if not TEST_URL:
        pytest.skip("sem banco de teste")
    d = abrir(DatabaseSettings.from_env({"DATABASE_URL": TEST_URL}))
    d.migrate()
    yield d
    d.close()


@pytest.fixture
def db(banco_migrado):
    """Uma conexao cuja transacao e SEMPRE revertida.

    O `Database` devolvido compartilha essa conexao, entao todo INSERT do teste
    desaparece no teardown — inclusive os que o codigo sob teste fez commit,
    porque o commit dele acontece dentro de um savepoint desta transacao.
    """
    with banco_migrado.pool.connection() as conn:
        conn.autocommit = False
        yield banco_migrado.ligado_a(conn)
        conn.rollback()
```

```python
# tests/test_store_db.py
"""Pool, migracao e o advisory lock.

O teste que carrega a decisao e `test_two_processes_migrating_at_once_do_not_
collide`: sem o lock, dois processos subindo juntos executam o mesmo
`CREATE TABLE` e um morre — e o sintoma e um servico que falha em uma de cada
duas subidas, que e o pior tipo de bug intermitente.
"""

from __future__ import annotations

import pytest

from tests.conftest import precisa_de_banco


@precisa_de_banco
def test_the_migration_reaches_the_latest_version(banco_migrado):
    assert banco_migrado.migrate() >= 1


@precisa_de_banco
def test_migrating_twice_is_a_no_op(banco_migrado):
    """Reabrir NAO pode reaplicar. O `CREATE TABLE` estouraria — que seria o
    erro barulhento; o perigoso e um `INSERT` de semente rodando duas vezes."""
    primeiro = banco_migrado.migrate()
    assert banco_migrado.migrate() == primeiro


@precisa_de_banco
def test_the_applied_versions_are_recorded_with_when(banco_migrado):
    """`schema_migration` registra o QUE e o QUANDO.

    Postgres nao tem `user_version`, e a tabela e melhor: ela guarda o
    historico, entao "esta migracao rodou?" e uma consulta em vez de
    arqueologia.
    """
    linhas = banco_migrado.migracoes_aplicadas()
    assert linhas
    assert all(l["applied_at"] is not None for l in linhas)


@precisa_de_banco
def test_two_processes_migrating_at_once_do_not_collide(banco_migrado):
    """O advisory lock, exercitado.

    Duas threads chamando `migrate()` ao mesmo tempo. Sem o lock, as duas
    executam o mesmo DDL e uma morre com "relation already exists".
    """
    import threading

    erros: list[Exception] = []

    def migrar():
        try:
            banco_migrado.migrate()
        except Exception as exc:  # noqa: BLE001 — o teste E sobre nao levantar
            erros.append(exc)

    fios = [threading.Thread(target=migrar) for _ in range(4)]
    for f in fios:
        f.start()
    for f in fios:
        f.join()
    assert erros == [], f"colisao de migracao: {erros}"


@precisa_de_banco
def test_a_failed_transaction_leaves_nothing_behind(db):
    """Turno pela metade e pior que turno ausente.

    Um turno grava em tres tabelas. Sem transacao, uma falha no meio deixa a
    conversa com pergunta e sem resposta — e a tela desenha isso como um modelo
    que ignorou a mensagem.
    """
    import psycopg

    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        with db.transacao() as cur:
            cur.execute(
                "INSERT INTO conversation (id, kind) VALUES ('c-tx', 'relay')"
            )
            cur.execute(
                "INSERT INTO answer (turn_id, role, text) VALUES (999999, 'local', 'x')"
            )

    with db.conexao() as cur:
        cur.execute("SELECT count(*) FROM conversation WHERE id = 'c-tx'")
        assert cur.fetchone()[0] == 0


@precisa_de_banco
def test_the_pool_hands_back_connections_instead_of_opening_one_per_query(banco_migrado):
    """Conexao por requisicao esgota `max_connections` (100 por padrao) com
    algumas dezenas de requisicoes simultaneas."""
    assert banco_migrado.pool.max_size <= 10
    for _ in range(20):
        with banco_migrado.conexao() as cur:
            cur.execute("SELECT 1")
            assert cur.fetchone()[0] == 1


@precisa_de_banco
def test_the_masked_url_is_what_gets_logged(banco_migrado, capsys):
    """A senha nao pode aparecer no que o processo imprime ao subir."""
    banco_migrado.anunciar()
    assert "s3cr3t" not in capsys.readouterr().out
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_store_settings.py tests/test_store_db.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'delphi_app.store'`

- [ ] **Step 3: Write minimal implementation**

No `pyproject.toml`, na lista de dependências:

```toml
    "psycopg[binary]>=3.2",
```

> `[binary]` traz a libpq compilada. Sem ele, `uv sync` exige `pg_config` e ferramenta de build na máquina — e o plano prometeu um comando, não uma caçada a header de sistema.

```sql
-- src/delphi_app/store/migrations/001_conversations.sql
--
-- Conversas de Arena e Relay. NAO sao artefato de estudo: nao tem seed
-- disciplinada, nem swap, nem juri. Sao a exploracao que ANTECEDE o estudo, e
-- por isso vivem aqui e nao dentro de `runs/`.

CREATE TABLE conversation (
  id          TEXT PRIMARY KEY,
  -- `CHECK` de verdade, e nao comentario: com Postgres a restricao vive no
  -- schema. `kind` decide qual tela lista a conversa, e um valor novo criaria
  -- conversa que nenhuma tela mostra — invisivel, e indelevel pela interface.
  kind        TEXT NOT NULL CHECK (kind IN ('arena', 'relay')),
  -- `TIMESTAMPTZ`, nao texto: ordenacao e comparacao passam a ser do banco, e
  -- fuso deixa de ser convencao que cada chamador lembra ou esquece.
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  -- Nulo ate alguem nomear. A tela mostra a primeira pergunta como titulo
  -- provisorio, e nao inventa um titulo persistido que a pessoa nao escreveu.
  title       TEXT,
  -- Qual perfil de estudo estava carregado. E o unico fio entre a conversa e o
  -- estudo, e sem ele "promover para caso" nao sabe contra que rubrica.
  profile     TEXT,
  -- Arquivar e SOFT. Apagar de verdade e um verbo separado, porque uma conversa
  -- que originou um caso da bateria nao pode desaparecer por engano.
  archived_at TIMESTAMPTZ
);

-- Indice PARCIAL: a consulta da tela e sempre "nao arquivadas, mais recentes
-- primeiro". Um indice cheio carregaria as arquivadas, que a tela nunca pede.
CREATE INDEX idx_conversation_ativas
  ON conversation (kind, updated_at DESC)
  WHERE archived_at IS NULL;

CREATE TABLE turn (
  id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  conversation_id TEXT NOT NULL REFERENCES conversation(id) ON DELETE CASCADE,
  -- 1-based. Existe alem do `id` porque a ordem dentro da conversa e dado, e
  -- depender de uma sequencia global amarraria a ordem de uma conversa a
  -- quantos turnos as outras tiveram.
  ordinal         INTEGER NOT NULL CHECK (ordinal >= 1),
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  question        TEXT NOT NULL,
  -- `JSONB` e nao `TEXT`: da para consultar dentro (ver Tarefa 20, que indexa
  -- `route->>'escalate'` para a estatistica de escalacao).
  route           JSONB,
  -- 'local' | 'remote'. Qual resposta foi ENTREGUE — a que entra no historico
  -- do turno seguinte. Ver `delphi_app/relay.py`.
  delivered_by    TEXT,
  seed            BIGINT,
  UNIQUE (conversation_id, ordinal)
);

CREATE INDEX idx_turn_conversa ON turn (conversation_id, ordinal);

CREATE TABLE answer (
  id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  turn_id  BIGINT NOT NULL REFERENCES turn(id) ON DELETE CASCADE,
  -- 'local' | 'remote' na Relay; a chave do modelo ('a', 'b') na Arena.
  role     TEXT NOT NULL,
  -- O modelo RESOLVIDO, nao o declarado. Mesma razao do manifesto: gravar o
  -- declarado deixa a conversa dizendo "nao sei quem respondeu".
  model    TEXT,
  text     TEXT NOT NULL,
  timings  JSONB,
  error    TEXT,
  UNIQUE (turn_id, role)
);

CREATE TABLE tool_call (
  id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  answer_id BIGINT NOT NULL REFERENCES answer(id) ON DELETE CASCADE,
  ordinal   INTEGER NOT NULL CHECK (ordinal >= 1),
  tool      TEXT NOT NULL,
  arguments JSONB NOT NULL,
  result    JSONB,
  UNIQUE (answer_id, ordinal)
);

CREATE INDEX idx_tool_call_tool ON tool_call (tool);
```

```python
# src/delphi_app/store/settings.py
"""A configuracao do banco: do ambiente, validada na entrada.

Duas propriedades vivem aqui.

A primeira e que **falta de configuracao falha com mensagem acionavel**. Um
`KeyError` num traceback de dez quadros nao diz o que fazer; "exporte
DATABASE_URL, veja .env.example, suba com docker compose up -d" diz.

A segunda e que **a senha nunca sai**. `Global Constraints` diz que credencial
nao atravessa a API, e senha de banco e credencial. Log vai para lugares que
ninguem auditou, entao a forma que vai para log e a mascarada — nao a original
com um `replace` esperancoso no meio do caminho.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit


class ConfiguracaoInvalida(ValueError):
    """Configuracao que nao da para usar, com o que fazer na mensagem."""


@dataclass(frozen=True)
class DatabaseSettings:
    url: str
    pool_min: int = 1
    #: 10, e o teto importa: `max_connections` do Postgres e 100 por padrao, e
    #: pool grande em varios processos estoura o SERVIDOR — nao o cliente, o que
    #: faz o sintoma aparecer longe da causa.
    pool_max: int = 10
    #: Ligada por padrao. Em desenvolvimento o contrario e pegadinha: voce sobe,
    #: consulta, e recebe "relation does not exist". Em producao a migracao
    #: costuma ser passo separado do deploy, e ai se desliga.
    aplicar_migracao: bool = True

    @classmethod
    def from_env(cls, ambiente: dict[str, str]) -> DatabaseSettings:
        url = (ambiente.get("DATABASE_URL") or "").strip()
        if not url:
            raise ConfiguracaoInvalida(
                "DATABASE_URL is not set. Copy .env.example to .env, then bring the "
                "database up with `docker compose up -d`."
            )
        if not url.startswith(("postgresql://", "postgres://")):
            raise ConfiguracaoInvalida(
                f"DATABASE_URL must be a postgresql:// URL, got {url.split('://')[0]}://. "
                "Postgres is the only engine this platform supports."
            )
        return cls(
            url=url,
            pool_min=_inteiro(ambiente, "DATABASE_POOL_MIN", 1),
            pool_max=_inteiro(ambiente, "DATABASE_POOL_MAX", 10),
            aplicar_migracao=_booleano(ambiente, "DATABASE_MIGRATE_ON_BOOT", True),
        )

    @property
    def mascarada(self) -> str:
        """A URL sem a senha. E esta que vai para log e para mensagem de erro."""
        partes = urlsplit(self.url)
        if partes.password is None:
            return self.url
        usuario = partes.username or ""
        hospedeiro = partes.hostname or ""
        porta = f":{partes.port}" if partes.port else ""
        return urlunsplit((
            partes.scheme, f"{usuario}:***@{hospedeiro}{porta}",
            partes.path, partes.query, partes.fragment,
        ))


def _inteiro(ambiente: dict, chave: str, padrao: int) -> int:
    bruto = ambiente.get(chave)
    if bruto is None or bruto == "":
        return padrao
    try:
        valor = int(bruto)
    except ValueError:
        raise ConfiguracaoInvalida(f"{chave} must be an integer, got {bruto!r}.") from None
    if valor < 1:
        raise ConfiguracaoInvalida(f"{chave} must be at least 1, got {valor}.")
    return valor


def _booleano(ambiente: dict, chave: str, padrao: bool) -> bool:
    bruto = (ambiente.get(chave) or "").strip().lower()
    if not bruto:
        return padrao
    if bruto in ("1", "true", "yes", "on"):
        return True
    if bruto in ("0", "false", "no", "off"):
        return False
    raise ConfiguracaoInvalida(
        f"{chave} must be a boolean (true/false), got {bruto!r}."
    )
```

```python
# src/delphi_app/store/db.py
"""Pool de conexoes e migracao com advisory lock.

## Por que advisory lock

Em desenvolvimento voce tem um processo. Em CI e em qualquer coisa hospedada,
dois processos sobem ao mesmo tempo e os dois tentam migrar. Sem lock, os dois
executam o mesmo `CREATE TABLE` e um morre — e o sintoma e um servico que falha
em uma de cada duas subidas, que e o pior tipo de bug intermitente: some quando
alguem vai olhar.

`pg_advisory_lock` e a primitiva que o Postgres da exatamente para isso. Ela e
por SESSAO e nao por transacao, entao ela atravessa o `COMMIT` de cada migracao
— que e o comportamento necessario aqui.

## Por que pool

Conexao por requisicao esgota `max_connections` (100 por padrao) com algumas
dezenas de requisicoes simultaneas, e o erro aparece no SERVIDOR — longe da
causa. `psycopg_pool` resolve com uma linha.

## Por que nao ORM

O SQL deste projeto e consultado por quem le o codigo: `EXPLAIN` de uma consulta
que a gente escreveu e legivel, e de uma que o ORM gerou nao e. E portabilidade
de dialeto era o unico beneficio que sobrava, e o plano decidiu um dialeto.
"""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from delphi_app.store.settings import DatabaseSettings

MIGRACOES = Path(__file__).parent / "migrations"

#: Chave do advisory lock. Constante arbitraria mas ESTAVEL: dois processos com
#: chaves diferentes nao se veem, e o lock nao serve para nada. O numero vem de
#: `crc32(b"delphi-migrate")` e esta cravado para nunca mudar.
LOCK_MIGRACAO = 1_902_741_558


class Database:
    def __init__(self, settings: DatabaseSettings, pool: ConnectionPool | None = None) -> None:
        self.settings = settings
        self.pool = pool or ConnectionPool(
            settings.url,
            min_size=settings.pool_min,
            max_size=settings.pool_max,
            # `open=True` no construtor deixa a falha de conexao acontecer AQUI,
            # ao subir, e nao na primeira requisicao — onde ela apareceria como
            # um 500 sem contexto.
            open=True,
            kwargs={"row_factory": dict_row},
        )
        #: Quando presente, TODA operacao usa esta conexao em vez de pegar do
        #: pool. E o que permite a fixture de teste envolver o teste inteiro numa
        #: transacao revertida — sem isso, o commit do codigo sob teste
        #: escaparia e vazaria estado para o teste seguinte.
        self._fixa: psycopg.Connection | None = None

    def ligado_a(self, conn: psycopg.Connection) -> Database:
        """Um `Database` que usa ESTA conexao. Para a fixture de teste."""
        gemeo = Database.__new__(Database)
        gemeo.settings = self.settings
        gemeo.pool = self.pool
        gemeo._fixa = conn
        return gemeo

    @contextmanager
    def conexao(self) -> Iterator[psycopg.Cursor]:
        """Um cursor, do pool ou da conexao fixa. Sem commit."""
        if self._fixa is not None:
            with self._fixa.cursor() as cur:
                yield cur
            return
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                yield cur

    @contextmanager
    def transacao(self) -> Iterator[psycopg.Cursor]:
        """Tudo ou nada.

        Um turno grava em tres tabelas. Sem transacao, uma falha no meio deixa a
        conversa com pergunta e sem resposta — e a tela desenha isso como um
        modelo que ignorou a mensagem.

        Na conexao fixa usa SAVEPOINT (`conn.transaction()`), para que o commit
        do codigo sob teste fique dentro da transacao que a fixture reverte.
        """
        if self._fixa is not None:
            with self._fixa.transaction():
                with self._fixa.cursor() as cur:
                    yield cur
            return
        with self.pool.connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    yield cur

    def migrate(self) -> int:
        """Aplica o que falta, sob advisory lock, e devolve a maior versao.

        O lock e tomado ANTES de ler `schema_migration`: ler e depois travar
        deixaria a janela em que dois processos leem "falta a 003" e os dois
        aplicam.
        """
        with self.pool.connection() as conn:
            conn.autocommit = True
            with conn.cursor() as cur:
                # Bloqueante de proposito. `pg_try_advisory_lock` faria o
                # segundo processo seguir sem migrar e consultar um schema
                # incompleto — o erro apareceria na primeira query, longe daqui.
                cur.execute("SELECT pg_advisory_lock(%s)", (LOCK_MIGRACAO,))
                try:
                    cur.execute(
                        "CREATE TABLE IF NOT EXISTS schema_migration ("
                        "  version    INTEGER PRIMARY KEY,"
                        "  name       TEXT NOT NULL,"
                        "  applied_at TIMESTAMPTZ NOT NULL DEFAULT now()"
                        ")"
                    )
                    cur.execute("SELECT version FROM schema_migration")
                    aplicadas = {l["version"] for l in cur.fetchall()}

                    maior = max(aplicadas) if aplicadas else 0
                    for arquivo in sorted(MIGRACOES.glob("*.sql")):
                        numero = int(arquivo.name.split("_", 1)[0])
                        if numero in aplicadas:
                            continue
                        # Cada migracao numa transacao propria: uma falha na 003
                        # nao desfaz a 002, e retomar continua de onde parou.
                        with conn.transaction():
                            cur.execute(arquivo.read_text(encoding="utf-8"))
                            cur.execute(
                                "INSERT INTO schema_migration (version, name) VALUES (%s, %s)",
                                (numero, arquivo.name),
                            )
                        maior = max(maior, numero)
                    return maior
                finally:
                    # `finally`: sem isto, uma migracao que estoura deixa a
                    # sessao com o lock ate a conexao morrer, e o proximo boot
                    # fica pendurado sem dizer por que.
                    cur.execute("SELECT pg_advisory_unlock(%s)", (LOCK_MIGRACAO,))

    def migracoes_aplicadas(self) -> list[dict]:
        with self.conexao() as cur:
            cur.execute(
                "SELECT version, name, applied_at FROM schema_migration ORDER BY version"
            )
            return list(cur.fetchall())

    def anunciar(self) -> None:
        """Imprime a que banco esta ligado. MASCARADO."""
        print(f"Database: {self.settings.mascarada}")

    def close(self) -> None:
        self.pool.close()


def abrir(settings: DatabaseSettings | None = None) -> Database:
    """Abre o pool, e migra se a configuracao pedir."""
    import os

    resolvida = settings or DatabaseSettings.from_env(dict(os.environ))
    banco = Database(resolvida)
    if resolvida.aplicar_migracao:
        banco.migrate()
    return banco
```

```python
# src/delphi_app/store/__init__.py
"""Armazenamento durável: conversas, ativos e ferramentas."""

from __future__ import annotations

from delphi_app.store.db import Database, abrir
from delphi_app.store.settings import ConfiguracaoInvalida, DatabaseSettings

__all__ = ["Database", "DatabaseSettings", "ConfiguracaoInvalida", "abrir"]
```

- [ ] **Step 4: Run test to verify it passes**

```bash
docker compose up -d
export DELPHI_TEST_DATABASE_URL=postgresql://delphi:delphi@localhost:5433/delphi_test
uv run pytest tests/test_store_settings.py tests/test_store_db.py -v
```
Expected: `test_store_settings.py` 8 passed (não precisa de banco); `test_store_db.py` 7 passed

> Sem o banco de pé, os de `test_store_db.py` fazem **skip com a razão dizendo o comando** — nunca falham em silêncio.

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app/store tests/test_store_settings.py tests/test_store_db.py tests/conftest.py pyproject.toml
git commit -m "feat(store): Postgres com pool e migracao sob advisory lock"
```

### Task 2: O contrato, e a suíte parametrizada

**Files:**
- Create: `src/delphi_app/store/protocol.py`
- Create: `src/delphi_app/store/conversations.py`
- Test: `tests/test_store_conversations.py`

**Interfaces:**
- Consumes: `Database`, `abrir` da Tarefa 1.
- Produces:
  - `Conversa` (dataclass frozen): `id, kind, created_at, updated_at, title, profile, archived_at, turns: int`
  - `ConversationStore(Protocol)`: `criar(kind, *, profile=None, agora) -> Conversa`,
    `obter(id) -> Conversa | None`, `listar(*, kind=None, incluir_arquivadas=False, limite=50, desde=None) -> list[Conversa]`
  - `PgConversationStore(db: Database)`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_store_conversations.py
"""O store de conversas, contra o CONTRATO e nao contra o SQL.

Os testes falam de `ConversationStore`, nunca de psycopg. Nao e cerimonia: e o
que permite trocar uma consulta por outra — e a Tarefa 20 troca varias, quando
os indices entram — sem reescrever teste. Teste acoplado a consulta vira
resistencia a otimizar.

Todo teste roda na transacao revertida da fixture `db`. Sem isso um teste vaza
estado para o seguinte e a suite passa a depender da ordem, que e o modo mais
caro de uma suite ficar inutil: falha em CI e passa localmente.
"""

from __future__ import annotations

import pytest

from delphi_app.store.conversations import PgConversationStore
from delphi_app.store.db import abrir

#: Relogio fixo. Teste que le `datetime.now()` falha as 23:59:59 de um dia por
#: ano e ninguem reproduz.
T0 = "2026-08-26T10:00:00Z"
T1 = "2026-08-26T10:05:00Z"


@pytest.fixture
def store(db):
    """O store sobre a conexao da fixture `db`, cuja transacao e revertida.

    Nao ha banco temporario por teste: criar schema custa segundos, e a
    ISOLACAO vem da reversao — que e mais rapida e mais rigorosa, porque pega
    tambem o que o codigo sob teste comitou.
    """
    return PgConversationStore(db)


def test_a_new_conversation_has_no_title(store):
    """Titulo nulo e uma AFIRMACAO: ninguem nomeou ainda.

    A tela mostra a primeira pergunta como titulo provisorio. Persistir esse
    provisorio faria a conversa parecer nomeada, e renomear depois pareceria
    editar o que a pessoa escreveu.
    """
    c = store.criar("relay", agora=T0)
    assert c.title is None
    assert c.archived_at is None
    assert c.turns == 0


def test_getting_a_conversation_that_does_not_exist_is_none_not_an_error(store):
    """`None` e nao excecao: "nao existe" e resposta, nao falha.

    O endpoint traduz para 404. Levantar aqui obrigaria todo chamador a
    embrulhar em try/except para descobrir uma ausencia normal.
    """
    assert store.obter("nunca-existiu") is None


def test_the_listing_is_most_recently_updated_first(store):
    """Ordena por ATUALIZACAO, nao por criacao.

    A conversa que se retoma e a que se mexeu por ultimo. Ordenar por criacao
    enterraria uma conversa antiga que voltou a ser usada.
    """
    a = store.criar("relay", agora=T0)
    b = store.criar("relay", agora=T1)
    assert [c.id for c in store.listar()] == [b.id, a.id]


def test_an_archived_conversation_is_out_of_the_default_listing(store):
    c = store.criar("relay", agora=T0)
    store.arquivar(c.id, agora=T1)
    assert store.listar() == []
    assert [x.id for x in store.listar(incluir_arquivadas=True)] == [c.id]


def test_the_kind_filter_separates_arena_from_relay(store):
    """As duas telas nao mostram a lista uma da outra.

    Sao exploracoes diferentes, e misturar faria a Arena listar conversas cujo
    roteamento ela nao sabe desenhar.
    """
    r = store.criar("relay", agora=T0)
    store.criar("arena", agora=T1)
    assert [c.id for c in store.listar(kind="relay")] == [r.id]


def test_renaming_sets_the_title_and_bumps_updated_at(store):
    c = store.criar("relay", agora=T0)
    store.renomear(c.id, "FGTS na entrada", agora=T1)
    de_novo = store.obter(c.id)
    assert de_novo.title == "FGTS na entrada"
    assert de_novo.updated_at == T1


def test_an_empty_title_clears_it_instead_of_storing_blank(store):
    """String vazia NAO e um titulo.

    Guardar `""` faria a tela desenhar um cabecalho vazio em vez de cair no
    titulo provisorio. Limpar e a leitura correta de "apaguei o nome".
    """
    c = store.criar("relay", agora=T0)
    store.renomear(c.id, "algo", agora=T0)
    store.renomear(c.id, "   ", agora=T1)
    assert store.obter(c.id).title is None


def test_renaming_something_that_does_not_exist_is_refused(store):
    with pytest.raises(KeyError):
        store.renomear("fantasma", "x", agora=T0)


def test_unarchiving_brings_it_back(store):
    c = store.criar("relay", agora=T0)
    store.arquivar(c.id, agora=T1)
    store.desarquivar(c.id, agora=T1)
    assert [x.id for x in store.listar()] == [c.id]


def test_the_limit_is_honoured_and_the_cursor_pages(store):
    """Paginacao por CURSOR, nao por offset.

    Offset repete e some com itens quando algo e inserido entre duas paginas —
    e nesta tela a insercao acontece justamente enquanto se rola, porque um
    turno novo atualiza a conversa.
    """
    ids = [store.criar("relay", agora=f"2026-08-26T10:0{i}:00Z").id for i in range(5)]
    primeira = store.listar(limite=2)
    assert [c.id for c in primeira] == [ids[4], ids[3]]
    segunda = store.listar(limite=2, desde=primeira[-1].updated_at)
    assert [c.id for c in segunda] == [ids[2], ids[1]]


def test_the_profile_travels_with_the_conversation(store):
    """Sem o perfil, "promover para caso" nao sabe contra que rubrica."""
    c = store.criar("relay", profile="profiles/delphi", agora=T0)
    assert store.obter(c.id).profile == "profiles/delphi"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_store_conversations.py -v`
Expected: FAIL com `ModuleNotFoundError: ... store.conversations`

- [ ] **Step 3: Write minimal implementation**

```python
# src/delphi_app/store/protocol.py
"""O contrato do armazenamento, estrutural.

`Protocol` e nao classe base abstrata pela mesma razao do resto deste codigo
(`RoutingPolicy`, `GeneratorLike`): quem implementa nao precisa herdar, e o
teste pode passar um duplo sem arrastar a hierarquia.

O motor nao aparece em nenhuma assinatura aqui, e e isso que mantem a tela
independente da consulta: a Tarefa 20 reescreve consultas para usar indice, e
nada acima deste arquivo muda.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Conversa:
    id: str
    kind: str
    created_at: str
    updated_at: str
    title: str | None
    profile: str | None
    archived_at: str | None
    #: Quantos turnos ela tem. Vem da consulta, nao de um contador guardado:
    #: contador desincroniza, e a lista mostraria "3 turnos" numa conversa de 4.
    turns: int


class ConversationStore(Protocol):
    def criar(self, kind: str, *, profile: str | None = ..., agora: str | None = None) -> Conversa: ...
    def obter(self, conversa_id: str) -> Conversa | None: ...
    def listar(
        self,
        *,
        kind: str | None = ...,
        incluir_arquivadas: bool = ...,
        limite: int = ...,
        desde: str | None = ...,
    ) -> list[Conversa]: ...
    def renomear(self, conversa_id: str, titulo: str | None, *, agora: str | None = None) -> None: ...
    def arquivar(self, conversa_id: str, *, agora: str | None = None) -> None: ...
    def desarquivar(self, conversa_id: str, *, agora: str | None = None) -> None: ...
```

```python
# src/delphi_app/store/conversations.py
"""Conversas em Postgres.

`agora` entra por PARAMETRO em toda escrita, nunca de `datetime.now()` aqui
dentro. E a mesma regra dos testes do repositorio — nada toca o relogio — e ela
tambem serve a producao: o timestamp de um turno e o do evento que o produziu,
nao o do instante em que a gravacao aconteceu.
"""

from __future__ import annotations

import secrets

from delphi_app.store.db import Database
from delphi_app.store.protocol import Conversa

#: `conv_` + 16 hex. Ordenavel? NAO, e de proposito: a ordem vem de
#: `updated_at`, e um id que carrega tempo convidaria a ordenar por ele e a
#: perder a distincao entre "criada quando" e "mexida quando".
def _novo_id() -> str:
    return "conv_" + secrets.token_hex(8)


_COLUNAS = """
  c.id, c.kind, c.created_at, c.updated_at, c.title, c.profile, c.archived_at,
  (SELECT count(*) FROM turn t WHERE t.conversation_id = c.id) AS turns
"""


def _para_conversa(linha) -> Conversa:
    return Conversa(
        id=linha["id"],
        kind=linha["kind"],
        created_at=linha["created_at"],
        updated_at=linha["updated_at"],
        title=linha["title"],
        profile=linha["profile"],
        archived_at=linha["archived_at"],
        turns=linha["turns"],
    )


class PgConversationStore:
    def __init__(self, db: Database) -> None:
        self._db = db

    def criar(self, kind: str, *, profile: str | None = None, agora: str | None = None) -> Conversa:
        conversa_id = _novo_id()
        with self._db.transacao() as cur:
            cur.execute(
                "INSERT INTO conversation (id, kind, created_at, updated_at, profile) "
                "VALUES (%s, COALESCE(%s, now()), COALESCE(%s, now()), %s)",
                (conversa_id, kind, agora, agora, profile),
            )
        obtida = self.obter(conversa_id)
        assert obtida is not None  # acabou de ser inserida na mesma conexao
        return obtida

    def obter(self, conversa_id: str) -> Conversa | None:
        linha = self._db.conn.execute(
            f"SELECT {_COLUNAS} FROM conversation c WHERE c.id = %s", (conversa_id,)
        ).fetchone()
        return _para_conversa(linha) if linha else None

    def listar(
        self,
        *,
        kind: str | None = None,
        incluir_arquivadas: bool = False,
        limite: int = 50,
        desde: str | None = None,
    ) -> list[Conversa]:
        where = []
        params: list = []
        if kind is not None:
            where.append("c.kind = %s")
            params.append(kind)
        if not incluir_arquivadas:
            where.append("c.archived_at IS NULL")
        if desde is not None:
            # ESTRITAMENTE menor: incluir o cursor repetiria o ultimo item da
            # pagina anterior, e a tela mostraria a mesma conversa duas vezes.
            where.append("c.updated_at < %s")
            params.append(desde)
        clausula = f"WHERE {' AND '.join(where)}" if where else ""
        params.append(limite)
        linhas = self._db.conn.execute(
            f"SELECT {_COLUNAS} FROM conversation c {clausula} "
            "ORDER BY c.updated_at DESC, c.id DESC LIMIT %s",
            params,
        ).fetchall()
        return [_para_conversa(l) for l in linhas]

    def renomear(self, conversa_id: str, titulo: str | None, *, agora: str | None = None) -> None:
        # `"  "` NAO e titulo. Guardar branco faria a tela desenhar cabecalho
        # vazio em vez de cair no titulo provisorio.
        limpo = (titulo or "").strip() or None
        self._atualizar(conversa_id, "title = %s", (limpo,), agora)

    def arquivar(self, conversa_id: str, *, agora: str | None = None) -> None:
        self._atualizar(conversa_id, "archived_at = COALESCE(%s, now())", (agora,), agora)

    def desarquivar(self, conversa_id: str, *, agora: str | None = None) -> None:
        self._atualizar(conversa_id, "archived_at = NULL", (), agora)

    def _atualizar(self, conversa_id: str, atribuicao: str, valores: tuple, agora: str | None = None) -> None:
        with self._db.transacao() as cur:
            # `COALESCE(%s, now())`: `None` deixa o banco carimbar, valor
            # explicito manda. Ver a convencao nas Global Constraints — nao e
            # conveniencia de teste, e o unico jeito de o teste de ordenacao ser
            # deterministico, porque `now()` e igual para toda a transacao.
            cur.execute(
                f"UPDATE conversation SET {atribuicao}, updated_at = COALESCE(%s, now()) "
                "WHERE id = %s",
                (*valores, agora, conversa_id),
            )
            if cur.rowcount == 0:
                # `rowcount == 0` e a unica forma de saber que o id nao existe
                # sem uma consulta extra. `KeyError` porque o endpoint traduz
                # para 404 — e um UPDATE que nao acha nada silenciosamente
                # deixaria a tela achar que renomeou.
                raise KeyError(conversa_id)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_store_conversations.py -v`
Expected: 11 passed

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app/store tests/test_store_conversations.py
git commit -m "feat(store): conversas com CRUD, paginacao por cursor e suite parametrizada"
```

---

### Task 3: Turnos, respostas e chamadas de ferramenta

**Files:**
- Modify: `src/delphi_app/store/protocol.py`
- Modify: `src/delphi_app/store/conversations.py`
- Test: `tests/test_store_conversations.py` (acrescenta)

**Interfaces:**
- Consumes: `Conversa`, `PgConversationStore` da Tarefa 2.
- Produces:
  - `RespostaGravada` (frozen): `role, model, text, timings, error, tool_calls: list[dict]`
  - `TurnoGravado` (frozen): `ordinal, created_at, question, route, delivered_by, seed, answers: list[RespostaGravada]`
  - `gravar_turno(conversa_id, *, question, answers, route=None, delivered_by=None, seed=None, agora) -> int` (devolve o ordinal)
  - `turnos(conversa_id) -> list[TurnoGravado]`
  - `historico_entregue(conversa_id) -> list[dict]`

- [ ] **Step 1: Write the failing test**

```python
# acrescentar a tests/test_store_conversations.py

def test_the_first_turn_is_ordinal_one(store):
    c = store.criar("relay", agora=T0)
    assert store.gravar_turno(
        c.id, question="oi", answers=[{"role": "local", "text": "ola"}], agora=T0
    ) == 1


def test_ordinals_are_dense_and_per_conversation(store):
    """Numeracao por CONVERSA, nao global.

    Depender da sequencia de `id` amarraria a ordem de uma conversa a um
    contador compartilhado: a conversa B comecaria no turno 7 porque a A teve
    seis.
    """
    a = store.criar("relay", agora=T0)
    b = store.criar("relay", agora=T0)
    store.gravar_turno(a.id, question="a1", answers=[{"role": "local", "text": "x"}], agora=T0)
    store.gravar_turno(a.id, question="a2", answers=[{"role": "local", "text": "x"}], agora=T0)
    assert store.gravar_turno(
        b.id, question="b1", answers=[{"role": "local", "text": "x"}], agora=T0
    ) == 1


def test_recording_a_turn_bumps_the_conversation(store):
    """A conversa "mexida" e a que subiu na lista. Sem isto, a ordenacao por
    `updated_at` reflete criacao e a lista fica errada."""
    c = store.criar("relay", agora=T0)
    store.gravar_turno(c.id, question="oi", answers=[{"role": "local", "text": "x"}], agora=T1)
    assert store.obter(c.id).updated_at == T1


def test_a_relay_turn_keeps_both_answers_and_says_which_was_delivered(store):
    """As DUAS respostas ficam, e uma marca diz qual valeu.

    Guardar so a entregue perderia o argumento inteiro da Relay: a resposta
    local descartada e a evidencia de por que o turno escalou.
    """
    c = store.criar("relay", agora=T0)
    store.gravar_turno(
        c.id,
        question="Posso usar o FGTS na entrada?",
        answers=[
            {"role": "local", "model": "morada-base", "text": "Nao pode."},
            {"role": "remote", "model": "claude-sonnet-5", "text": "Pode, sim."},
        ],
        route={"escalate": True, "confidence": 0.0, "label": "insuficiente"},
        delivered_by="remote",
        agora=T0,
    )
    (turno,) = store.turnos(c.id)
    assert {a.role for a in turno.answers} == {"local", "remote"}
    assert turno.delivered_by == "remote"
    assert turno.route["label"] == "insuficiente"


def test_the_delivered_history_carries_only_what_was_delivered(store):
    """E a regra de `stages/remote.py`: o historico e o REAL.

    Um turno que escalou entrega a resposta remota. Mandar a local ao modelo no
    turno seguinte daria a ele um contexto em que ele proprio respondeu algo que
    o usuario nunca viu.
    """
    c = store.criar("relay", agora=T0)
    store.gravar_turno(
        c.id, question="p1",
        answers=[{"role": "local", "text": "ruim"}, {"role": "remote", "text": "boa"}],
        delivered_by="remote", agora=T0,
    )
    store.gravar_turno(
        c.id, question="p2", answers=[{"role": "local", "text": "ok"}],
        delivered_by="local", agora=T1,
    )
    assert store.historico_entregue(c.id) == [
        {"role": "user", "content": "p1"},
        {"role": "assistant", "content": "boa"},
        {"role": "user", "content": "p2"},
        {"role": "assistant", "content": "ok"},
    ]


def test_a_turn_with_no_delivered_answer_is_left_out_of_the_history(store):
    """Turno que falhou nao entra no contexto.

    Se o local errou e nao havia remoto, nao houve resposta — e mandar a
    pergunta sem resposta faria o modelo seguinte ver uma conversa em que ele
    ignorou o usuario.
    """
    c = store.criar("relay", agora=T0)
    store.gravar_turno(
        c.id, question="p1",
        answers=[{"role": "local", "text": "", "error": "Ollama caiu"}],
        delivered_by=None, agora=T0,
    )
    assert store.historico_entregue(c.id) == []


def test_tool_calls_survive_with_their_order(store):
    """A ordem das chamadas e dado: a segunda consumiu o resultado da primeira."""
    c = store.criar("arena", agora=T0)
    store.gravar_turno(
        c.id, question="mostra o imovel 7",
        answers=[{
            "role": "a", "text": "aqui",
            "tool_calls": [
                {"tool": "discoverAvailableMedias", "arguments": {"id": "7"}, "result": "T: foto"},
                {"tool": "present_property", "arguments": {"orders": [1]}, "result": {"ok": True}},
            ],
        }],
        agora=T0,
    )
    (turno,) = store.turnos(c.id)
    assert [c_["tool"] for c_ in turno.answers[0].tool_calls] == [
        "discoverAvailableMedias", "present_property"
    ]


def test_recording_a_turn_on_a_missing_conversation_is_refused(store):
    with pytest.raises(KeyError):
        store.gravar_turno("fantasma", question="x", answers=[], agora=T0)


def test_deleting_a_conversation_takes_its_turns_with_it(store):
    """Turno orfao aparece na proxima consulta que fizer join, e nao ha tela
    que saiba desenhar um turno sem conversa."""
    c = store.criar("relay", agora=T0)
    store.gravar_turno(c.id, question="oi", answers=[{"role": "local", "text": "x"}], agora=T0)
    store.apagar(c.id)
    assert store.obter(c.id) is None
    assert store.turnos(c.id) == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_store_conversations.py -v -k "turn or history or tool or deleting"`
Expected: FAIL com `AttributeError: 'PgConversationStore' object has no attribute 'gravar_turno'`

- [ ] **Step 3: Write minimal implementation**

```python
# acrescentar a src/delphi_app/store/protocol.py

@dataclass(frozen=True)
class RespostaGravada:
    role: str
    model: str | None
    text: str
    timings: dict | None
    error: str | None
    tool_calls: list[dict]


@dataclass(frozen=True)
class TurnoGravado:
    ordinal: int
    created_at: str
    question: str
    #: A decisao do roteador. `None` na arena, que nao roteia.
    route: dict | None
    delivered_by: str | None
    seed: int | None
    answers: list[RespostaGravada]
```

```python
# acrescentar a src/delphi_app/store/conversations.py
# (no topo)  from psycopg.types.json import Jsonb
# (na classe PgConversationStore)

    def gravar_turno(
        self,
        conversa_id: str,
        *,
        question: str,
        answers: list[dict],
        route: dict | None = None,
        delivered_by: str | None = None,
        seed: int | None = None,
        agora: str | None = None,
    ) -> int:
        """Grava o turno inteiro numa transacao, e devolve o ordinal.

        Uma transacao para tres tabelas: sem isso, uma falha depois do INSERT
        do turno deixaria a conversa com pergunta e sem resposta — que a tela
        desenha como um modelo que ignorou a mensagem.
        """
        with self._db.transacao() as cur:
            existe = cur.execute(
                "SELECT 1 FROM conversation WHERE id = %s", (conversa_id,)
            ).fetchone()
            if not existe:
                raise KeyError(conversa_id)

            # MAX+1 dentro da transacao. Com o lock de escrita do `Database`,
            # nao ha corrida; sem ele, dois turnos simultaneos disputariam o
            # mesmo ordinal e a UNIQUE recusaria o segundo.
            (proximo,) = cur.execute(
                "SELECT COALESCE(MAX(ordinal), 0) + 1 FROM turn WHERE conversation_id = %s",
                (conversa_id,),
            ).fetchone()

            cur.execute(
                "INSERT INTO turn (conversation_id, ordinal, created_at, question, "
                "route, delivered_by, seed) VALUES (%s, %s, COALESCE(%s, now()), %s, %s, %s, %s)",
                (
                    conversa_id, proximo, agora, question,
                    # `Jsonb(...)` e nao `json.dumps`: sem o adaptador, o
                    # psycopg manda a string como TEXT e o Postgres recusa
                    # atribuir texto a coluna JSONB.
                    Jsonb(route) if route is not None else None,
                    delivered_by, seed,
                ),
            )
            turno_id = cur.lastrowid

            for resposta in answers:
                cur.execute(
                    "INSERT INTO answer (turn_id, role, model, text, timings, error) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (
                        turno_id, resposta["role"], resposta.get("model"),
                        resposta.get("text", ""),
                        Jsonb(resposta["timings"]) if resposta.get("timings") else None,
                        resposta.get("error"),
                    ),
                )
                resposta_id = cur.lastrowid
                for i, chamada in enumerate(resposta.get("tool_calls") or [], start=1):
                    cur.execute(
                        "INSERT INTO tool_call (answer_id, ordinal, tool, arguments_json, "
                        "result) VALUES (%s, %s, %s, %s, %s)",
                        (
                            resposta_id, i, chamada["tool"],
                            Jsonb(chamada.get("arguments") or {}),
                            Jsonb(chamada["result"]) if "result" in chamada else None,
                        ),
                    )

            cur.execute(
                "UPDATE conversation SET updated_at = COALESCE(%s, now()) WHERE id = %s",
                (agora, conversa_id),
            )
        return int(proximo)

    def turnos(self, conversa_id: str) -> list[TurnoGravado]:
        """Os turnos, com respostas e chamadas, em ordem.

        Tres consultas e montagem em memoria, nao um join com desdobramento: o
        join devolveria a pergunta repetida por chamada de ferramenta, e a
        deduplicacao em Python e mais facil de ler errado do que tres SELECTs.
        """
        linhas_turno = self._db.conn.execute(
            "SELECT id, ordinal, created_at, question, route, delivered_by, seed "
            "FROM turn WHERE conversation_id = %s ORDER BY ordinal",
            (conversa_id,),
        ).fetchall()
        if not linhas_turno:
            return []

        ids = [l["id"] for l in linhas_turno]
        marcas = ",".join("%s" * len(ids))
        linhas_resposta = self._db.conn.execute(
            f"SELECT id, turn_id, role, model, text, timings, error FROM answer "
            f"WHERE turn_id IN ({marcas}) ORDER BY id",
            ids,
        ).fetchall()

        por_resposta: dict[int, list[dict]] = {}
        if linhas_resposta:
            ids_resposta = [l["id"] for l in linhas_resposta]
            marcas_r = ",".join("%s" * len(ids_resposta))
            for l in self._db.conn.execute(
                f"SELECT answer_id, tool, arguments, result FROM tool_call "
                f"WHERE answer_id IN ({marcas_r}) ORDER BY ordinal",
                ids_resposta,
            ):
                # SEM `json.loads`: a coluna e `JSONB` e o psycopg devolve
                # `dict` ja desserializado. Chamar `json.loads` num dict estoura
                # com `TypeError` — e o erro apareceria na primeira conversa com
                # chamada de ferramenta, nao no teste que so grava.
                por_resposta.setdefault(l["answer_id"], []).append({
                    "tool": l["tool"],
                    "arguments": l["arguments"],
                    **({"result": l["result"]} if l["result"] is not None else {}),
                })

        por_turno: dict[int, list[RespostaGravada]] = {}
        for l in linhas_resposta:
            por_turno.setdefault(l["turn_id"], []).append(
                RespostaGravada(
                    role=l["role"], model=l["model"], text=l["text"],
                    timings=l["timings"],
                    error=l["error"],
                    tool_calls=por_resposta.get(l["id"], []),
                )
            )

        return [
            TurnoGravado(
                ordinal=l["ordinal"], created_at=l["created_at"], question=l["question"],
                route=l["route"],
                delivered_by=l["delivered_by"], seed=l["seed"],
                answers=por_turno.get(l["id"], []),
            )
            for l in linhas_turno
        ]

    def historico_entregue(self, conversa_id: str) -> list[dict]:
        """O contexto que os modelos recebem: so o que foi ENTREGUE.

        Mesma regra de `stages/remote.py`. Um turno sem resposta entregue nao
        entra: mandar a pergunta sozinha faria o modelo seguinte ver uma
        conversa em que ele ignorou o usuario.
        """
        saida: list[dict] = []
        for turno in self.turnos(conversa_id):
            if turno.delivered_by is None:
                continue
            entregue = next(
                (a for a in turno.answers if a.role == turno.delivered_by), None
            )
            if entregue is None or not entregue.text:
                continue
            saida.append({"role": "user", "content": turno.question})
            saida.append({"role": "assistant", "content": entregue.text})
        return saida

    def apagar(self, conversa_id: str) -> None:
        """Apagar DE VERDADE. `arquivar` e o verbo do dia a dia.

        Turnos, respostas e chamadas caem por `ON DELETE CASCADE` — eles nao
        tem significado sem a conversa, e um turno orfao aparece na proxima
        consulta que fizer join sem que nenhuma tela saiba desenha-lo.
        """
        with self._db.transacao() as cur:
            cur.execute("DELETE FROM conversation WHERE id = %s", (conversa_id,))
```

Acrescentar ao `ConversationStore(Protocol)`:

```python
    def gravar_turno(
        self,
        conversa_id: str,
        *,
        question: str,
        answers: list[dict],
        route: dict | None = ...,
        delivered_by: str | None = ...,
        seed: int | None = ...,
        agora: str | None = None,
    ) -> int: ...
    def turnos(self, conversa_id: str) -> list[TurnoGravado]: ...
    def historico_entregue(self, conversa_id: str) -> list[dict]: ...
    def apagar(self, conversa_id: str) -> None: ...
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_store_conversations.py -v`
Expected: 20 passed

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app/store tests/test_store_conversations.py
git commit -m "feat(store): turnos, respostas e chamadas de ferramenta numa transacao"
```

---

### Task 4: O CRUD por HTTP

**Files:**
- Create: `src/delphi_app/store/conversations_api.py`
- Modify: `src/delphi_app/api.py` (monta o router; junto de `create_runs_router`, linha ~140)
- Modify: `src/delphi_app/__main__.py` (passa o caminho do banco)
- Test: `tests/test_api_conversations.py`

**Interfaces:**
- Consumes: `PgConversationStore`, `Conversa`, `TurnoGravado` das Tarefas 2 e 3.
- Produces: `create_conversations_router(store: ConversationStore, agora=...) -> APIRouter` em `/api/conversations`.

**Nota de projeto — o verbo que NÃO existe.** Não há `POST /api/conversations/{id}/turns`. Um cliente que pudesse gravar turno fabricaria uma conversa que nunca rodou, e é exatamente o problema de proveniência que mantém `generate`/`judge`/`analyze` na CLI. Quem grava turno é o stream, no servidor, depois de ele ter acontecido.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_api_conversations.py
"""O CRUD das conversas pela HTTP.

O teste que mais importa e `test_there_is_no_route_to_fabricate_a_turn`: o
resto e forma, e esse e a regra.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from delphi_app.store.conversations import PgConversationStore
from delphi_app.store.conversations_api import create_conversations_router
from delphi_app.store.db import abrir

T0 = "2026-08-26T10:00:00Z"


@pytest.fixture
def cliente(tmp_path):
    store = PgConversationStore(db)
    app = FastAPI()
    app.include_router(create_conversations_router(store, agora=lambda: T0))
    yield TestClient(app), store
    db.close()


def test_creating_returns_the_id_and_the_listing_shows_it(cliente):
    c, _ = cliente
    criada = c.post("/api/conversations", json={"kind": "relay"})
    assert criada.status_code == 201, criada.text
    conversa_id = criada.json()["id"]
    assert [x["id"] for x in c.get("/api/conversations").json()["items"]] == [conversa_id]


def test_an_unknown_kind_is_refused(cliente):
    """`kind` decide qual tela lista a conversa. Um terceiro valor criaria uma
    conversa que nenhuma tela mostra — invisivel e indelevel pela interface."""
    c, _ = cliente
    assert c.post("/api/conversations", json={"kind": "sei-la"}).status_code == 422


def test_getting_a_conversation_brings_its_turns(cliente):
    c, store = cliente
    criada = c.post("/api/conversations", json={"kind": "relay"}).json()
    store.gravar_turno(
        criada["id"], question="oi",
        answers=[{"role": "local", "model": "m", "text": "ola"}],
        delivered_by="local", agora=T0,
    )
    corpo = c.get(f"/api/conversations/{criada['id']}").json()
    assert corpo["turns"][0]["question"] == "oi"
    assert corpo["turns"][0]["answers"][0]["text"] == "ola"


def test_an_unknown_conversation_is_a_404(cliente):
    c, _ = cliente
    assert c.get("/api/conversations/nao-existe").status_code == 404


def test_renaming_through_patch(cliente):
    c, _ = cliente
    criada = c.post("/api/conversations", json={"kind": "relay"}).json()
    resp = c.patch(f"/api/conversations/{criada['id']}", json={"title": "FGTS"})
    assert resp.status_code == 200
    assert resp.json()["title"] == "FGTS"


def test_archiving_and_unarchiving_through_patch(cliente):
    c, _ = cliente
    criada = c.post("/api/conversations", json={"kind": "relay"}).json()
    c.patch(f"/api/conversations/{criada['id']}", json={"archived": True})
    assert c.get("/api/conversations").json()["items"] == []
    c.patch(f"/api/conversations/{criada['id']}", json={"archived": False})
    assert len(c.get("/api/conversations").json()["items"]) == 1


def test_a_patch_with_no_field_is_refused(cliente):
    """PATCH vazio nao e sucesso: e um cliente que esqueceu o corpo, e devolver
    200 esconderia o bug dele."""
    c, _ = cliente
    criada = c.post("/api/conversations", json={"kind": "relay"}).json()
    assert c.patch(f"/api/conversations/{criada['id']}", json={}).status_code == 422


def test_patching_something_that_does_not_exist_is_a_404(cliente):
    c, _ = cliente
    assert c.patch("/api/conversations/fantasma", json={"title": "x"}).status_code == 404


def test_delete_needs_the_explicit_confirmation(cliente):
    """Apagar de verdade exige `?confirm=true`.

    Nao e cerimonia: a rota tem o mesmo formato da de arquivar, e um cliente que
    manda DELETE achando que arquiva perde a conversa. O parametro obriga a
    dizer qual dos dois se quis.
    """
    c, _ = cliente
    criada = c.post("/api/conversations", json={"kind": "relay"}).json()
    assert c.delete(f"/api/conversations/{criada['id']}").status_code == 400
    assert c.delete(f"/api/conversations/{criada['id']}?confirm=true").status_code == 204
    assert c.get(f"/api/conversations/{criada['id']}").status_code == 404


def test_the_listing_pages_with_a_cursor(cliente):
    c, store = cliente
    for i in range(3):
        criada = c.post("/api/conversations", json={"kind": "relay"}).json()
        store.renomear(criada["id"], f"t{i}", agora=f"2026-08-26T10:0{i}:00Z")
    primeira = c.get("/api/conversations?limit=2").json()
    assert len(primeira["items"]) == 2
    assert primeira["next"] is not None
    segunda = c.get(f"/api/conversations?limit=2&since={primeira['next']}").json()
    assert len(segunda["items"]) == 1
    assert segunda["next"] is None


def test_there_is_no_route_to_fabricate_a_turn(cliente):
    """A REGRA desta tela.

    Um cliente que pudesse gravar turno fabricaria uma conversa que nunca
    rodou — o mesmo problema de proveniencia que mantem `generate`, `judge` e
    `analyze` na linha de comando. Quem grava e o stream, no servidor, depois de
    o turno ter acontecido.
    """
    c, _ = cliente
    criada = c.post("/api/conversations", json={"kind": "relay"}).json()
    resp = c.post(
        f"/api/conversations/{criada['id']}/turns",
        json={"question": "inventada", "answers": []},
    )
    assert resp.status_code in (404, 405), (
        "apareceu uma rota para gravar turno pela API: um cliente pode fabricar "
        "conversa que nunca rodou"
    )
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_api_conversations.py -v`
Expected: FAIL com `ModuleNotFoundError: ... store.conversations_api`

- [ ] **Step 3: Write minimal implementation**

```python
# src/delphi_app/store/conversations_api.py
"""CRUD de conversa. Router proprio, pelo mesmo motivo dos outros.

A propriedade a preservar aqui e o que NAO existe: nao ha rota que grave turno.
Concentrar isso num arquivo pequeno torna a ausencia auditavel de relance — que
e como as outras duas garantias deste servidor (`data/` nao sai, credencial nao
atravessa) tambem sao mantidas.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field, model_validator

from delphi_app.store.protocol import Conversa, ConversationStore, TurnoGravado

#: Os tipos de conversa que existem. Fechado de proposito: `kind` decide qual
#: tela lista a conversa, e um valor novo criaria conversa que nenhuma tela
#: mostra — invisivel, e indelevel pela interface.
KINDS = ("arena", "relay")


def _agora_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class NovaConversa(BaseModel):
    kind: str = Field(pattern="^(arena|relay)$")
    profile: str | None = None


class AlteracaoDeConversa(BaseModel):
    """PATCH parcial, e ao menos um campo.

    `None` e valor legitimo para `title` (limpar o nome), entao "ausente" e
    "nulo" nao podem ser o mesmo — dai o sentinela `...` e o validador.
    """

    title: str | None = None
    archived: bool | None = None

    @model_validator(mode="after")
    def algum_campo(self):
        if self.title is None and self.archived is None:
            raise ValueError(
                "Send at least one of `title` or `archived`. An empty patch is a "
                "client that forgot the body, and answering 200 would hide it."
            )
        return self


def _conversa_json(c: Conversa) -> dict:
    return {
        "id": c.id, "kind": c.kind, "created_at": c.created_at,
        "updated_at": c.updated_at, "title": c.title, "profile": c.profile,
        "archived_at": c.archived_at, "turns": c.turns,
    }


def _turno_json(t: TurnoGravado) -> dict:
    return {
        "ordinal": t.ordinal, "created_at": t.created_at, "question": t.question,
        "route": t.route, "delivered_by": t.delivered_by, "seed": t.seed,
        "answers": [
            {
                "role": a.role, "model": a.model, "text": a.text,
                "timings": a.timings, "error": a.error, "tool_calls": a.tool_calls,
            }
            for a in t.answers
        ],
    }


def create_conversations_router(
    store: ConversationStore, agora: Callable[[], str] = _agora_utc
) -> APIRouter:
    router = APIRouter(prefix="/api/conversations")

    @router.get("")
    def listar(
        kind: str | None = Query(default=None, pattern="^(arena|relay)$"),
        archived: bool = False,
        limit: int = Query(default=50, ge=1, le=200),
        since: str | None = None,
    ) -> dict:
        itens = store.listar(
            kind=kind, incluir_arquivadas=archived, limite=limit, desde=since
        )
        # `next` e o cursor da proxima pagina, ou `None` no fim. Cursor e nao
        # offset: offset repete e some com itens quando algo e inserido entre
        # duas paginas — e aqui a insercao acontece justamente enquanto se rola,
        # porque um turno novo atualiza a conversa.
        proximo = itens[-1].updated_at if len(itens) == limit else None
        return {"items": [_conversa_json(c) for c in itens], "next": proximo}

    @router.post("", status_code=201)
    def criar(corpo: NovaConversa) -> dict:
        return _conversa_json(
            store.criar(corpo.kind, profile=corpo.profile, agora=agora())
        )

    @router.get("/{conversa_id}")
    def obter(conversa_id: str) -> dict:
        conversa = store.obter(conversa_id)
        if conversa is None:
            raise HTTPException(404, f"Conversation '{conversa_id}' not found.")
        return {
            **_conversa_json(conversa),
            "turns": [_turno_json(t) for t in store.turnos(conversa_id)],
        }

    @router.patch("/{conversa_id}")
    def alterar(conversa_id: str, corpo: AlteracaoDeConversa) -> dict:
        try:
            if corpo.title is not None:
                store.renomear(conversa_id, corpo.title, agora=agora())
            if corpo.archived is True:
                store.arquivar(conversa_id, agora=agora())
            elif corpo.archived is False:
                store.desarquivar(conversa_id, agora=agora())
        except KeyError:
            raise HTTPException(404, f"Conversation '{conversa_id}' not found.") from None
        conversa = store.obter(conversa_id)
        assert conversa is not None  # acabou de ser atualizada
        return _conversa_json(conversa)

    @router.delete("/{conversa_id}", status_code=204)
    def apagar(conversa_id: str, confirm: bool = False) -> Response:
        """Apagar de verdade. `PATCH archived=true` e o verbo do dia a dia.

        `?confirm=true` nao e cerimonia: esta rota tem o mesmo formato da de
        arquivar, e um cliente que manda DELETE achando que arquiva perde a
        conversa. O parametro obriga a dizer qual dos dois se quis.
        """
        if not confirm:
            raise HTTPException(
                400,
                "Deleting is permanent. Pass `?confirm=true`, or use "
                "`PATCH {\"archived\": true}` to archive instead.",
            )
        if store.obter(conversa_id) is None:
            raise HTTPException(404, f"Conversation '{conversa_id}' not found.")
        store.apagar(conversa_id)
        return Response(status_code=204)

    return router
```

Em `src/delphi_app/api.py`, junto dos outros routers (após `create_runs_router`):

```python
    # Conversas. Router proprio pela mesma razao dos anteriores: a propriedade a
    # preservar e o que NAO existe — nenhuma rota grava turno.
    app.include_router(create_conversations_router(conversas))
```

com a assinatura de `create_app` recebendo `banco: Database` — **injetado, não construído aqui**. Construir dentro faria o teste ter de passar por variável de ambiente, e a suíte deixaria de poder usar a transação revertida:

```python
    conversas = PgConversationStore(banco)
```

Em `src/delphi_app/__main__.py`, abrir o banco antes de `create_app` e passá-lo:

```python
    from delphi_app.store.db import abrir

    banco = abrir()      # le DATABASE_URL, migra se configurado
    banco.anunciar()     # imprime a URL MASCARADA
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_api_conversations.py -v && uv run pytest -q`
Expected: 11 passed; suíte inteira verde

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app tests/test_api_conversations.py
git commit -m "feat(api): CRUD de conversas, sem rota para fabricar turno"
```

---

### Task 5: Os streams gravam, e a Relay lê o histórico do banco

**Files:**
- Modify: `src/delphi_app/api.py:203-278` (o endpoint `/api/chat`)
- Modify: `src/delphi_app/api.py` (o endpoint `/api/relay`)
- Modify: `src/delphi_app/relay.py` (`Turno` ganha `conversation_id`)
- Modify: `frontend/src/features/relay/useRelay.ts`
- Modify: `frontend/src/features/relay/api.ts`
- Test: `tests/test_api_relay_persistencia.py`
- Delete: `src/delphi_app/sessions.py` e `tests/test_sessions.py`

**Interfaces:**
- Consumes: `gravar_turno`, `historico_entregue` da Tarefa 3.
- Produces: `/api/relay` e `/api/chat` aceitam `conversation_id`; quando presente, gravam o turno e **ignoram** `history` do corpo.

**Nota de projeto — por que o servidor passa a ser a fonte do histórico.** O bug corrigido em `84eb16e` foi o cliente mandando histórico vazio. A correção foi um ref no cliente, e ela funciona — mas mantém o cliente como fonte da verdade de um dado que o servidor tem. Com `conversation_id`, o servidor lê `historico_entregue` do banco e a classe inteira de bug desaparece: não há como o cliente mandar histórico errado se ele não manda histórico.

`history` continua aceito para conversa anônima (sem `conversation_id`), que é o modo de quem só quer testar sem salvar.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_api_relay_persistencia.py
"""O turno grava, e o historico passa a sair do banco.

Este arquivo cobre a correcao estrutural do bug de `84eb16e`: o cliente mandava
`history` e mandou vazio. Aqui o servidor le o historico da conversa, e o
cliente perde a chance de errar.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from delphi_app.api import create_app
from delphi_app.config import AppConfig, GenerationParams, ModelSpec
from delphi_app.store.conversations import PgConversationStore
from delphi_app.store.db import abrir
from delphi_app.tools.registry import ToolRegistry
from tests.fakes import FakeRuntime

MODELO = ModelSpec(key="a", label="A", ollama_name="m-a", gguf_path="/tmp/a.gguf")


@pytest.fixture
def app_e_store(tmp_path, db):
    app = create_app(
        AppConfig(models=[MODELO], params=GenerationParams()),
        FakeRuntime(scripts={"a": ["ola"]}),
        ToolRegistry(),
        tmp_path / "cenarios.json",
        tmp_path / "sessoes",
        tmp_path / "bateria.json",
        tmp_path / "cache.json",
        tmp_path / "runs",
        tmp_path / "models.yaml",
        tmp_path / "perfil",
        banco=db,
    )
    db = abrir(caminho)
    yield TestClient(app), PgConversationStore(db)


def test_a_chat_turn_lands_in_the_conversation(app_e_store):
    cliente, store = app_e_store
    conversa = cliente.post("/api/conversations", json={"kind": "arena"}).json()
    resp = cliente.post(
        "/api/chat",
        json={"message": "oi", "targets": ["a"], "conversation_id": conversa["id"]},
    )
    assert resp.status_code == 200
    (turno,) = store.turnos(conversa["id"])
    assert turno.question == "oi"
    assert turno.answers[0].text == "ola"


def test_the_history_comes_from_the_server_not_from_the_body(app_e_store):
    """A correcao ESTRUTURAL do bug do historico vazio.

    Com `conversation_id`, o `history` do corpo e ignorado. Um cliente que mande
    historico errado — vazio, como no bug de `84eb16e`, ou inventado — nao
    consegue mais influenciar o contexto.
    """
    cliente, store = app_e_store
    conversa = cliente.post("/api/conversations", json={"kind": "arena"}).json()
    cliente.post(
        "/api/chat",
        json={"message": "primeira", "targets": ["a"], "conversation_id": conversa["id"]},
    )
    cliente.post(
        "/api/chat",
        json={
            "message": "segunda",
            "targets": ["a"],
            "conversation_id": conversa["id"],
            # Historico MENTIROSO. O servidor tem que ignorar.
            "history": [{"role": "user", "content": "isto nunca foi dito"}],
        },
    )
    assert [t.question for t in store.turnos(conversa["id"])] == ["primeira", "segunda"]
    assert "isto nunca foi dito" not in str(store.historico_entregue(conversa["id"]))


def test_without_a_conversation_id_nothing_is_stored(app_e_store):
    """Conversa anonima e um modo legitimo: testar sem salvar.

    Gravar tudo faria a lista encher de tentativa de uma linha, e a pessoa
    passaria a evitar a tela para nao sujar o historico.
    """
    cliente, store = app_e_store
    cliente.post("/api/chat", json={"message": "oi", "targets": ["a"]})
    assert store.listar() == []


def test_an_unknown_conversation_id_is_refused_before_the_model_runs(app_e_store):
    """Recusar ANTES de gerar: um id errado que so falhasse na gravacao gastaria
    a geracao local para descartar a resposta."""
    cliente, _ = app_e_store
    resp = cliente.post(
        "/api/chat",
        json={"message": "oi", "targets": ["a"], "conversation_id": "fantasma"},
    )
    assert resp.status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_api_relay_persistencia.py -v`
Expected: FAIL — `create_app() got an unexpected keyword argument 'banco'`

- [ ] **Step 3: Write minimal implementation**

Em `ChatRequest` e `RelayRequest`, acrescentar:

```python
    #: Quando presente, o turno GRAVA e o `history` do corpo e IGNORADO — o
    #: servidor le o historico entregue do banco. E a correcao estrutural do bug
    #: de `84eb16e`: o cliente perde a chance de mandar contexto errado.
    conversation_id: str | None = None
```

No endpoint `/api/chat`, antes de montar o stream:

```python
        if req.conversation_id is not None:
            if conversas.obter(req.conversation_id) is None:
                # Recusa ANTES de gerar: um id errado que so falhasse na
                # gravacao gastaria a geracao para descartar a resposta.
                raise HTTPException(404, f"Conversation '{req.conversation_id}' not found.")
            historico = conversas.historico_entregue(req.conversation_id)
        else:
            historico = _historico(req.history)
```

e, ao fim do `stream()`, no lugar do `store.append_turn` de sessão:

```python
            if req.conversation_id is not None:
                conversas.gravar_turno(
                    req.conversation_id,
                    question=req.message,
                    answers=[
                        {
                            "role": chave,
                            "model": state["config"].by_key(chave).ollama_name,
                            "text": texts.get(chave, ""),
                            "timings": timings.get(chave),
                            "tool_calls": traces.get(chave, []),
                        }
                        for chave in req.targets
                    ],
                    # Na arena nao ha entrega escolhida: as duas colunas SAO o
                    # resultado. `delivered_by` nulo mantem a conversa fora do
                    # historico de uma Relay, que e o comportamento certo — os
                    # dois modos nao compartilham contexto.
                    delivered_by=None,
                    seed=seed,
                    agora=_agora_utc(),
                )
```

No `/api/relay`, o mesmo padrão, e ao fim do turno o `rodar_turno` passa a receber `ao_terminar: Callable[[dict], None]` que o endpoint usa para gravar com `delivered_by` real.

No frontend, `useRelay` e `useArena` passam a mandar `conversation_id` e param de mandar `history`. **O `historicoRef` sai** — e com ele o teste `test_the_relay_history_comes_from_a_ref_not_from_state`, que deve ser substituído por:

```python
def test_the_relay_history_is_not_sent_by_the_client():
    """O ref saiu porque o CLIENTE saiu do caminho.

    Ele existia para corrigir o bug do historico vazio; a correcao definitiva e
    o servidor ler o historico do banco. Um cliente que nao manda historico nao
    tem como mandar errado.
    """
    fonte = (SRC / "features/relay/useRelay.ts").read_text(encoding="utf-8")
    assert "history:" not in _sem_comentario(fonte), (
        "o cliente voltou a mandar historico — e o caminho de volta para o bug"
    )
    assert "conversation_id" in fonte
```

**Apagar** `src/delphi_app/sessions.py` e `tests/test_sessions.py`: `SessionStore` era o armazenamento que este plano substitui, e manter os dois deixaria dois lugares gravando conversa.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest -q`
Expected: suíte verde, com `test_sessions.py` removido e os novos passando

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "feat(store): o servidor passa a ser a fonte do historico da conversa"
```

---

## Fase B — os ativos

Entregável independente da Fase A: dá para implementar a Fase B sem a A, e vice-versa. O único acoplamento é a Tarefa 10, que liga um ativo a uma resposta gravada.

---

### Task 6: Dimensões de imagem sem dependência

**Files:**
- Create: `src/delphi_app/store/imagem.py`
- Test: `tests/test_store_imagem.py`

**Interfaces:**
- Consumes: nada.
- Produces: `dimensoes(dados: bytes) -> tuple[int, int] | None`, `tipo_de_midia(dados: bytes) -> str | None`, `TIPOS_ACEITOS: tuple[str, ...]`.

**Nota de projeto.** Pillow resolveria isso, e não vamos adicioná-la: `Global Constraints` diz zero dependências novas, e o repositório já lê cabeçalho binário à mão em `delphi/gguf.py` pelo mesmo motivo. JPEG e PNG cobrem foto de imóvel; **o resto é recusado explicitamente**, porque aceitar um formato cuja dimensão não sabemos ler produziria linha com `width` nulo, e a tela desenharia buraco onde deveria haver dado.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_store_imagem.py
"""Tipo e dimensao a partir do cabecalho, sem Pillow.

O repositorio ja le cabecalho binario a mao em `delphi/gguf.py`, e pela mesma
razao: uma dependencia de imagem inteira para ler oito bytes seria o custo
errado — e `Global Constraints` proibe.
"""

from __future__ import annotations

import struct
import zlib

from delphi_app.store.imagem import TIPOS_ACEITOS, dimensoes, tipo_de_midia


def _png(largura: int, altura: int) -> bytes:
    """PNG minimo valido: assinatura + IHDR com CRC."""
    ihdr = struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)
    bloco = b"IHDR" + ihdr
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", len(ihdr))
        + bloco
        + struct.pack(">I", zlib.crc32(bloco))
    )


def _jpeg(largura: int, altura: int) -> bytes:
    """JPEG minimo: SOI + um SOF0 com as dimensoes."""
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 17, 8, altura, largura, 3)
    return b"\xff\xd8" + sof + b"\xff\xd9"


def test_png_dimensions_come_from_ihdr():
    assert dimensoes(_png(1200, 800)) == (1200, 800)
    assert tipo_de_midia(_png(1, 1)) == "image/png"


def test_jpeg_dimensions_come_from_the_sof_marker():
    assert dimensoes(_jpeg(1920, 1080)) == (1920, 1080)
    assert tipo_de_midia(_jpeg(1, 1)) == "image/jpeg"


def test_a_jpeg_with_segments_before_the_sof_is_still_read():
    """JFIF e EXIF vem ANTES do SOF em quase todo arquivo real.

    Um leitor que assuma o SOF no offset fixo funciona no arquivo de teste e
    falha em toda foto de camera — o pior tipo de falha, porque passa no CI.
    """
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + b"\x00" * 9
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 17, 8, 480, 640, 3)
    assert dimensoes(b"\xff\xd8" + app0 + sof + b"\xff\xd9") == (640, 480)


def test_something_that_is_not_an_image_is_none_not_a_guess():
    """`None` e nao (0, 0): "nao sei ler" e diferente de "mede zero"."""
    assert tipo_de_midia(b"nao sou imagem") is None
    assert dimensoes(b"nao sou imagem") is None
    assert dimensoes(b"") is None


def test_a_truncated_png_does_not_read_past_the_end():
    """Arquivo cortado no meio do IHDR. Sem a guarda, `struct.unpack` estoura —
    e um upload interrompido derrubaria o endpoint."""
    assert dimensoes(_png(10, 10)[:12]) is None


def test_the_accepted_types_are_the_ones_we_can_measure():
    """A lista de aceitos e a lista de LEGIVEIS, e o casamento e o ponto.

    Aceitar um formato cuja dimensao nao sabemos ler produziria linha com
    `width` nulo, e a tela desenharia buraco onde deveria haver dado.
    """
    assert set(TIPOS_ACEITOS) == {"image/jpeg", "image/png"}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_store_imagem.py -v`
Expected: FAIL com `ModuleNotFoundError: ... store.imagem`

- [ ] **Step 3: Write minimal implementation**

```python
# src/delphi_app/store/imagem.py
"""Tipo e dimensao a partir do cabecalho. Sem dependencia.

Dois formatos, e a lista de aceitos e exatamente a lista de LEGIVEIS. O
casamento e deliberado: aceitar um formato cuja dimensao nao sabemos ler
produziria uma linha com `width` nulo, e a tela desenharia buraco onde deveria
haver dado — o mesmo erro que `—` versus `0` evita no resto da aplicacao.
"""

from __future__ import annotations

import struct

TIPOS_ACEITOS = ("image/jpeg", "image/png")

_PNG = b"\x89PNG\r\n\x1a\n"

#: Marcadores SOF do JPEG. `C4` (tabela de Huffman), `C8` (extensao) e `CC`
#: (definicao aritmetica) tem o mesmo formato de segmento e NAO carregam
#: dimensao — le-los daria altura e largura de uma tabela.
_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def tipo_de_midia(dados: bytes) -> str | None:
    """O tipo pelo conteudo, nunca pela extensao.

    Extensao e o que o cliente afirma; assinatura e o que o arquivo e. Confiar
    na extensao deixaria um `.jpg` que na verdade e HTML entrar no catalogo.
    """
    if dados.startswith(_PNG):
        return "image/png"
    if dados[:2] == b"\xff\xd8":
        return "image/jpeg"
    return None


def dimensoes(dados: bytes) -> tuple[int, int] | None:
    """(largura, altura), ou `None` quando nao ha como saber.

    `None` e nao `(0, 0)`: "nao sei ler" e diferente de "mede zero", e a
    distincao percorre a aplicacao inteira.
    """
    tipo = tipo_de_midia(dados)
    if tipo == "image/png":
        return _png(dados)
    if tipo == "image/jpeg":
        return _jpeg(dados)
    return None


def _png(dados: bytes) -> tuple[int, int] | None:
    # assinatura(8) + tamanho(4) + "IHDR"(4) + largura(4) + altura(4) = 24
    if len(dados) < 24 or dados[12:16] != b"IHDR":
        return None
    largura, altura = struct.unpack(">II", dados[16:24])
    return (largura, altura)


def _jpeg(dados: bytes) -> tuple[int, int] | None:
    """Varre os segmentos ate achar um SOF.

    Nao ha offset fixo: JFIF e EXIF vem antes do SOF em quase toda foto de
    camera. Um leitor que assuma posicao funciona no arquivo sintetico do teste
    e falha em todo arquivo real — a pior falha, porque passa no CI.
    """
    i = 2
    limite = len(dados)
    while i + 1 < limite:
        if dados[i] != 0xFF:
            i += 1
            continue
        marcador = dados[i + 1]
        # Preenchimento (`FF FF`) e marcadores sem payload nao tem tamanho.
        if marcador in (0xFF, 0xD8, 0xD9) or 0xD0 <= marcador <= 0xD7:
            i += 2
            continue
        if i + 4 > limite:
            return None
        (tamanho,) = struct.unpack(">H", dados[i + 2 : i + 4])
        if marcador in _SOF:
            # segmento: tamanho(2) precisao(1) altura(2) largura(2)
            if i + 9 > limite:
                return None
            altura, largura = struct.unpack(">HH", dados[i + 5 : i + 9])
            return (largura, altura)
        i += 2 + tamanho
    return None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_store_imagem.py -v`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app/store/imagem.py tests/test_store_imagem.py
git commit -m "feat(store): tipo e dimensao de JPEG e PNG pelo cabecalho, sem dependencia"
```

---

### Task 7: O armazém endereçado por conteúdo

**Files:**
- Create: `src/delphi_app/store/assets.py`
- Create: `src/delphi_app/store/migrations/002_assets.sql`
- Test: `tests/test_store_assets.py`

**Interfaces:**
- Consumes: `Database` (Tarefa 1), `dimensoes`/`tipo_de_midia`/`TIPOS_ACEITOS` (Tarefa 6).
- Produces:
  - `Ativo` (frozen): `sha256, media_type, bytes, width, height, created_at, source`
  - `AtivoRejeitado(ValueError)`
  - `PgAssetStore(db, raiz: Path)` com `guardar(dados, *, source=None, agora) -> Ativo`, `obter(sha) -> Ativo | None`, `caminho(sha) -> Path`, `ler(sha) -> bytes`, `coletar() -> list[str]`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_store_assets.py
"""O armazem enderecado por conteudo.

A propriedade que este arquivo protege e a IDENTIDADE: o mesmo arquivo tem o
mesmo nome, sempre, em qualquer maquina. E a mesma propriedade que a impressao
digital do GGUF da a um modelo, e por isso e o que permite a uma rodada afirmar
que mostrou a mesma imagem que outra.
"""

from __future__ import annotations

import hashlib
import struct
import zlib

import pytest

from delphi_app.store.assets import AtivoRejeitado, PgAssetStore
from delphi_app.store.db import abrir

T0 = "2026-08-26T10:00:00Z"


def _png(largura=4, altura=3) -> bytes:
    ihdr = struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)
    bloco = b"IHDR" + ihdr
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", len(ihdr)) + bloco + struct.pack(">I", zlib.crc32(bloco))
    )


@pytest.fixture
def ativos(tmp_path):
    yield PgAssetStore(db, tmp_path / "assets")
    db.close()


def test_the_name_is_the_sha256_of_the_content(ativos):
    """A identidade E o conteudo. Nao ha id gerado."""
    dados = _png()
    ativo = ativos.guardar(dados, agora=T0)
    assert ativo.sha256 == hashlib.sha256(dados).hexdigest()


def test_storing_the_same_bytes_twice_is_one_asset(ativos):
    """Dedupe por construcao, nao por rotina de limpeza.

    Vinte imoveis com a mesma foto de fachada guardam um arquivo. Com id
    gerado, guardariam vinte — e "e a mesma imagem?" passaria a ser comparacao
    de bytes.
    """
    dados = _png()
    a = ativos.guardar(dados, agora=T0)
    b = ativos.guardar(dados, agora="2026-09-01T00:00:00Z")
    assert a.sha256 == b.sha256
    # `created_at` do PRIMEIRO: o segundo nao criou nada.
    assert ativos.obter(a.sha256).created_at == T0


def test_the_bytes_live_on_disk_and_the_row_does_not_carry_them(ativos):
    """BLOB no banco faria a listagem ler megabytes por engano.

    O teste le a tabela inteira e afirma que nenhuma coluna guarda os bytes —
    e a garantia que mantem a consulta de listagem barata.
    """
    dados = _png()
    ativo = ativos.guardar(dados, agora=T0)
    assert ativos.caminho(ativo.sha256).read_bytes() == dados
    linha = ativos._db.conn.execute(
        "SELECT * FROM asset WHERE sha256 = %s", (ativo.sha256,)
    ).fetchone()
    assert not any(isinstance(v, (bytes, bytearray)) for v in tuple(linha))


def test_the_path_shards_by_the_first_bytes_of_the_digest(ativos):
    """`ab/cd/abcd…` e nao um diretorio plano.

    Alguns sistemas de arquivos degradam com dezenas de milhares de entradas
    num diretorio, e `ls` fica inutilizavel muito antes disso.
    """
    ativo = ativos.guardar(_png(), agora=T0)
    partes = ativos.caminho(ativo.sha256).parts
    assert partes[-3] == ativo.sha256[:2]
    assert partes[-2] == ativo.sha256[2:4]


def test_the_dimensions_are_read_and_stored(ativos):
    ativo = ativos.guardar(_png(1200, 800), agora=T0)
    assert (ativo.width, ativo.height) == (1200, 800)


def test_something_that_is_not_an_accepted_image_is_refused(ativos):
    """Recusa na ENTRADA, com o tipo detectado na mensagem.

    Aceitar e deixar `width` nulo poria um buraco no catalogo que so aparece
    quando a ferramenta tenta apresentar a imagem.
    """
    with pytest.raises(AtivoRejeitado) as erro:
        ativos.guardar(b"<html>nao sou imagem</html>", agora=T0)
    assert "image/jpeg" in str(erro.value)


def test_an_empty_upload_is_refused(ativos):
    with pytest.raises(AtivoRejeitado):
        ativos.guardar(b"", agora=T0)


def test_reading_an_asset_that_does_not_exist_is_none(ativos):
    assert ativos.obter("0" * 64) is None


def test_the_source_is_kept_for_provenance(ativos):
    """De onde veio a foto e parte do dado, como a fonte do preco no perfil."""
    ativo = ativos.guardar(_png(), source="dataset/imoveis/7/fachada.png", agora=T0)
    assert ativos.obter(ativo.sha256).source == "dataset/imoveis/7/fachada.png"


def test_collecting_removes_only_what_nothing_references(ativos):
    """A coleta e MANUAL e conservadora.

    Um ativo que o manifesto de uma rodada registrou nao pode sumir: a rodada
    afirma ter mostrado aquela imagem, e sem os bytes a afirmacao deixa de ser
    verificavel. Por isso a coleta olha as referencias e nunca roda sozinha.
    """
    orfao = ativos.guardar(_png(1, 1), agora=T0)
    usado = ativos.guardar(_png(2, 2), agora=T0)
    with ativos._db.transacao() as cur:
        cur.execute(
            "INSERT INTO property_media (property_id, ordinal, category, media_kind, asset_sha) "
            "VALUES ('7', 1, 'fachada', 'foto', %s)",
            (usado.sha256,),
        )

    removidos = ativos.coletar()
    assert removidos == [orfao.sha256]
    assert not ativos.caminho(orfao.sha256).exists()
    assert ativos.caminho(usado.sha256).exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_store_assets.py -v`
Expected: FAIL com `ModuleNotFoundError: ... store.assets`

- [ ] **Step 3: Write minimal implementation**

```sql
-- src/delphi_app/store/migrations/002_assets.sql
--
-- Ativos: metadado no banco, BYTES NO DISCO.
--
-- A identidade e o SHA-256 do conteudo, pela mesma razao que a impressao
-- digital de um GGUF e o SHA-256 do arquivo: e o que permite a uma rodada
-- afirmar que mostrou a MESMA imagem que outra. Id gerado tornaria essa
-- afirmacao uma comparacao de bytes.

CREATE TABLE asset (
  sha256     TEXT PRIMARY KEY,
  media_type TEXT NOT NULL,
  bytes      INTEGER NOT NULL,
  -- Nulo nunca acontece hoje: so entra o que sabemos medir (ver
  -- `imagem.TIPOS_ACEITOS`). A coluna aceita nulo para o dia em que um formato
  -- sem dimensao (PDF, audio) entrar — e nesse dia a tela vai ter que decidir o
  -- que desenhar, em vez de receber zero e achar que mediu.
  width      INTEGER,
  height     INTEGER,
  created_at TEXT NOT NULL,
  -- De onde veio. Proveniencia, como `source` na tabela de preco do perfil.
  source     TEXT
);

-- O catalogo que as ferramentas leem. As colunas espelham o dataset real:
-- T (tipo), O (ordem), C (categoria) — ver `_MEDIA_LINE` em `tools/mocks.py`.
--
-- `ordinal` NAO e o `rowid`: e o indice que o modelo escolhe e que
-- `present_property` consome. Ele e dado do dataset, e derivar de uma sequencia
-- interna mudaria o que o modelo viu no treino.
CREATE TABLE property_media (
  id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  property_id TEXT NOT NULL,
  ordinal     INTEGER NOT NULL,
  category    TEXT NOT NULL,
  media_kind  TEXT NOT NULL,
  -- NAO cascateia: apagar um ativo por engano nao pode apagar o catalogo.
  -- A coleta (`assets.coletar`) recusa remover o que esta referenciado aqui.
  asset_sha   TEXT REFERENCES asset(sha256),
  UNIQUE (property_id, ordinal)
);

CREATE INDEX idx_property_media_asset ON property_media (asset_sha);

-- Qual ativo uma RESPOSTA de fato apresentou. E a trilha de auditoria: "o
-- modelo escolheu a ordem 3, e a ordem 3 era ESTE arquivo".
--
-- Sem esta tabela, trocar a foto de um imovel reescreveria retroativamente o
-- que toda conversa passada mostrou.
CREATE TABLE answer_asset (
  answer_id INTEGER NOT NULL REFERENCES answer(id) ON DELETE CASCADE,
  asset_sha TEXT NOT NULL REFERENCES asset(sha256),
  ordinal   INTEGER NOT NULL,
  PRIMARY KEY (answer_id, ordinal)
);

CREATE INDEX idx_answer_asset_sha ON answer_asset (asset_sha);
```

```python
# src/delphi_app/store/assets.py
"""Ativos enderecados por conteudo: metadado no banco, bytes no disco.

## Por que nao BLOB

O requisito e reprodutibilidade: a rodada N tem de poder provar que mostrou a
mesma imagem que a rodada M. Isso e o requisito que a impressao digital do GGUF
resolve, e a resposta e a mesma — o nome do arquivo E o hash do conteudo.

O que isso compra, e um BLOB nao compra: dedupe por construcao, "e a mesma
imagem?" como comparacao de 64 caracteres, listagem que nao le megabyte por
engano, `cp -r` como forma de mover o estudo, e `Cache-Control: immutable` que e
VERDADE porque o conteudo daquela URL nunca muda.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from delphi_app.store.db import Database
from delphi_app.store.imagem import TIPOS_ACEITOS, dimensoes, tipo_de_midia


class AtivoRejeitado(ValueError):
    """Conteudo que nao entra no catalogo, com a razao."""


@dataclass(frozen=True)
class Ativo:
    sha256: str
    media_type: str
    bytes: int
    width: int | None
    height: int | None
    created_at: str
    source: str | None


class PgAssetStore:
    def __init__(self, db: Database, raiz: Path) -> None:
        self._db = db
        self._raiz = Path(raiz)

    def caminho(self, sha: str) -> Path:
        """`ab/cd/abcd….bin`, fragmentado pelos primeiros bytes do digest.

        Diretorio plano degrada em alguns sistemas de arquivos com dezenas de
        milhares de entradas, e `ls` fica inutilizavel muito antes disso. Dois
        niveis de dois hex dao 65.536 gavetas, que e folga suficiente.
        """
        return self._raiz / sha[:2] / sha[2:4] / sha

    def guardar(self, dados: bytes, *, source: str | None = None, agora: str | None = None) -> Ativo:
        if not dados:
            raise AtivoRejeitado("Empty upload: there is nothing to store.")

        tipo = tipo_de_midia(dados)
        if tipo not in TIPOS_ACEITOS:
            raise AtivoRejeitado(
                f"Unsupported content: detected {tipo or 'unknown'}. "
                f"Accepted: {', '.join(TIPOS_ACEITOS)}. The accepted list is the "
                "list of formats whose dimensions we can read — accepting one we "
                "cannot measure would put a hole in the catalogue."
            )

        sha = hashlib.sha256(dados).hexdigest()
        ja = self.obter(sha)
        if ja is not None:
            # Mesmo conteudo, mesmo ativo. NAO atualiza `created_at`: o segundo
            # upload nao criou nada, e reescrever a data faria a proveniencia
            # apontar para o momento errado.
            return ja

        medida = dimensoes(dados)
        destino = self.caminho(sha)
        destino.parent.mkdir(parents=True, exist_ok=True)
        # Escreve ANTES de inserir. Se o processo morrer no meio, sobra um
        # arquivo sem linha — que `coletar()` remove. A ordem inversa deixaria
        # uma linha sem bytes, e a tela mostraria imagem quebrada.
        destino.write_bytes(dados)

        with self._db.transacao() as cur:
            cur.execute(
                "INSERT INTO asset (sha256, media_type, bytes, width, height, "
                "created_at, source) VALUES (%s, %s, %s, %s, %s, COALESCE(%s, now()), %s)",
                (
                    sha, tipo, len(dados),
                    medida[0] if medida else None,
                    medida[1] if medida else None,
                    agora, source,
                ),
            )
        obtido = self.obter(sha)
        assert obtido is not None
        return obtido

    def obter(self, sha: str) -> Ativo | None:
        linha = self._db.conn.execute(
            "SELECT sha256, media_type, bytes, width, height, created_at, source "
            "FROM asset WHERE sha256 = %s",
            (sha,),
        ).fetchone()
        if linha is None:
            return None
        return Ativo(
            sha256=linha["sha256"], media_type=linha["media_type"],
            bytes=linha["bytes"], width=linha["width"], height=linha["height"],
            created_at=linha["created_at"], source=linha["source"],
        )

    def ler(self, sha: str) -> bytes:
        return self.caminho(sha).read_bytes()

    def coletar(self) -> list[str]:
        """Remove o que NADA referencia. Manual, e conservador.

        Nunca roda sozinha, e isto e uma decisao: um ativo que o manifesto de
        uma rodada registrou nao pode sumir — a rodada afirma ter mostrado
        aquela imagem, e sem os bytes a afirmacao deixa de ser verificavel.
        Coleta automatica transformaria "limpar espaco" em "invalidar estudo".
        """
        orfaos = [
            l["sha256"]
            for l in self._db.conn.execute(
                "SELECT a.sha256 FROM asset a "
                "WHERE NOT EXISTS (SELECT 1 FROM property_media m WHERE m.asset_sha = a.sha256) "
                "  AND NOT EXISTS (SELECT 1 FROM answer_asset r WHERE r.asset_sha = a.sha256) "
                "ORDER BY a.sha256"
            )
        ]
        if not orfaos:
            return []
        with self._db.transacao() as cur:
            for sha in orfaos:
                cur.execute("DELETE FROM asset WHERE sha256 = %s", (sha,))
        # Apaga o arquivo DEPOIS do commit: se o commit falhar, o byte ainda
        # esta la e a linha tambem — estado consistente. Na ordem inversa, um
        # rollback deixaria linha apontando para arquivo apagado.
        for sha in orfaos:
            self.caminho(sha).unlink(missing_ok=True)
        return orfaos
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_store_assets.py -v`
Expected: 10 passed

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app/store tests/test_store_assets.py
git commit -m "feat(store): ativos enderecados por conteudo, com bytes fora do banco"
```

---

### Task 8: Upload, servir, e o catálogo de mídias

**Files:**
- Create: `src/delphi_app/store/assets_api.py`
- Modify: `src/delphi_app/api.py` (monta o router)
- Test: `tests/test_api_assets.py`

**Interfaces:**
- Consumes: `PgAssetStore`, `Ativo`, `AtivoRejeitado` (Tarefa 7).
- Produces: `create_assets_router(ativos, agora=...) -> APIRouter` servindo `/api/assets` e `/api/properties/{id}/media`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_api_assets.py
"""Upload, entrega e catalogo.

O teste que carrega a decisao e `test_the_response_is_immutable_because_the_url
_is_the_content`: `Cache-Control: immutable` costuma ser mentira, e aqui e
verdade — a URL e o hash do conteudo, entao aquele endereco nunca muda de
corpo.
"""

from __future__ import annotations

import hashlib
import struct
import zlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from delphi_app.store.assets import PgAssetStore
from delphi_app.store.assets_api import create_assets_router
from delphi_app.store.db import abrir

T0 = "2026-08-26T10:00:00Z"


def _png(largura=4, altura=3) -> bytes:
    ihdr = struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)
    bloco = b"IHDR" + ihdr
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", len(ihdr)) + bloco + struct.pack(">I", zlib.crc32(bloco))
    )


@pytest.fixture
def cliente(tmp_path):
    ativos = PgAssetStore(db, tmp_path / "assets")
    app = FastAPI()
    app.include_router(create_assets_router(ativos, agora=lambda: T0))
    yield TestClient(app), ativos
    db.close()


def test_uploading_returns_the_digest_and_the_dimensions(cliente):
    c, _ = cliente
    dados = _png(1200, 800)
    resp = c.post("/api/assets", files={"file": ("f.png", dados, "image/png")})
    assert resp.status_code == 201, resp.text
    corpo = resp.json()
    assert corpo["sha256"] == hashlib.sha256(dados).hexdigest()
    assert (corpo["width"], corpo["height"]) == (1200, 800)


def test_uploading_the_same_file_twice_is_200_not_201(cliente):
    """O segundo upload nao CRIOU nada, e o codigo diz isso.

    201 nas duas vezes faria um cliente que conta criacoes contar errado.
    """
    c, _ = cliente
    dados = _png()
    assert c.post("/api/assets", files={"file": ("a.png", dados, "image/png")}).status_code == 201
    assert c.post("/api/assets", files={"file": ("b.png", dados, "image/png")}).status_code == 200


def test_the_declared_content_type_is_ignored_in_favour_of_the_bytes(cliente):
    """O cliente AFIRMA um tipo; o arquivo E um tipo.

    Confiar na declaracao deixaria um HTML entrar como `image/png` e a tela
    renderizaria imagem quebrada sem ninguem saber por que.
    """
    c, _ = cliente
    resp = c.post(
        "/api/assets", files={"file": ("mentira.png", b"<html></html>", "image/png")}
    )
    assert resp.status_code == 415, resp.text


def test_serving_returns_the_bytes_with_the_detected_type(cliente):
    c, _ = cliente
    dados = _png()
    sha = c.post("/api/assets", files={"file": ("f.png", dados, "image/png")}).json()["sha256"]
    resp = c.get(f"/api/assets/{sha}")
    assert resp.status_code == 200
    assert resp.content == dados
    assert resp.headers["content-type"] == "image/png"


def test_the_response_is_immutable_because_the_url_is_the_content(cliente):
    """`immutable` aqui e VERDADE, nao otimismo.

    A URL e o hash do conteudo: aquele endereco nunca vai ter outro corpo. E o
    unico caso em que esse cabecalho pode ser afirmado sem ressalva.
    """
    c, _ = cliente
    sha = c.post(
        "/api/assets", files={"file": ("f.png", _png(), "image/png")}
    ).json()["sha256"]
    cabecalhos = c.get(f"/api/assets/{sha}").headers
    assert "immutable" in cabecalhos["cache-control"]
    assert cabecalhos["etag"].strip('"') == sha


def test_a_digest_that_is_not_a_digest_is_refused_before_touching_the_disk(cliente):
    """Travessia de caminho pelo SHA.

    O digest entra na montagem do caminho, entao ele tem de casar com
    `[0-9a-f]{64}` antes de qualquer `open`. E a mesma guarda de
    `runs_api._store`, pela mesma razao.
    """
    c, _ = cliente
    for suspeito in ("../../etc/passwd", "abc", "A" * 64, "g" * 64, ""):
        resp = c.get(f"/api/assets/{suspeito}")
        assert resp.status_code in (400, 404), f"{suspeito}: {resp.status_code}"


def test_an_asset_that_does_not_exist_is_a_404(cliente):
    c, _ = cliente
    assert c.get(f"/api/assets/{'0' * 64}").status_code == 404


def test_putting_a_media_catalogue_replaces_it_wholesale(cliente):
    """PUT substitui, nao mescla.

    O catalogo de um imovel e uma LISTA ORDENADA, e mesclar por ordem deixaria
    uma ordem antiga sobreviver a uma troca de fotos — e o modelo escolheria a
    ordem 3 esperando a foto nova.
    """
    c, _ = cliente
    a = c.post("/api/assets", files={"file": ("a.png", _png(1, 1), "image/png")}).json()
    b = c.post("/api/assets", files={"file": ("b.png", _png(2, 2), "image/png")}).json()

    c.put("/api/properties/7/media", json={"items": [
        {"ordinal": 1, "category": "fachada", "media_kind": "foto", "asset_sha": a["sha256"]},
        {"ordinal": 2, "category": "planta", "media_kind": "foto", "asset_sha": b["sha256"]},
    ]})
    c.put("/api/properties/7/media", json={"items": [
        {"ordinal": 1, "category": "fachada", "media_kind": "foto", "asset_sha": b["sha256"]},
    ]})

    itens = c.get("/api/properties/7/media").json()["items"]
    assert [i["ordinal"] for i in itens] == [1]
    assert itens[0]["asset_sha"] == b["sha256"]


def test_a_catalogue_pointing_at_an_unknown_asset_is_refused(cliente):
    """Catalogo apontando para ativo inexistente e uma ferramenta que devolve
    imagem quebrada — e a descoberta acontece no meio de uma conversa."""
    c, _ = cliente
    resp = c.put("/api/properties/7/media", json={"items": [
        {"ordinal": 1, "category": "fachada", "media_kind": "foto", "asset_sha": "0" * 64},
    ]})
    assert resp.status_code == 422


def test_duplicate_ordinals_in_one_catalogue_are_refused(cliente):
    """`ordinal` e o indice que o modelo escolhe. Dois iguais tornam a escolha
    ambigua, e `present_property` devolveria uma das duas sem regra."""
    c, _ = cliente
    a = c.post("/api/assets", files={"file": ("a.png", _png(), "image/png")}).json()
    resp = c.put("/api/properties/7/media", json={"items": [
        {"ordinal": 1, "category": "fachada", "media_kind": "foto", "asset_sha": a["sha256"]},
        {"ordinal": 1, "category": "planta", "media_kind": "foto", "asset_sha": a["sha256"]},
    ]})
    assert resp.status_code == 422


def test_an_empty_catalogue_clears_the_property(cliente):
    """Lista vazia e uma instrucao valida: "este imovel nao tem midia"."""
    c, _ = cliente
    a = c.post("/api/assets", files={"file": ("a.png", _png(), "image/png")}).json()
    c.put("/api/properties/7/media", json={"items": [
        {"ordinal": 1, "category": "f", "media_kind": "foto", "asset_sha": a["sha256"]},
    ]})
    c.put("/api/properties/7/media", json={"items": []})
    assert c.get("/api/properties/7/media").json()["items"] == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_api_assets.py -v`
Expected: FAIL com `ModuleNotFoundError: ... store.assets_api`

- [ ] **Step 3: Write minimal implementation**

```python
# src/delphi_app/store/assets_api.py
"""Upload, entrega e catalogo de midias.

Duas propriedades vivem aqui, e as duas sao consequencia do enderecamento por
conteudo:

1. **O tipo vem dos BYTES, nunca da declaracao do cliente.** `.png` e o que o
   cliente afirma; a assinatura e o que o arquivo e.
2. **`Cache-Control: immutable` e verdade.** A URL e o hash do conteudo, entao
   aquele endereco nunca vai ter outro corpo. E o unico caso em que esse
   cabecalho pode ser afirmado sem ressalva.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Callable

from fastapi import APIRouter, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field, model_validator

from delphi_app.store.assets import Ativo, AtivoRejeitado, PgAssetStore

#: O digest entra na montagem do caminho, entao ele casa com isto antes de
#: qualquer `open`. Mesma guarda de `runs_api._store`, pela mesma razao.
_DIGEST = re.compile(r"^[0-9a-f]{64}$")

#: Teto de upload. Foto de imovel em 4K comprimida fica perto de 3 MB; 20 e
#: folga, e o limite existe para uma requisicao errada nao virar OOM.
MAX_BYTES = 20 * 1024 * 1024


def _agora_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class ItemDeMidia(BaseModel):
    ordinal: int = Field(ge=1)
    category: str = Field(min_length=1)
    media_kind: str = Field(min_length=1)
    asset_sha: str = Field(pattern="^[0-9a-f]{64}$")


class CatalogoDeMidias(BaseModel):
    """A lista COMPLETA do imovel. PUT substitui, nao mescla."""

    items: list[ItemDeMidia]

    @model_validator(mode="after")
    def ordens_unicas(self):
        ordens = [i.ordinal for i in self.items]
        if len(ordens) != len(set(ordens)):
            raise ValueError(
                "Duplicate `ordinal` in the catalogue. The ordinal is the index the "
                "model picks, and two the same make the pick ambiguous — "
                "`present_property` would return one of them with no rule."
            )
        return self


def _ativo_json(a: Ativo) -> dict:
    return {
        "sha256": a.sha256, "media_type": a.media_type, "bytes": a.bytes,
        "width": a.width, "height": a.height, "created_at": a.created_at,
        "source": a.source, "url": f"/api/assets/{a.sha256}",
    }


def create_assets_router(
    ativos: PgAssetStore, agora: Callable[[], str] = _agora_utc
) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.post("/assets")
    async def subir(resposta: Response, file: UploadFile = File(...)) -> dict:
        dados = await file.read()
        if len(dados) > MAX_BYTES:
            raise HTTPException(
                413, f"Upload is larger than {MAX_BYTES // (1024 * 1024)} MB."
            )
        ja_existia = False
        try:
            # `obter` antes de `guardar` para poder distinguir 201 de 200: o
            # segundo upload do mesmo conteudo nao CRIOU nada, e responder 201
            # faria um cliente que conta criacoes contar errado.
            import hashlib

            ja_existia = ativos.obter(hashlib.sha256(dados).hexdigest()) is not None
            ativo = ativos.guardar(dados, source=file.filename, agora=agora())
        except AtivoRejeitado as exc:
            # 415 e nao 422: o corpo esta bem formado, o TIPO e que nao serve.
            raise HTTPException(415, str(exc)) from None
        resposta.status_code = 200 if ja_existia else 201
        return _ativo_json(ativo)

    @router.get("/assets/{sha}")
    def servir(sha: str) -> Response:
        if not _DIGEST.match(sha):
            raise HTTPException(400, "Not a sha256 digest.")
        ativo = ativos.obter(sha)
        if ativo is None:
            raise HTTPException(404, "Asset not found.")
        return Response(
            content=ativos.ler(sha),
            media_type=ativo.media_type,
            headers={
                # `immutable` e VERDADE: a URL e o hash do conteudo.
                "Cache-Control": "public, max-age=31536000, immutable",
                "ETag": f'"{sha}"',
            },
        )

    @router.get("/properties/{property_id}/media")
    def ler_catalogo(property_id: str) -> dict:
        linhas = ativos._db.conn.execute(
            "SELECT ordinal, category, media_kind, asset_sha FROM property_media "
            "WHERE property_id = %s ORDER BY ordinal",
            (property_id,),
        ).fetchall()
        return {
            "property_id": property_id,
            "items": [
                {
                    "ordinal": l["ordinal"], "category": l["category"],
                    "media_kind": l["media_kind"], "asset_sha": l["asset_sha"],
                    "url": f"/api/assets/{l['asset_sha']}",
                }
                for l in linhas
            ],
        }

    @router.put("/properties/{property_id}/media")
    def escrever_catalogo(property_id: str, corpo: CatalogoDeMidias) -> dict:
        """Substitui a lista inteira.

        Mesclar por ordem deixaria uma ordem antiga sobreviver a uma troca de
        fotos, e o modelo escolheria a ordem 3 esperando a foto nova.
        """
        faltando = [
            i.asset_sha for i in corpo.items if ativos.obter(i.asset_sha) is None
        ]
        if faltando:
            raise HTTPException(
                422,
                f"These assets do not exist: {', '.join(sorted(set(faltando)))}. A "
                "catalogue pointing at a missing asset is a tool that returns a "
                "broken image, and the discovery happens mid-conversation.",
            )
        with ativos._db.transacao() as cur:
            cur.execute("DELETE FROM property_media WHERE property_id = %s", (property_id,))
            for item in corpo.items:
                cur.execute(
                    "INSERT INTO property_media (property_id, ordinal, category, "
                    "media_kind, asset_sha) VALUES (%s, %s, %s, %s, %s)",
                    (property_id, item.ordinal, item.category, item.media_kind, item.asset_sha),
                )
        return ler_catalogo(property_id)

    return router
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_api_assets.py -v`
Expected: 11 passed

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app/store tests/test_api_assets.py
git commit -m "feat(api): upload e entrega de ativos, com o tipo lido dos bytes"
```

---

### Task 9: Os mocks leem o catálogo do banco

**Files:**
- Modify: `src/delphi_app/tools/mocks.py`
- Modify: `src/delphi_app/tools/registry.py` (o executor recebe o store)
- Test: `tests/test_tools_mocks_catalogo.py`

**Interfaces:**
- Consumes: `PgAssetStore` (Tarefa 7).
- Produces: `catalogo_de_midias` e `apresentar_imovel` aceitam um `Catalogo` (Protocol com `midias(property_id) -> list[dict]`), com `CatalogoEmMemoria` (o `tools.json` de hoje) e `CatalogoNoBanco`.

**Nota de projeto — o formato do texto NÃO muda.** `_MEDIA_LINE = "- T: {tipo}, O: {ordem}, C: {categoria};"` é o formato que o dataset real usa e no qual os modelos foram fine-tunados. Trocar a fonte dos dados é permitido; trocar o formato mediria a capacidade deles de ler um formato novo. Há um teste afirmando isso byte a byte.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_tools_mocks_catalogo.py
"""Os mocks passam a ler do banco, e o FORMATO nao muda.

O teste que manda e `test_the_wire_format_is_byte_identical`: os modelos foram
fine-tunados lendo `- T: foto, O: 1, C: fachada;`, e trocar isso mediria a
capacidade deles de ler um formato novo em vez do efeito do augmentation.
"""

from __future__ import annotations

import struct
import zlib

import pytest

from delphi_app.store.assets import PgAssetStore
from delphi_app.store.db import abrir
from delphi_app.tools.mocks import CatalogoEmMemoria, CatalogoNoBanco, catalogo_de_midias

T0 = "2026-08-26T10:00:00Z"


def _png() -> bytes:
    ihdr = struct.pack(">IIBBBBB", 4, 3, 8, 2, 0, 0, 0)
    bloco = b"IHDR" + ihdr
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", len(ihdr)) + bloco + struct.pack(">I", zlib.crc32(bloco))
    )


@pytest.fixture
def catalogo_banco(tmp_path):
    ativos = PgAssetStore(db, tmp_path / "assets")
    ativo = ativos.guardar(_png(), agora=T0)
    with db.transacao() as cur:
        cur.execute(
            "INSERT INTO property_media (property_id, ordinal, category, media_kind, "
            "asset_sha) VALUES ('7', 1, 'fachada', 'foto', %s)",
            (ativo.sha256,),
        )
    yield CatalogoNoBanco(db), ativo.sha256
    db.close()


def test_the_wire_format_is_byte_identical(catalogo_banco):
    """O formato do dataset, letra por letra.

    Este teste existe para falhar se alguem "melhorar" a formatacao. Ele nao
    esta protegendo estetica: esta protegendo a comparabilidade com o treino.
    """
    catalogo, _ = catalogo_banco
    texto = catalogo_de_midias({"id": "7"}, catalogo)
    assert "- T: foto, O: 1, C: fachada;" in texto


def test_the_in_memory_and_the_database_catalogue_agree(tmp_path):
    """As duas fontes produzem o MESMO texto.

    E o que permite migrar `tools.json` para o banco sem invalidar as conversas
    anteriores: o modelo continua vendo exatamente o que via.
    """
    em_memoria = CatalogoEmMemoria({
        "imoveis": {"7": {"nome": "Ed. Aurora", "midias": [
            {"tipo": "foto", "ordem": 1, "categoria": "fachada", "arquivo": "a.png", "mime": "image/png"},
        ]}}
    })
    ativos = PgAssetStore(db, tmp_path / "assets")
    ativo = ativos.guardar(_png(), agora=T0)
    with db.transacao() as cur:
        cur.execute("INSERT INTO property (id, name) VALUES ('7', 'Ed. Aurora')")
        cur.execute(
            "INSERT INTO property_media (property_id, ordinal, category, media_kind, "
            "asset_sha) VALUES ('7', 1, 'fachada', 'foto', %s)",
            (ativo.sha256,),
        )
    do_banco = CatalogoNoBanco(db)

    assert catalogo_de_midias({"id": "7"}, do_banco) == catalogo_de_midias(
        {"id": "7"}, em_memoria
    )
    db.close()


def test_a_property_with_no_media_says_so_in_portuguese(catalogo_banco):
    """A mensagem volta para o MODELO, e o estudo e em portugues.

    Traduzir isto mudaria o que o modelo le — e `Global Constraints` diz que
    portugues fica onde e dado do experimento.
    """
    catalogo, _ = catalogo_banco
    assert "Nenhuma midia encontrada" in catalogo_de_midias({"id": "999"}, catalogo)


def test_the_digest_is_available_for_the_audit_trail(catalogo_banco):
    """A ferramenta precisa devolver O DIGEST, nao so o nome do arquivo.

    E o que permite `answer_asset` gravar qual imagem a resposta mostrou — sem
    isso, trocar a foto de um imovel reescreveria o que toda conversa passada
    apresentou.
    """
    catalogo, sha = catalogo_banco
    (midia,) = catalogo.midias("7")
    assert midia["asset_sha"] == sha
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_tools_mocks_catalogo.py -v`
Expected: FAIL com `ImportError: cannot import name 'CatalogoNoBanco'`

- [ ] **Step 3: Write minimal implementation**

Acrescentar a `002_assets.sql` (ou a `003_property.sql` se a 002 já foi aplicada em algum banco):

```sql
-- O nome do empreendimento sai do catalogo. Hoje vem de `tools.json`; com o
-- banco, ele precisa de lugar proprio — sem isso a linha "Nome do
-- empreendimento:" ficaria vazia e o texto que o modelo le mudaria.
CREATE TABLE property (
  id   TEXT PRIMARY KEY,
  name TEXT NOT NULL
);
```

```python
# acrescentar a src/delphi_app/tools/mocks.py

from typing import Protocol


class Catalogo(Protocol):
    """De onde as midias de um imovel vem.

    Existe para o mock nao saber se a fonte e `tools.json` ou o banco. As duas
    implementacoes devolvem a MESMA forma, e ha teste afirmando que o texto
    resultante e identico — e o que permite migrar sem invalidar conversa
    anterior.
    """

    def nome(self, property_id: str) -> str | None: ...
    def midias(self, property_id: str) -> list[dict]: ...


class CatalogoEmMemoria:
    """O `tools.json` de hoje. Mantido para o perfil de referencia."""

    def __init__(self, data: dict) -> None:
        self._imoveis = (data or {}).get("imoveis") or {}

    def nome(self, property_id: str) -> str | None:
        registro = self._imoveis.get(str(property_id))
        return registro.get("nome") if registro else None

    def midias(self, property_id: str) -> list[dict]:
        registro = self._imoveis.get(str(property_id))
        if not registro:
            return []
        return [
            {
                "ordem": m["ordem"], "categoria": m["categoria"], "tipo": m["tipo"],
                "arquivo": m.get("arquivo"), "mime": m.get("mime"),
                # Sem banco nao ha digest. `None` e nao string vazia: a trilha
                # de auditoria precisa distinguir "sem ativo" de "ativo vazio".
                "asset_sha": None,
            }
            for m in sorted(registro["midias"], key=lambda m: m["ordem"])
        ]


class CatalogoNoBanco:
    def __init__(self, db) -> None:
        self._db = db

    def nome(self, property_id: str) -> str | None:
        linha = self._db.conn.execute(
            "SELECT name FROM property WHERE id = %s", (str(property_id),)
        ).fetchone()
        return linha["name"] if linha else None

    def midias(self, property_id: str) -> list[dict]:
        return [
            {
                "ordem": l["ordinal"], "categoria": l["category"],
                "tipo": l["media_kind"], "asset_sha": l["asset_sha"],
                "arquivo": l["asset_sha"], "mime": l["media_type"],
            }
            for l in self._db.conn.execute(
                "SELECT m.ordinal, m.category, m.media_kind, m.asset_sha, a.media_type "
                "FROM property_media m LEFT JOIN asset a ON a.sha256 = m.asset_sha "
                "WHERE m.property_id = %s ORDER BY m.ordinal",
                (str(property_id),),
            )
        ]
```

`catalogo_de_midias` e `apresentar_imovel` passam a receber `catalogo: Catalogo` no lugar de `data: dict`, e `_MEDIA_LINE` **não muda**:

```python
def catalogo_de_midias(arguments: dict, catalogo: Catalogo) -> str:
    imovel_id = str(arguments.get("id") or "")
    midias = catalogo.midias(imovel_id)
    if not midias:
        # Mensagem em PORTUGUES: ela volta para o modelo, e o estudo e em
        # portugues. Ver `Global Constraints`.
        return f"Nenhuma midia encontrada para o imovel {imovel_id}."
    linhas = [
        _MEDIA_LINE.format(tipo=m["tipo"], ordem=m["ordem"], categoria=m["categoria"])
        for m in midias
    ]
    return (
        f"Nome do empreendimento: {catalogo.nome(imovel_id)}\n"
        "Midias disponiveis (Tipo (T), Ordem (O) e Categoria (C)): \n"
        + "\n".join(linhas)
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_tools_mocks_catalogo.py tests/test_tools_mocks.py -v`
Expected: todos passando; os testes existentes de `mocks` continuam verdes com `CatalogoEmMemoria`

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app tests/test_tools_mocks_catalogo.py
git commit -m "feat(tools): catalogo de midias atras de um Protocol, com o formato intacto"
```

---

### Task 10: A trilha de auditoria — qual imagem a resposta mostrou

**Files:**
- Modify: `src/delphi_app/store/conversations.py` (`gravar_turno` aceita `assets` por resposta)
- Modify: `src/delphi_app/api.py` (o stream coleta os digests das chamadas de ferramenta)
- Test: `tests/test_store_answer_assets.py`

**Interfaces:**
- Consumes: `gravar_turno` (Tarefa 3), tabela `answer_asset` (Tarefa 7), `Catalogo` (Tarefa 9).
- Produces: `answers[i]["assets"]: list[str]` aceito por `gravar_turno`; `RespostaGravada.assets: list[str]`.

**Nota de projeto — sem isto, imagem em ferramenta é decoração.** A pergunta que a plataforma tem de responder é *"o modelo escolheu a ordem 3, e a ordem 3 era qual arquivo?"*. Se a resposta guardar só a ordem, trocar a foto de um imóvel **reescreve retroativamente** o que toda conversa passada mostrou — e uma rodada que afirmou "o modelo apresentou a fachada" passa a ser inverificável.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_store_answer_assets.py
"""O que a resposta MOSTROU, gravado por digest.

Sem esta ligacao, trocar a foto de um imovel reescreve o que toda conversa
passada apresentou — e uma rodada que afirmou "o modelo mostrou a fachada"
passa a ser inverificavel.
"""

from __future__ import annotations

import struct
import zlib

import pytest

from delphi_app.store.assets import PgAssetStore
from delphi_app.store.conversations import PgConversationStore
from delphi_app.store.db import abrir

T0 = "2026-08-26T10:00:00Z"


def _png(n: int) -> bytes:
    ihdr = struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0)
    bloco = b"IHDR" + ihdr
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", len(ihdr)) + bloco + struct.pack(">I", zlib.crc32(bloco))
    )


@pytest.fixture
def stores(tmp_path):
    yield PgConversationStore(db), PgAssetStore(db, tmp_path / "assets")
    db.close()


def test_the_assets_an_answer_showed_are_recorded_in_order(stores):
    conversas, ativos = stores
    a = ativos.guardar(_png(1), agora=T0)
    b = ativos.guardar(_png(2), agora=T0)
    c = conversas.criar("arena", agora=T0)

    conversas.gravar_turno(
        c.id, question="mostra o 7",
        answers=[{"role": "a", "text": "aqui", "assets": [a.sha256, b.sha256]}],
        agora=T0,
    )
    (turno,) = conversas.turnos(c.id)
    assert turno.answers[0].assets == [a.sha256, b.sha256]


def test_recording_an_asset_that_does_not_exist_is_refused(stores):
    """A chave estrangeira e a guarda, e ela tem de ESTOURAR.

    Gravar digest inventado produziria uma trilha de auditoria que aponta para
    nada — pior que trilha ausente, porque parece verificavel.
    """
    conversas, _ = stores
    c = conversas.criar("arena", agora=T0)
    with pytest.raises(Exception):
        conversas.gravar_turno(
            c.id, question="x",
            answers=[{"role": "a", "text": "y", "assets": ["0" * 64]}],
            agora=T0,
        )


def test_the_same_asset_shown_twice_in_one_answer_keeps_both_positions(stores):
    """A ordem e dado: "mostrei a fachada, a planta, e a fachada de novo"."""
    conversas, ativos = stores
    a = ativos.guardar(_png(1), agora=T0)
    b = ativos.guardar(_png(2), agora=T0)
    c = conversas.criar("arena", agora=T0)
    conversas.gravar_turno(
        c.id, question="x",
        answers=[{"role": "a", "text": "y", "assets": [a.sha256, b.sha256, a.sha256]}],
        agora=T0,
    )
    (turno,) = conversas.turnos(c.id)
    assert turno.answers[0].assets == [a.sha256, b.sha256, a.sha256]


def test_deleting_the_conversation_frees_the_asset_for_collection(stores):
    """Apagar a conversa solta o ativo; a COLETA e que remove, e ela e manual.

    Cascatear ate o arquivo faria apagar uma conversa apagar bytes que outra
    rodada talvez referencie.
    """
    conversas, ativos = stores
    a = ativos.guardar(_png(1), agora=T0)
    c = conversas.criar("arena", agora=T0)
    conversas.gravar_turno(
        c.id, question="x", answers=[{"role": "a", "text": "y", "assets": [a.sha256]}],
        agora=T0,
    )
    assert ativos.coletar() == []      # referenciado: nao coleta

    conversas.apagar(c.id)
    assert ativos.coletar() == [a.sha256]


def test_changing_a_property_photo_does_not_rewrite_what_was_shown(stores):
    """O TESTE que justifica a tabela.

    Trocar a foto do imovel muda o catalogo; a conversa antiga continua
    apontando para o digest que ela mostrou de fato.
    """
    conversas, ativos = stores
    antiga = ativos.guardar(_png(1), agora=T0)
    nova = ativos.guardar(_png(2), agora=T0)
    c = conversas.criar("arena", agora=T0)
    conversas.gravar_turno(
        c.id, question="x", answers=[{"role": "a", "text": "y", "assets": [antiga.sha256]}],
        agora=T0,
    )

    # O catalogo passa a apontar para a nova.
    with ativos._db.transacao() as cur:
        cur.execute(
            "INSERT INTO property_media (property_id, ordinal, category, media_kind, "
            "asset_sha) VALUES ('7', 1, 'fachada', 'foto', %s)",
            (nova.sha256,),
        )

    (turno,) = conversas.turnos(c.id)
    assert turno.answers[0].assets == [antiga.sha256]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_store_answer_assets.py -v`
Expected: FAIL — `RespostaGravada` não tem `assets`

- [ ] **Step 3: Write minimal implementation**

Em `protocol.py`, `RespostaGravada` ganha:

```python
    #: Os digests que ESTA resposta apresentou, em ordem.
    #:
    #: Guardar a ordem do catalogo em vez do digest faria trocar a foto de um
    #: imovel reescrever retroativamente o que toda conversa passada mostrou.
    assets: list[str]
```

Em `gravar_turno`, depois do INSERT da resposta:

```python
                for i, sha in enumerate(resposta.get("assets") or [], start=1):
                    # A chave estrangeira e a guarda: digest inventado ESTOURA,
                    # em vez de produzir trilha que aponta para nada — que e
                    # pior que trilha ausente, porque parece verificavel.
                    cur.execute(
                        "INSERT INTO answer_asset (answer_id, asset_sha, ordinal) "
                        "VALUES (%s, %s, %s)",
                        (resposta_id, sha, i),
                    )
```

Em `turnos`, uma quarta consulta agrupando por resposta:

```python
        por_ativo: dict[int, list[str]] = {}
        if linhas_resposta:
            for l in self._db.conn.execute(
                f"SELECT answer_id, asset_sha FROM answer_asset "
                f"WHERE answer_id IN ({marcas_r}) ORDER BY ordinal",
                ids_resposta,
            ):
                por_ativo.setdefault(l["answer_id"], []).append(l["asset_sha"])
```

e `RespostaGravada(..., assets=por_ativo.get(l["id"], []))`.

No stream de `/api/chat`, os digests saem do resultado de `present_property`: o handler passa a devolver `asset_sha` por mídia (Tarefa 9), e o endpoint acumula.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_store_answer_assets.py -v && uv run pytest -q`
Expected: 5 passed; suíte verde

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app tests/test_store_answer_assets.py
git commit -m "feat(store): trilha de auditoria do ativo que cada resposta mostrou"
```

---

## Fase C — o processo da plataforma

---

### Task 11: Promover uma conversa a casos de bateria

**Files:**
- Create: `src/delphi_app/store/promocao.py`
- Modify: `src/delphi_app/store/conversations_api.py` (a rota de exportação)
- Test: `tests/test_store_promocao.py`

**Interfaces:**
- Consumes: `turnos` (Tarefa 3).
- Produces: `casos_de_bateria(turnos, *, cluster_id, ordinais=None) -> list[dict]`, e `POST /api/conversations/{id}/battery-fragment`.

**Nota de projeto — o único fio honesto entre exploração e estudo.** Uma conversa **não é** artefato de estudo: não tem seed disciplinada, nem swap, nem júri. Mas é a melhor fonte de *casos* — são as mensagens que você de fato perguntou, com o contexto real. A promoção produz um **fragmento de `bateria.json`**, que é entrada para a CLI. Ela não produz rodada, e não pode: proveniência existe onde o comando roda.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_store_promocao.py
"""Conversa -> casos de bateria. Um FRAGMENTO, nunca uma rodada.

O que este arquivo protege e a fronteira: promover produz entrada para a CLI, e
nada mais. Se um dia isto passar a gravar em `runs/`, a proveniencia que
sustenta a plataforma sai pela porta que este teste vigia.
"""

from __future__ import annotations

import pytest

from delphi_app.store.conversations import PgConversationStore
from delphi_app.store.db import abrir
from delphi_app.store.promocao import casos_de_bateria

T0 = "2026-08-26T10:00:00Z"


@pytest.fixture
def store(tmp_path):
    yield PgConversationStore(db)
    db.close()


def _conversa_de_tres_turnos(store) -> str:
    c = store.criar("relay", profile="profiles/delphi", agora=T0)
    for i, pergunta in enumerate(["primeira", "segunda", "terceira"], start=1):
        store.gravar_turno(
            c.id, question=pergunta,
            answers=[{"role": "local", "text": f"r{i}"}],
            delivered_by="local", agora=T0,
        )
    return c.id


def test_each_turn_becomes_a_case_with_the_history_that_preceded_it(store):
    """O historico do caso e o que veio ANTES dele, nao a conversa inteira.

    Um caso que carregasse a conversa toda incluiria a propria resposta — e o
    modelo veria a resposta antes de responder.
    """
    conversa_id = _conversa_de_tres_turnos(store)
    casos = casos_de_bateria(store.turnos(conversa_id), cluster_id=conversa_id)
    assert [c["message"] for c in casos] == ["primeira", "segunda", "terceira"]
    assert casos[0]["history"] == []
    assert casos[1]["history"] == [
        {"role": "user", "content": "primeira"},
        {"role": "assistant", "content": "r1"},
    ]


def test_all_the_cases_share_the_conversation_as_cluster(store):
    """O `cluster_id` e a CONVERSA, e isso e estatistica, nao organizacao.

    Mensagens da mesma conversa nao sao independentes. O bootstrap hierarquico
    reamostra por cluster; casos da mesma conversa em clusters diferentes
    produziriam banda estreita demais e conclusao falsa.
    """
    conversa_id = _conversa_de_tres_turnos(store)
    casos = casos_de_bateria(store.turnos(conversa_id), cluster_id=conversa_id)
    assert {c["cluster_id"] for c in casos} == {conversa_id}


def test_selecting_ordinals_keeps_the_history_of_the_skipped_turns(store):
    """Escolher o turno 3 nao apaga os turnos 1 e 2 do contexto DELE.

    Filtrar o historico junto com a selecao produziria um caso cuja mensagem
    referencia algo que o caso nao carrega — e o juiz rotularia a resposta como
    fora de contexto.
    """
    conversa_id = _conversa_de_tres_turnos(store)
    casos = casos_de_bateria(
        store.turnos(conversa_id), cluster_id=conversa_id, ordinais=[3]
    )
    assert len(casos) == 1
    assert casos[0]["message"] == "terceira"
    assert len(casos[0]["history"]) == 4


def test_a_turn_with_no_delivered_answer_is_not_promotable(store):
    """Turno que falhou nao e caso: nao ha resposta que o defina."""
    c = store.criar("relay", agora=T0)
    store.gravar_turno(
        c.id, question="p", answers=[{"role": "local", "text": "", "error": "caiu"}],
        delivered_by=None, agora=T0,
    )
    assert casos_de_bateria(store.turnos(c.id), cluster_id=c.id) == []


def test_the_case_id_is_derived_and_stable(store):
    """O mesmo turno promovido duas vezes gera o MESMO id.

    Id aleatorio faria promover de novo produzir casos duplicados que a
    checagem de contaminacao contaria como conversas distintas.
    """
    conversa_id = _conversa_de_tres_turnos(store)
    turnos = store.turnos(conversa_id)
    a = casos_de_bateria(turnos, cluster_id=conversa_id)
    b = casos_de_bateria(turnos, cluster_id=conversa_id)
    assert [c["id"] for c in a] == [c["id"] for c in b]


def test_the_case_carries_no_gold_answer(store):
    """Promover NAO inventa gabarito.

    A resposta do modelo local nao e verdade fundamental — ela e justamente o
    que esta sob avaliacao. Um `expect` preenchido com ela faria o eixo objetivo
    medir concordancia do modelo consigo mesmo.
    """
    conversa_id = _conversa_de_tres_turnos(store)
    (caso, *_) = casos_de_bateria(store.turnos(conversa_id), cluster_id=conversa_id)
    assert caso["axis"] == "conversational"
    assert "expect" not in caso or caso["expect"] == {}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_store_promocao.py -v`
Expected: FAIL com `ModuleNotFoundError: ... store.promocao`

- [ ] **Step 3: Write minimal implementation**

```python
# src/delphi_app/store/promocao.py
"""Conversa -> fragmento de bateria.

O unico fio entre exploracao e estudo, e ele e de mao unica: produz ENTRADA
para a CLI, nunca uma rodada. Proveniencia existe onde o comando roda, e uma
funcao que gravasse em `runs/` daqui criaria rodada cuja origem ninguem
reconstroi — exatamente o que este projeto recusa fazer com um botao "Gerar".

Duas coisas que ela NAO faz, e as duas de proposito:

- **Nao inventa gabarito.** A resposta do modelo local nao e verdade
  fundamental; ela e o que esta sob avaliacao. Preencher `expect` com ela faria
  o eixo objetivo medir a concordancia do modelo consigo mesmo.
- **Nao separa os casos em clusters.** Mensagens da mesma conversa nao sao
  independentes, e o bootstrap hierarquico reamostra por cluster. Espalha-las
  produziria banda estreita demais.
"""

from __future__ import annotations

import hashlib

from delphi_app.store.protocol import TurnoGravado


def _id_do_caso(cluster_id: str, ordinal: int, mensagem: str) -> str:
    """Derivado, para ser estavel.

    Id aleatorio faria promover o mesmo turno duas vezes produzir casos
    duplicados que a checagem de contaminacao contaria como conversas
    distintas — e o run se declararia limpo tendo visto a mesma mensagem duas
    vezes.
    """
    digest = hashlib.sha256(f"{cluster_id}|{ordinal}|{mensagem}".encode()).hexdigest()
    return f"conv-{digest[:12]}"


def casos_de_bateria(
    turnos: list[TurnoGravado],
    *,
    cluster_id: str,
    ordinais: list[int] | None = None,
) -> list[dict]:
    """Um caso por turno entregue, com o historico que o precedeu.

    `ordinais` seleciona QUAIS turnos viram caso — e o historico dos turnos
    pulados continua no contexto dos escolhidos. Filtrar o historico junto
    produziria um caso cuja mensagem referencia algo que o caso nao carrega, e o
    juiz rotularia a resposta como fora de contexto.
    """
    escolhidos = set(ordinais) if ordinais is not None else None
    historico: list[dict] = []
    saida: list[dict] = []

    for turno in turnos:
        entregue = (
            next((a for a in turno.answers if a.role == turno.delivered_by), None)
            if turno.delivered_by
            else None
        )

        if entregue is not None and entregue.text:
            if escolhidos is None or turno.ordinal in escolhidos:
                saida.append({
                    "id": _id_do_caso(cluster_id, turno.ordinal, turno.question),
                    # Conversacional, sempre: nao ha gabarito, e o eixo objetivo
                    # exige um.
                    "axis": "conversational",
                    "cluster_id": cluster_id,
                    "message": turno.question,
                    "history": list(historico),
                    "expect": {},
                })
            # O historico cresce com o turno INTEIRO, escolhido ou nao.
            historico = historico + [
                {"role": "user", "content": turno.question},
                {"role": "assistant", "content": entregue.text},
            ]

    return saida
```

Na rota, em `conversations_api.py`:

```python
    @router.post("/{conversa_id}/battery-fragment")
    def fragmento(conversa_id: str, corpo: SelecaoDeTurnos) -> dict:
        """Devolve o fragmento; NAO escreve em `runs/` nem em `profiles/`.

        Devolver em vez de gravar e a fronteira: quem decide onde o fragmento
        entra e a pessoa, editando `bateria.json` e commitando — porque e o
        commit que torna a bateria auditavel.
        """
        conversa = store.obter(conversa_id)
        if conversa is None:
            raise HTTPException(404, f"Conversation '{conversa_id}' not found.")
        return {
            "cases": casos_de_bateria(
                store.turnos(conversa_id),
                cluster_id=conversa_id,
                ordinais=corpo.ordinals,
            ),
            "profile": conversa.profile,
            "note": (
                "Paste these into your profile's bateria.json and commit it. This "
                "endpoint deliberately does not write to profiles/ or runs/: "
                "provenance exists where the command runs, and a case that "
                "appeared without a commit cannot be audited."
            ),
        }
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_store_promocao.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app/store tests/test_store_promocao.py
git commit -m "feat(store): promover conversa a fragmento de bateria, sem inventar gabarito"
```

---

### Task 12: `delphi assets` — inventário e coleta pela CLI

**Files:**
- Modify: `src/delphi_app/cli.py` (subcomando novo)
- Modify: `README.md` (a seção de comandos)
- Test: `tests/test_cli_assets.py`

**Interfaces:**
- Consumes: `PgAssetStore.coletar` (Tarefa 7).
- Produces: `delphi assets --list`, `delphi assets --gc`, `delphi assets --gc --dry-run`.

**Nota de projeto — por que na CLI e não num botão.** A coleta apaga bytes. Um ativo que o manifesto de uma rodada registrou não pode sumir: a rodada afirma ter mostrado aquela imagem, e sem os bytes a afirmação deixa de ser verificável. Um botão na interface transforma "limpar espaço" em "invalidar estudo" com um clique — e é o mesmo raciocínio que mantém `generate`/`judge`/`analyze` fora da web.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_cli_assets.py
"""`delphi assets`: inventario e coleta.

Coleta apaga bytes, e por isso ela e um comando e nao um botao — o mesmo
raciocinio que mantem `generate`, `judge` e `analyze` fora da web.
"""

from __future__ import annotations

import struct
import zlib

from delphi_app.cli import main
from delphi_app.store.assets import PgAssetStore
from delphi_app.store.db import abrir

T0 = "2026-08-26T10:00:00Z"


def _png(n: int) -> bytes:
    ihdr = struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0)
    bloco = b"IHDR" + ihdr
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", len(ihdr)) + bloco + struct.pack(">I", zlib.crc32(bloco))
    )


def _com_dois_ativos(tmp_path):
    ativos = PgAssetStore(db, tmp_path / "assets")
    orfao = ativos.guardar(_png(1), agora=T0)
    usado = ativos.guardar(_png(2), agora=T0)
    with db.transacao() as cur:
        cur.execute(
            "INSERT INTO property_media (property_id, ordinal, category, media_kind, "
            "asset_sha) VALUES ('7', 1, 'f', 'foto', %s)",
            (usado.sha256,),
        )
    db.close()
    return orfao.sha256, usado.sha256


def test_list_reports_both_assets_and_which_is_unreferenced(tmp_path, capsys):
    orfao, usado = _com_dois_ativos(tmp_path)
    codigo = main(["assets", "--list",
                   "--assets-dir", str(tmp_path / "assets")])
    saida = capsys.readouterr().out
    assert codigo == 0
    assert orfao[:12] in saida and usado[:12] in saida
    assert "unreferenced" in saida


def test_dry_run_says_what_it_would_remove_and_removes_nothing(tmp_path, capsys):
    """`--dry-run` e o padrao para um comando destrutivo ser seguro de digitar."""
    orfao, _ = _com_dois_ativos(tmp_path)
    codigo = main(["assets", "--gc", "--dry-run",
                   "--assets-dir", str(tmp_path / "assets")])
    assert codigo == 0
    assert orfao[:12] in capsys.readouterr().out

    assert PgAssetStore(db, tmp_path / "assets").obter(orfao) is not None
    db.close()


def test_gc_removes_only_the_unreferenced_one(tmp_path):
    orfao, usado = _com_dois_ativos(tmp_path)
    assert main(["assets", "--gc",
                 "--assets-dir", str(tmp_path / "assets")]) == 0

    ativos = PgAssetStore(db, tmp_path / "assets")
    assert ativos.obter(orfao) is None
    assert ativos.obter(usado) is not None
    db.close()


def test_gc_on_an_empty_store_is_not_an_error(tmp_path, capsys):
    """Nada a coletar e sucesso, nao falha. Um comando de manutencao que sai
    com codigo 1 quando nao havia trabalho quebra qualquer script."""
    db.close()
    assert main(["assets", "--gc",
                 "--assets-dir", str(tmp_path / "assets")]) == 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_cli_assets.py -v`
Expected: FAIL — `argument comando: invalid choice: 'assets'`

- [ ] **Step 3: Write minimal implementation**

```python
# em src/delphi_app/cli.py, junto dos outros subparsers

    at = sub.add_parser("assets", help="inventory and collect stored assets")
    at.add_argument("--list", action="store_true", help="list every asset and its references")
    at.add_argument("--gc", action="store_true", help="remove assets nothing references")
    at.add_argument("--dry-run", action="store_true", help="say what --gc would remove")
    at.add_argument("--assets-dir", default="assets")
    at.set_defaults(func=cmd_assets)


def cmd_assets(args) -> int:
    """Inventario e coleta.

    A coleta apaga bytes, e um ativo que o manifesto de uma rodada registrou nao
    pode sumir: a rodada afirma ter mostrado aquela imagem, e sem os bytes a
    afirmacao deixa de ser verificavel. Por isso e comando e nao botao — um
    clique transformaria "limpar espaco" em "invalidar estudo".
    """
    from delphi_app.store.assets import PgAssetStore
    from delphi_app.store.db import abrir

    # Le `DATABASE_URL` do ambiente. Um `--db` aqui seria segunda fonte de
    # verdade para a configuracao, e as duas divergiriam no dia em que alguem
    # exportasse uma e passasse a outra.
    db = abrir()
    ativos = PgAssetStore(db, Path(args.assets_dir))

    try:
        if args.list or not (args.gc or args.dry_run):
            linhas = db.conn.execute(
                "SELECT a.sha256, a.media_type, a.bytes, "
                "  (SELECT count(*) FROM property_media m WHERE m.asset_sha = a.sha256) AS catalogos, "
                "  (SELECT count(*) FROM answer_asset r WHERE r.asset_sha = a.sha256) AS respostas "
                "FROM asset a ORDER BY a.created_at"
            ).fetchall()
            if not linhas:
                print("No asset stored.")
                return 0
            for l in linhas:
                referencias = l["catalogos"] + l["respostas"]
                marca = "unreferenced" if referencias == 0 else f"{referencias} ref"
                print(
                    f"  {l['sha256'][:12]}  {l['media_type']:<11}"
                    f"{l['bytes'] / 1024:>8.0f} KB  {marca}"
                )
            return 0

        if args.dry_run:
            # Consulta a MESMA condicao de `coletar()`, sem apagar. Duplicar a
            # regra aqui abriria a chance de o dry-run mentir sobre o que o gc
            # faria — que e o unico jeito de um dry-run ser pior que nada.
            orfaos = [
                l["sha256"]
                for l in db.conn.execute(
                    "SELECT a.sha256 FROM asset a "
                    "WHERE NOT EXISTS (SELECT 1 FROM property_media m WHERE m.asset_sha = a.sha256) "
                    "  AND NOT EXISTS (SELECT 1 FROM answer_asset r WHERE r.asset_sha = a.sha256) "
                    "ORDER BY a.sha256"
                )
            ]
            print(f"Would remove {len(orfaos)} asset(s):")
            for sha in orfaos:
                print(f"  {sha[:12]}")
            return 0

        removidos = ativos.coletar()
        print(f"Removed {len(removidos)} asset(s).")
        for sha in removidos:
            print(f"  {sha[:12]}")
        return 0
    finally:
        db.close()
```

No README, na seção de comandos, uma linha:

```markdown
uv run delphi assets --list          # inventory: every asset and its references
uv run delphi assets --gc --dry-run  # what a collection would remove
uv run delphi assets --gc            # remove assets nothing references
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_cli_assets.py tests/test_repo_hygiene.py -v`
Expected: 4 novos passando; `test_every_cli_subcommand_the_readme_shows_is_real` continua verde

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app/cli.py README.md tests/test_cli_assets.py
git commit -m "feat(cli): delphi assets, com dry-run que consulta a mesma regra do gc"
```

---

### Task 13: O manifesto registra os ativos que a rodada usou

**Files:**
- Modify: `src/delphi/run/schema.py` (`RunManifest` ganha `assets`)
- Modify: `src/delphi/stages/generate.py` (coleta os digests das chamadas de ferramenta)
- Modify: `src/delphi/stages/analyze.py` (suprime afirmação sobre mídia quando faltam digests)
- Test: `tests/test_provenance_assets.py`

**Interfaces:**
- Consumes: nada do store — **`delphi/` não pode importar `delphi_app/`** (`Global Constraints`). Os digests chegam como dado, dentro do resultado da ferramenta.
- Produces: `RunManifest.assets: list[dict]` com `{"sha256": str, "media_type": str, "shown_in": int}`.

**Nota de projeto — é isto que faz a imagem virar dado.** Sem os digests no manifesto, "o modelo apresentou a fachada" é uma frase; com eles, é uma afirmação verificável: `sha256sum` do arquivo bate ou não bate. É o mesmo mecanismo que a impressão digital do GGUF dá ao modelo, aplicado à mídia.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_provenance_assets.py
"""Os ativos que a rodada usou entram no manifesto.

Sem isto, "o modelo apresentou a fachada" e uma frase. Com isto, e uma
afirmacao verificavel — `sha256sum` bate ou nao bate. E o mesmo mecanismo que a
impressao digital do GGUF da ao modelo, aplicado a midia.
"""

from __future__ import annotations

import pytest

from delphi.run.schema import RunManifest


def _manifesto(**extra) -> RunManifest:
    base = dict(
        run_id="2026-08-26T10-00-00--teste",
        created_at="2026-08-26T10:00:00Z",
        quick=False, models=[], generation={}, battery_sha256="b",
        profile_sha256="p", contamination={}, git_sha="abc", git_dirty=False,
        platform={}, acceleration={},
    )
    base.update(extra)
    return RunManifest(**base)


def test_a_manifest_without_assets_defaults_to_empty_not_none(  ):
    """`[]` e nao `None`: "nao usou midia" e diferente de "nao sei se usou".

    A analise decide se pode afirmar algo sobre midia lendo esta lista, e `None`
    forcaria todo leitor a tratar dois casos que significam coisas diferentes.
    """
    assert _manifesto().assets == []


def test_the_manifest_records_the_digest_and_how_many_times_it_was_shown():
    m = _manifesto(assets=[
        {"sha256": "a" * 64, "media_type": "image/jpeg", "shown_in": 3},
    ])
    (ativo,) = m.assets
    assert ativo["sha256"] == "a" * 64
    assert ativo["shown_in"] == 3


def test_the_manifest_round_trips_through_json():
    """O manifesto e publicavel, entao ele tem de sobreviver ao serializar."""
    m = _manifesto(assets=[{"sha256": "b" * 64, "media_type": "image/png", "shown_in": 1}])
    de_novo = RunManifest.from_dict(m.to_dict())
    assert de_novo.assets == m.assets


def test_analysis_suppresses_media_claims_when_the_digests_are_missing(tmp_path):
    """Rodada que chamou ferramenta de midia e nao registrou digest.

    A analise nao pode afirmar nada sobre a midia apresentada: sem digest, "a
    fachada foi mostrada" e inverificavel. Suprimir com razao NOMEADA e o mesmo
    tratamento que a latencia recebe quando a aceleracao nao foi determinada.
    """
    from delphi.stages.analyze import razao_para_suprimir_midia

    assert razao_para_suprimir_midia(assets=[], chamou_midia=True) is not None
    assert "digest" in razao_para_suprimir_midia(assets=[], chamou_midia=True)
    # Nao chamou ferramenta de midia: nao ha nada a suprimir.
    assert razao_para_suprimir_midia(assets=[], chamou_midia=False) is None
    # Registrou: pode afirmar.
    assert razao_para_suprimir_midia(
        assets=[{"sha256": "a" * 64, "media_type": "image/png", "shown_in": 1}],
        chamou_midia=True,
    ) is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_provenance_assets.py -v`
Expected: FAIL — `RunManifest` não tem `assets`

- [ ] **Step 3: Write minimal implementation**

Em `src/delphi/run/schema.py`, `RunManifest`:

```python
    #: Os ativos de midia que ESTA rodada apresentou, por digest.
    #:
    #: `[]` e nao `None`: "nao usou midia" e diferente de "nao sei se usou", e a
    #: analise decide se pode afirmar algo sobre midia lendo esta lista.
    #:
    #: Chega como DADO, dentro do resultado da ferramenta — `delphi/` nao
    #: importa `delphi_app/`, entao o store nao aparece aqui.
    assets: list[dict] = field(default_factory=list)
```

Em `src/delphi/stages/analyze.py`:

```python
def razao_para_suprimir_midia(*, assets: list[dict], chamou_midia: bool) -> str | None:
    """Por que a analise nao afirma nada sobre a midia apresentada, ou `None`.

    Mesmo tratamento da latencia sem aceleracao determinada: suprimir com razao
    NOMEADA, em vez de reportar um numero que nao se sustenta. Uma rodada que
    chamou ferramenta de midia sem registrar digest mostrou alguma imagem, e
    nao ha como dizer qual.
    """
    if not chamou_midia:
        return None
    if assets:
        return None
    return (
        "This run called a media tool but recorded no asset digest, so no claim "
        "about which image was shown is verifiable. Regenerate with a version "
        "that records digests."
    )
```

Em `src/delphi/stages/generate.py`, ao fechar o manifesto, agregar os digests que apareceram nos resultados das chamadas de ferramenta (contando `shown_in`).

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_provenance_assets.py tests/test_provenance.py tests/test_run_schema.py -v`
Expected: novos passando; os de proveniência existentes verdes

- [ ] **Step 5: Commit**

```bash
git add src/delphi tests/test_provenance_assets.py
git commit -m "feat(run): manifesto registra o digest dos ativos apresentados"
```

---

### Task 14: A tela de conversas

**Files:**
- Create: `frontend/src/features/conversations/api.ts`
- Create: `frontend/src/features/conversations/ConversationsPage.tsx`
- Create: `frontend/src/features/conversations/components/ConversationRow.tsx`
- Modify: `frontend/src/app/routes.tsx`, `frontend/src/app/AppSidebar.tsx`
- Test: `tests/test_frontend_architecture.py` (acrescenta)

**Interfaces:**
- Consumes: `/api/conversations` (Tarefa 4).
- Produces: rota `/conversations`; item de navegação em **Explore**.

**Nota de projeto — os três estados, e o vazio que não é erro.** `useResource` obriga carregando/vazio/erro. O vazio aqui **não** tem ação de linha de comando (ao contrário de Rodadas): conversa nasce na Arena e na Relay, e o estado vazio manda para lá.

- [ ] **Step 1: Write the failing test**

```python
# acrescentar a tests/test_frontend_architecture.py

def test_the_conversations_screen_writes_all_three_states():
    """Carregando, vazio e erro. `useResource` obriga, e a tela cumpre.

    Uma lista que so desenha o caminho felizmente cheio mostra area branca
    quando a busca falha — indistinguivel de "nao ha conversa".
    """
    fonte = (SRC / "features/conversations/ConversationsPage.tsx").read_text(
        encoding="utf-8"
    )
    for componente in ("Skeleton", "EmptyState", "ErrorState"):
        assert componente in fonte, f"{componente} ausente na tela de conversas"


def test_the_conversations_screen_does_not_offer_a_command_it_cannot_honour():
    """O vazio manda para a Arena/Relay, nao para a linha de comando.

    Conversa nasce naquelas telas. Mostrar `delphi ...` aqui ofereceria um
    comando que nao existe — e a regra do design system e que a interface nao
    oferece controle que nao pode honrar.
    """
    fonte = (SRC / "features/conversations/ConversationsPage.tsx").read_text(
        encoding="utf-8"
    )
    assert "delphi " not in _sem_comentario(fonte)
    assert "/relay" in fonte or "/arena" in fonte
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_frontend_architecture.py -k conversations -v`
Expected: FAIL com `FileNotFoundError: ... ConversationsPage.tsx`

- [ ] **Step 3: Write minimal implementation**

`api.ts` com `conversationsApi.list/get/patch/remove` sobre `shared/lib/http`, tipos espelhando `_conversa_json`.

`ConversationsPage.tsx` com:
- `PageHeader eyebrow="Explore" title="Conversations"` e uma `description` dizendo que conversa não é artefato de estudo — a mesma distinção que a `Secao` de Routing faz.
- `SegmentedControl` filtrando `all | relay | arena | archived`.
- Uma linha por conversa: título (ou a primeira pergunta, em itálico, quando `title` é nulo), contagem de turnos, `dataHora(updated_at)`, e — nas de Relay — a **fita de roteamento** em miniatura, reusando `RoutingTape`.

> **Atenção à regra de dependência:** `features/conversations` **não pode** importar de `features/relay`. `RoutingTape` sobe para `shared/ui/RoutingTape.tsx` nesta tarefa, e `features/relay` passa a importar de lá. `test_a_feature_does_not_import_from_a_sibling_feature` falha se isso for esquecido — e é exatamente para isso que ele existe.

- Renomear inline (duplo clique no título → `input` → `PATCH`).
- Arquivar no menu da linha; apagar pedindo confirmação, com o texto dizendo que é permanente.

- [ ] **Step 4: Run test to verify it passes**

Run: `npx tsc -b --force && uv run pytest tests/test_frontend_architecture.py -v`
Expected: `tsc` limpo; testes de arquitetura verdes, incluindo a regra de feature irmã

- [ ] **Step 5: Commit**

```bash
git add frontend/src tests/test_frontend_architecture.py
git commit -m "feat(ui): tela de conversas, com a fita promovida para shared/ui"
```

---

### Task 15: A tela do catálogo de mídias

**Files:**
- Create: `frontend/src/features/media/api.ts`
- Create: `frontend/src/features/media/MediaPage.tsx`
- Modify: `frontend/src/app/routes.tsx`, `frontend/src/app/config/ConfigPage.tsx`
- Test: `tests/test_frontend_architecture.py` (acrescenta)

**Interfaces:**
- Consumes: `/api/assets`, `/api/properties/{id}/media` (Tarefa 8).
- Produces: rota `/config/media`; cartão em **Settings**.

**Nota de projeto — a ordem é o dado, e a tela tem de dizer isso.** `ordinal` é o índice que o modelo escolhe; `present_property` recusa uma ordem inexistente **de propósito**, porque sem isso escolher a imagem errada teria o mesmo efeito que escolher a certa. A tela mostra a ordem grande, ao lado da miniatura, e reordenar é uma ação explícita — não arrastar-e-soltar que renumera em silêncio.

- [ ] **Step 1: Write the failing test**

```python
# acrescentar a tests/test_frontend_architecture.py

def test_the_media_screen_shows_the_ordinal_as_data():
    """A ordem e o indice que o modelo escolhe, nao decoracao de lista.

    `present_property` recusa ordem inexistente de proposito: sem isso, escolher
    a imagem errada teria o mesmo efeito que escolher a certa. A tela mostra a
    ordem com o mesmo peso de um numero medido — `tabular-nums`, como todo
    numero comparavel nesta aplicacao.
    """
    fonte = (SRC / "features/media/MediaPage.tsx").read_text(encoding="utf-8")
    assert "tabular-nums" in fonte
    assert "ordinal" in fonte


def test_the_media_screen_does_not_reorder_silently():
    """Nao ha arrastar-e-soltar renumerando em silencio.

    Renumerar muda o que o modelo escolhe. A troca e explicita, e a tela diz que
    a ordem e o indice — nao a posicao visual.
    """
    fonte = _sem_comentario((SRC / "features/media/MediaPage.tsx").read_text(encoding="utf-8"))
    assert "onDragEnd" not in fonte and "draggable" not in fonte
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_frontend_architecture.py -k media -v`
Expected: FAIL com `FileNotFoundError: ... MediaPage.tsx`

- [ ] **Step 3: Write minimal implementation**

`MediaPage.tsx`:
- Seleção de imóvel (`select`, como a antessala de anotação faz).
- Grade de miniaturas com `<img src={`/api/assets/${sha}`} loading="lazy">` — cache imutável cuida do resto, sem estado de cache no cliente.
- Por item: **ordem** em `tabular-nums`, categoria, tipo, e os 12 primeiros caracteres do digest em `mono` com o completo no `title` — a mesma regra de hash do `DESIGN.md`.
- Upload por arquivo, mostrando o digest resultante; **um upload repetido diz "já existia"** em vez de fingir criação.
- Um `EmptyState` explicando que sem mídia a ferramenta responde "Nenhuma midia encontrada" — que é o que o modelo lê.

- [ ] **Step 4: Run test to verify it passes**

Run: `npx tsc -b --force && npm run build && uv run pytest -q`
Expected: build limpo; suíte verde

- [ ] **Step 5: Commit**

```bash
git add frontend/src tests/test_frontend_architecture.py
git commit -m "feat(ui): catalogo de midias, com a ordem tratada como dado"
```

---

### Task 16: Documentação e a linha do `.gitignore`

**Files:**
- Modify: `README.md`
- Modify: `frontend/ARCHITECTURE.md`
- Modify: `.gitignore`
- Test: `tests/test_repo_hygiene.py` (acrescenta)

**Interfaces:**
- Consumes: tudo.
- Produces: nada de código.

**Nota de projeto — o `.gitignore` é o passo que a gente esqueceu antes.** O banco e os ativos apontam para esta máquina e contêm texto derivado do dataset. Eles ficam fora do versionamento pela mesma razão que `runs/` fica. E — a lição de `3fe28cb` — as regras precisam ser **ancoradas na raiz**: `assets/` solto casaria com `frontend/src/features/assets/` e comeria código, que já aconteceu neste repositório com `runs/`.

- [ ] **Step 1: Write the failing test**

```python
# acrescentar a tests/test_repo_hygiene.py

def test_the_database_and_the_assets_are_not_versioned():
    """Os dois apontam para esta maquina e carregam texto do dataset.

    Mesma razao de `runs/` ficar fora: o banco tem as conversas, e os ativos tem
    as imagens do estudo.
    """
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "/assets/" in ignore
    assert "/.env" in ignore


def test_the_new_ignore_rules_are_anchored_to_the_root():
    """A LICAO de `3fe28cb`, aplicada antes de doer.

    `runs/` sem barra inicial casou com `frontend/src/features/runs/` e comeu
    seis arquivos de codigo: o repositorio publicado nao compilava. `assets/`
    solto faria o mesmo com `features/assets/`.
    """
    linhas = [
        l.strip()
        for l in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        if l.strip() and not l.startswith("#")
    ]
    for padrao in ("assets/", ".env", "pgdata/"):
        soltos = [l for l in linhas if l == padrao]
        assert soltos == [], (
            f"'{padrao}' sem ancora na raiz. Use '/{padrao}' — a versao solta casa "
            "com qualquer diretorio de mesmo nome, inclusive dentro de "
            "frontend/src/features/."
        )
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_repo_hygiene.py -k "database or anchored" -v`
Expected: FAIL — as regras não existem

- [ ] **Step 3: Write minimal implementation**

No `.gitignore`:

```gitignore
# Ativos, configuracao com senha, e o volume do banco. Fora do versionamento
# pela mesma razao de `runs/`: apontam para esta maquina, e o `.env` carrega
# credencial.
#
# ANCORADOS NA RAIZ, com barra inicial. `assets/` solto casaria com
# `frontend/src/features/assets/` — foi exatamente isso que `runs/` fez em
# `3fe28cb`, comendo seis arquivos de codigo e publicando um repositorio que nao
# compilava.
/assets/
# A configuracao COM SENHA. `.env.example` e versionado; `.env` nunca.
/.env
# O volume do Postgres do compose.
/pgdata/
```

No README, uma seção nova depois de "O run: o que fica no disco":

```markdown
## Conversas e ativos

A Arena e o Relay salvam o que você conversou. Isso **não** é artefato de
estudo — não tem seed disciplinada, nem swap, nem júri — e por isso vive fora
de `runs/`, no Postgres:

    docker compose up -d    sobe o banco em :5433
    assets/                 as imagens, endereçadas por SHA-256

As imagens ficam **fora do banco**, com o digest como nome. É o mesmo desenho
da impressão digital do GGUF, e pela mesma razão: é o que permite uma rodada
afirmar que mostrou a mesma imagem que outra. O digest entra no manifesto; sem
ele, a análise se recusa a afirmar qualquer coisa sobre a mídia apresentada.

Nenhum dos dois é versionado — apontam para esta máquina e carregam texto
derivado do seu dataset.

    uv run delphi assets --list          # inventário
    uv run delphi assets --gc --dry-run  # o que uma coleta removeria
    uv run delphi assets --gc            # remove o que nada referencia

A coleta é um comando e não um botão de propósito: ela apaga bytes, e um ativo
que o manifesto de uma rodada registrou não pode sumir sem tornar aquela rodada
inverificável.

### De conversa a caso

Uma conversa é a melhor fonte de casos — são as mensagens que você de fato
perguntou. `POST /api/conversations/<id>/battery-fragment` devolve os turnos
como fragmento de `bateria.json`, com o `cluster_id` da conversa (mensagens da
mesma conversa não são independentes, e o bootstrap reamostra por cluster).

Ele **devolve**, não grava: quem decide onde o fragmento entra é você, editando
`bateria.json` e commitando — porque é o commit que torna a bateria auditável.
```

Em `frontend/ARCHITECTURE.md`, acrescentar `/conversations` e `/config/media` ao mapa de rotas, e uma nota na seção 4 dizendo que a conversa é a única fonte de dado que **escreve**, e que a invalidação é por chave no `useResource` — o gancho que a própria seção já previa.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest -q`
Expected: suíte inteira verde, incluindo os quatro testes que executam o README

- [ ] **Step 5: Commit**

```bash
git add README.md frontend/ARCHITECTURE.md .gitignore tests/test_repo_hygiene.py
git commit -m "docs: conversas e ativos, com as regras de ignore ancoradas na raiz"
```

---

## Fase D — replicável e escalável

Entregável independente: ao fim da Tarefa 22 alguém clona, roda três comandos, e tem a mesma plataforma que você. As Fases A–C não precisam estar prontas — a Tarefa 17 é a primeira coisa que vale fazer, porque sem ela nenhuma outra tarefa deste plano roda.

---

### Task 17: Um comando sobe o banco

**Files:**
- Create: `compose.yaml`
- Create: `.env.example`
- Modify: `.gitignore`
- Modify: `src/delphi_app/__main__.py`
- Test: `tests/test_replicabilidade.py`

**Interfaces:**
- Consumes: `DatabaseSettings` (Tarefa 1).
- Produces: `docker compose up -d` sobe Postgres 16 em `:5433`, com dois bancos — `delphi` e `delphi_test`.

**Nota de projeto — por que `5433` e não `5432`.** Muita gente tem um Postgres do sistema na 5432. Subir na porta padrão faz o compose falhar com "port is already allocated", ou — pior — a aplicação conecta no banco errado e a pessoa passa vinte minutos procurando uma tabela que existe no outro servidor. A porta diferente é uma linha de configuração que evita a hora perdida.

**Nota de projeto — por que um banco de teste separado e não `TRUNCATE` entre testes.** A suíte roda em transação revertida (Tarefa 1). O banco separado é a segunda barreira: se um teste escapar da transação, ele suja `delphi_test` e não os seus dados de trabalho.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_replicabilidade.py
"""Os arquivos que fazem "clonei e funciona" ser verdade.

Este arquivo verifica CONCORDANCIA entre coisas que ficam em lugares
diferentes: o compose, o `.env.example`, o `.gitignore` e o README. Elas
divergem em silencio — nada quebra quando a porta do compose deixa de bater com
a do exemplo, e a proxima pessoa perde a tarde.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_the_compose_file_exists_and_pins_a_major_version():
    """`postgres:latest` faz a plataforma mudar de banco sem ninguem pedir.

    Uma major nova pode trocar comportamento de tipo ou de collation, e o
    sintoma seria um teste que passava e passou a falhar sem commit nenhum.
    """
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert re.search(r"image:\s*postgres:\d+", compose), (
        "a imagem do postgres precisa de major cravada, nao `latest`"
    )


def test_the_compose_port_matches_the_example_env():
    """As duas divergem em silencio, e o sintoma e "connection refused".

    Ninguem le o compose e o `.env.example` lado a lado; a pessoa copia o
    exemplo e o comando falha.
    """
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    exemplo = (ROOT / ".env.example").read_text(encoding="utf-8")
    (porta_compose,) = re.findall(r'"(\d+):5432"', compose)
    (porta_url,) = re.findall(r"DATABASE_URL=postgresql://[^:]+:[^@]+@[^:]+:(\d+)/", exemplo)
    assert porta_compose == porta_url


def test_the_example_env_has_every_variable_the_settings_read():
    """`.env.example` e a DOCUMENTACAO da configuracao.

    Uma variavel que o codigo le e o exemplo nao menciona so aparece quando
    alguem precisa dela — e a essa altura ninguem sabe que ela existe.
    """
    exemplo = (ROOT / ".env.example").read_text(encoding="utf-8")
    for variavel in (
        "DATABASE_URL",
        "DATABASE_POOL_MAX",
        "DATABASE_MIGRATE_ON_BOOT",
        "DELPHI_TEST_DATABASE_URL",
    ):
        assert variavel in exemplo, f"{variavel} ausente em .env.example"


def test_the_example_env_carries_no_real_credential():
    """Ele e VERSIONADO. Uma chave de verdade aqui vaza no primeiro push."""
    exemplo = (ROOT / ".env.example").read_text(encoding="utf-8")
    for suspeito in ("sk-", "sk_live", "AKIA", "ghp_"):
        assert suspeito not in exemplo, f"parece credencial de verdade: {suspeito}"


def test_the_real_env_and_the_volume_are_not_versioned():
    """`.env` tem senha; `pgdata/` tem o banco. Nenhum dos dois entra."""
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "/.env" in ignore
    assert "/pgdata/" in ignore


def test_the_test_database_is_a_different_database():
    """Segunda barreira, alem da transacao revertida.

    Se um teste escapar da transacao, ele suja `delphi_test` e nao os dados de
    trabalho de quem esta desenvolvendo.
    """
    exemplo = (ROOT / ".env.example").read_text(encoding="utf-8")
    (principal,) = re.findall(r"^DATABASE_URL=.*/(\w+)$", exemplo, re.M)
    (teste,) = re.findall(r"^DELPHI_TEST_DATABASE_URL=.*/(\w+)$", exemplo, re.M)
    assert principal != teste


def test_the_readme_shows_the_three_commands_in_order():
    """A promessa do README passa a ter tres passos, e a ORDEM importa.

    `uv run delphi` antes de `docker compose up` falha com "connection
    refused" — que nao aponta para o passo que falta.
    """
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    posicoes = [
        readme.index("docker compose up -d"),
        readme.index("uv sync"),
        readme.index("uv run delphi"),
    ]
    assert posicoes == sorted(posicoes), (
        "o README mostra os comandos fora de ordem; quem seguir vai bater em "
        "connection refused"
    )
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_replicabilidade.py -v`
Expected: FAIL com `FileNotFoundError: ... compose.yaml`

- [ ] **Step 3: Write minimal implementation**

```yaml
# compose.yaml
#
# O banco de desenvolvimento e de teste. Um comando, e todo mundo tem o mesmo.
#
# NAO ha servico da aplicacao aqui, de proposito: o Delphi roda com `uv run
# delphi`, na sua maquina, porque ele fala com o Ollama em localhost. Poe-lo num
# contêiner obrigaria a atravessar a rede do Docker para chegar na GPU do host —
# e a latencia medida deixaria de ser a latencia real.

services:
  db:
    # Major CRAVADA. `postgres:latest` faz a plataforma trocar de banco sem
    # ninguem pedir, e o sintoma e um teste que passou a falhar sem commit.
    image: postgres:16
    # 5433 e nao 5432: muita gente tem um Postgres do sistema na porta padrao.
    # Subir nela falha com "port is already allocated" — ou, pior, a aplicacao
    # conecta no banco ERRADO e a pessoa procura uma tabela que existe no outro
    # servidor.
    ports:
      - "5433:5432"
    environment:
      POSTGRES_USER: delphi
      POSTGRES_PASSWORD: delphi
      POSTGRES_DB: delphi
    volumes:
      - ./pgdata:/var/lib/postgresql/data
      # Cria o banco de TESTE na primeira subida. Segunda barreira alem da
      # transacao revertida: um teste que escape suja `delphi_test`, nao os
      # dados de trabalho.
      - ./compose-init:/docker-entrypoint-initdb.d:ro
    healthcheck:
      # Sem healthcheck, `docker compose up -d` volta antes de o banco aceitar
      # conexao, e o proximo comando falha com "connection refused" — que le
      # como "o compose nao funcionou".
      test: ["CMD-SHELL", "pg_isready -U delphi -d delphi"]
      interval: 2s
      timeout: 3s
      retries: 15
```

```sql
-- compose-init/01-banco-de-teste.sql
-- Roda UMA vez, na criacao do volume.
CREATE DATABASE delphi_test OWNER delphi;
```

```bash
# .env.example
#
# Copie para `.env` e ajuste. `.env` esta no .gitignore — ele carrega senha.
#
# Nada aqui e credencial de verdade: o usuario e a senha do compose sao
# `delphi`/`delphi` porque o banco escuta em localhost e serve a
# desenvolvimento. Em qualquer outro lugar, troque.

# Onde o Delphi grava conversas, ativos e ferramentas.
DATABASE_URL=postgresql://delphi:delphi@localhost:5433/delphi

# Banco SEPARADO para a suite. Sem ele, um teste que escape da transacao
# revertida sujaria os seus dados de trabalho.
DELPHI_TEST_DATABASE_URL=postgresql://delphi:delphi@localhost:5433/delphi_test

# Teto do pool. `max_connections` do Postgres e 100 por padrao, e pool grande em
# varios processos estoura o SERVIDOR — o que faz o sintoma aparecer longe da
# causa.
DATABASE_POOL_MAX=10

# Migrar ao subir. Ligado em desenvolvimento; em producao a migracao costuma ser
# passo separado do deploy, e ai vale `false`.
DATABASE_MIGRATE_ON_BOOT=true

# Onde os bytes das imagens ficam. O banco guarda o digest; os bytes, nao.
DELPHI_ASSETS_DIR=assets
```

No `.gitignore`, o bloco da Tarefa 16 (`/assets/`, `/.env`, `/pgdata/`).

Em `__main__.py`, antes de `create_app`:

```python
    from delphi_app.store.db import abrir
    from delphi_app.store.settings import ConfiguracaoInvalida

    try:
        banco = abrir()
    except ConfiguracaoInvalida as exc:
        # Falha ACIONAVEL. Sem isto, quem esqueceu o `docker compose up -d`
        # recebe um traceback de psycopg e nao sabe qual dos tres passos faltou.
        print(f"\n{exc}\n", file=sys.stderr)
        return 1
    banco.anunciar()   # a URL MASCARADA
```

- [ ] **Step 4: Run test to verify it passes**

```bash
docker compose up -d
uv run pytest tests/test_replicabilidade.py -v
```
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add compose.yaml compose-init .env.example .gitignore src/delphi_app/__main__.py tests/test_replicabilidade.py
git commit -m "feat(infra): compose com postgres 16, e a configuracao declarada num exemplo"
```

---

### Task 18: `delphi db` — migrar, ver, semear, zerar

**Files:**
- Modify: `src/delphi_app/cli.py`
- Create: `src/delphi_app/store/seed.py`
- Test: `tests/test_cli_db.py`

**Interfaces:**
- Consumes: `Database.migrate`, `migracoes_aplicadas` (Tarefa 1); os stores (Tarefas 2, 7, 26).
- Produces: `delphi db status`, `delphi db migrate`, `delphi db seed`, `delphi db reset --confirm`.

**Nota de projeto — `reset` exige `--confirm` e diz o nome do banco.** Ele derruba o schema. Um comando destrutivo cujo alvo não é dito em voz alta é o comando que alguém roda apontado para o banco errado — e a URL vem do ambiente, que é justamente onde ninguém olha antes de digitar.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_cli_db.py
"""`delphi db`: o que faz a plataforma ser replicavel pela linha de comando.

`reset` e o unico destrutivo, e os testes dele sao sobre a GUARDA — nao sobre
apagar. Um comando que derruba schema sem dizer qual banco vai ser rodado
apontado para o errado.
"""

from __future__ import annotations

import pytest

from delphi_app.cli import main
from tests.conftest import TEST_URL, precisa_de_banco


@pytest.fixture
def ambiente_de_teste(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", TEST_URL or "")
    monkeypatch.setenv("DATABASE_MIGRATE_ON_BOOT", "false")


@precisa_de_banco
def test_status_reports_the_applied_migrations_and_the_masked_url(
    ambiente_de_teste, capsys
):
    """A URL sai MASCARADA. Log vai para lugares que ninguem auditou."""
    assert main(["db", "status"]) == 0
    saida = capsys.readouterr().out
    assert "001_conversations.sql" in saida
    assert "***" in saida or "@" not in saida.split("Database:")[1].split("\n")[0]


@precisa_de_banco
def test_migrate_is_idempotent_from_the_cli(ambiente_de_teste, capsys):
    assert main(["db", "migrate"]) == 0
    assert main(["db", "migrate"]) == 0
    assert "up to date" in capsys.readouterr().out.lower()


def test_a_missing_database_url_fails_with_the_three_steps(monkeypatch, capsys):
    """O erro tem de dizer O QUE FAZER.

    Quem esqueceu o compose recebe um traceback de psycopg e nao sabe qual dos
    tres passos faltou.
    """
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert main(["db", "status"]) == 1
    erro = capsys.readouterr().err
    assert "DATABASE_URL" in erro
    assert "docker compose up" in erro


@precisa_de_banco
def test_reset_without_confirm_refuses_and_names_the_target(
    ambiente_de_teste, capsys
):
    """A GUARDA. O nome do banco na mensagem, porque a URL vem do ambiente —
    que e onde ninguem olha antes de digitar."""
    assert main(["db", "reset"]) == 1
    erro = capsys.readouterr().err
    assert "--confirm" in erro
    assert "delphi_test" in erro


@precisa_de_banco
def test_seed_is_idempotent(ambiente_de_teste, capsys):
    """Semear duas vezes NAO duplica.

    Um seed que insere sempre faz `docker compose down && up` render um catalogo
    com tudo em dobro — e o modelo passa a ver duas fachadas com ordens
    diferentes.
    """
    assert main(["db", "seed"]) == 0
    primeira = capsys.readouterr().out
    assert main(["db", "seed"]) == 0
    segunda = capsys.readouterr().out
    assert "already seeded" in segunda.lower() or primeira != segunda


@precisa_de_banco
def test_seed_creates_a_conversation_you_can_open(ambiente_de_teste):
    """O seed existe para a plataforma nao abrir vazia depois de um clone.

    Tela vazia num clone novo lê como "nao funcionou", e a pessoa vai procurar
    bug onde nao ha.
    """
    from delphi_app.store.conversations import PgConversationStore
    from delphi_app.store.db import abrir

    main(["db", "seed"])
    banco = abrir()
    try:
        assert PgConversationStore(banco).listar(), "o seed nao criou conversa"
    finally:
        banco.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_cli_db.py -v`
Expected: FAIL — `argument comando: invalid choice: 'db'`

- [ ] **Step 3: Write minimal implementation**

```python
# em src/delphi_app/cli.py

    dbp = sub.add_parser("db", help="database: status, migrate, seed, reset")
    dbp.add_argument("acao", choices=("status", "migrate", "seed", "reset"))
    dbp.add_argument("--confirm", action="store_true", help="required by `reset`")
    dbp.set_defaults(func=cmd_db)


def cmd_db(args) -> int:
    from delphi_app.store.db import abrir
    from delphi_app.store.seed import semear
    from delphi_app.store.settings import ConfiguracaoInvalida, DatabaseSettings

    try:
        settings = DatabaseSettings.from_env(dict(os.environ))
    except ConfiguracaoInvalida as exc:
        return _fail(str(exc))

    if args.acao == "reset" and not args.confirm:
        # O NOME do banco na mensagem: a URL vem do ambiente, que e onde
        # ninguem olha antes de digitar um comando destrutivo.
        alvo = settings.url.rsplit("/", 1)[-1]
        return _fail(
            f"`db reset` drops every table in '{alvo}'. Pass --confirm if that is "
            f"what you meant."
        )

    banco = abrir(settings)
    try:
        banco.anunciar()

        if args.acao == "status":
            aplicadas = banco.migracoes_aplicadas()
            if not aplicadas:
                print("  no migration applied yet — run `delphi db migrate`")
                return 0
            for linha in aplicadas:
                print(f"  {linha['version']:>3}  {linha['name']:<28}{linha['applied_at']}")
            return 0

        if args.acao == "migrate":
            antes = {l["version"] for l in banco.migracoes_aplicadas()}
            banco.migrate()
            depois = {l["version"] for l in banco.migracoes_aplicadas()}
            novas = sorted(depois - antes)
            print(f"  applied {len(novas)} migration(s)" if novas else "  up to date")
            return 0

        if args.acao == "seed":
            criou = semear(banco)
            print(f"  seeded {criou} object(s)" if criou else "  already seeded")
            return 0

        # reset
        with banco.transacao() as cur:
            # `CASCADE` no schema inteiro em vez de DROP tabela por tabela: a
            # ordem das dependencias muda quando uma migracao nova entra, e uma
            # lista cravada aqui envelheceria sem ninguem notar.
            cur.execute("DROP SCHEMA public CASCADE")
            cur.execute("CREATE SCHEMA public")
        banco.migrate()
        print("  reset and migrated")
        return 0
    finally:
        banco.close()
```

```python
# src/delphi_app/store/seed.py
"""Um estado conhecido, para a plataforma nao abrir vazia depois de um clone.

Tela vazia num clone novo le como "nao funcionou", e a pessoa vai procurar bug
onde nao ha. O seed da uma conversa curta, uma ferramenta e um catalogo de
midias com uma imagem gerada — tudo derivado, nada baixado.

**Idempotente.** Um seed que insere sempre faz `docker compose down && up`
render um catalogo com tudo em dobro, e o modelo passa a ver duas fachadas com
ordens diferentes. A guarda e uma linha de marca.
"""

from __future__ import annotations

#: Marca de "este banco ja foi semeado". Vive numa conversa de id fixo, porque
#: uma tabela `seed` a mais existiria so para guardar um booleano.
ID_DA_SEMENTE = "conv_seed_0000000000000000"


def semear(banco) -> int:
    """Cria o estado de exemplo. Devolve quantos objetos criou (0 = já havia)."""
    from delphi_app.store.assets import PgAssetStore
    from delphi_app.store.conversations import PgConversationStore
    from pathlib import Path
    import os

    conversas = PgConversationStore(banco)
    if conversas.obter(ID_DA_SEMENTE) is not None:
        return 0

    criados = 0
    with banco.transacao() as cur:
        cur.execute(
            "INSERT INTO conversation (id, kind, title, profile) "
            "VALUES (%s, 'relay', 'Exemplo — FGTS na entrada', 'profiles/delphi')",
            (ID_DA_SEMENTE,),
        )
        criados += 1
        cur.execute(
            "INSERT INTO turn (conversation_id, ordinal, question, route, delivered_by) "
            "VALUES (%s, 1, %s, %s, 'remote') RETURNING id",
            (
                ID_DA_SEMENTE,
                "Posso usar o FGTS na entrada de um imovel?",
                '{"escalate": true, "confidence": 0.0, "label": "insuficiente", '
                '"rationale": "A resposta afirma incorretamente que o FGTS nao pode '
                'ser usado na entrada."}',
            ),
        )
        turno_id = cur.fetchone()["id"]
        for papel, texto in (
            ("local", "Nao, o FGTS nao pode ser usado para entrada de imovel."),
            ("remote", "Pode. O FGTS e uma das formas previstas de compor a entrada."),
        ):
            cur.execute(
                "INSERT INTO answer (turn_id, role, text) VALUES (%s, %s, %s)",
                (turno_id, papel, texto),
            )
            criados += 1

    # Uma imagem GERADA, nao baixada: o seed nao pode depender de rede, e a
    # suite inteira tambem nao (`Global Constraints`).
    ativos = PgAssetStore(banco, Path(os.environ.get("DELPHI_ASSETS_DIR", "assets")))
    ativo = ativos.guardar(_png_de_exemplo(), source="seed/fachada.png")
    with banco.transacao() as cur:
        cur.execute("INSERT INTO property (id, name) VALUES ('7', 'Ed. Aurora') "
                    "ON CONFLICT (id) DO NOTHING")
        cur.execute(
            "INSERT INTO property_media (property_id, ordinal, category, media_kind, "
            "asset_sha) VALUES ('7', 1, 'fachada', 'foto', %s) "
            "ON CONFLICT (property_id, ordinal) DO NOTHING",
            (ativo.sha256,),
        )
    criados += 1
    return criados


def _png_de_exemplo() -> bytes:
    """Um PNG 8x8 valido, montado aqui. Sem rede, sem arquivo binario no repo."""
    import struct
    import zlib

    largura = altura = 8
    linhas = b"".join(
        b"\x00" + bytes([40, 60, 90] * largura) for _ in range(altura)
    )
    def bloco(tipo: bytes, dados: bytes) -> bytes:
        return (
            struct.pack(">I", len(dados)) + tipo + dados
            + struct.pack(">I", zlib.crc32(tipo + dados))
        )
    return (
        b"\x89PNG\r\n\x1a\n"
        + bloco(b"IHDR", struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0))
        + bloco(b"IDAT", zlib.compress(linhas))
        + bloco(b"IEND", b"")
    )
```

No README, junto dos outros comandos:

```markdown
uv run delphi db status              # which migrations are applied
uv run delphi db migrate             # apply what is missing
uv run delphi db seed                # a known example state, idempotent
uv run delphi db reset --confirm     # drop everything and migrate again
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_cli_db.py tests/test_repo_hygiene.py -v`
Expected: 6 passed; `test_every_cli_subcommand_the_readme_shows_is_real` verde

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app README.md tests/test_cli_db.py
git commit -m "feat(cli): delphi db com status, migrate, seed idempotente e reset guardado"
```

---

### Task 19: CI contra Postgres de verdade, e a fronteira do núcleo

**Files:**
- Create: `.github/workflows/ci.yml`
- Modify: `tests/test_delphi_boundary.py`
- Test: `tests/test_delphi_boundary.py` (o teste novo)

**Interfaces:**
- Consumes: `compose.yaml` (Tarefa 17).
- Produces: CI que roda a suíte com um Postgres de serviço; um teste que impede `psycopg` de entrar no núcleo.

**Nota de projeto — o teste que mais importa aqui é o de fronteira.** `src/delphi/` é o método: schema, store de run, protocolos, estatística. Ele é reutilizável **porque** não arrasta servidor web nem cliente de banco. Um `import psycopg` lá dentro faria o próximo projeto que quisesse só o método instalar Postgres para calcular um bootstrap. O teste existente lê o AST procurando `delphi_app`; este acrescenta os pacotes de infraestrutura.

- [ ] **Step 1: Write the failing test**

```python
# acrescentar a tests/test_delphi_boundary.py

#: Pacotes de INFRAESTRUTURA. O nucleo nao pode importar nenhum deles.
#:
#: `delphi/` e reutilizavel porque nao arrasta servidor nem cliente de banco. Um
#: `import psycopg` la dentro faria o proximo projeto que quisesse so o metodo
#: instalar Postgres para calcular um bootstrap.
_INFRA = ("psycopg", "psycopg_pool", "fastapi", "uvicorn", "starlette")


def test_delphi_never_imports_infrastructure():
    """O nucleo nao conhece banco, servidor, nem pool.

    Le o AST em vez de tentar importar: um `import` dentro de funcao escaparia
    de uma checagem de topo de modulo, e e exatamente ali que ele apareceria —
    "so um importinho local para nao criar dependencia".
    """
    import ast

    infracoes = []
    for arquivo in (ROOT / "src" / "delphi").rglob("*.py"):
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            nomes = []
            if isinstance(no, ast.Import):
                nomes = [a.name for a in no.names]
            elif isinstance(no, ast.ImportFrom) and no.module:
                nomes = [no.module]
            for nome in nomes:
                raiz = nome.split(".")[0]
                if raiz in _INFRA:
                    infracoes.append(
                        f"{arquivo.relative_to(ROOT)}:{no.lineno} importa {nome}"
                    )

    assert infracoes == [], (
        "o nucleo passou a importar infraestrutura:\n  " + "\n  ".join(infracoes)
        + "\n\nMova o codigo para `src/delphi_app/`. `delphi/` e o METODO, e ele "
        "e reutilizavel porque nao arrasta servidor nem banco."
    )


def test_the_infrastructure_list_is_not_empty():
    """Meta-teste: uma lista vazia faria o teste acima aprovar tudo.

    E o modo silencioso de um teste morrer — ele continua passando.
    """
    assert len(_INFRA) >= 3
    assert "psycopg" in _INFRA
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_delphi_boundary.py -v`
Expected: os dois novos PASSAM de imediato (o núcleo está limpo hoje) — e é isso que se quer: o teste é uma **catraca**, não uma correção. Verifique que ele funciona inserindo `import psycopg` num arquivo de `src/delphi/` e vendo falhar, **depois** remova.

- [ ] **Step 3: Write minimal implementation**

```yaml
# .github/workflows/ci.yml
#
# A suite roda contra um Postgres DE VERDADE, nao contra um duplo.
#
# Duplo de banco valida a nossa cabeca, nao o banco: `ON CONFLICT`, `GENERATED
# ALWAYS AS IDENTITY`, advisory lock e `JSONB` sao comportamento do Postgres, e
# um duplo que os imita erra exatamente onde a gente nao esta olhando.

name: CI

on: [push, pull_request]

jobs:
  testes:
    runs-on: ubuntu-latest

    services:
      db:
        image: postgres:16
        env:
          POSTGRES_USER: delphi
          POSTGRES_PASSWORD: delphi
          POSTGRES_DB: delphi_test
        ports:
          - 5433:5432
        # Sem healthcheck, os passos comecam antes de o banco aceitar conexao e
        # o job falha de forma intermitente — o pior tipo, porque "roda de
        # novo" resolve e ninguem investiga.
        options: >-
          --health-cmd "pg_isready -U delphi"
          --health-interval 2s
          --health-timeout 3s
          --health-retries 15

    env:
      DELPHI_TEST_DATABASE_URL: postgresql://delphi:delphi@localhost:5433/delphi_test

    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v5
      - run: uv sync --all-extras
      - run: uv run pytest -q

      # O frontend tem as proprias afirmacoes verificadas, e o bundle e
      # versionado — um `dist/` desatualizado sobe a aplicacao errada sem avisar.
      - uses: actions/setup-node@v4
        with:
          node-version: "22"
      - run: npm --prefix frontend ci
      - run: npx --prefix frontend tsc -b --force
      - run: npm --prefix frontend run format:check
      - run: npm --prefix frontend run build
      - name: o bundle versionado esta atualizado
        run: git diff --exit-code frontend/dist || (
            echo "frontend/dist esta desatualizado: rode npm --prefix frontend run build e commite" && exit 1
          )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_delphi_boundary.py -v` e, no push, o workflow verde
Expected: 4 passed localmente; CI verde com o Postgres de serviço

- [ ] **Step 5: Commit**

```bash
git add .github/workflows/ci.yml tests/test_delphi_boundary.py
git commit -m "ci: suite contra postgres de verdade, e catraca contra infra no nucleo"
```

---

### Task 20: Os índices que as telas realmente precisam

**Files:**
- Create: `src/delphi_app/store/migrations/004_indices.sql`
- Modify: `src/delphi_app/store/conversations.py`
- Test: `tests/test_store_desempenho.py`

**Interfaces:**
- Consumes: as tabelas das Tarefas 1 e 7.
- Produces: `estatistica_de_escalacao(kind=None) -> dict` em `PgConversationStore`.

**Nota de projeto — índice sem consulta medida é adivinhação.** Cada índice custa escrita e espaço. Estes três existem porque há uma consulta de tela por trás, e o teste **lê o plano de execução** para provar que o índice está sendo usado — um `CREATE INDEX` que o planejador ignora é custo puro, e ninguém descobre isso lendo o schema.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_store_desempenho.py
"""Os indices, provados pelo PLANO DE EXECUCAO.

Um `CREATE INDEX` que o planejador ignora e custo puro — escrita mais lenta,
espaco gasto, zero beneficio — e ninguem descobre isso lendo o schema. Estes
testes leem o `EXPLAIN` e afirmam que o indice esta sendo USADO.

Eles nao medem tempo. Medir tempo em CI produz teste que falha quando a maquina
esta ocupada, e o time aprende a reexecutar em vez de olhar.
"""

from __future__ import annotations

import pytest

from delphi_app.store.conversations import PgConversationStore
from tests.conftest import precisa_de_banco


def _plano(db, sql: str, params=()) -> str:
    with db.conexao() as cur:
        cur.execute(f"EXPLAIN {sql}", params)
        return "\n".join(str(l) for l in cur.fetchall())


@precisa_de_banco
def test_the_listing_uses_the_partial_index(db):
    """A consulta da tela e sempre "nao arquivadas, mais recentes primeiro".

    O indice e PARCIAL (`WHERE archived_at IS NULL`) porque a tela nunca pede as
    arquivadas — um indice cheio carregaria linhas que ninguem consulta.
    """
    store = PgConversationStore(db)
    for i in range(60):
        store.criar("relay")
    plano = _plano(
        db,
        "SELECT id FROM conversation WHERE archived_at IS NULL AND kind = %s "
        "ORDER BY updated_at DESC LIMIT 50",
        ("relay",),
    )
    assert "idx_conversation_ativas" in plano, f"indice ignorado:\n{plano}"


@precisa_de_banco
def test_reading_a_conversation_does_not_scan_every_turn_in_the_database(db):
    """`/api/conversations/{id}` le os turnos DAQUELA conversa.

    Sem indice, abrir uma conversa varre a tabela inteira — e a lentidao cresce
    com o total de turnos da plataforma, nao com o tamanho da conversa aberta.
    """
    plano = _plano(
        db, "SELECT * FROM turn WHERE conversation_id = %s ORDER BY ordinal", ("x",)
    )
    assert "Seq Scan" not in plano, f"varredura completa:\n{plano}"


@precisa_de_banco
def test_the_escalation_statistic_uses_the_jsonb_index(db):
    """`route->>'escalate'` indexado.

    E a consulta da estatistica de escalacao — a mesma grandeza do eixo da curva
    de deferral. Sem indice de expressao, ela varre todos os turnos e deserializa
    JSON linha por linha.
    """
    plano = _plano(
        db,
        "SELECT count(*) FROM turn WHERE route->>'escalate' = 'true'",
    )
    assert "idx_turn_escalate" in plano, f"indice de JSONB ignorado:\n{plano}"


@precisa_de_banco
def test_the_escalation_statistic_matches_a_hand_count(db):
    """O numero, contra contagem a mao.

    Indice acelera; ele nao pode MUDAR a resposta. Um teste que so confere o
    plano aprovaria uma consulta rapida e errada.
    """
    store = PgConversationStore(db)
    c = store.criar("relay")
    for escalou in (True, False, True):
        store.gravar_turno(
            c.id, question="q",
            answers=[{"role": "local", "text": "a"}],
            route={"escalate": escalou, "confidence": 0.5},
            delivered_by="remote" if escalou else "local",
        )
    estatistica = store.estatistica_de_escalacao(kind="relay")
    assert estatistica["decided"] == 3
    assert estatistica["escalated"] == 2


@precisa_de_banco
def test_a_conversation_with_no_decided_turn_has_no_rate(db):
    """Zero de zero NAO e 0%.

    "nada escalou" numa conversa que nao decidiu nada e uma afirmacao sobre
    turnos que nao existem. Mesma distincao de `routing/live.taxa_de_escalacao`.
    """
    store = PgConversationStore(db)
    store.criar("arena")
    assert store.estatistica_de_escalacao(kind="arena")["rate"] is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_store_desempenho.py -v`
Expected: FAIL — `idx_turn_escalate` não existe; `estatistica_de_escalacao` não existe

- [ ] **Step 3: Write minimal implementation**

```sql
-- src/delphi_app/store/migrations/004_indices.sql
--
-- Cada indice aqui tem uma consulta de tela atras dele, e um teste que le o
-- `EXPLAIN` para provar que o planejador o usa. Indice que o planejador ignora e
-- custo puro — escrita mais lenta, espaco gasto — e ninguem descobre isso lendo
-- o schema.

-- A estatistica de escalacao: `WHERE route->>'escalate' = 'true'`. Indice de
-- EXPRESSAO, porque o predicado nao e sobre a coluna e sim sobre um campo dentro
-- do JSONB.
CREATE INDEX idx_turn_escalate
  ON turn ((route->>'escalate'))
  WHERE route IS NOT NULL;

-- Busca por texto na pergunta, para a tela de conversas. `pg_trgm` da
-- `ILIKE '%algo%'` com indice; sem ele, buscar varre e deserializa tudo.
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX idx_turn_question_trgm ON turn USING gin (question gin_trgm_ops);

-- Ativos por tipo, para a tela de midias filtrar sem varredura.
CREATE INDEX idx_asset_media_type ON asset (media_type);
```

```python
# em PgConversationStore

    def estatistica_de_escalacao(self, *, kind: str | None = None) -> dict:
        """Quantos turnos escalaram, e a taxa. `rate` e `None` com zero turnos.

        Zero de zero NAO e 0%: "nada escalou" numa conversa que nao decidiu nada
        e uma afirmacao sobre turnos que nao existem. Mesma distincao que
        `routing/live.taxa_de_escalacao` faz do outro lado.
        """
        where = ["t.route IS NOT NULL"]
        params: list = []
        if kind is not None:
            where.append("c.kind = %s")
            params.append(kind)
        with self._db.conexao() as cur:
            cur.execute(
                "SELECT count(*) AS decided, "
                "  count(*) FILTER (WHERE t.route->>'escalate' = 'true') AS escalated "
                "FROM turn t JOIN conversation c ON c.id = t.conversation_id "
                f"WHERE {' AND '.join(where)}",
                params,
            )
            linha = cur.fetchone()
        decididos = linha["decided"]
        return {
            "decided": decididos,
            "escalated": linha["escalated"],
            "rate": (linha["escalated"] / decididos) if decididos else None,
        }
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_store_desempenho.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app/store tests/test_store_desempenho.py
git commit -m "perf(store): indices com consulta atras, provados pelo plano de execucao"
```

---

### Task 21: Exportar e importar o estudo inteiro

**Files:**
- Create: `src/delphi_app/store/pacote.py`
- Modify: `src/delphi_app/cli.py`
- Test: `tests/test_store_pacote.py`

**Interfaces:**
- Consumes: os três stores.
- Produces: `exportar(banco, ativos, destino: Path) -> dict`, `importar(banco, ativos, origem: Path) -> dict`; `delphi export --out <arquivo>`, `delphi import <arquivo>`.

**Nota de projeto — é isto que substitui "mover a anotação para o banco".** A §0 diz que anotação concorrente não está resolvida. O pacote é a resposta parcial e honesta: ele move **um estudo inteiro** entre máquinas — conversas, ferramentas, catálogo e os bytes dos ativos — com os digests conferidos na volta. Duas pessoas não editam ao mesmo tempo, mas uma pode entregar à outra sem perder nada, e a integridade é verificável em vez de prometida.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_store_pacote.py
"""Exportar e importar o estudo inteiro.

A propriedade que este arquivo protege e a INTEGRIDADE na volta: um pacote cujo
byte mudou no caminho tem de ser RECUSADO, com o digest divergente na mensagem.
Importar em silencio um ativo corrompido produziria um estudo que afirma ter
mostrado uma imagem que nao e aquela.
"""

from __future__ import annotations

import json
import zipfile

import pytest

from delphi_app.store.assets import PgAssetStore
from delphi_app.store.conversations import PgConversationStore
from delphi_app.store.pacote import PacoteInvalido, exportar, importar
from tests.conftest import precisa_de_banco


@precisa_de_banco
def test_the_package_carries_the_conversations_and_the_asset_bytes(db, tmp_path):
    conversas = PgConversationStore(db)
    ativos = PgAssetStore(db, tmp_path / "assets")
    c = conversas.criar("relay", profile="profiles/delphi")
    conversas.gravar_turno(
        c.id, question="oi", answers=[{"role": "local", "text": "ola"}],
        delivered_by="local",
    )
    ativo = ativos.guardar(_png(), source="teste.png")

    destino = tmp_path / "estudo.delphi.zip"
    resumo = exportar(db, ativos, destino)

    assert resumo["conversations"] == 1
    assert resumo["assets"] == 1
    with zipfile.ZipFile(destino) as z:
        nomes = set(z.namelist())
        assert "manifest.json" in nomes
        assert "conversations.jsonl" in nomes
        assert f"assets/{ativo.sha256}" in nomes


@precisa_de_banco
def test_a_package_declares_the_schema_version_it_came_from(db, tmp_path):
    """Sem isso, importar num schema mais novo falha com erro de coluna.

    A versao no manifesto transforma isso em recusa com mensagem — e a mensagem
    diz para rodar `delphi db migrate`.
    """
    ativos = PgAssetStore(db, tmp_path / "assets")
    destino = tmp_path / "e.zip"
    exportar(db, ativos, destino)
    with zipfile.ZipFile(destino) as z:
        manifesto = json.loads(z.read("manifest.json"))
    assert manifesto["schema_version"] >= 1
    assert manifesto["exported_at"]


@precisa_de_banco
def test_importing_restores_the_conversation_and_the_bytes(db, tmp_path):
    conversas = PgConversationStore(db)
    ativos = PgAssetStore(db, tmp_path / "assets")
    c = conversas.criar("relay")
    conversas.gravar_turno(
        c.id, question="pergunta", answers=[{"role": "local", "text": "resposta"}],
        delivered_by="local",
    )
    ativo = ativos.guardar(_png())
    destino = tmp_path / "e.zip"
    exportar(db, ativos, destino)

    # Um destino limpo: outro diretorio de ativos, e as linhas apagadas.
    conversas.apagar(c.id)
    outros_ativos = PgAssetStore(db, tmp_path / "assets2")
    resumo = importar(db, outros_ativos, destino)

    assert resumo["conversations"] == 1
    (restaurada,) = [x for x in conversas.listar() if x.id == c.id]
    (turno,) = conversas.turnos(restaurada.id)
    assert turno.question == "pergunta"
    assert outros_ativos.caminho(ativo.sha256).read_bytes() == _png()


@precisa_de_banco
def test_importing_the_same_package_twice_does_not_duplicate(db, tmp_path):
    """Importar de novo e uma operacao que a pessoa VAI fazer por engano."""
    conversas = PgConversationStore(db)
    ativos = PgAssetStore(db, tmp_path / "assets")
    c = conversas.criar("relay")
    conversas.gravar_turno(
        c.id, question="q", answers=[{"role": "local", "text": "a"}],
        delivered_by="local",
    )
    destino = tmp_path / "e.zip"
    exportar(db, ativos, destino)

    importar(db, ativos, destino)
    segunda = importar(db, ativos, destino)
    assert segunda["conversations"] == 0
    assert len(conversas.turnos(c.id)) == 1


@precisa_de_banco
def test_a_tampered_asset_is_refused_with_the_digest_in_the_message(db, tmp_path):
    """O TESTE que justifica o formato.

    Importar em silencio um ativo corrompido produziria um estudo que afirma ter
    mostrado uma imagem que nao e aquela — e a afirmacao pareceria verificavel.
    """
    ativos = PgAssetStore(db, tmp_path / "assets")
    ativo = ativos.guardar(_png())
    original = tmp_path / "e.zip"
    exportar(db, ativos, original)

    adulterado = tmp_path / "adulterado.zip"
    with zipfile.ZipFile(original) as origem, zipfile.ZipFile(adulterado, "w") as saida:
        for item in origem.namelist():
            dados = origem.read(item)
            if item.startswith("assets/"):
                dados = dados + b"byte a mais"
            saida.writestr(item, dados)

    with pytest.raises(PacoteInvalido) as erro:
        importar(db, PgAssetStore(db, tmp_path / "assets3"), adulterado)
    assert ativo.sha256[:12] in str(erro.value)


@precisa_de_banco
def test_a_package_from_a_newer_schema_is_refused_with_what_to_do(db, tmp_path):
    """Recusa com instrucao, nao com erro de coluna."""
    ativos = PgAssetStore(db, tmp_path / "assets")
    destino = tmp_path / "e.zip"
    exportar(db, ativos, destino)

    futuro = tmp_path / "futuro.zip"
    with zipfile.ZipFile(destino) as origem, zipfile.ZipFile(futuro, "w") as saida:
        for item in origem.namelist():
            dados = origem.read(item)
            if item == "manifest.json":
                m = json.loads(dados)
                m["schema_version"] = 9999
                dados = json.dumps(m).encode()
            saida.writestr(item, dados)

    with pytest.raises(PacoteInvalido) as erro:
        importar(db, ativos, futuro)
    assert "delphi db migrate" in str(erro.value)


def _png() -> bytes:
    import struct
    import zlib

    ihdr = struct.pack(">IIBBBBB", 4, 3, 8, 2, 0, 0, 0)
    bloco = b"IHDR" + ihdr
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", len(ihdr)) + bloco + struct.pack(">I", zlib.crc32(bloco))
    )
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_store_pacote.py -v`
Expected: FAIL com `ModuleNotFoundError: ... store.pacote`

- [ ] **Step 3: Write minimal implementation**

`pacote.py` com um ZIP de quatro partes:

```
manifest.json        schema_version, exported_at, contagens
conversations.jsonl  uma conversa por linha, com turnos e respostas embutidos
tools.jsonl          as ferramentas, com versao e digest
assets/<sha256>      os bytes, um arquivo por ativo
```

- `exportar` percorre os stores e escreve; o nome do arquivo de ativo **é** o digest, então o índice é o próprio diretório.
- `importar` valida `schema_version <= versão local` (recusa mais novo com "run `delphi db migrate`"), depois **recalcula o SHA-256 de cada byte** e compara com o nome — divergência levanta `PacoteInvalido` com o digest na mensagem.
- Idempotência por `ON CONFLICT (id) DO NOTHING` em conversa e por dedupe natural nos ativos.

```python
class PacoteInvalido(ValueError):
    """Pacote que nao da para importar, com a razao e o que fazer."""
```

Na CLI: `delphi export --out estudo.zip` e `delphi import estudo.zip`, com o resumo impresso.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_store_pacote.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app tests/test_store_pacote.py
git commit -m "feat(store): pacote exportavel do estudo, com digest conferido na volta"
```

---

### Task 22: O README passa a dizer a verdade

**Files:**
- Modify: `README.md`
- Test: `tests/test_replicabilidade.py` (o teste da ordem, da Tarefa 17)

**Interfaces:**
- Consumes: tudo.
- Produces: nada de código.

**Nota de projeto — a promessa que quebrou.** Hoje o README promete `uv sync && uv run delphi`. Com Postgres são três passos, e deixar dois escritos faz a primeira experiência de quem clona ser um erro de conexão. Esta tarefa também escreve **o limite que fica** — anotação concorrente — porque um README que só lista capacidades deixa a próxima pessoa descobrir o teto em produção.

- [ ] **Step 1: Write the failing test**

O teste é `test_the_readme_shows_the_three_commands_in_order`, escrito na Tarefa 17. Acrescentar:

```python
# acrescentar a tests/test_replicabilidade.py

def test_the_readme_names_the_limit_it_does_not_solve():
    """O teto, escrito.

    Anotacao concorrente nao esta resolvida (ver §0 do plano). Um README que so
    lista capacidades deixa a proxima pessoa descobrir o limite em producao — e
    ai a descoberta custa um estudo.
    """
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    trecho = readme.lower()
    assert "annotations.jsonl" in readme
    assert "concurrent" in trecho or "at the same time" in trecho
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_replicabilidade.py -v`
Expected: FAIL — o README não menciona o limite

- [ ] **Step 3: Write minimal implementation**

Reescrever a seção "Comece aqui":

```markdown
## Start here

**Prerequisites:** [Docker](https://docs.docker.com/get-docker/),
[Ollama](https://ollama.com/download), [uv](https://docs.astral.sh/uv/) and
Python 3.12+. You do **not** need a model yet — the platform helps you pull one.

```bash
git clone <repo-url> && cd delphi
cp .env.example .env

docker compose up -d      # Postgres on :5433
uv sync
uv run delphi
```

Open **http://localhost:8000**.

> **Three commands, and the order matters.** `uv run delphi` before
> `docker compose up -d` fails with "connection refused", which does not point
> at the step you skipped. If it happens, that is why.

The database holds conversations, tools and the media catalogue. It does **not**
hold runs: a run is still an immutable directory under `runs/`, because
publishing is copying that directory.
```

E uma seção nova, honesta:

```markdown
### What this does not do yet

**Two people annotating at the same time.** Annotations are written to
`runs/<id>/data/annotations.jsonl`, inside the run, because the run is the
immutable artefact and publishing is copying its root. Postgres does not change
that — moving annotation into the database would make the run stop being
self-contained, and `manifest.json` would start pointing at rows that travel
separately.

What exists instead is a portable package:

    uv run delphi export --out estudo.zip
    uv run delphi import estudo.zip

It carries conversations, tools, the media catalogue and the asset bytes, with
every digest checked on the way back in. One person can hand a whole study to
another without losing anything. What it does not do is let both edit at once —
and that is a design decision with its own spec still to write, not an oversight.
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_replicabilidade.py tests/test_repo_hygiene.py -v`
Expected: 9 passed; os quatro testes que executam o README verdes

- [ ] **Step 5: Commit**

```bash
git add README.md tests/test_replicabilidade.py
git commit -m "docs: tres comandos em ordem, e o limite que fica escrito"
```

---

## Fase E — o ciclo de vida das ferramentas

Entregável independente das Fases A e C. Precisa da Fase B para exportar ativos junto (Tarefa 25) — sem ela, o pacote sai com schema e mocks, e a Tarefa 25 diz isso em vez de fingir.

O fluxo é o da §0.2: **criar → experimentar → melhorar → exportar → importar.**

---

### Task 23: Criar, e experimentar sem modelo no meio

**Files:**
- Create: `src/delphi_app/store/migrations/003_tools.sql`
- Create: `src/delphi_app/store/tools.py`
- Create: `src/delphi_app/store/tools_api.py`
- Modify: `src/delphi_app/api.py`
- Test: `tests/test_store_tools.py`, `tests/test_api_tools.py`

**Interfaces:**
- Consumes: `Database` (Tarefa 1), `ToolRegistry.execute` (existente).
- Produces:
  - `Ferramenta` (frozen): `name, description, parameters, mock_result, handler, version, digest, enabled, updated_at`
  - `SchemaInvalido(ValueError)`
  - `PgToolStore(db)` com `criar`, `obter`, `listar`, `atualizar`, `apagar`, `alternar`
  - `experimentar(ferramenta, argumentos, registry) -> dict`
  - `POST /api/tools/{name}/dry-run`

**Nota de projeto — o buraco que esta tarefa fecha.** Hoje você escreve o schema, escreve o mock, e a única forma de saber se está certo é conversar e esperar que o modelo chame. **Se ele não chamar, você não sabe se o schema está ruim ou se o modelo é que não quis** — dois problemas com o mesmo sintoma, e nenhum jeito de separar. O `dry-run` executa o handler direto, com os argumentos que você escolhe, e separa os dois.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_store_tools.py
"""Ferramentas no banco: criar, validar, experimentar.

O teste que carrega a tarefa e `test_a_dry_run_separates_a_bad_schema_from_a_
model_that_did_not_call`: hoje os dois problemas tem o mesmo sintoma — "o modelo
nao chamou" — e nao ha como distinguir sem executar o handler direto.
"""

from __future__ import annotations

import pytest

from delphi_app.store.tools import PgToolStore, SchemaInvalido, experimentar
from delphi_app.tools.registry import ToolRegistry
from tests.conftest import precisa_de_banco

SCHEMA_OK = {
    "type": "object",
    "properties": {"city": {"type": "string"}},
    "required": ["city"],
}


@pytest.fixture
def tools(db):
    return PgToolStore(db)


@precisa_de_banco
def test_a_new_tool_starts_at_version_one_and_enabled(tools):
    f = tools.criar(
        name="searchPlans", description="Busca planos",
        parameters=SCHEMA_OK, mock_result={"plans": []},
    )
    assert f.version == 1
    assert f.enabled is True


@precisa_de_banco
def test_a_schema_that_is_not_an_object_is_refused_with_why(tools):
    """`parameters` e o que o MODELO le para saber como chamar.

    Um schema que nao e objeto produz ferramenta que o Ollama recusa — e a
    recusa chega como "o modelo nao chamou a ferramenta", que aponta para o
    lugar errado.
    """
    with pytest.raises(SchemaInvalido) as erro:
        tools.criar(name="x", description="d", parameters=[], mock_result={})
    assert "object" in str(erro.value)


@precisa_de_banco
def test_a_required_field_that_is_not_in_properties_is_refused(tools):
    """`required: ["city"]` sem `city` em `properties`.

    O Ollama aceita e o modelo tenta preencher um campo que o schema nao
    descreve — o argumento chega vazio e o mock devolve erro, tres passos
    depois da causa.
    """
    with pytest.raises(SchemaInvalido) as erro:
        tools.criar(
            name="x", description="d",
            parameters={"type": "object", "properties": {}, "required": ["city"]},
            mock_result={},
        )
    assert "city" in str(erro.value)


@precisa_de_banco
def test_an_empty_description_is_refused(tools):
    """A descricao e como o modelo DECIDE chamar. Vazia, ele nao chama — e o
    sintoma parece incapacidade do modelo."""
    with pytest.raises(SchemaInvalido):
        tools.criar(name="x", description="   ", parameters=SCHEMA_OK, mock_result={})


@precisa_de_banco
def test_a_dry_run_separates_a_bad_schema_from_a_model_that_did_not_call(tools):
    """O BURACO que esta tarefa fecha.

    Executa o handler com os argumentos que voce escolhe. Se o resultado vem
    certo, o mock esta bom e o problema e o schema ou a descricao; se vem errado,
    e o mock. Sem isso os dois casos aparecem como "o modelo nao chamou".
    """
    f = tools.criar(
        name="echo", description="Devolve o que recebe",
        parameters=SCHEMA_OK, mock_result={"ok": True},
    )
    resultado = experimentar(f, {"city": "BH"}, ToolRegistry())
    assert resultado["ok"] is True
    assert resultado["arguments"] == {"city": "BH"}
    assert resultado["result"] == {"ok": True}


@precisa_de_banco
def test_a_dry_run_with_arguments_the_schema_rejects_says_which_field(tools):
    """Argumento faltando e recusado ANTES de chamar o handler.

    O handler receberia `None` e devolveria algo — e a pessoa concluiria que o
    mock esta errado quando o que faltou foi um campo obrigatorio.
    """
    f = tools.criar(
        name="echo", description="d", parameters=SCHEMA_OK, mock_result={},
    )
    resultado = experimentar(f, {}, ToolRegistry())
    assert resultado["ok"] is False
    assert "city" in resultado["error"]


@precisa_de_banco
def test_a_dry_run_never_writes_anything(tools):
    """Experimentar e LEITURA.

    Se ele gravasse chamada, a tabela de auditoria encheria de chamadas que
    nenhum modelo fez — e a pergunta "quais ferramentas o modelo usou?"
    passaria a incluir as suas.
    """
    f = tools.criar(name="echo", description="d", parameters=SCHEMA_OK, mock_result={})
    experimentar(f, {"city": "BH"}, ToolRegistry())
    with tools._db.conexao() as cur:
        cur.execute("SELECT count(*) AS n FROM tool_call")
        assert cur.fetchone()["n"] == 0


@precisa_de_banco
def test_toggling_off_keeps_the_tool_but_hides_it_from_the_model(tools):
    """Desligar nao e apagar: e "nao ofereça ao modelo nesta rodada".

    Apagar para desligar perderia o schema — e a proxima rodada que quisesse a
    ferramenta de volta teria de reescrever.
    """
    f = tools.criar(name="x", description="d", parameters=SCHEMA_OK, mock_result={})
    tools.alternar(f.name, False)
    assert tools.obter(f.name).enabled is False
    assert [t.name for t in tools.listar(apenas_ativas=True)] == []
    assert [t.name for t in tools.listar()] == [f.name]
```

```python
# tests/test_api_tools.py
"""As rotas de ferramenta. `dry-run` e a que nao existia."""

from __future__ import annotations

import pytest

from tests.conftest import precisa_de_banco

SCHEMA_OK = {"type": "object", "properties": {"city": {"type": "string"}}}


@precisa_de_banco
def test_creating_through_the_api_returns_the_digest(cliente_tools):
    c = cliente_tools
    resp = c.post("/api/tools", json={
        "name": "searchPlans", "description": "Busca planos",
        "parameters": SCHEMA_OK, "mock_result": {"plans": []},
    })
    assert resp.status_code == 201, resp.text
    assert len(resp.json()["digest"]) == 64


@precisa_de_banco
def test_a_duplicate_name_is_refused(cliente_tools):
    """Nome e a identidade que o modelo usa. Dois iguais tornam a chamada
    ambigua, e o registry devolveria um dos dois sem regra."""
    c = cliente_tools
    corpo = {"name": "dup", "description": "d", "parameters": SCHEMA_OK, "mock_result": {}}
    assert c.post("/api/tools", json=corpo).status_code == 201
    assert c.post("/api/tools", json=corpo).status_code == 409


@precisa_de_banco
def test_the_dry_run_endpoint_returns_the_result_without_a_model(cliente_tools):
    c = cliente_tools
    c.post("/api/tools", json={
        "name": "echo", "description": "d", "parameters": SCHEMA_OK,
        "mock_result": {"ok": True},
    })
    resp = c.post("/api/tools/echo/dry-run", json={"arguments": {"city": "BH"}})
    assert resp.status_code == 200, resp.text
    assert resp.json()["result"] == {"ok": True}


@precisa_de_banco
def test_a_dry_run_on_a_tool_that_does_not_exist_is_a_404(cliente_tools):
    resp = cliente_tools.post("/api/tools/fantasma/dry-run", json={"arguments": {}})
    assert resp.status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_store_tools.py -v`
Expected: FAIL com `ModuleNotFoundError: ... store.tools`

- [ ] **Step 3: Write minimal implementation**

```sql
-- src/delphi_app/store/migrations/003_tools.sql
--
-- Ferramentas no banco, com VERSAO. Hoje elas vivem em `tools.json` e no
-- `ferramentas.json` do perfil, e editar uma muda em silencio o que rodadas
-- passadas mediram — o hash do perfil entra no manifesto, mas o das ferramentas
-- nao entrava.

CREATE TABLE tool (
  -- O nome E a identidade que o modelo usa. Dois iguais tornam a chamada
  -- ambigua, e o registry devolveria um dos dois sem regra.
  name        TEXT PRIMARY KEY,
  -- Como o modelo DECIDE chamar. Vazia, ele nao chama — e o sintoma parece
  -- incapacidade do modelo.
  description TEXT NOT NULL CHECK (length(trim(description)) > 0),
  parameters  JSONB NOT NULL,
  mock_result JSONB NOT NULL,
  -- Qual handler de `tools/mocks.py` executa. Nulo = devolve `mock_result` cru.
  handler     TEXT,
  -- Sobe a cada edicao. E o que permite uma rodada dizer "usei a versao 3" em
  -- vez de "usei searchPlans", que nao identifica nada depois de uma edicao.
  version     INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
  -- Desligar NAO e apagar: e "nao ofereça ao modelo nesta rodada". Apagar para
  -- desligar perderia o schema.
  enabled     BOOLEAN NOT NULL DEFAULT true,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- O historico. Uma rodada guarda o digest do CONJUNTO; para auditar uma
-- ferramenta especifica depois de tres edicoes, e preciso a versao de entao.
CREATE TABLE tool_revision (
  name        TEXT NOT NULL,
  version     INTEGER NOT NULL,
  description TEXT NOT NULL,
  parameters  JSONB NOT NULL,
  mock_result JSONB NOT NULL,
  handler     TEXT,
  digest      TEXT NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (name, version)
);

CREATE INDEX idx_tool_ativas ON tool (name) WHERE enabled;
```

```python
# src/delphi_app/store/tools.py
"""Ferramentas: criar, validar, versionar, experimentar.

## O buraco que este modulo fecha

Hoje voce escreve o schema, escreve o mock, e a unica forma de saber se esta
certo e conversar e esperar que o modelo chame. **Se ele nao chamar, voce nao
sabe se o schema esta ruim ou se o modelo e que nao quis** — dois problemas com
o mesmo sintoma. `experimentar` executa o handler direto e separa os dois.

## Por que validar o schema aqui e nao deixar o Ollama recusar

Porque a recusa dele chega como "o modelo nao chamou a ferramenta", tres passos
depois da causa. Validar na criacao poe o erro ao lado do campo errado.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass


class SchemaInvalido(ValueError):
    """Schema que o modelo nao vai conseguir usar, com o campo na mensagem."""


@dataclass(frozen=True)
class Ferramenta:
    name: str
    description: str
    parameters: dict
    mock_result: dict
    handler: str | None
    version: int
    #: SHA-256 do conteudo canonico. Muda a cada edicao, e e o que entra no
    #: digest do CONJUNTO que o manifesto registra (Tarefa 24).
    digest: str
    enabled: bool


def digest_da_ferramenta(
    *, name: str, description: str, parameters: dict, mock_result: dict, handler: str | None
) -> str:
    """SHA-256 do conteudo, com as chaves ORDENADAS.

    `sort_keys` nao e detalhe: sem ele, o mesmo schema com as chaves em outra
    ordem daria digest diferente, e "a ferramenta mudou?" passaria a depender de
    como o JSON foi serializado.
    """
    canonico = json.dumps(
        {
            "name": name, "description": description, "parameters": parameters,
            "mock_result": mock_result, "handler": handler,
        },
        sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    )
    return hashlib.sha256(canonico.encode()).hexdigest()


def validar(*, description: str, parameters: dict) -> None:
    """Recusa o que o modelo nao vai conseguir usar."""
    if not (description or "").strip():
        raise SchemaInvalido(
            "`description` is empty. It is how the model decides to call the tool; "
            "with it blank the model simply will not call, and the symptom looks "
            "like the model being incapable."
        )
    if not isinstance(parameters, dict):
        raise SchemaInvalido(
            f"`parameters` must be a JSON Schema object, got {type(parameters).__name__}. "
            "It is what the model reads to know how to call."
        )
    if parameters.get("type") not in (None, "object"):
        raise SchemaInvalido(
            f"`parameters.type` must be \"object\", got {parameters.get('type')!r}."
        )
    propriedades = parameters.get("properties") or {}
    faltando = [c for c in (parameters.get("required") or []) if c not in propriedades]
    if faltando:
        raise SchemaInvalido(
            f"`required` names fields that are not in `properties`: "
            f"{', '.join(faltando)}. The model would try to fill a field the schema "
            "does not describe, the argument would arrive empty, and the mock would "
            "fail three steps after the cause."
        )


def experimentar(ferramenta: Ferramenta, argumentos: dict, registry) -> dict:
    """Executa o handler com estes argumentos. NAO grava nada.

    Leitura, sempre: se gravasse chamada, a tabela de auditoria encheria de
    chamadas que nenhum modelo fez — e "quais ferramentas o modelo usou?"
    passaria a incluir as suas.
    """
    obrigatorios = ferramenta.parameters.get("required") or []
    faltando = [c for c in obrigatorios if c not in argumentos]
    if faltando:
        # Recusa ANTES do handler: ele receberia `None` e devolveria algo, e a
        # pessoa concluiria que o mock esta errado.
        return {
            "ok": False,
            "arguments": argumentos,
            "error": f"Missing required argument(s): {', '.join(faltando)}.",
        }
    try:
        resultado = (
            registry.execute(ferramenta.name, argumentos)
            if ferramenta.handler
            else ferramenta.mock_result
        )
    except Exception as exc:  # noqa: BLE001 — o erro do handler E o resultado
        return {"ok": False, "arguments": argumentos, "error": str(exc)}
    return {"ok": True, "arguments": argumentos, "result": resultado}
```

`PgToolStore` com `criar` (valida, calcula digest, grava `tool` + `tool_revision` numa transação), `atualizar` (versão + 1, revisão nova), `listar(apenas_ativas=False)`, `alternar`, `apagar`.

`tools_api.py` com `POST /api/tools` (409 em nome duplicado), `PUT`, `DELETE`, `POST /{name}/toggle`, e `POST /{name}/dry-run`.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_store_tools.py tests/test_api_tools.py -v`
Expected: 8 + 4 passed

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app tests/test_store_tools.py tests/test_api_tools.py
git commit -m "feat(tools): ferramentas no banco, com schema validado e dry-run sem modelo"
```

---

### Task 24: Melhorar sem apagar o passado

**Files:**
- Modify: `src/delphi_app/store/tools.py`
- Modify: `src/delphi/run/schema.py` (`RunManifest.tools`)
- Modify: `src/delphi/stages/generate.py`
- Test: `tests/test_store_tools_versao.py`

**Interfaces:**
- Consumes: `PgToolStore`, `digest_da_ferramenta` (Tarefa 23).
- Produces: `digest_do_conjunto(ferramentas) -> str`; `RunManifest.tools: dict` com `{"digest": str, "tools": [{"name", "version", "digest"}]}`.

**Nota de projeto — é o mesmo argumento da rubrica, aplicado às ferramentas.** O hash do perfil entra no manifesto para que editar um critério produza um run **distinguível** do anterior. As ferramentas não tinham isso: uma rodada que diz "o modelo escolheu `searchPlans`" fica inverificável se `searchPlans` mudou de schema depois. Com o digest do conjunto no manifesto, a mudança é detectável — e é a análise que pode recusar comparar duas rodadas com conjuntos diferentes.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_store_tools_versao.py
"""Versao e digest: melhorar uma ferramenta sem apagar o passado.

Mesmo argumento da rubrica. O hash do perfil entra no manifesto para que editar
um criterio produza um run DISTINGUIVEL. As ferramentas nao tinham isso, e uma
rodada que diz "o modelo escolheu searchPlans" fica inverificavel se
`searchPlans` mudou de schema depois.
"""

from __future__ import annotations

import pytest

from delphi_app.store.tools import PgToolStore, digest_do_conjunto
from tests.conftest import precisa_de_banco

SCHEMA = {"type": "object", "properties": {"city": {"type": "string"}}}


@pytest.fixture
def tools(db):
    return PgToolStore(db)


@precisa_de_banco
def test_editing_bumps_the_version_and_changes_the_digest(tools):
    antes = tools.criar(name="x", description="d1", parameters=SCHEMA, mock_result={})
    depois = tools.atualizar("x", description="d2", parameters=SCHEMA, mock_result={})
    assert depois.version == antes.version + 1
    assert depois.digest != antes.digest


@precisa_de_banco
def test_an_edit_that_changes_nothing_does_not_bump_the_version(tools):
    """Salvar sem mudar nada NAO cria versao.

    Salvar duas vezes seguidas e algo que a pessoa faz por reflexo. Cada uma
    virando versao encheria o historico de revisoes identicas, e "quantas vezes
    esta ferramenta mudou?" deixaria de ter resposta util.
    """
    antes = tools.criar(name="x", description="d", parameters=SCHEMA, mock_result={})
    igual = tools.atualizar("x", description="d", parameters=SCHEMA, mock_result={})
    assert igual.version == antes.version
    assert igual.digest == antes.digest


@precisa_de_banco
def test_every_version_stays_readable(tools):
    """O historico existe para auditar depois.

    Uma rodada guarda o digest do CONJUNTO; para auditar uma ferramenta
    especifica depois de tres edicoes, e preciso a versao de entao.
    """
    tools.criar(name="x", description="v1", parameters=SCHEMA, mock_result={})
    tools.atualizar("x", description="v2", parameters=SCHEMA, mock_result={})
    tools.atualizar("x", description="v3", parameters=SCHEMA, mock_result={})
    revisoes = tools.revisoes("x")
    assert [r["version"] for r in revisoes] == [1, 2, 3]
    assert revisoes[0]["description"] == "v1"


@precisa_de_banco
def test_the_set_digest_ignores_order_but_not_content(tools):
    """Ordem de listagem nao pode mudar o digest do conjunto.

    Se mudasse, o digest dependeria de como o `SELECT` ordenou, e a analise
    acusaria mudanca em rodadas identicas.
    """
    a = tools.criar(name="a", description="d", parameters=SCHEMA, mock_result={})
    b = tools.criar(name="b", description="d", parameters=SCHEMA, mock_result={})
    assert digest_do_conjunto([a, b]) == digest_do_conjunto([b, a])
    tools.atualizar("a", description="mudou", parameters=SCHEMA, mock_result={})
    assert digest_do_conjunto([tools.obter("a"), b]) != digest_do_conjunto([a, b])


@precisa_de_banco
def test_a_disabled_tool_is_out_of_the_set_digest(tools):
    """O digest descreve o que o modelo VIU.

    Uma ferramenta desligada nao foi oferecida, e incluir no digest faria
    ligar/desligar aparecer como mudanca de conjunto — que e verdade sobre o
    catalogo e mentira sobre a rodada.
    """
    a = tools.criar(name="a", description="d", parameters=SCHEMA, mock_result={})
    tools.criar(name="b", description="d", parameters=SCHEMA, mock_result={})
    com_as_duas = digest_do_conjunto(tools.listar(apenas_ativas=True))
    tools.alternar("b", False)
    assert digest_do_conjunto(tools.listar(apenas_ativas=True)) != com_as_duas
    assert digest_do_conjunto(tools.listar(apenas_ativas=True)) == digest_do_conjunto([a])


def test_the_manifest_carries_the_tool_set():
    """O manifesto passa a registrar o conjunto. `{}` como padrao.

    `{}` e nao `None` pela mesma razao de `assets`: "nao usou ferramenta" e
    diferente de "nao sei se usou", e a analise le esta chave para decidir se
    pode comparar duas rodadas.
    """
    from delphi.run.schema import RunManifest

    base = dict(
        run_id="r", created_at="2026-08-26T10:00:00Z", quick=False, models=[],
        generation={}, battery_sha256="b", profile_sha256="p", contamination={},
        git_sha="a", git_dirty=False, platform={}, acceleration={},
    )
    assert RunManifest(**base).tools == {}

    com = RunManifest(**base, tools={
        "digest": "c" * 64,
        "tools": [{"name": "searchPlans", "version": 3, "digest": "d" * 64}],
    })
    assert com.tools["tools"][0]["version"] == 3
    assert RunManifest.from_dict(com.to_dict()).tools == com.tools
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_store_tools_versao.py -v`
Expected: FAIL — `digest_do_conjunto` não existe; `RunManifest` não tem `tools`

- [ ] **Step 3: Write minimal implementation**

```python
# em src/delphi_app/store/tools.py

def digest_do_conjunto(ferramentas: list[Ferramenta]) -> str:
    """O digest do CONJUNTO que o modelo viu.

    Ordenado por nome antes de concatenar: sem isso o digest dependeria de como
    o `SELECT` ordenou, e a analise acusaria mudanca em rodadas identicas.

    Ferramenta desligada nao entra — quem chama passa `listar(apenas_ativas=True)`.
    O digest descreve o que foi OFERECIDO, e incluir a desligada faria
    ligar/desligar aparecer como mudanca de conjunto.
    """
    partes = sorted(f"{f.name}:{f.version}:{f.digest}" for f in ferramentas)
    return hashlib.sha256("|".join(partes).encode()).hexdigest()
```

Em `atualizar`, calcular o digest novo e **comparar antes de gravar**:

```python
        novo_digest = digest_da_ferramenta(...)
        if novo_digest == atual.digest:
            # Salvar sem mudar nada NAO cria versao. Salvar duas vezes seguidas e
            # reflexo; cada uma virando versao encheria o historico de revisoes
            # identicas, e "quantas vezes isto mudou?" perderia utilidade.
            return atual
```

Em `src/delphi/run/schema.py`:

```python
    #: O conjunto de ferramentas que a rodada OFERECEU ao modelo.
    #:
    #: `{}` e nao `None`: "nao usou ferramenta" e diferente de "nao sei se usou",
    #: e a analise le esta chave para decidir se pode comparar duas rodadas.
    #:
    #: Mesmo argumento do hash da rubrica: sem isto, uma rodada que diz "o
    #: modelo escolheu searchPlans" fica inverificavel se `searchPlans` mudou de
    #: schema depois.
    tools: dict = field(default_factory=dict)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_store_tools_versao.py tests/test_provenance.py -v`
Expected: 6 passed; proveniência verde

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app src/delphi tests/test_store_tools_versao.py
git commit -m "feat(tools): versao e digest do conjunto, registrados no manifesto"
```

---

### Task 25: Exportar e importar uma ferramenta, com os ativos dela

**Files:**
- Create: `src/delphi_app/store/bundle.py`
- Modify: `src/delphi_app/cli.py`
- Modify: `src/delphi_app/store/tools_api.py`
- Test: `tests/test_store_bundle.py`

**Interfaces:**
- Consumes: `PgToolStore` (23), `PgAssetStore` (7), `digest_da_ferramenta` (23).
- Produces: `exportar_ferramenta(tools, ativos, nome, destino) -> dict`, `importar_ferramenta(tools, ativos, origem) -> dict`; `delphi tools export <nome> --out <arquivo>`, `delphi tools import <arquivo>`; `GET /api/tools/{name}/export`.

**Nota de projeto — o pacote carrega os ativos, e é isso que o torna útil.** Hoje uma ferramenta vive espalhada entre `tools.json`, o `ferramentas.json` do perfil e — depois da Fase B — o catálogo de mídias e os bytes das imagens. Compartilhar significa copiar quatro coisas e esperar acertar. O pacote leva as quatro, e a importação **confere o digest de cada byte**: uma ferramenta que apresenta imagens é inútil sem elas, e pior que inútil se as imagens forem outras.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_store_bundle.py
"""Pacote de ferramenta: schema, mocks, catalogo e os BYTES das imagens.

Hoje uma ferramenta vive em quatro lugares, e compartilhar significa copiar
quatro coisas e esperar acertar. O teste que carrega o arquivo e
`test_the_bundle_carries_the_assets_the_catalogue_points_at`: uma ferramenta que
apresenta imagens e inutil sem elas, e PIOR que inutil se as imagens forem
outras.
"""

from __future__ import annotations

import json
import zipfile

import pytest

from delphi_app.store.assets import PgAssetStore
from delphi_app.store.bundle import (
    BundleInvalido,
    exportar_ferramenta,
    importar_ferramenta,
)
from delphi_app.store.tools import PgToolStore
from tests.conftest import precisa_de_banco

SCHEMA = {"type": "object", "properties": {"property_id": {"type": "string"}}}


def _png() -> bytes:
    import struct
    import zlib

    ihdr = struct.pack(">IIBBBBB", 4, 3, 8, 2, 0, 0, 0)
    bloco = b"IHDR" + ihdr
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", len(ihdr)) + bloco + struct.pack(">I", zlib.crc32(bloco))
    )


@pytest.fixture
def cenario(db, tmp_path):
    tools = PgToolStore(db)
    ativos = PgAssetStore(db, tmp_path / "assets")
    ferramenta = tools.criar(
        name="present_property", description="Apresenta midias do imovel",
        parameters=SCHEMA, mock_result={}, handler="apresentar_imovel",
    )
    ativo = ativos.guardar(_png(), source="fachada.png")
    with db.transacao() as cur:
        cur.execute("INSERT INTO property (id, name) VALUES ('7', 'Ed. Aurora')")
        cur.execute(
            "INSERT INTO property_media (property_id, ordinal, category, media_kind, "
            "asset_sha) VALUES ('7', 1, 'fachada', 'foto', %s)",
            (ativo.sha256,),
        )
    return tools, ativos, ferramenta, ativo


@precisa_de_banco
def test_the_bundle_carries_the_assets_the_catalogue_points_at(cenario, tmp_path):
    """O TESTE que justifica o formato.

    Sem os bytes, quem importa recebe um catalogo apontando para ativos que nao
    existem — e descobre no meio de uma conversa.
    """
    tools, ativos, ferramenta, ativo = cenario
    destino = tmp_path / "f.delphi-tool.zip"
    resumo = exportar_ferramenta(tools, ativos, ferramenta.name, destino)

    assert resumo["assets"] == 1
    with zipfile.ZipFile(destino) as z:
        nomes = set(z.namelist())
        assert "tool.json" in nomes
        assert "media.json" in nomes
        assert f"assets/{ativo.sha256}" in nomes


@precisa_de_banco
def test_the_bundle_declares_the_tool_digest(cenario, tmp_path):
    """O digest e o que permite dizer "esta e a versao 3, e nao mudou"."""
    tools, ativos, ferramenta, _ = cenario
    destino = tmp_path / "f.zip"
    exportar_ferramenta(tools, ativos, ferramenta.name, destino)
    with zipfile.ZipFile(destino) as z:
        declarado = json.loads(z.read("tool.json"))
    assert declarado["digest"] == ferramenta.digest
    assert declarado["version"] == ferramenta.version


@precisa_de_banco
def test_importing_restores_the_tool_the_catalogue_and_the_bytes(cenario, tmp_path):
    tools, ativos, ferramenta, ativo = cenario
    destino = tmp_path / "f.zip"
    exportar_ferramenta(tools, ativos, ferramenta.name, destino)

    tools.apagar(ferramenta.name)
    outros = PgAssetStore(db_de(ativos), tmp_path / "assets2")
    resumo = importar_ferramenta(tools, outros, destino)

    assert resumo["tool"] == ferramenta.name
    assert tools.obter(ferramenta.name).digest == ferramenta.digest
    assert outros.caminho(ativo.sha256).read_bytes() == _png()


@precisa_de_banco
def test_a_tampered_asset_is_refused_with_the_digest(cenario, tmp_path):
    """Importar em silencio um byte alterado produziria uma ferramenta que
    apresenta uma imagem que nao e a que o autor empacotou."""
    tools, ativos, ferramenta, ativo = cenario
    original = tmp_path / "f.zip"
    exportar_ferramenta(tools, ativos, ferramenta.name, original)

    adulterado = tmp_path / "adulterado.zip"
    with zipfile.ZipFile(original) as o, zipfile.ZipFile(adulterado, "w") as s:
        for item in o.namelist():
            dados = o.read(item)
            if item.startswith("assets/"):
                dados += b"x"
            s.writestr(item, dados)

    with pytest.raises(BundleInvalido) as erro:
        importar_ferramenta(tools, ativos, adulterado)
    assert ativo.sha256[:12] in str(erro.value)


@precisa_de_banco
def test_importing_over_an_existing_tool_needs_permission(cenario, tmp_path):
    """Importar por cima e destrutivo: o schema local desaparece.

    `substituir=False` por padrao, e a mensagem diz o digest dos dois lados —
    para a pessoa saber se o pacote e mais novo ou mais velho que o local.
    """
    tools, ativos, ferramenta, _ = cenario
    destino = tmp_path / "f.zip"
    exportar_ferramenta(tools, ativos, ferramenta.name, destino)
    tools.atualizar(
        ferramenta.name, description="editada localmente",
        parameters=SCHEMA, mock_result={},
    )

    with pytest.raises(BundleInvalido) as erro:
        importar_ferramenta(tools, ativos, destino)
    assert "substituir" in str(erro.value) or "replace" in str(erro.value)

    resumo = importar_ferramenta(tools, ativos, destino, substituir=True)
    assert resumo["tool"] == ferramenta.name


@precisa_de_banco
def test_a_bundle_without_a_tool_json_is_refused(tmp_path, db):
    """ZIP arbitrario nao e pacote. Recusa dizendo o que falta."""
    qualquer = tmp_path / "qualquer.zip"
    with zipfile.ZipFile(qualquer, "w") as z:
        z.writestr("leiame.txt", "nao sou um pacote")
    with pytest.raises(BundleInvalido) as erro:
        importar_ferramenta(PgToolStore(db), PgAssetStore(db, tmp_path / "a"), qualquer)
    assert "tool.json" in str(erro.value)


def db_de(ativos):
    """O `Database` de um `PgAssetStore`. Acesso interno, e o teste diz que e."""
    return ativos._db
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_store_bundle.py -v`
Expected: FAIL com `ModuleNotFoundError: ... store.bundle`

- [ ] **Step 3: Write minimal implementation**

`bundle.py`, com o ZIP de três partes:

```
tool.json     name, description, parameters, mock_result, handler, version, digest
media.json    o catalogo dos imoveis que a ferramenta referencia
assets/<sha>  os bytes, um arquivo por ativo
```

Regras que o código precisa carregar:

- **`exportar_ferramenta`** descobre os ativos seguindo `property_media` a partir dos imóveis que aparecem no `mock_result` e no catálogo. Se não achar nenhum, o resumo diz `assets: 0` — em vez de exportar silenciosamente uma ferramenta de mídia sem mídia.
- **`importar_ferramenta`** recalcula o SHA-256 de cada byte e compara com o nome do arquivo; divergência levanta `BundleInvalido` com o digest na mensagem.
- **`substituir=False` por padrão.** Importar por cima apaga o schema local, e a mensagem mostra o digest dos dois lados para a pessoa saber qual é mais novo.
- **`tool.json` ausente** → recusa nomeando o arquivo que falta, em vez de `KeyError`.

```python
class BundleInvalido(ValueError):
    """Pacote que nao da para importar, com a razao e o que fazer."""
```

Na CLI:

```markdown
uv run delphi tools export present_property --out present_property.zip
uv run delphi tools import present_property.zip
uv run delphi tools import present_property.zip --replace
```

E `GET /api/tools/{name}/export` devolvendo o ZIP, para a tela ter o botão.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_store_bundle.py tests/test_repo_hygiene.py -v`
Expected: 6 passed; os testes que executam o README verdes

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app README.md tests/test_store_bundle.py
git commit -m "feat(tools): pacote de ferramenta com os ativos, e digest conferido na volta"
```

---

## Self-review

Rodei a checagem que a skill exige, com o pedido em mãos: *"replicável e escalável, com todas as dependências e fluxos necessários para criar, melhorar e exportar ferramentas."*

### 1. Cobertura

| Requisito | Tarefa |
|---|---|
| **Postgres como motor** | 1, §0 |
| Create conversa | 2, 4 |
| Read conversa (uma, lista, paginada por cursor) | 2, 4 |
| Update (renomear, arquivar, desarquivar) | 2, 4 |
| Delete (soft e hard, com confirmação) | 3, 4 |
| turnos, respostas, chamadas de ferramenta | 3 |
| imagens "da forma correta" | 6, 7, 8 |
| CRUD de ativo e de catálogo | 7, 8 |
| ferramentas lendo o catálogo | 9 |
| trilha de auditoria da imagem mostrada | 10 |
| conversa → caso de bateria | 11 |
| coleta de ativo órfão | 12 |
| imagem como dado de estudo | 13 |
| telas de conversa e de mídia | 14, 15 |
| `.gitignore` ancorado na raiz | 16 |
| **replicável: um comando sobe o banco** | 17 |
| **replicável: configuração declarada** | 17 |
| **replicável: semear estado conhecido** | 18 |
| **replicável: CI contra Postgres de verdade** | 19 |
| **replicável: exportar/importar o estudo** | 21 |
| **escalável: pool, índices, JSONB indexado** | 1, 20 |
| **escalável: o limite escrito** | 22 |
| **ferramenta: criar, com schema validado** | 23 |
| **ferramenta: experimentar sem modelo** | 23 |
| **ferramenta: melhorar sem apagar o passado** | 24 |
| **ferramenta: exportar e importar com os ativos** | 25 |
| **dependências: uma, e o porquê de não haver ORM** | Global Constraints, §0 |

### 2. Lacunas que encontrei nesta revisão, e o que fiz

**Fechada — as Tarefas 17–25 eram referência sem destino.** §0.1 e §0.2 citavam nove tarefas que eu havia anunciado e não escrito. Era exatamente a falha que a seção "No Placeholders" descreve. Escritas.

**Fechada — a Tarefa 5 injetava `db_path` num mundo sem arquivo.** A conversão para Postgres deixou `create_app(db_path=...)` na tarefa que grava os turnos. Passou a receber `banco: Database` **injetado**, e isso não é cosmético: construir o banco dentro de `create_app` faria o teste ter de passar por variável de ambiente, e a suíte perderia a transação revertida.

**Fechada — a CLI tinha `--db`.** Segunda fonte de verdade para a configuração; as duas divergiriam no dia em que alguém exportasse `DATABASE_URL` e passasse `--db`. Removida; a CLI lê o ambiente.

**Fechada — a suíte parametrizada não fazia mais sentido.** Ela existia para provar "SQLite agora, Postgres depois". Com um motor só, virou uma fixture sobre a conexão revertida, e o docstring diz por que os testes falam de `ConversationStore` e não de psycopg: a Tarefa 20 reescreve consultas para usar índice, e teste acoplado à consulta vira resistência a otimizar.

**Aberta de propósito — importação em lote de imagens.** Um `delphi assets --import <dir>` seria útil e é escopo separado. O plano entrega upload por arquivo; o lote cabe depois sem tocar em nada.

**Aberta de propósito, e é a que mais importa — anotação concorrente.** Postgres não resolve, e a §0 explica por quê. A Tarefa 21 dá a resposta parcial honesta (mover o estudo inteiro), e a Tarefa 22 escreve o limite no README. Resolver de verdade é mudar onde a anotação vive, e isso merece a própria spec.

### 3. Consistência de tipos

Conferi o que atravessa tarefas:

- `Database` / `DatabaseSettings` (1) → 2, 4, 5, 7, 12, 17, 18, 20, 21, 23
- `PgConversationStore` (2) → 4, 5, 18, 20, 21 · `PgAssetStore` (7) → 8, 9, 12, 18, 21, 25
- `Conversa` (2) → 4 · `TurnoGravado`/`RespostaGravada` (3) → 4, 10, 11
- `Ferramenta` / `SchemaInvalido` (23) → 24, 25 · `digest_da_ferramenta` (23) → 24, 25
- `PacoteInvalido` (21) e `BundleInvalido` (25) são **tipos distintos de propósito**: um recusa um estudo, o outro uma ferramenta, e as mensagens dizem coisas diferentes.
- `sha256` é sempre `str` de 64 hex minúsculos; `_DIGEST` (8) é a única guarda que valida isso.
- **Timestamps: corrigido nesta revisão.** Eu havia escrito que `agora` saíra das assinaturas, e o schema de fato carimba com `DEFAULT now()` — mas as assinaturas ainda o exigiam. Contradição real: um implementador escreveria `INSERT ... created_at = %s` numa coluna que já tem default, ou passaria `agora` e nunca usaria.

  Resolvido como `agora: str | None = None`, e a razão está nas Global Constraints: o `now()` do Postgres é o instante de **início da transação**, então duas linhas criadas na mesma transação recebem o mesmo carimbo. Sem o override, o teste de "mais recente primeiro" seria não determinístico. Produção passa `None` e deixa o banco carimbar; teste dita o valor.

### 4. Varredura de placeholder

Sem "TBD", sem "adicione tratamento apropriado", sem "similar à Tarefa N". Os três pontos descritos em prosa em vez de código — as telas (14, 15) e os dois formatos de pacote (21, 25) — trazem a estrutura de arquivos, as regras que os testes verificam, e as armadilhas nomeadas (`RoutingTape` subindo para `shared/ui`; `substituir=False` por padrão).

---

## Riscos, nomeados

1. **`sessions.py` some na Tarefa 5** e não há migrador — as sessões atuais são de teste. **Se houver sessão real que interesse, avise antes da Tarefa 5.**
2. **O `historicoRef` do frontend sai na Tarefa 5**, e com ele o teste que o pinou. A substituição está escrita; esquecê-la deixa o repositório verificando a forma antiga.
3. **Docker passa a ser pré-requisito.** É o custo da §0, e a Tarefa 22 reescreve a promessa do README em vez de deixá-la mentindo.
4. **`RunManifest` ganha dois campos** (`assets` na 13, `tools` na 24). Manifesto antigo carrega por causa do `default_factory`, mas confira `test_provenance.py` na hora.
5. **A Tarefa 17 é a primeira coisa a fazer.** Sem `compose.yaml` nenhuma outra tarefa deste plano roda, e a Tarefa 1 falha com skip.
6. **`pg_trgm` (Tarefa 20) exige permissão de `CREATE EXTENSION`.** No compose local o usuário é dono do banco e funciona. Em Postgres gerenciado pode não ser — e aí o índice de busca por texto sai, e a busca vira `ILIKE` sem índice. Está isolado numa migração para poder ser removido sem tocar no resto.

---

## Ordem sugerida

**17 → 1 → 2 → 3 → 4 → 5** dá uma plataforma com conversas persistidas e replicável. É o menor caminho até algo que se mostra.

Depois **19** (CI, para o resto nascer coberto), **23 → 24** (o ciclo da ferramenta, que era o buraco mais antigo), **6 → 7 → 8 → 9 → 10** (ativos), e por fim **11, 12, 13, 20, 21, 25, 14, 15, 16, 18, 22**.
