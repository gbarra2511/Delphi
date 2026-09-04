import asyncio

import pytest

from delphi_app.tools.execution import ToolExecutionRouter
from delphi_app.tools.registry import ToolDefinition, ToolRegistry


def _registry(*, catalog: bool = False) -> ToolRegistry:
    return ToolRegistry(
        _tools={
            "catalog_search": ToolDefinition(
                name="catalog_search",
                description="Searches an available catalog.",
                parameters={"type": "object", "properties": {}},
                mock_result={},
                requires_catalog=catalog,
            ),
            "legacy_search": ToolDefinition(
                name="legacy_search",
                description="Legacy test tool.",
                parameters={"type": "object", "properties": {}},
                mock_result={"legacy": True},
            ),
        },
        _enabled={"catalog_search": True, "legacy_search": True},
    )


class AwaitingCatalogExecutor:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    async def run(self, arguments: dict) -> dict:
        await asyncio.sleep(0)
        self.calls.append(arguments)
        return {"results": [], "has_more": False, "total_shown": 0}


class AwaitingDetailsExecutor:
    async def run(self, arguments: dict) -> dict:
        return {"properties": {identifier: None for identifier in arguments["propertiesIds"]}}


@pytest.mark.asyncio
async def test_router_reports_unknown_tools_without_calling_the_registry_mock() -> None:
    """A hallucinated name must be a structured error, not a legacy mock response."""
    router = ToolExecutionRouter(_registry())

    result = await router.execute("invented_tool", {})

    assert result == {"error": "unknown_tool", "message": "Tool is not registered."}


@pytest.mark.asyncio
async def test_router_keeps_legacy_tool_execution_on_the_registry_path() -> None:
    """Adding catalog dispatch must not alter results from existing non-catalog tools."""
    router = ToolExecutionRouter(_registry())

    result = await router.execute("legacy_search", {"ignored": True})

    assert result == {"legacy": True}


@pytest.mark.asyncio
async def test_router_refuses_a_tool_disabled_after_schema_snapshot() -> None:
    """A stale or hallucinated call must not bypass the UI toggle."""
    registry = _registry()
    registry.set_enabled("legacy_search", False)

    result = await ToolExecutionRouter(registry).execute("legacy_search", {})

    assert result == {"error": "tool_disabled", "message": "Tool is disabled."}


@pytest.mark.asyncio
async def test_router_returns_unavailable_when_the_catalog_executor_is_not_composed() -> None:
    """A declared catalog tool cannot silently fall back to a mock response."""
    router = ToolExecutionRouter(_registry(catalog=True))

    result = await router.execute("catalog_search", {"mode": "sale"})

    assert result == {
        "error": "catalog_unavailable",
        "message": "Property catalog is temporarily unavailable.",
    }


@pytest.mark.asyncio
async def test_router_awaits_the_catalog_executor_for_catalog_definitions() -> None:
    """Catalog tools must await real asynchronous I/O before yielding an SSE result."""
    executor = AwaitingCatalogExecutor()
    router = ToolExecutionRouter(_registry(catalog=True), catalog_executor=executor)

    result = await router.execute("catalog_search", {"mode": "sale"})

    assert executor.calls == [{"mode": "sale"}]
    assert result == {"results": [], "has_more": False, "total_shown": 0}


@pytest.mark.asyncio
async def test_router_uses_declared_catalog_operation_for_a_second_executor() -> None:
    """Dispatching by customer tool name would leak a profile contract into source code."""
    registry = ToolRegistry(
        _tools={
            "profile_detail_tool": ToolDefinition(
                name="profile_detail_tool",
                description="Resolves property details.",
                parameters={"type": "object", "properties": {}},
                mock_result={},
                requires_catalog=True,
                catalog_operation="details",
            )
        },
        _enabled={"profile_detail_tool": True},
    )

    result = await ToolExecutionRouter(
        registry,
        catalog_executors={"details": AwaitingDetailsExecutor()},
    ).execute("profile_detail_tool", {"propertiesIds": ["source:1"]})

    assert result == {"properties": {"source:1": None}}
