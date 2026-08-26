# Armazenamento de conversas e ativos — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** dar às conversas de Arena e Relay armazenamento durável com CRUD completo, e às ferramentas um catálogo de imagens endereçado por conteúdo — sem quebrar a regra de que publicar uma rodada é copiar um diretório.

**Architecture:** SQLite embutido atrás de um `Protocol`, com as **imagens fora do banco**, em armazenamento endereçado por SHA-256. O banco guarda metadado e digest; os bytes vivem no disco, no mesmo desenho que o Ollama usa para blobs de modelo e que o Delphi já lê em `setup.resolve_gguf_path`.

**Tech Stack:** `sqlite3` (biblioteca padrão), FastAPI, Pydantic v2. **Nenhuma dependência nova.**

**Spec:** este documento. Não há spec separada — as decisões e as razões estão na §0, e é de lá que cada tarefa argumenta.

---

## §0 — A decisão que você pediu: SQLite ou Postgres

Você e o Hugo puseram a escolha como PoC×futuro. Há uma terceira variável que decide, e ela não é escala.

### O que eu recomendo

**SQLite agora, com a interface desenhada para o Postgres entrar sem reescrita — e as imagens fora do banco nos dois casos.**

Três razões, em ordem de peso:

**1. A portabilidade da rodada aponta para o SQLite, não contra.**

A propriedade que sustenta a plataforma inteira é: *uma rodada é um diretório imutável, e publicar é copiar a raiz.* Está codificada em `PUBLISHABLE = (MANIFEST_FILE, REPORT_FILE)` e verificada por teste. Um arquivo SQLite **também é um arquivo que se copia**. Um banco Postgres não é: ele precisa de dump, versão de schema e restore. No dia em que a conversa que originou um estudo estiver no Postgres, "copiar a rodada" para de ser como se move um estudo.

**2. O repositório tem seis dependências, e isso é uma propriedade, não um acidente.**

`fastapi`, `uvicorn`, `httpx`, `pydantic`, `pyyaml`, `anthropic`. Postgres acrescenta driver (`psycopg`), quase certamente ORM e ferramenta de migração — e, antes de qualquer coisa, **um serviço que a pessoa precisa subir**. O README promete `uv sync && uv run delphi`. Postgres torna essa promessa falsa para todo mundo que só quer rodar a ferramenta. `sqlite3` é biblioteca padrão: zero linhas no `pyproject.toml`.

**3. O gargalo previsto não é o banco.**

O que quebra primeiro num Delphi multiusuário é `annotations.jsonl` recebendo append de duas máquinas — e Postgres não resolve isso, porque a anotação grava dentro da rodada, que é o artefato imutável. Postgres resolveria um problema de escrita concorrente em *conversas*, que são exploração local de uma pessoa. É a resposta certa para a pergunta errada.

### O que a recomendação NÃO diz

Não estou dizendo "Postgres nunca". Estou dizendo que a forma de deixar a porta aberta é a **interface**, não o motor:

- `ConversationStore` é um `Protocol` (estrutural, como `RoutingPolicy` e `GeneratorLike` já são neste código).
- A suíte de testes do store é **parametrizada pela implementação**. Uma `PostgresConversationStore` futura roda os mesmos ~30 testes sem escrever teste novo.
- O SQL fica em `.sql` numerado, não embutido em f-string. Migração para Postgres é traduzir arquivos, não caçar consultas.

O custo de trocar depois, com essa estrutura, é uma classe nova e um dialeto de DDL. O custo de subir Postgres agora é pago por cada pessoa que clona o repositório, todos os dias, para uma capacidade que ninguém vai usar nesta fase.

**Se você discordar e quiser Postgres já:** a única mudança neste plano é a Tarefa 2 (nasce com duas implementações em vez de uma) e o `pyproject.toml`. As outras quatorze não mudam — o que é a prova de que o boundary está no lugar certo.

### As imagens ficam FORA do banco, e isto não é preferência

O requisito do estudo é **reprodutibilidade**: a rodada N tem de poder provar que mostrou a mesma imagem que a rodada M. Isso é exatamente o requisito que a impressão digital do GGUF resolve, e a resposta é a mesma — **endereçamento por conteúdo**:

```
assets/sha256/ab/cd/abcd1234….jpg     ← os bytes, imutáveis
asset (sha256 PK, media_type, bytes, width, height)   ← a linha, no banco
```

O que isso compra, e um BLOB não compra:

| | BLOB no banco | endereçado por conteúdo |
|---|---|---|
| dedupe de foto repetida | não, N cópias | sim, por construção |
| "é a mesma imagem?" | comparar bytes | comparar 64 caracteres |
| listar conversas | lê MB de BLOB por engano | lê só metadado |
| copiar o estudo | dump | `cp -r` |
| servir com cache do navegador | precisa de ETag inventado | o SHA **é** o ETag, e `immutable` é verdade |

O digest é o que entra no manifesto da rodada. Sem isso, imagem em ferramenta é decoração; com isso, é dado com proveniência.

---

## §0.1 — "Mas o projeto vai crescer, não é melhor Postgres?"

Você perguntou duas vezes, então deixe eu separar o que *crescer* significa aqui — porque três coisas diferentes estão dentro dessa palavra, e só uma delas é resolvida pelo motor.

### Crescer em volume

Mais conversas, mais imagens, um pesquisador. **SQLite não é o gargalo** — ele aguenta milhões de linhas com índice, e a consulta mais pesada deste plano é `ORDER BY updated_at DESC LIMIT 50`. Postgres aqui não compra nada.

### Crescer em concorrência

Dois anotadores ao mesmo tempo. **Este é o caso real, e Postgres não resolve** — e isto é o ponto que decide.

