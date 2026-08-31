"""Public contract for the catalog detail tool executor."""

from __future__ import annotations

from decimal import Decimal

import pytest

from delphi_app.store.catalog.models import PropertyDetail
from delphi_app.tools.get_property_details import GetPropertyDetailsExecutor


def _detail() -> PropertyDetail:
    return PropertyDetail(
        merge_key="source:1",
        title="Apartment",
        transaction_type="sale",
        property_type="apartamento",
        price_centavos=26_112_500,
        area_m2=Decimal("71.5"),
        bedrooms=2,
        bathrooms=2,
        suites=1,
        parking_spaces=1,
        condo_fee_centavos=41_000,
        iptu_centavos=0,
        city="Belo Horizonte",
        state="MG",
        neighborhood="Centro",
        description="Description",
        url="https://example.test/1",
        accepts_pets=None,
        accepts_fgts=None,
    )


class _Repository:
    def __init__(self) -> None:
        self.requested_ids: list[str] | None = None

    async def get_by_ids(self, ids: list[str]) -> dict[str, PropertyDetail | None]:
        self.requested_ids = ids
        return {identifier: _detail() if identifier == "source:1" else None for identifier in ids}


class _UnavailableRepository:
    async def get_by_ids(self, ids: list[str]) -> dict[str, PropertyDetail | None]:
        raise RuntimeError("database connection was lost")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({}, "Field 'propertiesIds' is required."),
        ({"propertiesIds": []}, "Field 'propertiesIds' must be a non-empty list of strings."),
        ({"propertiesIds": [1]}, "All items in 'propertiesIds' must be strings."),
        ({"propertiesIds": [" "]}, "ID at index 0 must not be blank."),
        ({"propertiesIds": ["x" * 201]}, "ID at index 0 exceeds maximum length of 200 characters."),
        ({"propertiesIds": ["source:1"], "extra": True}, "Unexpected field 'extra'."),
    ],
)
async def test_executor_rejects_malformed_detail_arguments(arguments: dict, message: str) -> None:
    """Invalid protocol input must never reach the repository."""
    result = await GetPropertyDetailsExecutor(_Repository()).run(arguments)

    assert result == {"error": "invalid_arguments", "message": message}


@pytest.mark.asyncio
async def test_executor_limits_lookup_to_first_ten_valid_ids() -> None:
    """The tool cap prevents a client from turning one call into an unbounded lookup."""
    repository = _Repository()
    result = await GetPropertyDetailsExecutor(repository).run(
        {"propertiesIds": [f"source:{number}" for number in range(11)]}
    )

    assert repository.requested_ids == [f"source:{number}" for number in range(10)]
    assert set(result["properties"]) == set(repository.requested_ids)


@pytest.mark.asyncio
async def test_executor_serializes_complete_detail_and_missing_id() -> None:
    """Zero stored money means unavailable, while a missing listing stays a map key with null."""
    result = await GetPropertyDetailsExecutor(_Repository()).run(
        {"propertiesIds": ["source:1", "missing:2"]}
    )

    detail = result["properties"]["source:1"]
    assert detail == {
        "id": "source:1",
        "title": "Apartment",
        "transaction_type": "sale",
        "property_type": "apartamento",
        "price_brl": 261_125,
        "area_m2": 71.5,
        "bedrooms": 2,
        "bathrooms": 2,
        "suites": 1,
        "parking_spaces": 1,
        "condo_fee_brl": 410,
        "iptu_brl": None,
        "city": "Belo Horizonte",
        "state": "MG",
        "neighborhood": "Centro",
        "description": "Description",
        "url": "https://example.test/1",
        "accepts_pets": None,
        "accepts_fgts": None,
    }
    assert result["properties"]["missing:2"] is None


@pytest.mark.asyncio
async def test_executor_contains_repository_failure() -> None:
    """A failed detail read is recoverable tool output, not an SSE stream failure."""
    result = await GetPropertyDetailsExecutor(_UnavailableRepository()).run(
        {"propertiesIds": ["source:1"]}
    )

    assert result == {
        "error": "catalog_unavailable",
        "message": "Property catalog is temporarily unavailable.",
    }
