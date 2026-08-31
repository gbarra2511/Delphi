"""Behavioral tests for active-snapshot property detail lookups."""

from __future__ import annotations

from contextlib import asynccontextmanager
from decimal import Decimal

from delphi_app.store.catalog.postgres import PgCatalogRepository, _build_get_by_ids_query


def test_detail_query_keeps_ids_parameterized_and_uses_active_snapshot() -> None:
    """Interpolating one external ID would turn a normal lookup into SQL injection."""
    hostile_id = "x'); DROP TABLE catalog_properties; --"

    sql, params = _build_get_by_ids_query([hostile_id])

    assert hostile_id not in sql
    assert params == ([hostile_id],)
    normalized = " ".join(sql.split()).lower()
    assert "merge_key = any(%s)" in normalized
    assert "where status = 'active'" in normalized


class _Cursor:
    def __init__(self, rows: list[dict]) -> None:
        self._rows = rows

    async def fetchall(self) -> list[dict]:
        return self._rows


class _Connection:
    def __init__(self, rows: list[dict]) -> None:
        self._rows = rows
        self.query: str | None = None
        self.params: tuple | None = None

    async def execute(self, query: str, params: tuple) -> _Cursor:
        self.query = query
        self.params = params
        return _Cursor(self._rows)


class _Database:
    def __init__(self, rows: list[dict]) -> None:
        self.connection_value = _Connection(rows)

    @asynccontextmanager
    async def connection(self):
        yield self.connection_value


async def test_detail_lookup_returns_requested_missing_id_as_none() -> None:
    """Models must correlate each requested ID even when the active snapshot lacks it."""
    database = _Database([
        {
            "merge_key": "source:1",
            "title": "Apartment",
            "transaction_type": "sale",
            "property_type": "apartamento",
            "price_centavos": 26_112_500,
            "area_m2": Decimal("71.5"),
            "bedrooms": 2,
            "bathrooms": 2,
            "suites": 1,
            "parking_spaces": 1,
            "condo_fee_centavos": 41_000,
            "iptu_centavos": 0,
            "city": "Belo Horizonte",
            "state": "MG",
            "neighborhood": "Centro",
            "description": "Description",
            "url": "https://example.test/1",
            "accepts_pets": None,
            "accepts_fgts": None,
        }
    ])

    result = await PgCatalogRepository(database).get_by_ids(["source:1", "missing:2"])

    assert set(result) == {"source:1", "missing:2"}
    assert result["source:1"] is not None
    assert result["source:1"].condo_fee_centavos == 41_000
    assert result["missing:2"] is None
    assert database.connection_value.params == (["source:1", "missing:2"],)
