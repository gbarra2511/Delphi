"""A fundacao contra um Postgres de verdade.

Os dois testes que carregam as decisoes desta camada:

`test_duas_instancias_migrando_ao_mesmo_tempo_nao_colidem` — sem o advisory
lock, dois processos subindo juntos executam o mesmo `CREATE TABLE` e um morre. O
sintoma e um servico que falha em uma de cada duas subidas, que e o pior tipo de
bug intermitente: some quando alguem vai olhar.

`test_migration_modificada_depois_de_aplicada_e_recusada` — editar uma migration
ja aplicada nao da erro em lugar nenhum. As maquinas que ja rodaram ficam com o
schema velho, as novas com o novo, e as duas acham que estao iguais. O checksum
transforma isso num estado observavel no boot.

Cada teste roda num schema proprio (ver `conftest`), porque estes testes criam
tabela e confirmam — transacao revertida nao isolaria o registro de migrations.
"""

from __future__ import annotations

import asyncio

import pytest

from tests.conftest import TEST_URL, nome_de_schema, precisa_de_banco

# Sem o pacote instalado, este arquivo inteiro faz skip em vez de estourar na
# coleta. O resto da suite nao depende de psycopg — os imports em `store` sao
# tardios de proposito.
psycopg = pytest.importorskip("psycopg")

from delphi_app.store import migrations as mig  # noqa: E402
from delphi_app.store.pool import Database, construir_pool  # noqa: E402
from delphi_app.store.runtime import StoreRuntime  # noqa: E402
from delphi_app.store.settings import StoreSettings  # noqa: E402

pytestmark = precisa_de_banco


def _url_no_schema(schema: str) -> str:
    """A mesma URL, com `search_path` fixado num schema exclusivo.

    Via `options` da libpq e nao por `SET`: precisa valer para toda conexao que
    o pool abrir, inclusive as que ele repoe depois.
    """
    separador = "&" if "?" in TEST_URL else "?"
    return f"{TEST_URL}{separador}options=-csearch_path%3D{schema}"


@pytest.fixture
async def schema(request):
    nome = nome_de_schema(request.node.nodeid)
    async with await psycopg.AsyncConnection.connect(TEST_URL, autocommit=True) as conn:
        await conn.execute(f'DROP SCHEMA IF EXISTS "{nome}" CASCADE')
        await conn.execute(f'CREATE SCHEMA "{nome}"')
    yield nome
    async with await psycopg.AsyncConnection.connect(TEST_URL, autocommit=True) as conn:
        await conn.execute(f'DROP SCHEMA IF EXISTS "{nome}" CASCADE')


def _settings(schema: str, **extra) -> StoreSettings:
    return StoreSettings.from_env({"DELPHI_DATABASE_URL": _url_no_schema(schema), **extra})


@pytest.fixture
async def db(schema):
    pool = construir_pool(_settings(schema))
    await pool.open(wait=True, timeout=5)
    try:
        yield Database(pool)
    finally:
        await pool.close()


# ── pool ────────────────────────────────────────────────────────────────────


async def test_o_pool_entrega_e_devolve_conexoes(db):
    """Conexao por requisicao esgota `max_connections` (100 por padrao) com
    algumas dezenas de requisicoes simultaneas, e o erro aparece no SERVIDOR —
    longe da causa."""
    for _ in range(20):
        async with db.connection() as conn:
            cur = await conn.execute("SELECT 1 AS um")
            assert (await cur.fetchone())["um"] == 1


async def test_o_statement_timeout_foi_aplicado(db):
    """Configurado por conexao no `configure` do pool.

    Sem ele, uma consulta presa segura a conexao para sempre e o pool seca — o
    servidor para de responder sem nenhum erro no log.
    """
    async with db.connection() as conn:
        cur = await conn.execute("SHOW statement_timeout")
        assert (await cur.fetchone())["statement_timeout"] == "5s"


async def test_a_conexao_devolve_dict_e_nao_tupla(db):
    """`dict_row` no pool. Indice numerico em resultado de consulta e o tipo de
    acoplamento que quebra em silencio quando alguem acrescenta uma coluna."""
    async with db.connection() as conn:
        cur = await conn.execute("SELECT 1 AS um, 2 AS dois")
        assert await cur.fetchone() == {"um": 1, "dois": 2}


async def test_o_pool_usa_autocommit_e_nao_deixa_transacao_aberta(db):
    """Transacao implicita aberta numa conexao devolvida ao pool segura snapshot
    e lock ate a proxima operacao — e ninguem sabe por que o `VACUUM` nao
    limpa."""
    async with db.connection() as conn:
        assert conn.autocommit is True


