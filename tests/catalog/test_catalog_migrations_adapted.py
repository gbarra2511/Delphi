from pathlib import Path

from delphi_app.store.migrations import descobrir


ROOT = Path(__file__).resolve().parents[2]


def test_catalog_migrations_follow_existing_store_schema() -> None:
    names = [migration.name for migration in descobrir()]
    assert names[:4] == [
        "0001_conversations.sql", "0002_assets.sql",
        "0003_catalog.sql", "0004_catalog_detail.sql",
    ]


def test_catalog_schema_has_snapshot_and_filter_indexes() -> None:
    sql = (ROOT / "src/delphi_app/store/migrations/0003_catalog.sql").read_text().lower()
    assert "where status = 'active'" in sql
    assert "unique (snapshot_id, merge_key)" in sql
    assert "location_corrected_count" in sql
    assert "idx_catalog_properties_numeric_filters" in sql


def test_catalog_detail_preserves_unknown_boolean_values() -> None:
    sql = (ROOT / "src/delphi_app/store/migrations/0004_catalog_detail.sql").read_text().lower()
    assert "accepts_pets boolean" in sql
    assert "accepts_fgts boolean" in sql
    assert "not null" not in sql.split("accepts_pets", 1)[1].split(",", 1)[0]
