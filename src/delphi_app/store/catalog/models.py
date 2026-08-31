"""Infrastructure-independent domain types for the property catalog."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

__all__ = [
    "CatalogRow",
    "ImportReport",
    "ParsedCatalog",
    "PropertyDetail",
    "PropertyResult",
    "SearchFilters",
]

_MODES = frozenset({"sale", "rent"})
_PROPERTY_TYPES = frozenset({"apartamento", "casa", "cobertura", "outro"})


@dataclass(frozen=True)
class SearchFilters:
    """Normalized filters that a repository can translate into a query.

    ``max_price_brl`` is a whole-BRL amount; storage/query code converts it to
    centavos only at its persistence boundary.
    """

    mode: str
    query: str | None = None
    locations: tuple[str, ...] = ()
    property_types: tuple[str, ...] = ()
    min_bedrooms: int | None = None
    max_price_brl: int | None = None

    def __post_init__(self) -> None:
        if self.mode not in _MODES:
            raise ValueError("Mode must be either 'sale' or 'rent'.")
        if any(not value.strip() for value in self.locations):
            raise ValueError("Locations must not contain blank values.")
        invalid_types = set(self.property_types) - _PROPERTY_TYPES
        if invalid_types:
            raise ValueError("Property types contain an unsupported value.")
        if self.min_bedrooms is not None and not 1 <= self.min_bedrooms <= 20:
            raise ValueError("Minimum bedrooms must be between 1 and 20.")
        if self.max_price_brl is not None:
            if type(self.max_price_brl) is not int or self.max_price_brl <= 0:
                raise ValueError("Maximum price must be a positive integer.")


@dataclass(frozen=True)
class PropertyResult:
    """Public search row with the stable source identity used by clients."""

    merge_key: str
    title: str
    price_centavos: int
    city: str
    neighborhood: str
    property_type: str
    area_m2: Decimal | None
    bedrooms: int | None


@dataclass(frozen=True)
class PropertyDetail:
    """Complete active-catalog record returned only after a lookup by ID."""

    merge_key: str
    title: str
    transaction_type: str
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


@dataclass(frozen=True)
class CatalogRow:
    """An accepted CSV row, already safe for later persistence."""

    merge_key: str
    transaction_type: str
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


@dataclass(frozen=True)
class ParsedCatalog:
    """Validated catalog input ready for one later atomic import."""

    rows: tuple[CatalogRow, ...]
    csv_hash: str
    source_date_min: date
    source_date_max: date
    warnings: tuple[str, ...] = field(default_factory=tuple)
    rejected_count: int = 0
    condo_sanitized_count: int = 0
    description_null_count: int = 0
    url_null_count: int = 0


@dataclass(frozen=True)
class ImportReport:
    """Immutable summary returned to the CLI after importing a snapshot."""

    snapshot_id: int
    accepted_count: int
    rejected_count: int
    csv_hash: str
    source_date_min: date
    source_date_max: date
    condo_sanitized_count: int = 0
    description_null_count: int = 0
    url_null_count: int = 0