A anotação não vai para o banco neste plano. Ela grava em `runs/<id>/data/annotations.jsonl`, porque a rodada é o artefato imutável e publicar é copiar a raiz. Para dois anotadores em máquinas diferentes você teria de **mover a anotação para o banco**, e aí a rodada deixa de ser autossuficiente: o `manifest.json` passa a apontar para linhas que viajam separado, e "copiar a raiz" para de ser como se publica.

Ou seja: multiusuário é uma decisão de arquitetura *maior* que a escolha do motor, e adotar Postgres agora não avança um passo nela. É a resposta certa para uma pergunta que não é essa.

### Crescer para produto hospedado

Delphi na nuvem, várias pessoas, login. **Aí sim Postgres** — junto com autenticação, multi-tenancy, e as rodadas saindo do disco local. É um produto diferente do que o README descreve ("instrumento de estudo, não middleware de produção"), e a migração do banco seria a parte fácil.

### O argumento que você tem, e que eu não tinha pesado

Se isto vai ser **mostrado** como plataforma — para o Hugo, para uma banca, para quem financia —, um `docker-compose` com Postgres lê como mais sério que um arquivo `.sqlite3`. Isso é percepção, não engenharia, e percepção conta quando o objetivo é convencer alguém. Vale dizer em voz alta em vez de fingir que só o técnico importa.

### O que eu recomendo agora que você insistiu

**As duas implementações, e o Postgres opcional.** Concretamente:

| | custo | quem paga |
|---|---|---|
| `SqliteConversationStore` | já está nas Tarefas 2–3 | ninguém |
| `PostgresConversationStore` | ~150 linhas, mesma suíte de testes | quem escrever, uma vez |
| driver `psycopg[binary]` | grupo **opcional** no `pyproject.toml` | só quem escolher Postgres |
| escolher qual roda | `DELPHI_DATABASE_URL` ausente → SQLite | ninguém |

Isso te dá o Postgres para o demo e para o futuro, **sem quebrar `uv sync && uv run delphi`** para quem só quer rodar a ferramenta — que é a promessa que o README faz hoje.

O que **não** muda de qualquer forma: as imagens ficam fora do banco (§0), e o SQL fica em arquivo `.sql`, não em f-string.

### O delta exato, se você escolher isso

Uma tarefa nova e duas linhas em outras. Nada mais — e é essa a prova de que o boundary está no lugar certo:

- **Tarefa 2** passa a listar `params=["sqlite", "postgres"]` na fixture, com `pytest.mark.skipif` quando não há `DELPHI_TEST_DATABASE_URL`.
- **Tarefa 2b (nova)**: `src/delphi_app/store/conversations_pg.py` + `migrations_pg/001_conversations.sql`. As diferenças de dialeto são três e conhecidas: `INTEGER PRIMARY KEY AUTOINCREMENT` → `GENERATED ALWAYS AS IDENTITY`, `PRAGMA foreign_keys` desnecessário (Postgres já obriga), e o `user_version` vira uma tabela `schema_version` de uma linha.
- **`pyproject.toml`**: `[project.optional-dependencies] postgres = ["psycopg[binary]>=3.2"]`.
- **`db.abrir`** lê `DELPHI_DATABASE_URL` e devolve a implementação correspondente.

**Se você preferir Postgres puro, sem SQLite:** também dá, e o delta é menor ainda — apagar a implementação SQLite. Só saiba que aí `uv run delphi` passa a exigir um serviço de pé, e é isso que eu queria que fosse uma escolha explícita e não um efeito colateral.

---

## Global Constraints

Valores copiados do estado atual do repositório. **Os requisitos de toda tarefa incluem esta seção.**

- **Zero dependências novas.** `sqlite3`, `hashlib`, `struct`, `pathlib` — todos da biblioteca padrão. Se uma tarefa parecer exigir um pacote, ela está errada.
- **`src/delphi/` não importa `src/delphi_app/`.** Verificado por `tests/test_delphi_boundary.py` lendo o AST. Todo código deste plano vive em `src/delphi_app/`.
- **Nenhuma credencial atravessa a API.** Afirmado por `test_no_credential_ever_crosses_the_api`.
- **`data/` de uma rodada nunca é servido.** Só contagens. Afirmado em `tests/test_api_runs.py`.
- **Python 3.12+**, `from __future__ import annotations` no topo de todo módulo novo.
- **Testes não tocam GPU, rede nem relógio.** Timestamp entra por parâmetro ou por um `agora()` injetável — nunca `datetime.now()` dentro da lógica.
- **Comentário explica POR QUE, não o quê.** É a convenção deste código; um comentário que parafraseia a linha seguinte será rejeitado na revisão.
- **Rodar `uv run pytest` antes de cada commit.** 726 testes passando hoje; o número só sobe.
- **Mensagens de interface e de erro em inglês.** Comentários e nomes internos em português, como o resto do código.

---

## File Structure

```
src/delphi_app/store/
  __init__.py           reexporta o que o resto da aplicacao usa
  db.py                 conexao, migracao, `Database`
  migrations/
    001_conversations.sql
    002_assets.sql
  protocol.py           `ConversationStore` e `AssetStore` como Protocol
  conversations.py      `SqliteConversationStore`
  assets.py             `SqliteAssetStore` + o disco enderecado por conteudo
  imagem.py             largura/altura de JPEG e PNG, sem dependencia
  conversations_api.py  o CRUD HTTP das conversas
  assets_api.py         upload, servir, e o catalogo de midias

tests/
  test_store_db.py            migracao e reabertura
  test_store_conversations.py a suite parametrizada pela implementacao
  test_store_assets.py        enderecamento, dedupe, coleta
  test_store_imagem.py        cabecalho de JPEG e PNG
  test_api_conversations.py   o CRUD pela HTTP
  test_api_assets.py          upload, servir, cache
```

**Por que `store/` e não um `database.py` só:** `db.py` sabe de conexão e migração; `conversations.py` sabe de conversa; `assets.py` sabe de bytes. Os três mudam por razões diferentes, e o arquivo único obrigaria a carregar as três preocupações para mexer numa.

