"""Unit tests for catalog snapshot persistence without a PostgreSQL service."""

from __future__ import annotations

from contextlib import asynccontextmanager
from copy import deepcopy
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from delphi_app.store.catalog.models import CatalogRow, ParsedCatalog
from delphi_app.store.catalog.postgres import PgCatalogRepository
from tests.conftest import TEST_URL, nome_de_schema, precisa_de_banco


def _parsed() -> ParsedCatalog:
    return ParsedCatalog(
        rows=(
            CatalogRow(
                merge_key="origin:1",
                transaction_type="sale",
                property_type="apartamento",
                price_centavos=26_112_500,
                city="Belo Horizonte",
                state="MG",
                neighborhood="Centro",
                title="Apartment",
                quality_score=Decimal("11"),
                area_m2=Decimal("71.5"),
                bedrooms=2,
                bathrooms=2,
                suites=1,
                parking_spaces=1,
                url="https://example.test/1",
                condo_fee_centavos=41_000,
                iptu_centavos=10_000,
                description="Detail description",
                accepts_pets=None,
                accepts_fgts=None,
            ),
        ),
        csv_hash="a" * 64,
        source_date_min=date(2026, 6, 4),
        source_date_max=date(2026, 6, 13),
        rejected_count=2,
        condo_sanitized_count=1,
        description_null_count=0,
        url_null_count=0,
    )


class _Cursor:
    def __init__(self, state: dict, *, fail_bulk: bool) -> None:
        self._state = state
        self._fail_bulk = fail_bulk

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_exc):
        return False

    async def executemany(self, _query: str, rows: list[tuple]) -> None:
        if self._fail_bulk:
            raise RuntimeError("bulk insert failed")
        self._state["properties"].extend(rows)


class _Result:
    def __init__(self, row: dict) -> None:
        self._row = row

    async def fetchone(self) -> dict:
        return self._row


class _Connection:
    def __init__(self, state: dict, *, fail_bulk: bool) -> None:
        self._state = state
        self._fail_bulk = fail_bulk

    async def execute(self, query: str, params: tuple | None = None):
        if "INSERT INTO catalog_snapshots" in query:
            snapshot_id = self._state["next_id"]
            self._state["next_id"] += 1
            self._state["snapshots"].append(
                {
                    "id": snapshot_id,
                    "status": "staging",
                    "csv_path": params[0],
                    "csv_hash": params[1],
                    "source_date_min": params[2],
                    "source_date_max": params[3],
                    "rejected_count": params[4],
                    "row_count": 0,
                }
            )
            return _Result({"id": snapshot_id})
        if query.startswith("UPDATE catalog_snapshots SET row_count"):
            for snapshot in self._state["snapshots"]:
                if snapshot["id"] == params[1]:
                    snapshot["row_count"] = params[0]
            return None
        if "SET status = 'retired'" in query:
            for snapshot in self._state["snapshots"]:
                if snapshot["status"] == "active":
                    snapshot["status"] = "retired"
            return None
        if "SET status = 'active'" in query:
            for snapshot in self._state["snapshots"]:
                if snapshot["id"] == params[0] and snapshot["status"] == "staging":
                    snapshot["status"] = "active"
            return None
        return None

    def cursor(self) -> _Cursor:
        return _Cursor(self._state, fail_bulk=self._fail_bulk)


class _Database:
    def __init__(self, *, fail_bulk: bool = False) -> None:
        self.state = {
            "next_id": 2,
            "snapshots": [{"id": 1, "status": "active", "row_count": 99}],
            "properties": [],
        }
        self.fail_bulk = fail_bulk

    @asynccontextmanager
    async def transaction(self):
        before = deepcopy(self.state)
        try:
            yield _Connection(self.state, fail_bulk=self.fail_bulk)
        except Exception:
            self.state = before
            raise


async def test_import_writes_staging_then_promotes_and_persists_all_supported_fields(
    tmp_path: Path,
) -> None:
    database = _Database()
    report = await PgCatalogRepository(database).import_snapshot(
        _parsed(), csv_path=tmp_path / "catalog.csv"
    )

    assert report.snapshot_id == 2
    assert report.accepted_count == 1
    assert report.rejected_count == 2
    assert report.condo_sanitized_count == 1
    assert database.state["snapshots"] == [
        {"id": 1, "status": "retired", "row_count": 99},
        {
            "id": 2,
            "status": "active",
            "csv_path": str((tmp_path / "catalog.csv").resolve()),
            "csv_hash": "a" * 64,
            "source_date_min": date(2026, 6, 4),
            "source_date_max": date(2026, 6, 13),
            "rejected_count": 2,
            "row_count": 1,
        },
    ]
    property_values = database.state["properties"][0]
    assert property_values[8:10] == (1, 1)  # suites, parking spaces
    assert property_values[14:] == (
        "https://example.test/1",
        Decimal("11"),
        41_000,
        10_000,
        "Detail description",
        None,
        None,
    )


