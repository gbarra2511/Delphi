"""Asynchronous dispatch for tools that require application services."""

from __future__ import annotations

from typing import Protocol

from delphi_app.tools.registry import ToolRegistry

__all__ = ["ToolExecutionRouter"]


_CATALOG_UNAVAILABLE = {
    "error": "catalog_unavailable",
    "message": "Property catalog is temporarily unavailable.",
}


class CatalogExecutor(Protocol):
    """The minimal asynchronous boundary required by catalog-backed tools."""

    async def run(self, arguments: dict) -> dict:
        """Execute validated catalog work and return a tool payload."""
        ...


class ToolExecutionRouter:
    """Route catalog-dependent definitions without embedding client tool names."""

    def __init__(
        self,
        registry: ToolRegistry,
        *,
        catalog_executor: CatalogExecutor | None = None,
        catalog_executors: dict[str, CatalogExecutor] | None = None,
    ) -> None:
        self._registry = registry
        self._catalog_executors = dict(catalog_executors or {})
        if catalog_executor is not None:
            self._catalog_executors.setdefault("default", catalog_executor)

    async def execute(self, name: str, arguments: dict) -> dict | str:
        """Execute a declared tool and contain all dispatch-time failures."""
        try:
            definition = self._registry.get(name)
        except KeyError:
            return {"error": "unknown_tool", "message": "Tool is not registered."}

        if definition.requires_catalog:
            operation = definition.catalog_operation or "default"
            executor = self._catalog_executors.get(operation)
            if executor is None:
                return dict(_CATALOG_UNAVAILABLE)
            try:
                return await executor.run(arguments)
            except Exception:
                return dict(_CATALOG_UNAVAILABLE)

        try:
            return self._registry.execute(name, arguments)
        except ValueError:
            return {"error": "tool_execution_failed", "message": "Tool execution failed."}
        except Exception:
            return {"error": "tool_execution_failed", "message": "Tool execution failed."}
