"""Despacho assincrono de ferramentas que dependem de servicos da aplicacao."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

from delphi_app.tools.registry import ToolRegistry

__all__ = ["ToolExecutionContext", "ToolExecutionRouter", "ToolPolicy"]

logger = logging.getLogger(__name__)

_CATALOG_UNAVAILABLE = {
    "error": "catalog_unavailable",
    "message": "Property catalog is temporarily unavailable.",
}


class CatalogExecutor(Protocol):
    async def run(self, arguments: dict) -> dict: ...


class SideEffectExecutor(Protocol):
    async def run(self, arguments: dict, context: "ToolExecutionContext") -> dict: ...


@dataclass(frozen=True)
class ToolPolicy:
    """Autoridade de escrita decidida antes de qualquer modelo gerar."""

    write_mode: str = "dry_run"
    writer: str | None = None

    def __post_init__(self) -> None:
        if self.write_mode not in {"dry_run", "confirm", "automatic"}:
            raise ValueError("write_mode must be dry_run, confirm, or automatic.")
        if self.write_mode != "dry_run" and not self.writer:
            raise ValueError("A writer is required outside dry-run mode.")


@dataclass
class ToolExecutionContext:
    """Estado por modelo e turno; nunca entra no schema visto pelo modelo."""

    model_key: str
    turn_id: str
    policy: ToolPolicy
    lead_context_id: str
    user_messages: tuple[str, ...] = ()
    allowed_property_ids: frozenset[str] = frozenset()
    write_claimed: bool = False
    claimed_status: str | None = None


class ToolExecutionRouter:
    """Resolve a operacao declarada sem acoplar nomes publicos a infraestrutura."""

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
        user_messages: list[str] | None = None,
    ) -> dict | str:
        """Executa uma capacidade e converte falhas em payloads de ferramenta."""
        try:
            definition = self._registry.get(name)
        except KeyError:
            return {"error": "unknown_tool", "message": "Tool is not registered."}

        if not self._registry.is_enabled(name):
            return {"error": "tool_disabled", "message": "Tool is disabled."}

        if definition.side_effect == "write" or definition.requires_catalog:
            validated_arguments = arguments
            if definition.requires_catalog and definition.catalog_operation == "search":
                from delphi_app.tools.search_normalization import (
                    normalize_search_arguments,
                )

                validated_arguments = normalize_search_arguments(arguments)
            try:
                refused = self._registry.validate_call(
                    name,
                    validated_arguments,
                    user_messages=user_messages,
                )
            except Exception:  # noqa: BLE001 - guard tambem e fronteira de entrada
                logger.exception("Tool guard failed: %s", name)
                return {
                    "error": "tool_execution_failed",
                    "message": "Tool validation failed.",
                }
            if refused is not None:
                return refused

        if definition.side_effect == "write":
            operation = definition.executable_operation or name
            executor = self._side_effect_executors.get(operation)
            if executor is None:
                return {
                    "error": "tool_unavailable",
                    "message": "The executable tool is not available.",
                }
            safe_context = context or ToolExecutionContext(
                model_key="unknown",
                turn_id="legacy",
                policy=ToolPolicy(),
                lead_context_id="legacy",
            )
            try:
                return await executor.run(arguments, safe_context)
            except Exception:  # noqa: BLE001 - fronteira de capability
                logger.exception("Side-effect tool operation failed: %s", operation)
                return {
                    "error": "tool_execution_failed",
                    "message": "Tool execution failed.",
                }

        if definition.requires_catalog:
            operation = definition.catalog_operation or definition.operation or "default"
            executor = self._catalog_executors.get(operation)
            if executor is None:
                return dict(_CATALOG_UNAVAILABLE)
            try:
                executable_arguments = arguments
                if operation == "search":
                    from delphi_app.tools.search_normalization import (
                        normalize_search_arguments,
                    )

                    executable_arguments = normalize_search_arguments(arguments)
                return await executor.run(executable_arguments)
            except Exception:  # noqa: BLE001 - fronteira de capability
                logger.exception("Catalog tool operation failed: %s", operation)
                return dict(_CATALOG_UNAVAILABLE)

        try:
            return self._registry.execute(
                name,
                arguments,
                user_messages=user_messages,
            )
        except Exception:  # noqa: BLE001 - o stream deve continuar
            logger.exception("Tool execution failed: %s", name)
            return {
                "error": "tool_execution_failed",
                "message": "Tool execution failed.",
            }
