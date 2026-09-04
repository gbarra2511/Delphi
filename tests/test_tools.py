from pathlib import Path
import json

import pytest

from delphi_app.tools.registry import (
    MAX_TOOL_ITERATIONS,
    ToolDefinition,
    ToolRegistry,
)
from delphi_app.tools.seeds import SEED_TOOLS


def test_max_iterations_is_three():
    """Teto: evita que um modelo em laco trave a apresentacao."""
    assert MAX_TOOL_ITERATIONS == 3


def test_seed_tools_are_domain_neutral_and_complete():
    """As sementes sao da Aurora Ficticia, nao de cliente real.

    Este arquivo e versionado; schema de API de cliente vive no perfil, fora do
    git. O que as sementes demonstram e o MECANISMO — inclusive o par de duas
    etapas, que e o mais discriminante que existe.
    """
    names = {t.name for t in SEED_TOOLS}
    assert "discoverAvailableMedias" in names
    assert "present_property" in names  # a segunda etapa do par
    assert len(names) == len(SEED_TOOLS)  # sem nome repetido



def test_tool_definition_renders_ollama_schema():
    tool = ToolDefinition(
        name="buscar",
        description="Busca imoveis",
        parameters={"type": "object", "properties": {"cidade": {"type": "string"}}},
        mock_result={"total": 3},
    )
    schema = tool.to_ollama_schema()
    assert schema["type"] == "function"
    assert schema["function"]["name"] == "buscar"
    assert schema["function"]["description"] == "Busca imoveis"
    assert schema["function"]["parameters"]["properties"]["cidade"]["type"] == "string"
    assert "mock_result" not in schema["function"]


def test_registry_starts_with_seeds():
    reg = ToolRegistry()
    assert len(reg.list()) == len(SEED_TOOLS)
    assert all(reg.is_enabled(t.name) for t in SEED_TOOLS)


def test_registry_toggle_controls_active_schemas():
    reg = ToolRegistry()
    desligada, ligada = SEED_TOOLS[0].name, SEED_TOOLS[1].name
    reg.set_enabled(desligada, False)
    active = {s["function"]["name"] for s in reg.active_schemas()}
    assert desligada not in active
    assert ligada in active


def test_catalog_dependent_tools_are_only_active_when_catalog_is_ready():
    reg = ToolRegistry(
        _tools={
            "catalog_search": ToolDefinition(
                name="catalog_search",
                description="Searches catalog properties.",
                parameters={"type": "object", "properties": {}},
                mock_result={},
                requires_catalog=True,
            )
        },
        _enabled={"catalog_search": True},
    )

    assert reg.active_definitions(catalog_ready=False) == []
    assert reg.active_schemas(catalog_ready=False) == []
    assert [tool.name for tool in reg.active_definitions(catalog_ready=True)] == [
        "catalog_search"
    ]
    assert [schema["function"]["name"] for schema in reg.active_schemas(catalog_ready=True)] == [
        "catalog_search"
    ]


def test_profile_tool_keeps_catalog_operation_separate_from_its_client_name():
    """A local profile may select a handler without putting its tool name in source dispatch."""
    tool = ToolDefinition(
        name="profile_specific_name",
        description="Profile-owned catalog detail lookup.",
        parameters={"type": "object", "properties": {}},
        mock_result={},
        requires_catalog=True,
        catalog_operation="details",
    )

    assert tool.catalog_operation == "details"


def test_registry_upsert_adds_and_replaces():
    reg = ToolRegistry()
    before = len(reg.list())
    reg.upsert(ToolDefinition(name="nova", description="d", parameters={}, mock_result={}))
    assert len(reg.list()) == before + 1

    reg.upsert(ToolDefinition(name="nova", description="mudou", parameters={}, mock_result={}))
    assert len(reg.list()) == before + 1
    assert reg.get("nova").description == "mudou"


def test_registry_delete():
    reg = ToolRegistry()
    reg.delete(SEED_TOOLS[0].name)
    with pytest.raises(KeyError):
        reg.get(SEED_TOOLS[0].name)


def test_execute_returns_deterministic_mock():
    """Determinismo e requisito: resultado variavel invalidaria a comparacao."""
    reg = ToolRegistry()
    first = reg.execute(SEED_TOOLS[0].name, {"cidade": "SP"})
    second = reg.execute(SEED_TOOLS[0].name, {"cidade": "RJ"})
    assert first == second
    assert isinstance(first, dict)


def test_execute_unknown_tool_reports_hallucination():
    reg = ToolRegistry()
    result = reg.execute("ferramenta_inventada", {})
    assert result["error"] == "unknown_tool"
    assert "ferramenta_inventada" in result["message"]


def test_registry_round_trips_through_disk(tmp_path: Path):
    path = tmp_path / "tools.json"
    reg = ToolRegistry()
    reg.upsert(ToolDefinition(name="custom", description="x", parameters={}, mock_result={"ok": 1}))
    reg.set_enabled(SEED_TOOLS[0].name, False)
    reg.save(path)

    loaded = ToolRegistry.load(path)
    assert loaded.get("custom").mock_result == {"ok": 1}
    assert loaded.is_enabled(SEED_TOOLS[0].name) is False


def test_load_missing_file_returns_seeded_registry(tmp_path: Path):
    reg = ToolRegistry.load(tmp_path / "nao_existe.json")
    assert len(reg.list()) == len(SEED_TOOLS)


def test_load_preserves_an_intentionally_empty_registry(tmp_path: Path):
    path = tmp_path / "tools.json"
    reg = ToolRegistry()
    for tool in list(reg.list()):
        reg.delete(tool.name)
    reg.save(path)

    loaded = ToolRegistry.load(path)
    assert loaded.list() == []


def test_load_accepts_legacy_persisted_tool_fields(tmp_path: Path):
    path = tmp_path / "tools.json"
    path.write_text(
        json.dumps(
            {
                "tools": [
                    {
                        "name": "legacy_catalog_tool",
                        "description": "old profile",
                        "parameters": {"type": "object"},
                        "mock_result": {},
                        "operation": "details",
                        "requires_database": True,
                        "side_effect": False,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    loaded = ToolRegistry.load(path)

    tool = loaded.get("legacy_catalog_tool")
    assert tool.requires_catalog is True
    assert tool.catalog_operation == "details"
