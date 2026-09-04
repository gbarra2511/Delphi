from decimal import Decimal

import pytest

from delphi_app.store.catalog.models import PropertyDetail, PropertyMedia, PropertyResult
from delphi_app.tools.catalog import PropertyDetailsExecutor, PropertySearchExecutor

pytestmark = pytest.mark.asyncio


class Catalog:
    def __init__(self):
        self.filters = None

    async def search(self, filters):
        self.filters = filters
        return ([PropertyResult(
            merge_key="source:1", title="Apartamento", purpose="sale",
            price_centavos=47790000, city="Belo Horizonte", state="MG",
            neighborhood="Colégio Batista", property_type="apartamento",
            area_m2=Decimal("68"), bedrooms=3, bathrooms=2,
            parking_spaces=1, has_media=True, media_count=4,
        )], False)

    async def get_by_ids(self, ids):
        if ids != ["source:1"]:
            return {ids[0]: None}
        return {"source:1": PropertyDetail(
            merge_key="source:1", title="Apartamento", purpose="sale",
            property_type="apartamento", price_centavos=47790000,
            area_m2=Decimal("68"), bedrooms=3, bathrooms=2, suites=0,
            parking_spaces=1, condo_fee_centavos=50000, iptu_centavos=12000,
            city="Belo Horizonte", state="MG", neighborhood="Colégio Batista",
            description=None, url="https://example.test/1", accepts_pets=None,
            accepts_fgts=True, media=(PropertyMedia(1, "foto", "Sala", "a" * 64),),
        )}


async def test_search_maps_public_filters_and_returns_card_contract():
    catalog = Catalog()
    result = await PropertySearchExecutor(catalog).run({
        "purpose": "sale", "city": "Belo Horizonte", "max_price": 500000,
        "bedrooms": 3, "bathrooms": 2,
    })
    assert catalog.filters.max_price_brl == 500000
    assert catalog.filters.bedrooms == 3
    assert result["properties"][0]["property_id"] == "source:1"
    assert result["properties"][0]["media_count"] == 4


async def test_details_returns_classified_media_by_digest():
    result = await PropertyDetailsExecutor(Catalog()).run({"property_id": "source:1"})
    assert result["property_id"] == "source:1"
    assert result["medias"] == [{
        "ordem": 1, "type": "foto", "categoria": "Sala",
        "sha256": "a" * 64, "property_id": "source:1",
    }]


async def test_search_rejects_unknown_filters_without_querying():
    catalog = Catalog()
    result = await PropertySearchExecutor(catalog).run({
        "purpose": "sale", "city": "Belo Horizonte", "invented": True,
    })
    assert result["error"] == "invalid_arguments"
    assert catalog.filters is None


async def test_details_reports_missing_property():
    result = await PropertyDetailsExecutor(Catalog()).run({"property_id": "missing"})
    assert result["error"] == "property_not_found"
