"""Pure contracts for the property catalog.

This package knows neither HTTP, pools, nor Psycopg. CSV input is validated
before a PostgreSQL implementation can open a transaction.
"""

from delphi_app.store.catalog.importer import parse_csv, price_to_centavos
from delphi_app.store.catalog.models import (
    CatalogRow,
    ImportReport,
    ParsedCatalog,
    PropertyDetail,
    PropertyResult,
    SearchFilters,
)
from delphi_app.store.catalog.protocol import CatalogRepository

__all__ = [
    "CatalogRepository",
    "CatalogRow",
    "ImportReport",
    "ParsedCatalog",
    "PropertyDetail",
    "PropertyResult",
    "SearchFilters",
    "parse_csv",
    "price_to_centavos",
]