async def test_failed_bulk_insert_leaves_staging_and_preserves_previous_active(
    tmp_path: Path,
) -> None:
    database = _Database(fail_bulk=True)

    with pytest.raises(RuntimeError, match="bulk insert failed"):
        await PgCatalogRepository(database).import_snapshot(
            _parsed(), csv_path=tmp_path / "catalog.csv"
        )

    assert database.state["properties"] == []
    assert database.state["snapshots"] == [
        {"id": 1, "status": "active", "row_count": 99},
        {
            "id": 2,
            "status": "staging",
            "csv_path": str((tmp_path / "catalog.csv").resolve()),
            "csv_hash": "a" * 64,
            "source_date_min": date(2026, 6, 4),
            "source_date_max": date(2026, 6, 13),
            "rejected_count": 2,
            "row_count": 0,
        },
    ]


async def test_reimporting_identical_content_creates_a_new_active_snapshot(
    tmp_path: Path,
) -> None:
    database = _Database()
    repository = PgCatalogRepository(database)

    first = await repository.import_snapshot(_parsed(), csv_path=tmp_path / "catalog.csv")
    second = await repository.import_snapshot(_parsed(), csv_path=tmp_path / "catalog.csv")

    assert second.snapshot_id == first.snapshot_id + 1
    assert database.state["snapshots"][-2]["status"] == "retired"
    assert database.state["snapshots"][-1]["status"] == "active"
    assert database.state["snapshots"][-2]["csv_hash"] == "a" * 64
    assert database.state["snapshots"][-1]["csv_hash"] == "a" * 64


def _test_url(schema: str) -> str:
    separator = "&" if "?" in TEST_URL else "?"
    return f"{TEST_URL}{separator}options=-csearch_path%3D{schema}"


@precisa_de_banco
async def test_postgres_promotes_complete_snapshot_and_keeps_failed_one_staging(request) -> None:
    """The real database proves the two-transaction failure boundary.

    The test is deliberately optional outside the PostgreSQL integration setup;
    the regular unit tests above still verify the command's behavior locally.
    """
    psycopg = pytest.importorskip("psycopg")
    from delphi_app.store import migrations
    from delphi_app.store.pool import Database, construir_pool
    from delphi_app.store.settings import StoreSettings

    schema = nome_de_schema(request.node.nodeid)
    async with await psycopg.AsyncConnection.connect(TEST_URL, autocommit=True) as conn:
        await conn.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        await conn.execute(f'CREATE SCHEMA "{schema}"')

    pool = construir_pool(StoreSettings.from_env({"DELPHI_DATABASE_URL": _test_url(schema)}))
    await pool.open(wait=True, timeout=5)
    database = Database(pool)
    try:
        async with database.connection() as conn:
            async with migrations.LockDeMigracao(conn):
                _, _, pending = await migrations.verificar(conn, migrations.descobrir())
                await migrations.aplicar(conn, pending)

        repository = PgCatalogRepository(database)
        first = await repository.import_snapshot(_parsed(), csv_path=Path("catalog.csv"))
        invalid_row = replace(
            _parsed().rows[0], merge_key="origin:bad", transaction_type="invalid"
        )
        invalid = ParsedCatalog(
            rows=(invalid_row,),
            csv_hash="b" * 64,
            source_date_min=date(2026, 6, 4),
            source_date_max=date(2026, 6, 4),
        )

        with pytest.raises(Exception):
            await repository.import_snapshot(invalid, csv_path=Path("invalid.csv"))

        async with database.connection() as conn:
            cursor = await conn.execute(
                "SELECT id, status, row_count FROM catalog_snapshots ORDER BY id"
            )
            snapshots = await cursor.fetchall()
        assert snapshots == [
            {"id": first.snapshot_id, "status": "active", "row_count": 1},
            {"id": first.snapshot_id + 1, "status": "staging", "row_count": 0},
        ]
    finally:
        await pool.close()
        async with await psycopg.AsyncConnection.connect(TEST_URL, autocommit=True) as conn:
            await conn.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
