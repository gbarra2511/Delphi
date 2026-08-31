from decimal import Decimal

import pytest

from delphi_app.store.catalog.models import PropertyDetail, PropertyResult, SearchFilters


@pytest.mark.parametrize("mode", ["sale", "rent"])
def test_filters_accept_the_catalog_modes(mode: str) -> None:
    filters = SearchFilters(mode=mode)

    assert filters.locations == ()
    assert filters.property_types == ()


def test_filters_reject_an_unknown_mode() -> None:
    with pytest.raises(ValueError, match="Mode must"):
        SearchFilters(mode="lease")


@pytest.mark.parametrize("max_price_brl", [Decimal("1.5"), True, 0, -1])
def test_filters_require_a_positive_native_integer_price(max_price_brl: object) -> None:
    with pytest.raises(ValueError, match="Maximum price must be a positive integer"):
        SearchFilters(mode="sale", max_price_brl=max_price_brl)  # type: ignore[arg-type]


def test_filters_accept_a_whole_brl_price() -> None:
    assert SearchFilters(mode="sale", max_price_brl=500_000).max_price_brl == 500_000


def test_property_result_keeps_nullable_physical_values() -> None:
    result = PropertyResult(
        merge_key="source:7",
        title="Apartment",
        price_centavos=26112500,
        city="Belo Horizonte",
        neighborhood="Centro",
        property_type="apartamento",
        area_m2=Decimal("31"),
        bedrooms=None,
    )

    assert result.price_centavos == 26_112_500
    assert result.merge_key == "source:7"


def test_property_detail_keeps_unknown_enriched_fields_nullable() -> None:
    """Changing unknown enriched data to false would incorrectly claim a fact."""
    detail = PropertyDetail(
        merge_key="source:7",
        title="Apartment",
        transaction_type="sale",
        property_type="apartamento",
        price_centavos=26_112_500,
        area_m2=Decimal("31"),
        bedrooms=2,
        bathrooms=1,
        suites=None,
        parking_spaces=1,
        condo_fee_centavos=41_000,
        iptu_centavos=0,
        city="Belo Horizonte",
        state="MG",
        neighborhood="Centro",
        description="Description",
        url="https://example.test/source-7",
        accepts_pets=None,
        accepts_fgts=None,
    )

    assert detail.condo_fee_centavos == 41_000
    assert detail.accepts_pets is None
    assert detail.accepts_fgts is None
