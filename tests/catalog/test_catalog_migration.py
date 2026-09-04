"""Structural guarantees for the immutable property-catalog migration.

These assertions intentionally inspect SQL rather than require a PostgreSQL
service.  The normal store integration suite exercises applying all discovered
migrations when ``DELPHI_TEST_DATABASE_URL`` is configured.
"""

from __future__ import annotations

import re
from pathlib import Path

from delphi_app.store.migrations import descobrir


MIGRATION_PATH = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "delphi_app"
    / "store"
    / "migrations"
    / "0003_catalog.sql"
)

DETAIL_MIGRATION_PATH = MIGRATION_PATH.with_name("0004_catalog_detail.sql")


def _migration_sql() -> str:
    return MIGRATION_PATH.read_text(encoding="utf-8").lower()


def test_catalog_migration_is_discovered_after_existing_migrations():
    migrations = descobrir()
    assert migrations[2].name == "0003_catalog.sql"
    assert migrations[3].name == "0004_catalog_detail.sql"
    assert migrations[-1].version == 5
    assert migrations[-1].name == "0005_leads.sql"


def test_detail_migration_adds_only_the_columns_missing_from_0003() -> None:
    """Editing or duplicating 0003 columns would break already migrated databases."""
    sql = DETAIL_MIGRATION_PATH.read_text(encoding="utf-8").lower()

    assert "alter table catalog_properties" in sql
    for column in (
        "condo_fee_centavos",
        "iptu_centavos",
        "description",
        "accepts_pets",
        "accepts_fgts",
    ):
        assert f"add column {column}" in sql
    assert "add column bathrooms" not in sql
    assert "add column suites" not in sql
    assert "add column url" not in sql


def test_catalog_migration_defines_snapshot_lifecycle_and_listing_identity():
    sql = _migration_sql()

    assert "create table catalog_snapshots" in sql
    assert "status in ('staging', 'active', 'retired')" in sql
    assert "source_date_min" in sql
    assert "source_date_max" in sql
    assert "check (source_date_min <= source_date_max)" in sql
    assert "create table catalog_properties" in sql
    assert "unique (snapshot_id, merge_key)" in sql
    assert "price_centavos  bigint not null default 0" in sql
    assert "suites          integer check (suites is null or suites >= 0)" in sql


def test_catalog_migration_uses_legal_active_snapshot_and_query_indexes():
    sql = _migration_sql()

    assert "create unique index uq_catalog_snapshot_active" in sql
    assert "where status = 'active'" in sql
    assert "create index idx_catalog_properties_browse" in sql
    assert "create index idx_catalog_properties_city" in sql
    assert "create index idx_catalog_properties_neighborhood" in sql
    assert "create index idx_catalog_properties_type_bedrooms" in sql
    assert "on catalog_properties (snapshot_id, lower(city))" in sql
    assert "on catalog_properties (snapshot_id, lower(neighborhood))" in sql
    assert "on catalog_properties (snapshot_id, transaction_type, property_type, bedrooms)" in sql


def test_catalog_migration_remains_runner_safe():
    sql = _migration_sql()

    assert "begin;" not in sql
    assert "commit;" not in sql
    assert "create index concurrently" not in sql
    assert re.search(r"where\s+[^;]*\bselect\b", sql, re.DOTALL) is None
