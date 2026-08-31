"""PostgreSQL integration coverage for active catalog searches."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from delphi_app.store.catalog.models import CatalogRow, ParsedCatalog, SearchFilters
from delphi_app.store.catalog.postgres import PgCatalogRepository
from tests.conftest import TEST_URL, nome_de_schema, precisa_de_banco


def _test_url(schema: str) -> str:
    separator = "&" if "?" in TEST_URL else "?"
    return f"{TEST_URL}{separator}options=-csearch_path%3D{schema}"


def _parsed(*rows: CatalogRow, csv_hash: str = "a" * 64) -> ParsedCatalog:
    return ParsedCatalog(
        rows=rows,
        csv_hash=csv_hash,
        source_date_min=date(2026, 6, 4),
        source_date_max=date(2026, 6, 13),
    )


def _row(
    number: int,
    *,
    mode: str = "sale",
    property_type: str = "apartamento",
    price: int = 100_000,
    city: str = "Belo Horizonte",
    neighborhood: str = "Centro",
    title: str = "Apartamento iluminado",
    bedrooms: int | None = 2,
    quality: str = "10",
) -> CatalogRow:
    return CatalogRow(
        merge_key=f"source:{number}",
        transaction_type=mode,
        property_type=property_type,
        price_centavos=price,
        city=city,
        state="MG",
        neighborhood=neighborhood,
        title=title,
        quality_score=Decimal(quality),
        bedrooms=bedrooms,
    )


@precisa_de_banco
async def test_catalog_search_filters_active_snapshot_and_has_stable_order(request) -> None:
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
        await repository.import_snapshot(
            _parsed(_row(99, title="Legacy listing")), csv_path=Path("old.csv")
        )
        await repository.import_snapshot(
            _parsed(
                _row(1, price=300_000, quality="20"),
                _row(2, price=100_000, quality="20"),
                _row(3, mode="rent", price=180_000),
                _row(4, property_type="casa", neighborhood="Savassi"),
                _row(5, city="Contagem", bedrooms=1),
                _row(6, price=0),
                _row(7, title="Cobertura panorâmica", bedrooms=3),
                _row(8, price=200_000, quality="15"),
                _row(9, price=250_000, quality="14"),
            ),
            csv_hash="b" * 64,
            csv_path=Path("active.csv"),
        )

        result, has_more = await repository.search(SearchFilters(mode="sale"))
        assert [item.merge_key for item in result] == ["source:2", "source:1", "source:8"]
        assert has_more is True

        composed, more = await repository.search(
            SearchFilters(
                mode="sale",
                query="panorâmica",
                locations=("Belo Horizonte", "savassi"),
                property_types=("apartamento",),
                min_bedrooms=3,
                max_price_brl=4_000,
            )
        )
        assert [item.merge_key for item in composed] == ["source:7"]
        assert more is False

        city_result, _ = await repository.search(
            SearchFilters(mode="sale", locations=("contagem",))
        )
        assert [item.merge_key for item in city_result] == ["source:5"]

        neighborhood_result, _ = await repository.search(
            SearchFilters(mode="sale", locations=("SAVASSI",))
        )
        assert [item.merge_key for item in neighborhood_result] == ["source:4"]

        type_result, _ = await repository.search(
            SearchFilters(mode="sale", property_types=("casa",))
        )
        assert [item.merge_key for item in type_result] == ["source:4"]

        bedrooms_result, _ = await repository.search(
            SearchFilters(mode="sale", min_bedrooms=3)
        )
        assert [item.merge_key for item in bedrooms_result] == ["source:7"]

        price_result, _ = await repository.search(
            SearchFilters(mode="sale", max_price_brl=1_000)
        )
        assert [item.merge_key for item in price_result] == ["source:4", "source:5", "source:7"]

        rent_result, _ = await repository.search(SearchFilters(mode="rent"))
        assert [item.merge_key for item in rent_result] == ["source:3"]

        inactive_result, _ = await repository.search(
            SearchFilters(mode="sale", query="Legacy")
        )
        assert inactive_result == []
    finally:
        await pool.close()
        async with await psycopg.AsyncConnection.connect(TEST_URL, autocommit=True) as conn:
            await conn.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
