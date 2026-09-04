"""Executores das ferramentas imobiliarias sobre o catalogo persistido."""

from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal

from delphi_app.store.catalog.models import PropertyDetail, PropertyResult, SearchFilters

__all__ = ["PropertyDetailsExecutor", "PropertySearchExecutor"]


def _number(value: Decimal | int | float | None) -> int | float | None:
    if value is None:
        return None
    number = float(value)
    return int(number) if number.is_integer() else number


def _money(centavos: int | None) -> float | None:
    return None if centavos is None else centavos / 100


def _result(item: PropertyResult) -> dict:
    return {
        "property_id": item.merge_key,
        "id": item.merge_key,
        "title": item.title,
        "purpose": item.purpose,
        "property_type": item.property_type,
        "price_brl": _money(item.price_centavos),
        "area_m2": _number(item.area_m2),
        "bedrooms": item.bedrooms,
        "bathrooms": item.bathrooms,
        "parking_spaces": item.parking_spaces,
        "city": item.city,
        "state": item.state,
        "neighborhood": item.neighborhood,
        "availability_status": "not_verified",
        "has_images": item.has_media,
        "media_count": item.media_count,
    }


class PropertySearchExecutor:
    """Traduz o schema publico do modelo para filtros tipados do repositorio."""

    _ALIASES = {
        "price": "price_brl",
        "min_price": "min_price_brl",
        "max_price": "max_price_brl",
    }
    _FIELDS = frozenset(field.name for field in SearchFilters.__dataclass_fields__.values())

    def __init__(self, repository) -> None:
        self._repository = repository

    async def run(self, arguments: dict) -> dict:
        if not isinstance(arguments, dict):
            return {"error": "invalid_arguments", "message": "Search arguments must be an object."}
        normalized: dict = {}
        unknown: list[str] = []
        for key, value in arguments.items():
            target = self._ALIASES.get(key, key)
            if target not in self._FIELDS:
                unknown.append(key)
            else:
                normalized[target] = value
        if unknown:
            return {
                "error": "invalid_arguments",
                "message": "One or more search filters are unsupported.",
                "fields": sorted(unknown),
            }
        try:
            filters = SearchFilters(**normalized)
        except (TypeError, ValueError) as exc:
            return {"error": "invalid_arguments", "message": str(exc)}

        results, has_more = await self._repository.search(filters)
        properties = [_result(item) for item in results]
        applied = {
            key: (_number(value) if isinstance(value, Decimal) else value)
            for key, value in asdict(filters).items()
            if value is not None and key not in {"limit", "prefer_with_media"}
        }
        return {
            "total": len(properties),
            "returned": len(properties),
            "has_more": has_more,
            "limit": filters.limit,
            "sort": "media_and_quality",
            "filters_applied": applied,
            "properties": properties,
        }


def _detail(item: PropertyDetail) -> dict:
    return {
        "property_id": item.merge_key,
        "id": item.merge_key,
        "title": item.title,
        "purpose": item.purpose,
        "property_type": item.property_type,
        "price_brl": _money(item.price_centavos),
        "area_m2": _number(item.area_m2),
        "bedrooms": item.bedrooms,
        "bathrooms": item.bathrooms,
        "suites": item.suites,
        "parking_spaces": item.parking_spaces,
        "condo_fee_brl": _money(item.condo_fee_centavos),
        "iptu_brl": _money(item.iptu_centavos),
        "city": item.city,
        "state": item.state,
        "neighborhood": item.neighborhood,
        "description": item.description,
        "url": item.url,
        "accepts_pets": item.accepts_pets,
        "accepts_fgts": item.accepts_fgts,
        "availability_status": "not_verified",
        "has_images": bool(item.media),
        "media_count": len(item.media),
        # O frontend atual reconhece `medias` e `sha256`; manter o contrato aqui
        # evita que o texto do modelo precise carregar ou repetir URLs de fotos.
        "medias": [
            {
                "ordem": media.order,
                "type": media.media_type,
                "categoria": media.category,
                "sha256": media.asset_sha256,
                "property_id": item.merge_key,
            }
            for media in item.media
        ],
        "warnings": [
            "Price and availability are a historical catalog snapshot and must be confirmed with a human broker."
        ],
    }


class PropertyDetailsExecutor:
    def __init__(self, repository) -> None:
        self._repository = repository

    async def run(self, arguments: dict) -> dict:
        identifier = arguments.get("property_id") if isinstance(arguments, dict) else None
        if not isinstance(identifier, str) or not identifier.strip() or len(identifier) > 200:
            return {
                "error": "invalid_arguments",
                "message": "A valid property_id is required.",
            }
        identifier = identifier.strip()
        found = (await self._repository.get_by_ids([identifier])).get(identifier)
        if found is None:
            return {
                "error": "property_not_found",
                "message": "Property was not found in the active catalog snapshot.",
                "property_id": identifier,
            }
        return _detail(found)
