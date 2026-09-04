"""Asynchronous dispatch for tools that require application services."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

from delphi_app.tools.registry import ToolRegistry

__all__ = ["ToolExecutionContext", "ToolExecutionRouter", "ToolPolicy"]


_CATALOG_UNAVAILABLE = {
    "error": "catalog_unavailable",
    "message": "Property catalog is temporarily unavailable.",
}
logger = logging.getLogger(__name__)


class CatalogExecutor(Protocol):
    """The minimal asynchronous boundary required by catalog-backed tools."""

    async def run(self, arguments: dict) -> dict:
        """Execute validated catalog work and return a tool payload."""
        ...


class SideEffectExecutor(Protocol):
    """A contextual executor for a declared persistent operation."""

    async def run(self, arguments: dict, context: "ToolExecutionContext") -> dict:
        ...


@dataclass(frozen=True)
class ToolPolicy:
    """Write authority selected before a model starts generating."""

    write_mode: str = "dry_run"
    writer: str | None = None

    def __post_init__(self) -> None:
        if self.write_mode not in {"dry_run", "confirm", "automatic"}:
            raise ValueError("write_mode must be dry_run, confirm, or automatic.")
        if self.write_mode != "dry_run" and not self.writer:
            raise ValueError("A writer is required outside dry-run mode.")


@dataclass
class ToolExecutionContext:
    """Per-model state for one turn; never serialized into the model schema."""

    model_key: str
    turn_id: str
    policy: ToolPolicy
    lead_context_id: str
    write_claimed: bool = False
    claimed_status: str | None = None


class ToolExecutionRouter:
    """Route catalog-dependent definitions without embedding client tool names."""

    def __init__(
        self,
        registry: ToolRegistry,
        *,
        catalog_executor: CatalogExecutor | None = None,
        catalog_executors: dict[str, CatalogExecutor] | None = None,
        side_effect_executors: dict[str, SideEffectExecutor] | None = None,
    ) -> None:
        self._registry = registry
        self._catalog_executors = dict(catalog_executors or {})
        if catalog_executor is not None:
            self._catalog_executors.setdefault("default", catalog_executor)
        self._side_effect_executors = dict(side_effect_executors or {})

    async def execute(
        self,
        name: str,
        arguments: dict,
        *,
        context: ToolExecutionContext | None = None,
    ) -> dict | str:
        """Execute a declared tool and contain all dispatch-time failures."""
        try:
            definition = self._registry.get(name)
        except KeyError:
            return {"error": "unknown_tool", "message": "Tool is not registered."}

        if not self._registry.is_enabled(name):
            return {"error": "tool_disabled", "message": "Tool is disabled."}

        if definition.side_effect == "write":
            operation = definition.executable_operation or name
            executor = self._side_effect_executors.get(operation)
            if executor is None:
                return {
                    "error": "tool_unavailable",
                    "message": "The executable tool is not available.",
                }
            # Chamador antigo sem politica nunca recebe autoridade implicita.
            contexto = context or ToolExecutionContext(
                model_key="unknown",
                turn_id="legacy",
                policy=ToolPolicy(),
                lead_context_id="legacy",
            )
            try:
                return await executor.run(arguments, contexto)
            except Exception:  # noqa: BLE001 - capability boundary
                logger.exception("Side-effect tool operation failed: %s", operation)
                return {
                    "error": "tool_execution_failed",
                    "message": "Tool execution failed.",
                }

        if definition.requires_catalog:
            operation = definition.catalog_operation or "default"
            executor = self._catalog_executors.get(operation)
            if executor is None:
                return dict(_CATALOG_UNAVAILABLE)
            try:
                return await executor.run(arguments)
            except Exception:  # noqa: BLE001 - capability boundary
                logger.exception("Catalog tool operation failed: %s", operation)
                return dict(_CATALOG_UNAVAILABLE)

        try:
            return self._registry.execute(name, arguments)
        except ValueError:
            logger.exception("Tool validation failed: %s", name)
            return {"error": "tool_execution_failed", "message": "Tool execution failed."}
        except Exception:  # noqa: BLE001 - capability boundary
            logger.exception("Tool execution failed: %s", name)
            return {"error": "tool_execution_failed", "message": "Tool execution failed."}