async def test_ping_funciona(db):
    await db.ping()


async def test_a_versao_do_servidor_e_legivel(db):
    """Usada para recusar Postgres velho dizendo a versao, em vez de estourar
    com erro de sintaxe SQL na primeira consulta."""
    assert await db.server_version() >= 14


# ── transacao ───────────────────────────────────────────────────────────────


async def test_a_transacao_confirma_no_sucesso(db):
    async with db.transaction() as conn:
        await conn.execute("CREATE TABLE t_ok (id INT)")
    async with db.connection() as conn:
        cur = await conn.execute("SELECT count(*) AS n FROM t_ok")
        assert (await cur.fetchone())["n"] == 0


async def test_a_transacao_reverte_na_excecao(db):
    """Turno pela metade e pior que turno ausente.

    Um turno grava em tres tabelas. Sem transacao, uma falha no meio deixa a
    conversa com pergunta e sem resposta — e a tela desenha isso como um modelo
    que ignorou a mensagem.
    """
    with pytest.raises(RuntimeError):
        async with db.transaction() as conn:
            await conn.execute("CREATE TABLE t_reverter (id INT)")
            raise RuntimeError("algo estourou no meio do turno")

    async with db.connection() as conn:
        cur = await conn.execute(
            "SELECT to_regclass('t_reverter') IS NULL AS sumiu"
        )
        assert (await cur.fetchone())["sumiu"] is True


# ── migrations ──────────────────────────────────────────────────────────────


async def _migrar(db, locais):
    async with db.connection() as conn:
        async with mig.LockDeMigracao(conn):
            _, _, pendentes = await mig.verificar(conn, locais)
            return await mig.aplicar(conn, pendentes)


async def test_a_migration_aplica_uma_vez_e_depois_e_no_op(db):
    locais = mig.descobrir()
    assert await _migrar(db, locais) == len(locais)
    assert await _migrar(db, locais) == 0


async def test_o_registro_guarda_versao_nome_checksum_e_quando(db):
    """Postgres nao tem `user_version`, e a tabela e melhor: guarda o
    historico, entao "esta migration rodou?" e uma consulta em vez de
    arqueologia."""
    await _migrar(db, mig.descobrir())
    async with db.connection() as conn:
        cur = await conn.execute(
            f"SELECT version, name, checksum, applied_at FROM {mig.TABELA} "
            "ORDER BY version"
        )
        linhas = await cur.fetchall()
    assert linhas
    for linha in linhas:
        assert len(linha["checksum"]) == 64
        assert linha["applied_at"] is not None


async def test_o_ddl_e_o_registro_da_versao_sao_atomicos(db):
    """`DB-MIG-003`. Registrar fora da transacao deixaria a janela em que a
    tabela existe e o registro nao — e a proxima subida tentaria criar de novo,
    estourando com "relation already exists"."""
    quebrada = mig.Migration(
        version=9001,
        name="9001_quebrada.sql",
        checksum="0" * 64,
        sql="CREATE TABLE meia (id INT); SELECT 1/0;",
    )
    with pytest.raises(psycopg.Error):
        await _migrar(db, [quebrada])

    async with db.connection() as conn:
        cur = await conn.execute("SELECT to_regclass('meia') IS NULL AS sumiu")
        assert (await cur.fetchone())["sumiu"] is True, "DDL da migration falha ficou"


async def test_migration_que_falha_nao_e_registrada(db):
    """`DB-MIG-004`. Registrar uma que falhou faria a proxima subida pular a
    correcao e seguir com schema incompleto."""
    quebrada = mig.Migration(
        version=9002, name="9002_ruim.sql", checksum="0" * 64, sql="SELECT 1/0;"
    )
    with pytest.raises(psycopg.Error):
        await _migrar(db, [quebrada])

    async with db.connection() as conn:
        cur = await conn.execute(
            f"SELECT count(*) AS n FROM {mig.TABELA} WHERE version = 9002"
        )
        assert (await cur.fetchone())["n"] == 0


async def test_migration_modificada_depois_de_aplicada_e_recusada(db):
    """`DB-MIG-002`, e o teste que carrega a decisao do checksum."""
    locais = mig.descobrir()
    await _migrar(db, locais)

    adulterada = [
        mig.Migration(
            version=locais[0].version,
            name=locais[0].name,
            checksum="f" * 64,
            sql=locais[0].sql,
        ),
        *locais[1:],
    ]
    async with db.connection() as conn:
        divergencia, _, _ = await mig.verificar(conn, adulterada)
    assert divergencia is not None
    assert "modified" in divergencia


