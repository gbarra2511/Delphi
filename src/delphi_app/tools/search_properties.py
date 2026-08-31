"""Validation and public-result serialization for catalog search tools."""

from __future__ import annotations

from decimal import Decimal

from delphi_app.store.catalog.models import PropertyResult, SearchFilters
from delphi_app.store.catalog.protocol import CatalogRepository

__all__ = ["SearchPropertiesExecutor"]


_ALLOWED_FIELDS = frozenset(
    {"mode", "query", "locations", "propertyTypes", "minBedrooms", "maxPrice"}
)
_PROPERTY_TYPES = frozenset({"apartamento", "casa", "cobertura", "outro"})
_CATALOG_UNAVAILABLE = {
    "error": "catalog_unavailable",
    "message": "Property catalog is temporarily unavailable.",
}


class SearchPropertiesExecutor:
    """Validate catalog-search arguments and serialize safe public results."""

    def __init__(self, repository: CatalogRepository) -> None:
        self._repository = repository

    async def run(self, arguments: dict) -> dict:
        """Return a tool payload without allowing repository failures to escape."""
        filters, error = self._validate(arguments)
        if error is not None:
            return error

        try:
            rows, has_more = await self._repository.search(filters)
        except Exception:
            return dict(_CATALOG_UNAVAILABLE)

        results = [self._serialize_row(row) for row in rows]
        return {
            "results": results,
            "has_more": has_more,
            "total_shown": len(results),
        }

    @staticmethod
    def _validate(arguments: dict) -> tuple[SearchFilters | None, dict | None]:
        if type(arguments) is not dict:
            return None, _invalid("Arguments must be an object.")

        unexpected = set(arguments) - _ALLOWED_FIELDS
        if unexpected:
            field = sorted(unexpected)[0]
            return None, _invalid(f"Unexpected field '{field}'.")

        if "mode" not in arguments:
            return None, _invalid("Field 'mode' is required.")
        mode = arguments["mode"]
        if type(mode) is not str or mode not in {"sale", "rent"}:
            return None, _invalid("Field 'mode' must be either 'sale' or 'rent'.")

        query = arguments.get("query")
        if query is not None:
            if type(query) is not str:
                return None, _invalid("Field 'query' must be a string.")
            if len(query) > 200:
                return None, _invalid("Field 'query' must be at most 200 characters.")

        locations, error = _validate_locations(arguments.get("locations"))
        if error is not None:
            return None, error

        property_types, error = _validate_property_types(arguments.get("propertyTypes"))
        if error is not None:
            return None, error

        min_bedrooms = arguments.get("minBedrooms")
        if min_bedrooms is not None and (
            type(min_bedrooms) is not int or not 1 <= min_bedrooms <= 20
        ):
            return None, _invalid("Field 'minBedrooms' must be an integer between 1 and 20.")

        max_price = arguments.get("maxPrice")
        if max_price is not None and (type(max_price) is not int or max_price <= 0):
            return None, _invalid("Field 'maxPrice' must be a positive integer.")

        return (
            SearchFilters(
                mode=mode,
                query=query,
                locations=locations,
                property_types=property_types,
                min_bedrooms=min_bedrooms,
                max_price_brl=max_price,
            ),
            None,
        )

    @staticmethod
    def _serialize_row(row: PropertyResult) -> dict:
        return {
            "id": row.merge_key,
            "title": row.title,
            "price_brl": row.price_centavos // 100 if row.price_centavos else None,
            "city": row.city,
            "neighborhood": row.neighborhood,
            "property_type": row.property_type,
            "area_m2": _json_number(row.area_m2),
            "bedrooms": row.bedrooms,
        }


def _validate_locations(value: object) -> tuple[tuple[str, ...], dict | None]:
    if value is None:
        return (), None
    if (
        type(value) is not list
        or not 1 <= len(value) <= 5
        or any(type(item) is not str or not item.strip() for item in value)
    ):
        return (), _invalid("Field 'locations' must contain between 1 and 5 nonblank strings.")
    return tuple(value), None


def _validate_property_types(value: object) -> tuple[tuple[str, ...], dict | None]:
    if value is None:
        return (), None
    if type(value) is not list or not 1 <= len(value) <= 4:
        return (), _invalid("Field 'propertyTypes' must contain between 1 and 4 property types.")
    if any(type(item) is not str or item not in _PROPERTY_TYPES for item in value):
        return (), _invalid("Field 'propertyTypes' contains an unsupported value.")
    return tuple(value), None


def _invalid(message: str) -> dict:
    return {"error": "invalid_arguments", "message": message}


def _json_number(value: Decimal | None) -> float | None:
    return None if value is None else float(value)
