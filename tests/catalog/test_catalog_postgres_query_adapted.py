from delphi_app.store.catalog.models import SearchFilters
from delphi_app.store.catalog.postgres import _build_get_by_ids_query, _build_search_query


def test_rich_query_parameterizes_every_external_value() -> None:
    hostile = "x'); DROP TABLE catalog_properties; --"
    filters = SearchFilters(
        purpose="sale", query=hostile, city="Belo Horizonte", state="MG",
        neighborhood="Savassi", property_type="apartamento",
        min_price_brl=100_000, max_price_brl=500_000,
        bedrooms=3, min_bathrooms=2, max_parking_spaces=2,
        min_area_m2=60, limit=7,
    )
    sql, params = _build_search_query(filters)
    assert hostile not in sql
    assert sql.count("%s") == len(params)
    assert params[-1] == 8
    assert 10_000_000 in params and 50_000_000 in params
    assert "media_count DESC" in sql
    for column in ("city", "state", "neighborhood", "bedrooms", "bathrooms", "parking_spaces", "area_m2"):
        assert f"p.{column}" in sql


def test_media_preference_can_be_disabled_without_disabling_media_metadata() -> None:
    sql, _ = _build_search_query(SearchFilters(purpose="rent", prefer_with_media=False))
    order = sql.split("ORDER BY", 1)[1]
    assert "media_count DESC" not in order
    assert "property_media" in sql


def test_detail_query_parameterizes_ids_and_joins_classified_media() -> None:
    hostile = "x'); DROP TABLE property_media; --"
    sql, params = _build_get_by_ids_query([hostile])
    assert hostile not in sql
    assert params == ([hostile],)
    assert "LEFT JOIN property_media" in sql
    assert "pm.categoria AS media_category" in sql