**O que NÃO se cria:** nada em `src/delphi/`. Conversa é exploração, não método — e o teste de fronteira falharia, com razão.

---
## Fase A — o store de conversas

Entregável independente: ao fim da Tarefa 7 as conversas de Arena e Relay são
salvas, listadas, renomeadas e apagadas. A Fase B não é pré-requisito.

---

### Task 1: Conexão e migração

**Files:**
- Create: `src/delphi_app/store/__init__.py`
- Create: `src/delphi_app/store/db.py`
- Create: `src/delphi_app/store/migrations/001_conversations.sql`
- Test: `tests/test_store_db.py`

**Interfaces:**
- Consumes: nada.
- Produces: `Database(caminho: Path)` com `.conn: sqlite3.Connection`,
  `.migrate() -> int` (devolve a versão alcançada), `.close()`, e
  `.transacao()` como context manager. `abrir(caminho: Path) -> Database`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_store_db.py
"""A camada de conexao: migracao idempotente, e uma so.

O que se protege aqui e a REABERTURA. Um banco que aplica a migracao de novo
ao abrir apaga dado; um banco que nao aplica nada num arquivo novo estoura na
primeira consulta. Os dois erros aparecem tarde e parecem outra coisa.
"""

from __future__ import annotations

import sqlite3

import pytest

from delphi_app.store.db import abrir


def test_a_fresh_file_reaches_the_latest_version(tmp_path):
    db = abrir(tmp_path / "d.sqlite3")
    assert db.migrate() == 1
    db.close()


def test_migrating_twice_is_a_no_op(tmp_path):
    """Reabrir NAO pode reaplicar.

    O `CREATE TABLE` sem `IF NOT EXISTS` estouraria, o que seria o erro
    barulhento; o perigoso e o `INSERT` de semente rodando duas vezes.
    """
    caminho = tmp_path / "d.sqlite3"
    primeiro = abrir(caminho)
    assert primeiro.migrate() == 1
    primeiro.close()

    segundo = abrir(caminho)
    assert segundo.migrate() == 1
    segundo.close()


def test_foreign_keys_are_on(tmp_path):
    """SQLite desliga chave estrangeira por PADRAO, por compatibilidade.

    Sem ligar, `ON DELETE CASCADE` e decoracao: apagar uma conversa deixaria
    turnos orfaos que aparecem na proxima consulta que fizer join.
    """
    db = abrir(tmp_path / "d.sqlite3")
    db.migrate()
    (valor,) = db.conn.execute("PRAGMA foreign_keys").fetchone()
    assert valor == 1
    db.close()


def test_a_failed_transaction_leaves_nothing_behind(tmp_path):
    """Turno pela metade e pior que turno ausente.

    Um turno grava em tres tabelas. Sem transacao, uma falha no meio deixa a
    conversa com um turno sem resposta — e a tela desenha isso como uma
    pergunta que o modelo ignorou.
    """
    db = abrir(tmp_path / "d.sqlite3")
    db.migrate()

    with pytest.raises(sqlite3.IntegrityError):
        with db.transacao() as cur:
            cur.execute(
                "INSERT INTO conversation (id, kind, created_at, updated_at) "
                "VALUES ('c1', 'relay', 'agora', 'agora')"
            )
            # `turn_id` inexistente: a chave estrangeira recusa.
            cur.execute(
                "INSERT INTO answer (turn_id, role, text) VALUES (999, 'local', 'x')"
            )

    assert db.conn.execute("SELECT count(*) FROM conversation").fetchone()[0] == 0
    db.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_store_db.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'delphi_app.store'`

- [ ] **Step 3: Write minimal implementation**

```sql
-- src/delphi_app/store/migrations/001_conversations.sql
--
-- Conversas de Arena e Relay. NAO sao artefato de estudo: nao tem seed
-- disciplinada, nem swap, nem juri. Sao a exploracao que ANTECEDE o estudo, e
-- por isso vivem aqui e nao dentro de `runs/`.

CREATE TABLE conversation (
  id          TEXT PRIMARY KEY,
  -- 'arena' | 'relay'. Nao e enum porque SQLite nao tem, e um CHECK aqui
  -- travaria a proxima tela que quiser guardar conversa.
  kind        TEXT NOT NULL,
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL,
  -- Nulo ate alguem nomear. A tela mostra a primeira pergunta como titulo
  -- provisorio, e nao inventa um titulo persistido que a pessoa nao escreveu.
  title       TEXT,
  -- Qual perfil de estudo estava carregado. E o unico fio entre a conversa e o
  -- estudo, e sem ele "promover para caso" nao sabe contra que rubrica.
  profile     TEXT,
  -- Arquivar e SOFT. Apagar de verdade e um verbo separado, porque uma
  -- conversa que originou um caso da bateria nao pode desaparecer por engano.
  archived_at TEXT
);

CREATE INDEX idx_conversation_kind_updated ON conversation (kind, updated_at DESC);

CREATE TABLE turn (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  conversation_id TEXT NOT NULL REFERENCES conversation(id) ON DELETE CASCADE,
  -- 1-based. Existe alem do `id` porque a ordem dentro da conversa e dado, e
  -- depender de AUTOINCREMENT global amarraria a ordem a uma sequencia
  -- compartilhada entre conversas.
  ordinal         INTEGER NOT NULL,
  created_at      TEXT NOT NULL,
  question        TEXT NOT NULL,
  -- A decisao do roteador, serializada. NULO na arena, que nao roteia.
  route_json      TEXT,
  -- 'local' | 'remote'. Qual resposta foi ENTREGUE — a que entra no historico
  -- do turno seguinte. Ver `delphi_app/relay.py`.
  delivered_by    TEXT,
  seed            INTEGER,
  UNIQUE (conversation_id, ordinal)
);

