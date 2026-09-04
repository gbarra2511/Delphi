import pytest

from delphi_app.store.leads.postgres import PgLeadRepository
from delphi_app.tools.lead_update import LeadPatch
from tests.conftest import TEST_URL, nome_de_schema, precisa_de_banco


def _test_url(schema: str) -> str:
    separator = "&" if "?" in TEST_URL else "?"
    return f"{TEST_URL}{separator}options=-csearch_path%3D{schema}"


@precisa_de_banco
async def test_lead_write_and_confirmation_are_idempotent(request):
    psycopg = pytest.importorskip("psycopg")
    from delphi_app.store import migrations
    from delphi_app.store.pool import Database, construir_pool
    from delphi_app.store.settings import StoreSettings

    schema = nome_de_schema(request.node.nodeid)
    async with await psycopg.AsyncConnection.connect(TEST_URL, autocommit=True) as conn:
        await conn.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        await conn.execute(f'CREATE SCHEMA "{schema}"')

    pool = construir_pool(
        StoreSettings.from_env({"DELPHI_DATABASE_URL": _test_url(schema)})
    )
    await pool.open(wait=True, timeout=5)
    database = Database(pool)
    try:
        async with database.connection() as conn:
            async with migrations.LockDeMigracao(conn):
                _, _, pending = await migrations.verificar(
                    conn, migrations.descobrir()
                )
                await migrations.aplicar(conn, pending)

        repository = PgLeadRepository(database)
        first = await repository.apply(
            "lead-one", "turn-one", "lead_update", LeadPatch({"name": "Ana"})
        )
        replay = await repository.apply(
            "lead-one",
            "turn-one",
            "lead_update",
            LeadPatch({"name": "Must not replace"}),
        )
        proposal = await repository.propose(
            "lead-one",
            "turn-two",
            "lead_update",
            LeadPatch({"email": "ana@example.com"}),
        )
        confirmed = await repository.confirm(proposal["proposal_id"])
        confirmed_again = await repository.confirm(proposal["proposal_id"])

        assert first == {
            "lead_context_id": "lead-one",
            "version": 1,
            "replayed": False,
        }
        assert replay["version"] == 1 and replay["replayed"] is True
        assert confirmed["version"] == 2
        assert confirmed_again["version"] == 2
        assert confirmed_again["replayed"] is True

        async with database.connection() as conn:
            row = await (
                await conn.execute(
                    "SELECT name, email, version FROM lead WHERE id = %s",
                    ("lead-one",),
                )
            ).fetchone()
        assert row == {"name": "Ana", "email": "ana@example.com", "version": 2}
    finally:
        await pool.close()
        async with await psycopg.AsyncConnection.connect(
            TEST_URL, autocommit=True
        ) as conn:
            await conn.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
