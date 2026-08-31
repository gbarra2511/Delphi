"""Unit tests for the parameterized catalog search statement."""

from __future__ import annotations

from contextlib import asynccontextmanager
from decimal import Decimal

from delphi_app.store.catalog.models import SearchFilters
from delphi_app.store.catalog.postgres import PgCatalogRepository, _build_search_query


def test_search_query_keeps_hostile_values_out_of_sql() -> None:
    hostile_query = "x'); DROP TABLE catalog_properties; --"
    hostile_location = "Centro'); DELETE FROM catalog_snapshots; --"
    hostile_type = "casa'); UPDATE catalog_properties SET price_centavos = 0; --"
    filters = SearchFilters(
        mode="sale",
        query=hostile_query,
        locations=(hostile_location,),
        property_types=("casa",),
        min_bedrooms=2,
        max_price_brl=450_000,
    )
    # The domain model rejects unsupported types.  The query builder still
    # must never turn a malformed value into SQL if it is reached incorrectly.
    object.__setattr__(filters, "property_types", (hostile_type,))

    sql, params = _build_search_query(filters)

    assert hostile_query not in sql
    assert hostile_location not in sql
    assert hostile_type not in sql
    assert params == (
        "sale",
        f"%{hostile_query}%",
        hostile_location.lower(),
        hostile_location.lower(),
        hostile_type,
        2,
        45_000_000,
    )
    assert sql.count("%s") == len(params)


def test_search_query_has_literal_cap_and_whole_brl_conversion() -> None:
    sql, params = _build_search_query(
        SearchFilters(mode="rent", max_price_brl=3_200)
    )

    assert "LIMIT 4" in sql
    assert "LIMIT %s" not in sql
    assert params == ("rent", 320_000)
    assert "p.price_centavos > 0" in sql


def test_search_query_owns_active_snapshot_selection_in_a_cte() -> None:
    sql, _ = _build_search_query(SearchFilters(mode="sale"))

    normalized = " ".join(sql.split()).lower()
    assert "with active_snapshot as ( select id from catalog_snapshots where status = 'active' )" in normalized
    assert "join active_snapshot on active_snapshot.id = p.snapshot_id" in normalized
    assert "join catalog_snapshots as snapshot" not in normalized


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


async def test_search_returns_three_rows_and_detects_a_fourth() -> None:
    rows = [
        {
            "merge_key": f"source:{number}",
            "title": f"Property {number}",
            "price_centavos": number * 100_000,
            "city": "Belo Horizonte",
            "neighborhood": "Centro",
            "property_type": "apartamento",
            "area_m2": Decimal("70.5"),
            "bedrooms": 2,
        }
        for number in range(1, 5)
    ]
    database = _Database(rows)

    result, has_more = await PgCatalogRepository(database).search(SearchFilters(mode="sale"))

    assert [row.merge_key for row in result] == ["source:1", "source:2", "source:3"]
    assert has_more is True
    assert database.connection_value.params == ("sale",)
    assert database.connection_value.query is not None
    assert "catalog_snapshots" in database.connection_value.query
