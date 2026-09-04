"""Fronteira estrutural do repositório de catálogo."""

from __future__ import annotations

from typing import Protocol

from delphi_app.store.catalog.models import PropertyDetail, PropertyResult, SearchFilters

__all__ = ["CatalogRepository"]


class CatalogRepository(Protocol):
    async def search(self, filters: SearchFilters) -> tuple[list[PropertyResult], bool]: ...

    async def get_by_ids(self, ids: list[str]) -> dict[str, PropertyDetail | None]: ...
