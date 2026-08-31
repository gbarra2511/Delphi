"""Validation and public serialization for catalog property detail lookups."""

from __future__ import annotations

from decimal import Decimal

from delphi_app.store.catalog.models import PropertyDetail
from delphi_app.store.catalog.protocol import CatalogRepository

__all__ = ["GetPropertyDetailsExecutor"]

_CATALOG_UNAVAILABLE = {
    "error": "catalog_unavailable",
    "message": "Property catalog is temporarily unavailable.",
}


class GetPropertyDetailsExecutor:
    """Validate closed detail arguments and isolate persistence failures."""

    _MAX_IDS = 10
    _MAX_ID_LENGTH = 200

    def __init__(self, repository: CatalogRepository) -> None:
        self._repository = repository

    async def run(self, arguments: dict) -> dict:
        try:
            identifiers = self._validate(arguments)
        except ValueError as exc:
            return {"error": "invalid_arguments", "message": str(exc)}

        try:
            details = await self._repository.get_by_ids(identifiers)
        except Exception:
            return dict(_CATALOG_UNAVAILABLE)
        return {
            "properties": {
                identifier: self._serialize(detail) if detail is not None else None
                for identifier in identifiers
                for detail in [details.get(identifier)]
            }
        }

    def _validate(self, arguments: dict) -> list[str]:
        unexpected = set(arguments) - {"propertiesIds"}
        if unexpected:
            raise ValueError(f"Unexpected field '{sorted(unexpected)[0]}'.")
        if "propertiesIds" not in arguments:
            raise ValueError("Field 'propertiesIds' is required.")
        identifiers = arguments["propertiesIds"]
        if type(identifiers) is not list or not identifiers:
            raise ValueError("Field 'propertiesIds' must be a non-empty list of strings.")
        if not all(type(identifier) is str for identifier in identifiers):
            raise ValueError("All items in 'propertiesIds' must be strings.")
        for index, identifier in enumerate(identifiers):
            if len(identifier) > self._MAX_ID_LENGTH:
                raise ValueError(
                    f"ID at index {index} exceeds maximum length of {self._MAX_ID_LENGTH} characters."
                )
            if not identifier.strip():
                raise ValueError(f"ID at index {index} must not be blank.")
        return identifiers[: self._MAX_IDS]

    @staticmethod
    def _serialize(detail: PropertyDetail) -> dict:
        area_m2 = float(detail.area_m2) if isinstance(detail.area_m2, Decimal) else detail.area_m2
        return {
            "id": detail.merge_key,
            "title": detail.title,
            "transaction_type": detail.transaction_type,
            "property_type": detail.property_type,
            "price_brl": detail.price_centavos // 100 if detail.price_centavos else None,
            "area_m2": area_m2,
            "bedrooms": detail.bedrooms,
            "bathrooms": detail.bathrooms,
            "suites": detail.suites,
            "parking_spaces": detail.parking_spaces,
            "condo_fee_brl": (
                detail.condo_fee_centavos // 100 if detail.condo_fee_centavos else None
            ),
            "iptu_brl": detail.iptu_centavos // 100 if detail.iptu_centavos else None,
            "city": detail.city,
            "state": detail.state,
            "neighborhood": detail.neighborhood,
            "description": detail.description,
            "url": detail.url,
            "accepts_pets": detail.accepts_pets,
            "accepts_fgts": detail.accepts_fgts,
        }
