"""Structural boundary for a property catalog repository."""

from __future__ import annotations

from typing import Protocol

from delphi_app.store.catalog.models import PropertyDetail, PropertyResult, SearchFilters

__all__ = ["CatalogRepository"]


class CatalogRepository(Protocol):
    async def search(self, filters: SearchFilters) -> tuple[list[PropertyResult], bool]:
        """Return up to three results and state whether another result exists."""
        ...

    async def get_by_ids(self, ids: list[str]) -> dict[str, PropertyDetail | None]:
        """Return every requested ID, using ``None`` for missing active rows."""
        ...
