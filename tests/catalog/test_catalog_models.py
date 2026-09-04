from decimal import Decimal

import pytest

from delphi_app.store.catalog.models import SearchFilters


def test_search_filters_accept_full_consultative_contract() -> None:
    filters = SearchFilters(
        purpose="sale", city="Belo Horizonte", state="MG", neighborhood="Savassi",
        property_type="apartamento", price_brl=500_000, bedrooms=3, bathrooms=2,
        parking_spaces=1, area_m2=Decimal("68.5"), limit=20,
    )
    assert filters.bedrooms == 3
    assert filters.prefer_with_media is True


@pytest.mark.parametrize("limit", [0, 21, True])
def test_search_filters_limit_context_size(limit: object) -> None:
    with pytest.raises(ValueError, match="Limit"):
        SearchFilters(purpose="sale", limit=limit)  # type: ignore[arg-type]


def test_search_filters_reject_inverted_ranges() -> None:
    with pytest.raises(ValueError, match="Minimum"):
        SearchFilters(purpose="rent", min_area_m2=80, max_area_m2=50)


def test_search_filters_reject_non_finite_numbers() -> None:
    with pytest.raises(ValueError, match="finite"):
        SearchFilters(purpose="sale", max_price_brl=float("nan"))