CREATE TABLE answer (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  turn_id      INTEGER NOT NULL REFERENCES turn(id) ON DELETE CASCADE,
  -- 'local' | 'remote' na Relay; a chave do modelo ('a', 'b') na Arena.
  role         TEXT NOT NULL,
  -- O modelo RESOLVIDO, nao o declarado. Mesma razao do manifesto: gravar o
  -- declarado deixa a conversa dizendo "nao sei quem respondeu".
  model        TEXT,
  text         TEXT NOT NULL,
  timings_json TEXT,
  error        TEXT,
  UNIQUE (turn_id, role)
);

CREATE TABLE tool_call (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  answer_id      INTEGER NOT NULL REFERENCES answer(id) ON DELETE CASCADE,
  ordinal        INTEGER NOT NULL,
  tool           TEXT NOT NULL,
  arguments_json TEXT NOT NULL,
  result_json    TEXT,
  UNIQUE (answer_id, ordinal)
);
```

```python
# src/delphi_app/store/db.py
"""Conexao e migracao. Um arquivo, um escritor, nenhuma dependencia.

## Por que SQLite

A propriedade que sustenta a plataforma e "publicar e copiar a raiz". Um
arquivo SQLite tambem se copia; um banco servido nao. E `sqlite3` e biblioteca
padrao, o que mantem a promessa do README — `uv sync && uv run delphi` — de pe
para quem so quer rodar a ferramenta.

A porta para o Postgres fica aberta na INTERFACE (`store/protocol.py`), nao no
motor: a suite de testes do store e parametrizada pela implementacao, entao uma
`PostgresConversationStore` roda os mesmos testes sem escrever teste novo.

## check_same_thread=False, e por que e seguro

O FastAPI roda endpoint sincrono num threadpool, entao a conexao atravessa
threads. `check_same_thread=False` desliga a guarda do driver, e a exclusao
passa a ser nossa: `_LOCK` serializa toda escrita. Um escritor por vez e o
modelo do SQLite de qualquer forma — o lock nao esta contornando o banco, esta
declarando o que ele ja exige.
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

MIGRACOES = Path(__file__).parent / "migrations"

#: Serializa escrita. Ver a nota do modulo.
_LOCK = threading.Lock()


class Database:
    def __init__(self, caminho: Path) -> None:
        self.caminho = Path(caminho)
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.caminho, check_same_thread=False)
        # Linha como mapeamento: consulta que muda de coluna nao quebra em
        # silencio num indice numerico.
        self.conn.row_factory = sqlite3.Row
        # SQLite desliga chave estrangeira por padrao, por compatibilidade com
        # bancos de 2005. Sem isto, `ON DELETE CASCADE` e comentario.
        self.conn.execute("PRAGMA foreign_keys = ON")
        # WAL: leitor nao bloqueia escritor. A lista de conversas e lida
        # enquanto um turno grava, e sem WAL a leitura esperaria o commit.
        self.conn.execute("PRAGMA journal_mode = WAL")

    def versao(self) -> int:
        return int(self.conn.execute("PRAGMA user_version").fetchone()[0])

    def migrate(self) -> int:
        """Aplica o que falta, em ordem, e devolve a versao alcancada.

        `PRAGMA user_version` em vez de tabela propria: e um inteiro que o
        proprio SQLite carrega no arquivo, entao nao existe o estado em que a
        tabela de versao esta ausente e o schema esta presente.
        """
        with _LOCK:
            atual = self.versao()
            arquivos = sorted(MIGRACOES.glob("*.sql"))
            for arquivo in arquivos:
                numero = int(arquivo.name.split("_", 1)[0])
                if numero <= atual:
                    continue
                self.conn.executescript(arquivo.read_text(encoding="utf-8"))
                # `user_version` nao aceita parametro ligado — e um pragma, nao
                # uma consulta. O numero vem do nome do arquivo, que e nosso.
                self.conn.execute(f"PRAGMA user_version = {numero}")
                self.conn.commit()
                atual = numero
            return atual

    @contextmanager
    def transacao(self) -> Iterator[sqlite3.Cursor]:
        """Tudo ou nada, com o lock de escrita.

        Um turno grava em tres tabelas. Sem transacao, uma falha no meio deixa a
        conversa com pergunta e sem resposta — e a tela desenha isso como um
        modelo que ignorou a mensagem.
        """
        with _LOCK:
            cur = self.conn.cursor()
            try:
                yield cur
                self.conn.commit()
            except Exception:
                self.conn.rollback()
                raise
            finally:
                cur.close()

    def close(self) -> None:
        self.conn.close()


def abrir(caminho: Path) -> Database:
    return Database(caminho)
```

```python
# src/delphi_app/store/__init__.py
"""Armazenamento durável: conversas e ativos."""

from __future__ import annotations

from delphi_app.store.db import Database, abrir

__all__ = ["Database", "abrir"]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_store_db.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app/store tests/test_store_db.py
git commit -m "feat(store): conexao SQLite com migracao versionada por user_version"
```

---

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
  - `SqliteConversationStore(db: Database)`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_store_conversations.py
"""O store de conversas, contra o CONTRATO e nao contra o SQLite.

