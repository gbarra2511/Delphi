"""Tipos de domínio independentes da infraestrutura do catálogo."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

__all__ = [
    "CatalogRow",
    "ImportReport",
    "ParsedCatalog",
    "PropertyDetail",
    "PropertyMedia",
    "PropertyResult",
    "SearchFilters",
]

_PURPOSES = frozenset({"sale", "rent"})
_PROPERTY_TYPES = frozenset({"apartamento", "casa", "cobertura", "outro"})


def _validate_number(name: str, value: int | float | Decimal | None) -> None:
    if value is None:
        return
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a finite non-negative number.")
    try:
        decimal = Decimal(str(value))
    except Exception as exc:
        raise ValueError(f"{name} must be a finite non-negative number.") from exc
    if not decimal.is_finite() or decimal < 0:
        raise ValueError(f"{name} must be a finite non-negative number.")


def _validate_integer(name: str, value: int | None) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer.")


@dataclass(frozen=True)
class SearchFilters:
    """Filtros normalizados do contrato rico de busca da Arena.

    Valores monetários são expressos em reais e convertidos em centavos apenas
    na fronteira SQL. ``limit`` é deliberadamente limitado a 20 para uma tool
    call não despejar o catálogo inteiro no contexto do modelo.
    """

    purpose: str
    query: str | None = None
    city: str | None = None
    state: str | None = None
    neighborhood: str | None = None
    property_type: str | None = None
    price_brl: int | float | Decimal | None = None
    min_price_brl: int | float | Decimal | None = None
    max_price_brl: int | float | Decimal | None = None
    bedrooms: int | None = None
    min_bedrooms: int | None = None
    max_bedrooms: int | None = None
    bathrooms: int | None = None
    min_bathrooms: int | None = None
    max_bathrooms: int | None = None
    parking_spaces: int | None = None
    min_parking_spaces: int | None = None
    max_parking_spaces: int | None = None
    area_m2: int | float | Decimal | None = None
    min_area_m2: int | float | Decimal | None = None
    max_area_m2: int | float | Decimal | None = None
    limit: int = 5
    prefer_with_media: bool = True

    def __post_init__(self) -> None:
        if self.purpose not in _PURPOSES:
            raise ValueError("Purpose must be either 'sale' or 'rent'.")
        for name in ("query", "city", "state", "neighborhood"):
            value = getattr(self, name)
            if value is not None and not value.strip():
                raise ValueError(f"{name} must not be blank.")
        if self.property_type is not None and self.property_type not in _PROPERTY_TYPES:
            raise ValueError("Property type is unsupported.")
        for name in (
            "price_brl", "min_price_brl", "max_price_brl",
            "area_m2", "min_area_m2", "max_area_m2",
        ):
            _validate_number(name, getattr(self, name))
        for name in (
            "bedrooms", "min_bedrooms", "max_bedrooms",
            "bathrooms", "min_bathrooms", "max_bathrooms",
            "parking_spaces", "min_parking_spaces", "max_parking_spaces",
        ):
            _validate_integer(name, getattr(self, name))
        if isinstance(self.limit, bool) or not isinstance(self.limit, int) or not 1 <= self.limit <= 20:
            raise ValueError("Limit must be between 1 and 20.")
        for minimum, maximum in (
            (self.min_price_brl, self.max_price_brl),
            (self.min_bedrooms, self.max_bedrooms),
            (self.min_bathrooms, self.max_bathrooms),
            (self.min_parking_spaces, self.max_parking_spaces),
            (self.min_area_m2, self.max_area_m2),
        ):
            if minimum is not None and maximum is not None and Decimal(str(minimum)) > Decimal(str(maximum)):
                raise ValueError("Minimum filters cannot be greater than maximum filters.")


@dataclass(frozen=True)
class PropertyMedia:
    order: int
    media_type: str
    category: str
    asset_sha256: str


@dataclass(frozen=True)
class PropertyResult:
    merge_key: str
    title: str
    purpose: str
    price_centavos: int
    city: str
    state: str
    neighborhood: str
    property_type: str
    area_m2: Decimal | None
    bedrooms: int | None
    bathrooms: int | None
    parking_spaces: int | None
    has_media: bool = False
    media_count: int = 0


@dataclass(frozen=True)
class PropertyDetail:
    merge_key: str
    title: str
    purpose: str
    property_type: str
    price_centavos: int
    area_m2: Decimal | None
    bedrooms: int | None
    bathrooms: int | None
    suites: int | None
    parking_spaces: int | None
    condo_fee_centavos: int
    iptu_centavos: int
    city: str
    state: str
    neighborhood: str
    description: str | None
    url: str | None
    accepts_pets: bool | None
    accepts_fgts: bool | None
    media: tuple[PropertyMedia, ...] = ()

    @property
    def transaction_type(self) -> str:
        """Alias para consumidores trazidos da branch anterior."""
        return self.purpose


@dataclass(frozen=True)
class CatalogRow:
    merge_key: str
    purpose: str
    property_type: str
    price_centavos: int
    city: str
    state: str
    neighborhood: str
    title: str
    quality_score: Decimal
    url: str | None = None
    area_m2: Decimal | None = None
    bedrooms: int | None = None
    bathrooms: int | None = None
    suites: int | None = None
    parking_spaces: int | None = None
    condo_fee_centavos: int = 0
    iptu_centavos: int = 0
    description: str | None = None
    accepts_pets: bool | None = None
    accepts_fgts: bool | None = None
    warnings: tuple[str, ...] = field(default_factory=tuple)

    @property
    def transaction_type(self) -> str:
        return self.purpose


@dataclass(frozen=True)
class ParsedCatalog:
    rows: tuple[CatalogRow, ...]
    csv_hash: str
    source_date_min: date
    source_date_max: date
    warnings: tuple[str, ...] = field(default_factory=tuple)
    rejected_count: int = 0
    sanity_rejected_count: int = 0
    condo_sanitized_count: int = 0
    description_null_count: int = 0
    url_null_count: int = 0
    location_corrected_count: int = 0
    city_corrected_count: int = 0
    state_corrected_count: int = 0
    neighborhood_corrected_count: int = 0


@dataclass(frozen=True)
class ImportReport:
    snapshot_id: int
    accepted_count: int
    rejected_count: int
    csv_hash: str
    source_date_min: date
    source_date_max: date
    condo_sanitized_count: int = 0
    description_null_count: int = 0
    url_null_count: int = 0
    location_corrected_count: int = 0
    city_corrected_count: int = 0
    state_corrected_count: int = 0
    neighborhood_corrected_count: int = 0
