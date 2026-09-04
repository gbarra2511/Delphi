"""Regressoes do protocolo nativo de tool calling da Arena e do Relay."""

from __future__ import annotations

import asyncio

from delphi_app.config import AppConfig, GenerationParams, ModelSpec
from delphi_app.orchestrator import Orchestrator
from delphi_app.relay import _Chamadas
from delphi_app.runtime.base import (
    DoneEvent,
    ErrorEvent,
    Timings,
    TokenEvent,
    ToolCallEvent,
    ToolResultEvent,
)
from delphi_app.tools.registry import ToolDefinition, ToolRegistry
from tests.fakes import RecordedCall


MODEL_A = ModelSpec(key="a", label="A", ollama_name="a", gguf_path="/tmp/a.gguf")
MODEL_B = ModelSpec(key="b", label="B", ollama_name="b", gguf_path="/tmp/b.gguf")


def _config() -> AppConfig:
    return AppConfig(models=[MODEL_A, MODEL_B], params=GenerationParams())


def _registry() -> ToolRegistry:
    tool = ToolDefinition(
        name="lookup",
        description="Lookup",
        parameters={"type": "object", "properties": {}},
        mock_result={"ok": True},
    )
    return ToolRegistry(_tools={tool.name: tool}, _enabled={tool.name: True})


def _timings(round_number: int) -> Timings:
    return Timings(
        ttft_ms=round_number,
        prompt_tokens=10 * round_number,
        tokens_generated=round_number,
        generation_ms=20 * round_number,
        total_ms=30 * round_number,
    )


async def test_multiple_equal_calls_keep_ids_text_and_one_assistant_message():
    class TwoCallsThenAnswer:
        def __init__(self) -> None:
            self.calls: list[RecordedCall] = []
            self.round = 0

        async def chat_stream(self, spec, messages, params, tools):
            self.calls.append(
                RecordedCall(spec.key, [dict(item) for item in messages], params, tools)
            )
            self.round += 1
            if self.round == 1:
                yield TokenEvent(model_key=spec.key, text="Vou consultar. ")
                yield ToolCallEvent(
                    model_key=spec.key,
                    tool_name="lookup",
                    arguments={"query": "primeiro"},
                    call_id="call-1",
                )
                yield ToolCallEvent(
                    model_key=spec.key,
                    tool_name="lookup",
                    arguments={"query": "segundo"},
                    call_id="call-2",
                )
            else:
                yield TokenEvent(model_key=spec.key, text="Concluido.")
            yield DoneEvent(model_key=spec.key, timings=_timings(self.round))

    runtime = TwoCallsThenAnswer()
    orchestrator = Orchestrator(runtime, _config(), _registry())

    events = [
        event
        async for event in orchestrator.run_turn("consulte", ["a"], [], seed=1)
    ]

    results = [event for event in events if isinstance(event, ToolResultEvent)]
    assert [event.call_id for event in results] == ["call-1", "call-2"]
    continuation = runtime.calls[1].messages
    assert continuation[-3:] == [
        {
            "role": "assistant",
            "content": "Vou consultar. ",
            "tool_calls": [
                {
                    "function": {
                        "name": "lookup",
                        "arguments": {"query": "primeiro"},
                    },
                    "id": "call-1",
                },
                {
                    "function": {
                        "name": "lookup",
                        "arguments": {"query": "segundo"},
                    },
                    "id": "call-2",
                },
            ],
        },
        {
            "role": "tool",
            "content": '{"ok": true}',
            "name": "lookup",
            "tool_call_id": "call-1",
        },
        {
            "role": "tool",
            "content": '{"ok": true}',
            "name": "lookup",
            "tool_call_id": "call-2",
        },
    ]


