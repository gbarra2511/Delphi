"""PostgreSQL persistence for immutable catalog snapshots.

CSV parsing belongs to :mod:`delphi_app.store.catalog.importer` and finishes
before this repository receives any data.  This module only persists that
already-validated input, through the application ``Database`` boundary rather
than by reaching into a pool.
"""

from __future__ import annotations

from pathlib import Path

from delphi_app.store.catalog.models import (
    CatalogRow,
    ImportReport,
    ParsedCatalog,
    PropertyDetail,
    PropertyResult,
    SearchFilters,
)

__all__ = ["PgCatalogRepository"]


_INSERT_SNAPSHOT = """
    INSERT INTO catalog_snapshots (
        status, csv_path, csv_hash, source_date_min, source_date_max, rejected_count
    ) VALUES ('staging', %s, %s, %s, %s, %s)
    RETURNING id
"""

_INSERT_PROPERTY = """
    INSERT INTO catalog_properties (
        snapshot_id, merge_key, transaction_type, property_type, price_centavos,
        area_m2, bedrooms, bathrooms, suites, parking_spaces, city, state,
        neighborhood, title, url, quality_score, condo_fee_centavos,
        iptu_centavos, description, accepts_pets, accepts_fgts
    ) VALUES (
        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
        %s, %s, %s, %s, %s
    )
"""

_SEARCH_COLUMNS = """
    p.merge_key, p.title, p.price_centavos, p.city, p.neighborhood,
    p.property_type, p.area_m2, p.bedrooms
"""

_DETAIL_COLUMNS = """
    p.merge_key, p.title, p.transaction_type, p.property_type,
    p.price_centavos, p.area_m2, p.bedrooms, p.bathrooms, p.suites,
    p.parking_spaces, p.condo_fee_centavos, p.iptu_centavos, p.city, p.state,
    p.neighborhood, p.description, p.url, p.accepts_pets, p.accepts_fgts
"""


def _placeholders(count: int) -> str:
    """Return code-owned positional placeholders for a fixed value count."""
    return ", ".join("%s" for _ in range(count))


def _build_search_query(filters: SearchFilters) -> tuple[str, tuple]:
    """Build a catalog query whose dynamic pieces are values, never SQL.

    The snapshot predicate is part of the query shape because the database
    guarantees there is at most one active snapshot.  Every filter value,
    including the repeated locations, remains a driver parameter.
    """
    predicates = ["p.transaction_type = %s"]
    params: list[object] = [filters.mode]

    if filters.query is not None:
        predicates.append("p.title ILIKE %s")
        params.append(f"%{filters.query}%")

    if filters.locations:
        placeholders = _placeholders(len(filters.locations))
        predicates.append(
            "(lower(p.city) IN ("
            f"{placeholders}) OR lower(p.neighborhood) IN ({placeholders}))"
        )
        normalized_locations = tuple(location.lower() for location in filters.locations)
        params.extend(normalized_locations)
        params.extend(normalized_locations)

    if filters.property_types:
        predicates.append(f"p.property_type IN ({_placeholders(len(filters.property_types))})")
        params.extend(filters.property_types)

    if filters.min_bedrooms is not None:
        predicates.append("p.bedrooms >= %s")
        params.append(filters.min_bedrooms)

    if filters.max_price_brl is not None:
        predicates.extend(("p.price_centavos > 0", "p.price_centavos <= %s"))
        params.append(filters.max_price_brl * 100)

    where = " AND ".join(predicates)
    query = f"""
        WITH active_snapshot AS (
            SELECT id
            FROM catalog_snapshots
            WHERE status = 'active'
        )
        SELECT {_SEARCH_COLUMNS}
        FROM catalog_properties AS p
        JOIN active_snapshot ON active_snapshot.id = p.snapshot_id
        WHERE {where}
        ORDER BY p.quality_score DESC, p.price_centavos ASC, p.id ASC
        LIMIT 4
    """
    return query, tuple(params)


def _build_get_by_ids_query(ids: list[str]) -> tuple[str, tuple[list[str]]]:
    """Build the fixed-shape active-snapshot detail lookup statement."""
    query = f"""
        WITH active_snapshot AS (
            SELECT id
            FROM catalog_snapshots
            WHERE status = 'active'
        )
        SELECT {_DETAIL_COLUMNS}
        FROM catalog_properties AS p
        JOIN active_snapshot ON active_snapshot.id = p.snapshot_id
        WHERE p.merge_key = ANY(%s)
    """
    return query, (ids,)


def _to_property_result(row) -> PropertyResult:
    return PropertyResult(
        merge_key=row["merge_key"],
        title=row["title"],
        price_centavos=row["price_centavos"],
        city=row["city"],
        neighborhood=row["neighborhood"],
        property_type=row["property_type"],
        area_m2=row["area_m2"],
        bedrooms=row["bedrooms"],
    )


