import json
from pathlib import Path

from fastapi.testclient import TestClient

from delphi_app.api import create_app
from delphi_app.config import AppConfig, GenerationParams, ModelSpec
from delphi_app.runtime.base import DoneEvent, Timings, TokenEvent, ToolCallEvent
from delphi_app.tools.registry import ToolRegistry


MODELS = [
    ModelSpec(key="a", label="A", ollama_name="a", gguf_path="a.gguf"),
    ModelSpec(key="b", label="B", ollama_name="b", gguf_path="b.gguf"),
]
TIMINGS = Timings(1, 1, 1, 1, 1)
UPDATE_LEAD = "update" + "_lead_data"


class BothCallLead:
    def __init__(self):
        self.rounds = {"a": 0, "b": 0}

    async def chat_stream(self, spec, messages, params, tools):
        self.rounds[spec.key] += 1
        if self.rounds[spec.key] == 1:
            yield ToolCallEvent(
                model_key=spec.key,
                tool_name=UPDATE_LEAD,
                arguments={"email": f"{spec.key}@example.com"},
                call_id=f"call-{spec.key}",
            )
        else:
            yield TokenEvent(model_key=spec.key, text="done")
        yield DoneEvent(model_key=spec.key, timings=TIMINGS)

    async def detect_acceleration(self):
        return type("Report", (), {"using_gpu": None, "warning": None})()


def _events(response):
    return [
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


def _client(tmp_path: Path):
    registry = ToolRegistry.load(Path("tools.json"))
    app = create_app(
        AppConfig(models=MODELS, params=GenerationParams()),
        BothCallLead(),
        registry,
        tmp_path / "scenarios.json",
    )
    return TestClient(app)


def test_both_arena_models_keep_explicit_calls_in_dry_run(tmp_path: Path):
    events = _events(
        _client(tmp_path).post(
            "/api/chat",
            json={
                "message": "collect",
                "targets": ["a", "b"],
                "tool_policy": {"write_mode": "dry_run", "writer": None},
            },
        )
    )

    calls = [event for event in events if event["type"] == "tool_call"]
    results = [event for event in events if event["type"] == "tool_result"]
    assert {(event["model"], event["call_id"]) for event in calls} == {
        ("a", "call-a"),
        ("b", "call-b"),
    }
    assert {(event["model"], event["outcome"]) for event in results} == {
        ("a", "dry_run"),
        ("b", "dry_run"),
    }


def test_automatic_mode_keeps_non_writer_visible_without_database(tmp_path: Path):
    events = _events(
        _client(tmp_path).post(
            "/api/chat",
            json={
                "message": "collect",
                "targets": ["a", "b"],
                "tool_policy": {"write_mode": "automatic", "writer": "a"},
            },
        )
    )

    results = {
        event["model"]: event["result"]
        for event in events
        if event["type"] == "tool_result"
    }
    assert results["a"]["error"] == "database_unavailable"
    assert results["b"]["status"] == "dry_run"
    assert results["b"]["reason"] == "not_writer"


def test_writer_must_be_an_active_target(tmp_path: Path):
    response = _client(tmp_path).post(
        "/api/chat",
        json={
            "message": "collect",
            "targets": ["a"],
            "tool_policy": {"write_mode": "automatic", "writer": "b"},
        },
    )

    assert response.status_code == 422
    assert "writer" in response.text


def test_targets_are_bounded_and_unique(tmp_path: Path):
    client = _client(tmp_path)
    assert client.post(
        "/api/chat", json={"message": "x", "targets": ["a", "a"]}
    ).status_code == 422
    assert client.post(
        "/api/chat", json={"message": "x", "targets": ["a", "b", "c"]}
    ).status_code == 422