async def test_final_timings_aggregate_every_tool_iteration():
    class ToolThenAnswer:
        def __init__(self) -> None:
            self.round = 0

        async def chat_stream(self, spec, messages, params, tools):
            self.round += 1
            if self.round == 1:
                yield ToolCallEvent(
                    model_key=spec.key,
                    tool_name="lookup",
                    arguments={},
                    call_id="one",
                )
            else:
                yield TokenEvent(model_key=spec.key, text="pronto")
            yield DoneEvent(model_key=spec.key, timings=_timings(self.round))

    events = [
        event
        async for event in Orchestrator(
            ToolThenAnswer(), _config(), _registry()
        ).run_turn("consulte", ["a"], [], seed=1)
    ]

    done = next(event for event in events if isinstance(event, DoneEvent))
    assert done.timings.ttft_ms == 1
    assert done.timings.prompt_tokens == 30
    assert done.timings.tokens_generated == 3
    assert done.timings.generation_ms == 60
    assert done.timings.total_ms >= 90


async def test_stream_without_done_is_an_error_and_does_not_execute_tool():
    class Interrupted:
        async def chat_stream(self, spec, messages, params, tools):
            yield ToolCallEvent(
                model_key=spec.key,
                tool_name="lookup",
                arguments={},
                call_id="unsafe",
            )

    class RecordingRegistry(ToolRegistry):
        executed = False

        def execute(self, name, arguments, *, user_messages=None):
            self.executed = True
            return {"ok": True}

    registry = RecordingRegistry(
        _tools=_registry()._tools,
        _enabled={"lookup": True},
    )
    events = [
        event
        async for event in Orchestrator(
            Interrupted(), _config(), registry
        ).run_turn("consulte", ["a"], [], seed=1)
    ]

    assert registry.executed is False
    assert isinstance(events[-1], ErrorEvent)
    assert "without completion metadata" in events[-1].message
    assert not any(isinstance(event, ToolResultEvent) for event in events)


async def test_unexpected_failure_is_isolated_between_arena_columns():
    class HalfBroken:
        async def chat_stream(self, spec, messages, params, tools):
            if spec.key == "a":
                raise RuntimeError("private internal failure")
            yield TokenEvent(model_key=spec.key, text="B continua")
            yield DoneEvent(model_key=spec.key, timings=_timings(1))

    events = [
        event
        async for event in Orchestrator(
            HalfBroken(), _config(), _registry()
        ).run_turn("oi", ["a", "b"], [], seed=1)
    ]

    errors = [event for event in events if isinstance(event, ErrorEvent)]
    assert errors == [
        ErrorEvent(model_key="a", message="Model generation failed unexpectedly.")
    ]
    assert any(
        isinstance(event, TokenEvent)
        and event.model_key == "b"
        and event.text == "B continua"
        for event in events
    )
    assert any(
        isinstance(event, DoneEvent) and event.model_key == "b" for event in events
    )


async def test_cancelled_arena_consumer_waits_for_both_pumps_to_finish():
    class Blocking:
        def __init__(self) -> None:
            self.finalized: set[str] = set()

        async def chat_stream(self, spec, messages, params, tools):
            try:
                yield TokenEvent(model_key=spec.key, text=spec.key)
                await asyncio.Event().wait()
            finally:
                self.finalized.add(spec.key)

    runtime = Blocking()
    stream = Orchestrator(runtime, _config(), _registry()).run_turn(
        "oi", ["a", "b"], [], seed=1
    )
    await anext(stream)
    await stream.aclose()

    assert runtime.finalized == {"a", "b"}


def test_relay_pairs_native_ids_and_legacy_calls_fifo():
    calls = _Chamadas()
    calls.chamou("lookup", {"query": "one"}, "call-1")
    calls.chamou("lookup", {"query": "two"}, "call-2")
    calls.voltou("lookup", {"result": "two"}, "call-2")
    calls.voltou("lookup", {"result": "one"}, "call-1")

    assert calls.lista() == [
        {
            "tool": "lookup",
            "arguments": {"query": "one"},
            "result": {"result": "one"},
            "call_id": "call-1",
        },
        {
            "tool": "lookup",
            "arguments": {"query": "two"},
            "result": {"result": "two"},
            "call_id": "call-2",
        },
    ]

    legacy = _Chamadas()
    legacy.chamou("lookup", {"query": "first"})
    legacy.chamou("lookup", {"query": "second"})
    legacy.voltou("lookup", {"result": "first"})
    legacy.voltou("lookup", {"result": "second"})
    assert [item["result"]["result"] for item in legacy.lista()] == [
        "first",
        "second",
    ]
