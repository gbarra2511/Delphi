from decimal import Decimal

import pytest

from delphi_app.store.catalog.models import PropertyResult
from delphi_app.tools.search_properties import SearchPropertiesExecutor


class RecordingRepository:
    def __init__(self, rows: list[PropertyResult], has_more: bool = False) -> None:
        self.rows = rows
        self.has_more = has_more
        self.filters = None

    async def search(self, filters):  # type: ignore[no-untyped-def]
        self.filters = filters
        return self.rows, self.has_more


class UnavailableRepository:
    async def search(self, filters):  # type: ignore[no-untyped-def]
        raise RuntimeError("database connection was lost")


def _property(*, price_centavos: int = 26_112_500) -> PropertyResult:
    return PropertyResult(
        merge_key="source:1",
        title="Sunny apartment",
        price_centavos=price_centavos,
        city="Belo Horizonte",
        neighborhood="Centro",
        property_type="apartamento",
        area_m2=Decimal("70.5"),
        bedrooms=2,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({}, "Field 'mode' is required."),
        ({"mode": "lease"}, "Field 'mode' must be either 'sale' or 'rent'."),
        ({"mode": "sale", "extra": 1}, "Unexpected field 'extra'."),
        ({"mode": "sale", "query": 42}, "Field 'query' must be a string."),
        ({"mode": "sale", "query": "x" * 201}, "Field 'query' must be at most 200 characters."),
        ({"mode": "sale", "locations": []}, "Field 'locations' must contain between 1 and 5 nonblank strings."),
        ({"mode": "sale", "locations": ["Centro", ""]}, "Field 'locations' must contain between 1 and 5 nonblank strings."),
        ({"mode": "sale", "propertyTypes": ["loft"]}, "Field 'propertyTypes' contains an unsupported value."),
        ({"mode": "sale", "minBedrooms": True}, "Field 'minBedrooms' must be an integer between 1 and 20."),
        ({"mode": "sale", "minBedrooms": 21}, "Field 'minBedrooms' must be an integer between 1 and 20."),
        ({"mode": "sale", "maxPrice": Decimal("5")}, "Field 'maxPrice' must be a positive integer."),
        ({"mode": "sale", "maxPrice": 0}, "Field 'maxPrice' must be a positive integer."),
    ],
)
async def test_executor_rejects_invalid_catalog_arguments(arguments: dict, message: str) -> None:
    """Rejecting one malformed field prevents invalid filters reaching the repository."""
    executor = SearchPropertiesExecutor(RecordingRepository([]))

    result = await executor.run(arguments)

    assert result == {"error": "invalid_arguments", "message": message}


@pytest.mark.asyncio
async def test_executor_normalizes_filters_and_serializes_only_public_fields() -> None:
    """The executor must not leak source fields or Decimal values into the tool result."""
    repository = RecordingRepository([_property()], has_more=True)
    executor = SearchPropertiesExecutor(repository)

    result = await executor.run(
        {
            "mode": "sale",
            "query": "Sunny",
            "locations": ["Belo Horizonte"],
            "propertyTypes": ["apartamento"],
            "minBedrooms": 2,
            "maxPrice": 500_000,
        }
    )

    assert repository.filters is not None
    assert repository.filters.locations == ("Belo Horizonte",)
    assert repository.filters.property_types == ("apartamento",)
    assert repository.filters.max_price_brl == 500_000
    assert set(result) == {"results", "has_more", "total_shown"}
    assert result["has_more"] is True
    assert result["total_shown"] == 1
    assert result["results"] == [
        {
            "id": "source:1",
            "title": "Sunny apartment",
            "price_brl": 261125,
            "city": "Belo Horizonte",
            "neighborhood": "Centro",
            "property_type": "apartamento",
            "area_m2": 70.5,
            "bedrooms": 2,
        }
    ]


@pytest.mark.asyncio
async def test_executor_returns_none_for_an_unpriced_property() -> None:
    """A stored zero price is an unknown value, not a free property."""
    executor = SearchPropertiesExecutor(RecordingRepository([_property(price_centavos=0)]))

    result = await executor.run({"mode": "rent"})

    assert result["results"][0]["price_brl"] is None


@pytest.mark.asyncio
async def test_executor_floors_price_to_integer_brl() -> None:
    """Centavos are intentionally floored when exposing the BRL integer field."""
    executor = SearchPropertiesExecutor(RecordingRepository([_property(price_centavos=10_251)]))

    result = await executor.run({"mode": "sale"})

    price = result["results"][0]["price_brl"]
    assert price == 102
    assert type(price) is int


@pytest.mark.asyncio
async def test_executor_contains_repository_failures() -> None:
    """A database failure becomes a recoverable tool result instead of ending SSE."""
    executor = SearchPropertiesExecutor(UnavailableRepository())

    result = await executor.run({"mode": "rent"})

    assert result == {
        "error": "catalog_unavailable",
        "message": "Property catalog is temporarily unavailable.",
    }