A suite e parametrizada pela implementacao de proposito: a decisao registrada
na §0 do plano e "SQLite agora, Postgres possivel depois", e ela so e verdade
se trocar o motor nao exigir escrever teste novo. Hoje a lista tem um item;
acrescentar `PostgresConversationStore` a ela e o teste da decisao.
"""

from __future__ import annotations

import pytest

from delphi_app.store.conversations import SqliteConversationStore
from delphi_app.store.db import abrir

#: Relogio fixo. Teste que le `datetime.now()` falha as 23:59:59 de um dia por
#: ano e ninguem reproduz.
T0 = "2026-08-26T10:00:00Z"
T1 = "2026-08-26T10:05:00Z"


@pytest.fixture(params=["sqlite"])
def store(request, tmp_path):
    if request.param == "sqlite":
        db = abrir(tmp_path / "d.sqlite3")
        db.migrate()
        yield SqliteConversationStore(db)
        db.close()
    else:  # pragma: no cover — reservado para o motor seguinte
        raise NotImplementedError(request.param)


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

E o lugar onde a decisao "SQLite agora, Postgres possivel" e realmente tomada.
O motor nao aparece em nenhuma assinatura aqui — e por isso trocar o motor nao
toca quem chama.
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
    def criar(self, kind: str, *, profile: str | None = ..., agora: str) -> Conversa: ...
    def obter(self, conversa_id: str) -> Conversa | None: ...
    def listar(
        self,
        *,
        kind: str | None = ...,
        incluir_arquivadas: bool = ...,
        limite: int = ...,
        desde: str | None = ...,
    ) -> list[Conversa]: ...
    def renomear(self, conversa_id: str, titulo: str | None, *, agora: str) -> None: ...
    def arquivar(self, conversa_id: str, *, agora: str) -> None: ...
    def desarquivar(self, conversa_id: str, *, agora: str) -> None: ...
```

```python
# src/delphi_app/store/conversations.py
"""Conversas em SQLite.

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


