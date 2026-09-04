"""Persistência PostgreSQL do catálogo por snapshots imutáveis."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from delphi_app.store.catalog.models import (
    CatalogRow,
    ImportReport,
    ParsedCatalog,
    PropertyDetail,
    PropertyMedia,
    PropertyResult,
    SearchFilters,
)

__all__ = ["PgCatalogRepository"]

_INSERT_SNAPSHOT = """
    INSERT INTO catalog_snapshots (
        status, csv_path, csv_hash, source_date_min, source_date_max,
        rejected_count, warning_count, location_corrected_count,
        city_corrected_count, state_corrected_count, neighborhood_corrected_count
    ) VALUES ('staging', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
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
    p.merge_key, p.title, p.transaction_type AS purpose, p.price_centavos,
    p.city, p.state, p.neighborhood, p.property_type, p.area_m2, p.bedrooms,
    p.bathrooms, p.parking_spaces,
    (SELECT count(*) FROM property_media pm WHERE pm.property_id = p.merge_key) AS media_count
"""

_DETAIL_COLUMNS = """
    p.merge_key, p.title, p.transaction_type AS purpose, p.property_type,
    p.price_centavos, p.area_m2, p.bedrooms, p.bathrooms, p.suites,
    p.parking_spaces, p.condo_fee_centavos, p.iptu_centavos, p.city, p.state,
    p.neighborhood, p.description, p.url, p.accepts_pets, p.accepts_fgts,
    pm.ordem AS media_order, pm.tipo AS media_type,
    pm.categoria AS media_category, pm.asset_sha AS media_asset_sha
"""


def _brl_to_centavos(value: int | float | Decimal) -> int:
    return int(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) * 100)


def _clausula_de_ordenacao(*, prefer_with_media: bool) -> str:
    """A ordem dos resultados da busca.

    `media_count` ja esteve na frente, foi tirado dela e VOLTOU. Vale registrar
    por que, porque o diagnostico do meio era plausivel e errado.

    Uma busca por Sao Paulo / aluguel subia "Conjunto de Salas" e "Casa
    Comercial" — 19 vagas, 8 m2 com tres quartos. Culpou-se a foto na frente.
    Mas nenhum imovel de Sao Paulo tem foto (os 6 fotografados do catalogo sao
    de Belo Horizonte e de venda), entao `media_count` era 0 em todos e nao
    desempatava nada: o lixo estava no topo por ser o mais BARATO. A causa era o
    dado, e ela foi corrigida na quarentena do importador.

    Tirar a foto da frente nao consertava o lixo e tornava imagem
    indemonstravel: com preco na frente, os imoveis fotografados afundam e
    `get_property_details` nunca tem foto para mostrar. A flag se chama
    `prefer_with_media`; honrar o nome e o certo agora que a qualidade tem dono.

    `p.id ASC` fecha a ordem sempre: sem ele o Postgres pode devolver ordens
    diferentes para a mesma busca, e a lista mudaria sozinha entre dois turnos.
    """
    # `media_count` e o alias da subconsulta em `_SEARCH_COLUMNS`, nao uma coluna
    # de `catalog_properties`; por isso ele nao recebe o prefixo `p.`.
    media = "media_count DESC, " if prefer_with_media else ""
    return f"{media}p.quality_score DESC, p.price_centavos ASC, p.id ASC"


def _build_search_query(filters: SearchFilters) -> tuple[str, tuple]:
    """Monta SQL parametrizado; somente nomes de colunas controlados viram SQL."""
    predicates = ["p.transaction_type = %s"]
    params: list[object] = [filters.purpose]

    if filters.query is not None:
        predicates.append("(p.title ILIKE %s OR COALESCE(p.description, '') ILIKE %s)")
        query = f"%{filters.query}%"
        params.extend((query, query))
    for field in ("city", "state", "neighborhood", "property_type"):
        value = getattr(filters, field)
        if value is not None:
            predicates.append(f"lower(p.{field}) = lower(%s)")
            params.append(value)

    numeric_columns = {
        "price_brl": ("price_centavos", "=", True),
        "min_price_brl": ("price_centavos", ">=", True),
        "max_price_brl": ("price_centavos", "<=", True),
        "bedrooms": ("bedrooms", "=", False),
        "min_bedrooms": ("bedrooms", ">=", False),
        "max_bedrooms": ("bedrooms", "<=", False),
        "bathrooms": ("bathrooms", "=", False),
        "min_bathrooms": ("bathrooms", ">=", False),
        "max_bathrooms": ("bathrooms", "<=", False),
        "parking_spaces": ("parking_spaces", "=", False),
        "min_parking_spaces": ("parking_spaces", ">=", False),
        "max_parking_spaces": ("parking_spaces", "<=", False),
        "area_m2": ("area_m2", "=", False),
        "min_area_m2": ("area_m2", ">=", False),
        "max_area_m2": ("area_m2", "<=", False),
    }
    has_price_filter = False
    for field, (column, operator, money) in numeric_columns.items():
        value = getattr(filters, field)
        if value is None:
            continue
        predicates.append(f"p.{column} {operator} %s")
        params.append(_brl_to_centavos(value) if money else value)
        has_price_filter = has_price_filter or money
    if has_price_filter:
        predicates.append("p.price_centavos > 0")

    params.append(filters.limit + 1)
    sql = f"""
        WITH active_snapshot AS (
            SELECT id FROM catalog_snapshots WHERE status = 'active'
        )
        SELECT {_SEARCH_COLUMNS}
        FROM catalog_properties p
        JOIN active_snapshot s ON s.id = p.snapshot_id
        WHERE {' AND '.join(predicates)}
        ORDER BY {_clausula_de_ordenacao(prefer_with_media=filters.prefer_with_media)}
        LIMIT %s
    """
    return sql, tuple(params)


def _build_get_by_ids_query(ids: list[str]) -> tuple[str, tuple[list[str]]]:
    sql = f"""
        WITH active_snapshot AS (
            SELECT id FROM catalog_snapshots WHERE status = 'active'
        )
        SELECT {_DETAIL_COLUMNS}
        FROM catalog_properties p
        JOIN active_snapshot s ON s.id = p.snapshot_id
        LEFT JOIN property_media pm ON pm.property_id = p.merge_key
        WHERE p.merge_key = ANY(%s)
        ORDER BY p.id, pm.ordem
    """
    return sql, (ids,)


def _to_property_result(row) -> PropertyResult:
    media_count = int(row["media_count"] or 0)
    return PropertyResult(
        merge_key=row["merge_key"], title=row["title"], purpose=row["purpose"],
        price_centavos=row["price_centavos"], city=row["city"], state=row["state"],
        neighborhood=row["neighborhood"], property_type=row["property_type"],
        area_m2=row["area_m2"], bedrooms=row["bedrooms"], bathrooms=row["bathrooms"],
        parking_spaces=row["parking_spaces"], has_media=media_count > 0,
        media_count=media_count,
    )


def _detail_from_rows(rows: list) -> PropertyDetail:
    row = rows[0]
    media = tuple(
        PropertyMedia(
            order=item["media_order"], media_type=item["media_type"],
            category=item["media_category"], asset_sha256=item["media_asset_sha"],
        )
        for item in rows if item["media_order"] is not None
    )
    return PropertyDetail(
        merge_key=row["merge_key"], title=row["title"], purpose=row["purpose"],
        property_type=row["property_type"], price_centavos=row["price_centavos"],
        area_m2=row["area_m2"], bedrooms=row["bedrooms"], bathrooms=row["bathrooms"],
        suites=row["suites"], parking_spaces=row["parking_spaces"],
        condo_fee_centavos=row["condo_fee_centavos"], iptu_centavos=row["iptu_centavos"],
        city=row["city"], state=row["state"], neighborhood=row["neighborhood"],
        description=row["description"], url=row["url"], accepts_pets=row["accepts_pets"],
        accepts_fgts=row["accepts_fgts"], media=media,
    )


class PgCatalogRepository:
    def __init__(self, database) -> None:
        self._db = database

    async def search(self, filters: SearchFilters) -> tuple[list[PropertyResult], bool]:
        query, params = _build_search_query(filters)
        async with self._db.connection() as conn:
            cursor = await conn.execute(query, params)
            rows = await cursor.fetchall()
        return [_to_property_result(row) for row in rows[: filters.limit]], len(rows) > filters.limit

    async def get_by_ids(self, ids: list[str]) -> dict[str, PropertyDetail | None]:
        if not ids:
            return {}
        query, params = _build_get_by_ids_query(ids)
        async with self._db.connection() as conn:
            cursor = await conn.execute(query, params)
            rows = await cursor.fetchall()
        grouped: dict[str, list] = {}
        for row in rows:
            grouped.setdefault(row["merge_key"], []).append(row)
        return {
            identifier: _detail_from_rows(grouped[identifier]) if identifier in grouped else None
            for identifier in ids
        }

    async def cities(self) -> list[dict]:
        """Cidades do snapshot ativo, com a contagem por finalidade."""
        sql = """
            WITH active_snapshot AS (
                SELECT id FROM catalog_snapshots WHERE status = 'active'
            )
            SELECT p.city, p.state, p.transaction_type AS purpose, COUNT(*) AS total
              FROM catalog_properties p
              JOIN active_snapshot s ON s.id = p.snapshot_id
             GROUP BY p.city, p.state, p.transaction_type
             ORDER BY total DESC, p.city ASC
        """
        async with self._db.connection() as conn:
            cursor = await conn.execute(sql)
            rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def import_snapshot(self, parsed: ParsedCatalog, *, csv_path: Path) -> ImportReport:
        """Registra proveniência e promove o conteúdo completo atomicamente."""
        resolved_path = str(Path(csv_path).resolve())
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                _INSERT_SNAPSHOT,
                (
                    resolved_path, parsed.csv_hash, parsed.source_date_min,
                    parsed.source_date_max, parsed.rejected_count, len(parsed.warnings),
                    parsed.location_corrected_count, parsed.city_corrected_count,
                    parsed.state_corrected_count, parsed.neighborhood_corrected_count,
                ),
            )
            snapshot_id = (await cursor.fetchone())["id"]

        values = [_property_values(snapshot_id, row) for row in parsed.rows]
        async with self._db.transaction() as conn:
            await conn.execute("LOCK TABLE catalog_snapshots IN SHARE ROW EXCLUSIVE MODE")
            async with conn.cursor() as cursor:
                await cursor.executemany(_INSERT_PROPERTY, values)
            await conn.execute(
                "UPDATE catalog_snapshots SET row_count = %s WHERE id = %s",
                (len(values), snapshot_id),
            )
            await conn.execute("UPDATE catalog_snapshots SET status = 'retired' WHERE status = 'active'")
            await conn.execute(
                "UPDATE catalog_snapshots SET status = 'active' WHERE id = %s AND status = 'staging'",
                (snapshot_id,),
            )

        return ImportReport(
            snapshot_id=snapshot_id, accepted_count=len(parsed.rows),
            rejected_count=parsed.rejected_count, csv_hash=parsed.csv_hash,
            source_date_min=parsed.source_date_min, source_date_max=parsed.source_date_max,
            condo_sanitized_count=parsed.condo_sanitized_count,
            description_null_count=parsed.description_null_count,
            url_null_count=parsed.url_null_count,
            location_corrected_count=parsed.location_corrected_count,
            city_corrected_count=parsed.city_corrected_count,
            state_corrected_count=parsed.state_corrected_count,
            neighborhood_corrected_count=parsed.neighborhood_corrected_count,
        )


def _property_values(snapshot_id: int, row: CatalogRow) -> tuple:
    return (
        snapshot_id, row.merge_key, row.purpose, row.property_type,
        row.price_centavos, row.area_m2, row.bedrooms, row.bathrooms, row.suites,
        row.parking_spaces, row.city, row.state, row.neighborhood, row.title,
        row.url, row.quality_score, row.condo_fee_centavos, row.iptu_centavos,
        row.description, row.accepts_pets, row.accepts_fgts,
    )