async def test_migration_aplicada_que_desapareceu_e_recusada(db):
    """Banco construido por um conjunto de arquivos que nao e este.

    Acontece ao voltar para um commit antigo com um banco novo. Continuar
    aplicaria a diferenca por cima de premissa errada.
    """
    locais = mig.descobrir()
    await _migrar(db, locais)
    async with db.connection() as conn:
        divergencia, _, _ = await mig.verificar(conn, [])
    assert divergencia is not None
    assert "missing" in divergencia


async def test_duas_instancias_migrando_ao_mesmo_tempo_nao_colidem(schema):
    """O advisory lock, exercitado de verdade.

    Quatro runtimes subindo em paralelo contra o mesmo banco, como acontece em
    CI e em qualquer coisa hospedada. Sem o lock, os quatro executam o mesmo
    `CREATE TABLE` e tres morrem.
    """
    runtimes = [StoreRuntime(_settings(schema)) for _ in range(4)]
    try:
        estados = await asyncio.gather(*(r.start() for r in runtimes))
    finally:
        await asyncio.gather(*(r.stop() for r in runtimes))

    assert [e.state for e in estados] == ["ready"] * 4, [
        (e.state, e.reason) for e in estados
    ]


# ── o runtime ponta a ponta ─────────────────────────────────────────────────


async def test_o_runtime_migra_e_publica_ready_com_as_versoes(schema):
    runtime = StoreRuntime(_settings(schema))
    try:
        status = await runtime.start()
        assert status.state == "ready", status.reason
        ultima = mig.descobrir()[-1].version
        assert status.current_version == ultima
        assert status.latest_version == ultima
        assert runtime.database() is not None
    finally:
        await runtime.stop()


async def test_subir_duas_vezes_e_no_op_e_continua_ready(schema):
    """Reiniciar o servidor nao pode reaplicar nada."""
    for _ in range(2):
        runtime = StoreRuntime(_settings(schema))
        try:
            assert (await runtime.start()).state == "ready"
        finally:
            await runtime.stop()


async def test_pendencia_com_migracao_desligada_vira_incompatible_schema(schema):
    """`migrate_on_startup=false` e o modo de producao, onde migrar e passo
    separado do deploy. Subir e consultar um schema que nao existe daria
    "relation does not exist" na primeira query, longe da causa."""
    runtime = StoreRuntime(
        _settings(schema, DELPHI_DATABASE_MIGRATE_ON_STARTUP="false")
    )
    try:
        status = await runtime.start()
        assert status.state == "incompatible_schema"
        assert "pending" in status.reason
        assert runtime.database() is None
    finally:
        await runtime.stop()


async def test_banco_inalcancavel_nao_impede_o_startup(schema):
    """`DB-LIFE-001` e `DB-BACK-002` no mesmo teste.

    A aplicacao sobe, o estado diz `unavailable`, e o backend **nao** cai para
    disco — cair deixaria metade do historico em cada lugar.
    """
    settings = StoreSettings.from_env(
        {
            "DELPHI_DATABASE_URL": "postgresql://delphi:delphi@127.0.0.1:1/vazio",
            "DELPHI_DATABASE_CONNECT_TIMEOUT_SECONDS": "1",
        }
    )
    runtime = StoreRuntime(settings)
    try:
        status = await runtime.start()
        assert status.state == "unavailable"
        assert status.reason
        assert runtime.database() is None
    finally:
        await runtime.stop()


async def test_a_razao_de_indisponibilidade_nao_carrega_a_senha(schema):
    """`DB-SEC-001` contra um erro de conexao REAL, e nao um sintetico.

    O texto que o Psycopg produz aqui e o que vai para a tela, e e ele que
    precisa estar limpo.
    """
    settings = StoreSettings.from_env(
        {
            "DELPHI_DATABASE_URL": "postgresql://delphi:s3cr3t@127.0.0.1:1/vazio",
            "DELPHI_DATABASE_CONNECT_TIMEOUT_SECONDS": "1",
        }
    )
    runtime = StoreRuntime(settings)
    try:
        status = await runtime.start()
        assert "s3cr3t" not in (status.reason or "")
    finally:
        await runtime.stop()


async def test_o_pool_fecha_no_stop(schema):
    runtime = StoreRuntime(_settings(schema))
    assert (await runtime.start()).state == "ready"
    await runtime.stop()
    assert runtime.database() is None