class SqliteConversationStore:
    def __init__(self, db: Database) -> None:
        self._db = db

    def criar(self, kind: str, *, profile: str | None = None, agora: str) -> Conversa:
        conversa_id = _novo_id()
        with self._db.transacao() as cur:
            cur.execute(
                "INSERT INTO conversation (id, kind, created_at, updated_at, profile) "
                "VALUES (?, ?, ?, ?, ?)",
                (conversa_id, kind, agora, agora, profile),
            )
        obtida = self.obter(conversa_id)
        assert obtida is not None  # acabou de ser inserida na mesma conexao
        return obtida

    def obter(self, conversa_id: str) -> Conversa | None:
        linha = self._db.conn.execute(
            f"SELECT {_COLUNAS} FROM conversation c WHERE c.id = ?", (conversa_id,)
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
            where.append("c.kind = ?")
            params.append(kind)
        if not incluir_arquivadas:
            where.append("c.archived_at IS NULL")
        if desde is not None:
            # ESTRITAMENTE menor: incluir o cursor repetiria o ultimo item da
            # pagina anterior, e a tela mostraria a mesma conversa duas vezes.
            where.append("c.updated_at < ?")
            params.append(desde)
        clausula = f"WHERE {' AND '.join(where)}" if where else ""
        params.append(limite)
        linhas = self._db.conn.execute(
            f"SELECT {_COLUNAS} FROM conversation c {clausula} "
            "ORDER BY c.updated_at DESC, c.id DESC LIMIT ?",
            params,
        ).fetchall()
        return [_para_conversa(l) for l in linhas]

    def renomear(self, conversa_id: str, titulo: str | None, *, agora: str) -> None:
        # `"  "` NAO e titulo. Guardar branco faria a tela desenhar cabecalho
        # vazio em vez de cair no titulo provisorio.
        limpo = (titulo or "").strip() or None
        self._atualizar(conversa_id, "title = ?", (limpo,), agora)

    def arquivar(self, conversa_id: str, *, agora: str) -> None:
        self._atualizar(conversa_id, "archived_at = ?", (agora,), agora)

    def desarquivar(self, conversa_id: str, *, agora: str) -> None:
        self._atualizar(conversa_id, "archived_at = NULL", (), agora)

    def _atualizar(self, conversa_id: str, atribuicao: str, valores: tuple, agora: str) -> None:
        with self._db.transacao() as cur:
            cur.execute(
                f"UPDATE conversation SET {atribuicao}, updated_at = ? WHERE id = ?",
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
- Consumes: `Conversa`, `SqliteConversationStore` da Tarefa 2.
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

    Depender do AUTOINCREMENT amarraria a ordem de uma conversa a uma sequencia
    compartilhada: a conversa B comecaria no turno 7 porque a A teve seis.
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
Expected: FAIL com `AttributeError: 'SqliteConversationStore' object has no attribute 'gravar_turno'`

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
# (no topo)  import json
# (na classe SqliteConversationStore)

    def gravar_turno(
        self,
        conversa_id: str,
        *,
        question: str,
        answers: list[dict],
        route: dict | None = None,
        delivered_by: str | None = None,
        seed: int | None = None,
        agora: str,
    ) -> int:
        """Grava o turno inteiro numa transacao, e devolve o ordinal.

        Uma transacao para tres tabelas: sem isso, uma falha depois do INSERT
        do turno deixaria a conversa com pergunta e sem resposta — que a tela
        desenha como um modelo que ignorou a mensagem.
        """
        with self._db.transacao() as cur:
            existe = cur.execute(
                "SELECT 1 FROM conversation WHERE id = ?", (conversa_id,)
            ).fetchone()
            if not existe:
                raise KeyError(conversa_id)

            # MAX+1 dentro da transacao. Com o lock de escrita do `Database`,
            # nao ha corrida; sem ele, dois turnos simultaneos disputariam o
            # mesmo ordinal e a UNIQUE recusaria o segundo.
            (proximo,) = cur.execute(
                "SELECT COALESCE(MAX(ordinal), 0) + 1 FROM turn WHERE conversation_id = ?",
                (conversa_id,),
            ).fetchone()

            cur.execute(
                "INSERT INTO turn (conversation_id, ordinal, created_at, question, "
                "route_json, delivered_by, seed) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    conversa_id, proximo, agora, question,
                    json.dumps(route, ensure_ascii=False) if route is not None else None,
                    delivered_by, seed,
                ),
            )
            turno_id = cur.lastrowid

            for resposta in answers:
                cur.execute(
                    "INSERT INTO answer (turn_id, role, model, text, timings_json, error) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        turno_id, resposta["role"], resposta.get("model"),
                        resposta.get("text", ""),
                        json.dumps(resposta["timings"], ensure_ascii=False)
                        if resposta.get("timings") else None,
                        resposta.get("error"),
                    ),
                )
                resposta_id = cur.lastrowid
                for i, chamada in enumerate(resposta.get("tool_calls") or [], start=1):
                    cur.execute(
                        "INSERT INTO tool_call (answer_id, ordinal, tool, arguments_json, "
                        "result_json) VALUES (?, ?, ?, ?, ?)",
                        (
                            resposta_id, i, chamada["tool"],
                            json.dumps(chamada.get("arguments") or {}, ensure_ascii=False),
                            json.dumps(chamada.get("result"), ensure_ascii=False)
                            if "result" in chamada else None,
                        ),
                    )

            cur.execute(
                "UPDATE conversation SET updated_at = ? WHERE id = ?", (agora, conversa_id)
            )
        return int(proximo)

    def turnos(self, conversa_id: str) -> list[TurnoGravado]:
        """Os turnos, com respostas e chamadas, em ordem.

        Tres consultas e montagem em memoria, nao um join com desdobramento: o
        join devolveria a pergunta repetida por chamada de ferramenta, e a
        deduplicacao em Python e mais facil de ler errado do que tres SELECTs.
        """
        linhas_turno = self._db.conn.execute(
            "SELECT id, ordinal, created_at, question, route_json, delivered_by, seed "
            "FROM turn WHERE conversation_id = ? ORDER BY ordinal",
            (conversa_id,),
        ).fetchall()
        if not linhas_turno:
            return []

        ids = [l["id"] for l in linhas_turno]
        marcas = ",".join("?" * len(ids))
        linhas_resposta = self._db.conn.execute(
            f"SELECT id, turn_id, role, model, text, timings_json, error FROM answer "
            f"WHERE turn_id IN ({marcas}) ORDER BY id",
            ids,
        ).fetchall()

        por_resposta: dict[int, list[dict]] = {}
        if linhas_resposta:
            ids_resposta = [l["id"] for l in linhas_resposta]
            marcas_r = ",".join("?" * len(ids_resposta))
            for l in self._db.conn.execute(
                f"SELECT answer_id, tool, arguments_json, result_json FROM tool_call "
                f"WHERE answer_id IN ({marcas_r}) ORDER BY ordinal",
                ids_resposta,
            ):
                por_resposta.setdefault(l["answer_id"], []).append({
                    "tool": l["tool"],
                    "arguments": json.loads(l["arguments_json"]),
                    **({"result": json.loads(l["result_json"])} if l["result_json"] else {}),
                })

        por_turno: dict[int, list[RespostaGravada]] = {}
        for l in linhas_resposta:
            por_turno.setdefault(l["turn_id"], []).append(
                RespostaGravada(
                    role=l["role"], model=l["model"], text=l["text"],
                    timings=json.loads(l["timings_json"]) if l["timings_json"] else None,
                    error=l["error"],
                    tool_calls=por_resposta.get(l["id"], []),
                )
            )

        return [
            TurnoGravado(
                ordinal=l["ordinal"], created_at=l["created_at"], question=l["question"],
                route=json.loads(l["route_json"]) if l["route_json"] else None,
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
            cur.execute("DELETE FROM conversation WHERE id = ?", (conversa_id,))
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
        agora: str,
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
- Consumes: `SqliteConversationStore`, `Conversa`, `TurnoGravado` das Tarefas 2 e 3.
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

from delphi_app.store.conversations import SqliteConversationStore
from delphi_app.store.conversations_api import create_conversations_router
from delphi_app.store.db import abrir

T0 = "2026-08-26T10:00:00Z"


@pytest.fixture
def cliente(tmp_path):
    db = abrir(tmp_path / "d.sqlite3")
    db.migrate()
    store = SqliteConversationStore(db)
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

com a assinatura de `create_app` recebendo `db_path: Path = Path("delphi.sqlite3")` e, no corpo:

```python
    banco = abrir(db_path)
    banco.migrate()
    conversas = SqliteConversationStore(banco)
```

Em `src/delphi_app/__main__.py`, acrescentar `ROOT / "delphi.sqlite3"` à chamada.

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
from delphi_app.store.conversations import SqliteConversationStore
from delphi_app.store.db import abrir
from delphi_app.tools.registry import ToolRegistry
from tests.fakes import FakeRuntime

MODELO = ModelSpec(key="a", label="A", ollama_name="m-a", gguf_path="/tmp/a.gguf")


@pytest.fixture
def app_e_store(tmp_path):
    caminho = tmp_path / "d.sqlite3"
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
        db_path=caminho,
    )
    db = abrir(caminho)
    yield TestClient(app), SqliteConversationStore(db)
    db.close()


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
Expected: FAIL — `create_app() got an unexpected keyword argument 'db_path'`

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
  - `SqliteAssetStore(db, raiz: Path)` com `guardar(dados, *, source=None, agora) -> Ativo`, `obter(sha) -> Ativo | None`, `caminho(sha) -> Path`, `ler(sha) -> bytes`, `coletar() -> list[str]`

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

from delphi_app.store.assets import AtivoRejeitado, SqliteAssetStore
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
    db = abrir(tmp_path / "d.sqlite3")
    db.migrate()
    yield SqliteAssetStore(db, tmp_path / "assets")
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
        "SELECT * FROM asset WHERE sha256 = ?", (ativo.sha256,)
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
            "VALUES ('7', 1, 'fachada', 'foto', ?)",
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
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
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


class SqliteAssetStore:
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

    def guardar(self, dados: bytes, *, source: str | None = None, agora: str) -> Ativo:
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
                "created_at, source) VALUES (?, ?, ?, ?, ?, ?, ?)",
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
            "FROM asset WHERE sha256 = ?",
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
                cur.execute("DELETE FROM asset WHERE sha256 = ?", (sha,))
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
- Consumes: `SqliteAssetStore`, `Ativo`, `AtivoRejeitado` (Tarefa 7).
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

from delphi_app.store.assets import SqliteAssetStore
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
    db = abrir(tmp_path / "d.sqlite3")
    db.migrate()
    ativos = SqliteAssetStore(db, tmp_path / "assets")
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

from delphi_app.store.assets import Ativo, AtivoRejeitado, SqliteAssetStore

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
    ativos: SqliteAssetStore, agora: Callable[[], str] = _agora_utc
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
            "WHERE property_id = ? ORDER BY ordinal",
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
            cur.execute("DELETE FROM property_media WHERE property_id = ?", (property_id,))
            for item in corpo.items:
                cur.execute(
                    "INSERT INTO property_media (property_id, ordinal, category, "
                    "media_kind, asset_sha) VALUES (?, ?, ?, ?, ?)",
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
- Consumes: `SqliteAssetStore` (Tarefa 7).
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

from delphi_app.store.assets import SqliteAssetStore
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
    db = abrir(tmp_path / "d.sqlite3")
    db.migrate()
    ativos = SqliteAssetStore(db, tmp_path / "assets")
    ativo = ativos.guardar(_png(), agora=T0)
    with db.transacao() as cur:
        cur.execute(
            "INSERT INTO property_media (property_id, ordinal, category, media_kind, "
            "asset_sha) VALUES ('7', 1, 'fachada', 'foto', ?)",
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
    db = abrir(tmp_path / "d.sqlite3")
    db.migrate()
    ativos = SqliteAssetStore(db, tmp_path / "assets")
    ativo = ativos.guardar(_png(), agora=T0)
    with db.transacao() as cur:
        cur.execute("INSERT INTO property (id, name) VALUES ('7', 'Ed. Aurora')")
        cur.execute(
            "INSERT INTO property_media (property_id, ordinal, category, media_kind, "
            "asset_sha) VALUES ('7', 1, 'fachada', 'foto', ?)",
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
            "SELECT name FROM property WHERE id = ?", (str(property_id),)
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
                "WHERE m.property_id = ? ORDER BY m.ordinal",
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

from delphi_app.store.assets import SqliteAssetStore
from delphi_app.store.conversations import SqliteConversationStore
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
    db = abrir(tmp_path / "d.sqlite3")
    db.migrate()
    yield SqliteConversationStore(db), SqliteAssetStore(db, tmp_path / "assets")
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
            "asset_sha) VALUES ('7', 1, 'fachada', 'foto', ?)",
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
                        "VALUES (?, ?, ?)",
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

from delphi_app.store.conversations import SqliteConversationStore
from delphi_app.store.db import abrir
from delphi_app.store.promocao import casos_de_bateria

T0 = "2026-08-26T10:00:00Z"


@pytest.fixture
def store(tmp_path):
    db = abrir(tmp_path / "d.sqlite3")
    db.migrate()
    yield SqliteConversationStore(db)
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
- Consumes: `SqliteAssetStore.coletar` (Tarefa 7).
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
from delphi_app.store.assets import SqliteAssetStore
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
    db = abrir(tmp_path / "d.sqlite3")
    db.migrate()
    ativos = SqliteAssetStore(db, tmp_path / "assets")
    orfao = ativos.guardar(_png(1), agora=T0)
    usado = ativos.guardar(_png(2), agora=T0)
    with db.transacao() as cur:
        cur.execute(
            "INSERT INTO property_media (property_id, ordinal, category, media_kind, "
            "asset_sha) VALUES ('7', 1, 'f', 'foto', ?)",
            (usado.sha256,),
        )
    db.close()
    return orfao.sha256, usado.sha256


def test_list_reports_both_assets_and_which_is_unreferenced(tmp_path, capsys):
    orfao, usado = _com_dois_ativos(tmp_path)
    codigo = main(["assets", "--list", "--db", str(tmp_path / "d.sqlite3"),
                   "--assets-dir", str(tmp_path / "assets")])
    saida = capsys.readouterr().out
    assert codigo == 0
    assert orfao[:12] in saida and usado[:12] in saida
    assert "unreferenced" in saida


def test_dry_run_says_what_it_would_remove_and_removes_nothing(tmp_path, capsys):
    """`--dry-run` e o padrao para um comando destrutivo ser seguro de digitar."""
    orfao, _ = _com_dois_ativos(tmp_path)
    codigo = main(["assets", "--gc", "--dry-run", "--db", str(tmp_path / "d.sqlite3"),
                   "--assets-dir", str(tmp_path / "assets")])
    assert codigo == 0
    assert orfao[:12] in capsys.readouterr().out

    db = abrir(tmp_path / "d.sqlite3")
    assert SqliteAssetStore(db, tmp_path / "assets").obter(orfao) is not None
    db.close()


def test_gc_removes_only_the_unreferenced_one(tmp_path):
    orfao, usado = _com_dois_ativos(tmp_path)
    assert main(["assets", "--gc", "--db", str(tmp_path / "d.sqlite3"),
                 "--assets-dir", str(tmp_path / "assets")]) == 0

    db = abrir(tmp_path / "d.sqlite3")
    ativos = SqliteAssetStore(db, tmp_path / "assets")
    assert ativos.obter(orfao) is None
    assert ativos.obter(usado) is not None
    db.close()


def test_gc_on_an_empty_store_is_not_an_error(tmp_path, capsys):
    """Nada a coletar e sucesso, nao falha. Um comando de manutencao que sai
    com codigo 1 quando nao havia trabalho quebra qualquer script."""
    db = abrir(tmp_path / "d.sqlite3")
    db.migrate()
    db.close()
    assert main(["assets", "--gc", "--db", str(tmp_path / "d.sqlite3"),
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
    at.add_argument("--db", default="delphi.sqlite3")
    at.add_argument("--assets-dir", default="assets")
    at.set_defaults(func=cmd_assets)


def cmd_assets(args) -> int:
    """Inventario e coleta.

    A coleta apaga bytes, e um ativo que o manifesto de uma rodada registrou nao
    pode sumir: a rodada afirma ter mostrado aquela imagem, e sem os bytes a
    afirmacao deixa de ser verificavel. Por isso e comando e nao botao — um
    clique transformaria "limpar espaco" em "invalidar estudo".
    """
    from delphi_app.store.assets import SqliteAssetStore
    from delphi_app.store.db import abrir

    db = abrir(Path(args.db))
    db.migrate()
    ativos = SqliteAssetStore(db, Path(args.assets_dir))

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
    assert "/delphi.sqlite3" in ignore
    assert "/assets/" in ignore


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
    for padrao in ("assets/", "delphi.sqlite3", "delphi.sqlite3-wal", "delphi.sqlite3-shm"):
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
# O banco de conversas e os ativos. Fora do versionamento pela mesma razao de
# `runs/`: apontam para esta maquina e carregam texto derivado do dataset.
#
# ANCORADOS NA RAIZ, com barra inicial. `assets/` solto casaria com
# `frontend/src/features/assets/` — foi exatamente isso que `runs/` fez em
# `3fe28cb`, comendo seis arquivos de codigo e publicando um repositorio que nao
# compilava.
/delphi.sqlite3
/delphi.sqlite3-wal
/delphi.sqlite3-shm
/assets/
```

No README, uma seção nova depois de "O run: o que fica no disco":

```markdown
## Conversas e ativos

A Arena e o Relay salvam o que você conversou. Isso **não** é artefato de
estudo — não tem seed disciplinada, nem swap, nem júri — e por isso vive fora
de `runs/`, num SQLite na raiz:

    delphi.sqlite3     conversas, turnos, respostas, chamadas de ferramenta
    assets/            as imagens, endereçadas por SHA-256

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

## Self-review

**1. Cobertura da spec (§0 e o pedido: "todo o CRUD e o processo da plataforma")**

| Requisito | Tarefa |
|---|---|
| escolha do banco, com razão | §0, §0.1 |
| Create conversa | 2, 4 |
| Read conversa (uma, lista, paginada) | 2, 4 |
| Update (renomear, arquivar, desarquivar) | 2, 4 |
| Delete (soft e hard, com confirmação) | 3, 4 |
| turnos, respostas, chamadas de ferramenta | 3 |
| imagens "da forma correta" | 6, 7, 8 |
| CRUD de ativo e de catálogo | 7, 8 |
| ferramentas lendo o catálogo | 9 |
| trilha de auditoria da imagem mostrada | 10 |
| o processo (conversa → caso) | 11 |
| manutenção (coleta) | 12 |
| a imagem como dado de estudo | 13 |
| as telas | 14, 15 |
| documentação e `.gitignore` | 16 |

**Lacuna que encontrei e fechei:** eu não tinha tarefa para o `.gitignore`, e este repositório já perdeu seis arquivos de código por uma regra sem âncora (`3fe28cb`). Virou a Tarefa 16, com o teste que verifica a âncora.

**Lacuna que encontrei e NÃO fechei, de propósito:** não há tarefa de *importação em lote* de imagens de um diretório. Ela seria útil e é escopo separado — o plano entrega upload por arquivo, e um `delphi assets --import <dir>` cabe depois sem tocar em nada do que está aqui.

**2. Varredura de placeholder**

Sem "TBD", sem "adicione tratamento de erro apropriado", sem "similar à Tarefa N". Os dois pontos em que descrevi em prosa em vez de código — as telas das Tarefas 14 e 15 — trazem os componentes nomeados, as regras que os testes verificam, e a armadilha de dependência (`RoutingTape` subindo para `shared/ui`). Um implementador que siga aquilo não precisa adivinhar nada que os testes cobrem.

**3. Consistência de tipos**

Verifiquei os nomes que atravessam tarefas:

- `Conversa` (2) → usada em 4 · `TurnoGravado`/`RespostaGravada` (3) → usadas em 4, 10, 11
- `gravar_turno` (3) → chamada em 5, 10 · `historico_entregue` (3) → chamada em 5
- `Ativo`/`AtivoRejeitado`/`SqliteAssetStore` (7) → usados em 8, 9, 12
- `dimensoes`/`tipo_de_midia`/`TIPOS_ACEITOS` (6) → usados em 7
- `Catalogo` (9) → usado em 10 · `casos_de_bateria` (11) → usada na rota da 11
- `coletar` (7) → usada em 12
- `agora` é `str` ISO-8601 em **toda** assinatura; `sha256` é sempre `str` de 64 hex minúsculos, e `_DIGEST` (8) é a única guarda que valida isso.

Uma inconsistência corrigida: na primeira escrita a Tarefa 9 dizia `data: dict` e a 10 esperava `Catalogo`. As duas agora falam `Catalogo`.

---

## Riscos, nomeados

1. **`sessions.py` some na Tarefa 5.** Se alguém tiver sessão em JSON que importe, ela não é migrada — o plano não escreve migrador porque as sessões atuais são de teste. **Se houver sessão real que interesse, avise antes da Tarefa 5.**
2. **O `historicoRef` do frontend sai na Tarefa 5**, e com ele o teste que o pinou. A substituição está escrita na tarefa; esquecê-la deixaria o repositório com um teste que verifica a forma antiga.
3. **`answer_asset` depende da Fase A.** É o único acoplamento entre as fases, e está isolado na Tarefa 10.
4. **`RunManifest` ganha campo na Tarefa 13.** Manifesto antigo continua carregando por causa do `default_factory`, mas vale conferir `test_provenance.py` na hora.