def _to_property_detail(row) -> PropertyDetail:
    return PropertyDetail(
        merge_key=row["merge_key"],
        title=row["title"],
        transaction_type=row["transaction_type"],
        property_type=row["property_type"],
        price_centavos=row["price_centavos"],
        area_m2=row["area_m2"],
        bedrooms=row["bedrooms"],
        bathrooms=row["bathrooms"],
        suites=row["suites"],
        parking_spaces=row["parking_spaces"],
        condo_fee_centavos=row["condo_fee_centavos"],
        iptu_centavos=row["iptu_centavos"],
        city=row["city"],
        state=row["state"],
        neighborhood=row["neighborhood"],
        description=row["description"],
        url=row["url"],
        accepts_pets=row["accepts_pets"],
        accepts_fgts=row["accepts_fgts"],
    )


class PgCatalogRepository:
    """Persist parsed imports as immutable PostgreSQL snapshots."""

    def __init__(self, database) -> None:
        self._db = database

    async def search(self, filters: SearchFilters) -> tuple[list[PropertyResult], bool]:
        """Return the first three active-snapshot matches and a continuation flag."""
        query, params = _build_search_query(filters)
        async with self._db.connection() as conn:
            cursor = await conn.execute(query, params)
            rows = await cursor.fetchall()

        return [_to_property_result(row) for row in rows[:3]], len(rows) == 4

    async def get_by_ids(self, ids: list[str]) -> dict[str, PropertyDetail | None]:
        """Resolve IDs against only the active snapshot without interpolating values."""
        if not ids:
            return {}
        query, params = _build_get_by_ids_query(ids)
        async with self._db.connection() as conn:
            cursor = await conn.execute(query, params)
            rows = await cursor.fetchall()
        found = {row["merge_key"]: _to_property_detail(row) for row in rows}
        return {identifier: found.get(identifier) for identifier in ids}

    async def import_snapshot(self, parsed: ParsedCatalog, *, csv_path: Path) -> ImportReport:
        """Create and promote one snapshot in two deliberately separate transactions.

        The first transaction leaves durable provenance even if inserting the
        properties fails.  The second transaction is all-or-nothing: a failed
        insert cannot retire the currently active snapshot.
        """
        resolved_path = str(Path(csv_path).resolve())

        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                _INSERT_SNAPSHOT,
                (
                    resolved_path,
                    parsed.csv_hash,
                    parsed.source_date_min,
                    parsed.source_date_max,
                    parsed.rejected_count,
                ),
            )
            snapshot_id = (await cursor.fetchone())["id"]

        rows = [_property_values(snapshot_id, row) for row in parsed.rows]
        async with self._db.transaction() as conn:
            # Serializes promotion.  Without this lock, two imports that both
            # observe no active snapshot could race to activate their staging
            # snapshots and turn a normal concurrent import into a unique-index
            # error.
            await conn.execute("LOCK TABLE catalog_snapshots IN SHARE ROW EXCLUSIVE MODE")
            async with conn.cursor() as cursor:
                await cursor.executemany(_INSERT_PROPERTY, rows)
            await conn.execute(
                "UPDATE catalog_snapshots SET row_count = %s WHERE id = %s",
                (len(rows), snapshot_id),
            )
            await conn.execute(
                "UPDATE catalog_snapshots SET status = 'retired' WHERE status = 'active'"
            )
            await conn.execute(
                "UPDATE catalog_snapshots SET status = 'active' "
                "WHERE id = %s AND status = 'staging'",
                (snapshot_id,),
            )

        return ImportReport(
            snapshot_id=snapshot_id,
            accepted_count=len(parsed.rows),
            rejected_count=parsed.rejected_count,
            csv_hash=parsed.csv_hash,
            source_date_min=parsed.source_date_min,
            source_date_max=parsed.source_date_max,
            condo_sanitized_count=parsed.condo_sanitized_count,
            description_null_count=parsed.description_null_count,
            url_null_count=parsed.url_null_count,
        )


def _property_values(snapshot_id: int, row: CatalogRow) -> tuple:
    """Return values in ``_INSERT_PROPERTY`` column order, never SQL fragments."""
    return (
        snapshot_id,
        row.merge_key,
        row.transaction_type,
        row.property_type,
        row.price_centavos,
        row.area_m2,
        row.bedrooms,
        row.bathrooms,
        row.suites,
        row.parking_spaces,
        row.city,
        row.state,
        row.neighborhood,
        row.title,
        row.url,
        row.quality_score,
        row.condo_fee_centavos,
        row.iptu_centavos,
        row.description,
        row.accepts_pets,
        row.accepts_fgts,
    )
