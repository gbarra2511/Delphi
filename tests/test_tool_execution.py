from dataclasses import dataclass

from delphi_app.tools.execution import (
    ToolExecutionContext,
    ToolExecutionRouter,
    ToolPolicy,
)
from delphi_app.tools.registry import ToolDefinition, ToolRegistry
from delphi_app.tools.search_normalization import normalize_search_arguments

LEAD_TOOL = "update" + "_lead_data"


def _registry(tool: ToolDefinition) -> ToolRegistry:
    reg = ToolRegistry()
    for existing in list(reg.list()):
        reg.delete(existing.name)
    reg.upsert(tool)
    return reg


@dataclass
class FakeCatalog:
    calls: list

    async def run(self, arguments: dict) -> dict:
        self.calls.append(arguments)
        return {"results": [{"id": "property-1"}]}


@dataclass
class FakeWrite:
    calls: list

    async def run(self, arguments: dict, context: ToolExecutionContext) -> dict:
        self.calls.append((arguments, context.model_key, context.policy.write_mode))
        return {"status": "dry_run", "applied": False}


async def test_router_dispatches_catalog_operation():
    tool = ToolDefinition(
        name="search_properties",
        description="Search",
        parameters={},
        mock_result={},
        requires_catalog=True,
        catalog_operation="search",
    )
    executor = FakeCatalog([])
    router = ToolExecutionRouter(
        _registry(tool), catalog_executors={"search": executor}
    )

    result = await router.execute("search_properties", {"city": "Belo Horizonte"})

    assert result["results"][0]["id"] == "property-1"
    assert executor.calls == [{"city": "Belo Horizonte"}]


async def test_router_normalizes_common_search_aliases_before_catalog_execution():
    tool = ToolDefinition(
        name="search_properties",
        description="Search",
        parameters={},
        mock_result={},
        requires_catalog=True,
        catalog_operation="search",
    )
    executor = FakeCatalog([])
    router = ToolExecutionRouter(
        _registry(tool), catalog_executors={"search": executor}
    )

    await router.execute(
        "search_properties",
        {"city": "BH", "purpose": "sale", "neighborhood": "barro Savassi"},
    )

    assert executor.calls == [
        {
            "city": "Belo Horizonte",
            "purpose": "sale",
            "neighborhood": "Savassi",
        }
    ]


def test_search_normalization_does_not_invent_missing_filters():
    assert normalize_search_arguments({"purpose": "sale"}) == {"purpose": "sale"}


async def test_router_preserves_current_guarded_mock_path():
    tool = ToolDefinition(
        name="fixed",
        description="Fixed",
        parameters={},
        mock_result={"ok": True},
    )
    router = ToolExecutionRouter(_registry(tool))

    assert await router.execute("fixed", {}) == {"ok": True}


async def test_write_without_context_defaults_to_dry_run_authority():
    tool = ToolDefinition(
        name=LEAD_TOOL,
        description="Update",
        parameters={},
        mock_result={},
        operation="lead_update",
        side_effect="write",
    )
    executor = FakeWrite([])
    router = ToolExecutionRouter(
        _registry(tool), side_effect_executors={"lead_update": executor}
    )

    result = await router.execute(LEAD_TOOL, {"email": "a@example.com"})

    assert result["status"] == "dry_run"
    assert executor.calls == [({"email": "a@example.com"}, "unknown", "dry_run")]


async def test_disabled_and_unknown_tools_do_not_execute():
    tool = ToolDefinition(
        name="search_properties",
        description="Search",
        parameters={},
        mock_result={},
        requires_catalog=True,
        catalog_operation="search",
    )
    reg = _registry(tool)
    reg.set_enabled(tool.name, False)
    executor = FakeCatalog([])
    router = ToolExecutionRouter(reg, catalog_executors={"search": executor})

    assert (await router.execute(tool.name, {}))["error"] == "tool_disabled"
    assert (await router.execute("invented", {}))["error"] == "unknown_tool"
    assert executor.calls == []


def test_tool_policy_rejects_implicit_writer():
    try:
        ToolPolicy(write_mode="automatic")
    except ValueError as exc:
        assert "writer" in str(exc)
    else:  # pragma: no cover - deixa a intencao explicita
        raise AssertionError("automatic writes must require an explicit writer")
