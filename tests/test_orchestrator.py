import pytest

from delphi_app.config import AppConfig, GenerationParams, ModelSpec
from delphi_app.orchestrator import Orchestrator, build_messages
from delphi_app.runtime.base import (
    DoneEvent,
    ErrorEvent,
    Timings,
    TokenEvent,
    ToolCallEvent,
    ToolResultEvent,
)
from delphi_app.tools.registry import ToolDefinition, ToolRegistry
from tests.fakes import FakeRuntime, RecordedCall

MODEL_A = ModelSpec(key="a", label="A", ollama_name="morada-base", gguf_path="/tmp/a.gguf")
MODEL_B = ModelSpec(key="b", label="B", ollama_name="morada-aug", gguf_path="/tmp/b.gguf")

_T = Timings(ttft_ms=1, prompt_tokens=1, tokens_generated=1, generation_ms=10, total_ms=20)


def _config() -> AppConfig:
    return AppConfig(models=[MODEL_A, MODEL_B], params=GenerationParams())


def _catalog_registry() -> ToolRegistry:
    return ToolRegistry(
        _tools={
            "catalog_search": ToolDefinition(
                name="catalog_search",
                description="Search the catalog.",
                parameters={"type": "object", "properties": {}},
                mock_result={},
                requires_catalog=True,
            )
        },
        _enabled={"catalog_search": True},
    )


def test_build_messages_puts_system_first():
    msgs = build_messages("sou o sistema", [], "oi")
    assert msgs[0] == {"role": "system", "content": "sou o sistema"}
    assert msgs[-1] == {"role": "user", "content": "oi"}


def test_build_messages_preserves_history_order():
    history = [
        {"role": "user", "content": "primeira"},
        {"role": "assistant", "content": "resposta"},
    ]
    msgs = build_messages("sys", history, "segunda")
    assert [m["content"] for m in msgs] == ["sys", "primeira", "resposta", "segunda"]


def test_build_messages_places_catalog_reference_after_base_system():
    messages = build_messages(
        "base", [], "detail the second", catalog_context="CATALOG: id=lugarcerto:2"
    )

    assert messages[:2] == [
        {"role": "system", "content": "base"},
        {"role": "system", "content": "CATALOG: id=lugarcerto:2"},
    ]
    assert messages[-1] == {"role": "user", "content": "detail the second"}


async def test_single_target_streams_only_that_model():
    rt = FakeRuntime(scripts={"a": ["oi"], "b": ["nao deveria aparecer"]})
    orch = Orchestrator(rt, _config(), ToolRegistry())

    events = [e async for e in orch.run_turn("pergunta", ["a"], [], seed=1)]

    assert {e.model_key for e in events} == {"a"}
    assert [c.model_key for c in rt.calls] == ["a"]


async def test_dual_target_streams_both_models():
    rt = FakeRuntime(scripts={"a": ["A1", "A2"], "b": ["B1"]})
    orch = Orchestrator(rt, _config(), ToolRegistry())

    events = [e async for e in orch.run_turn("pergunta", ["a", "b"], [], seed=1)]

    assert {e.model_key for e in events} == {"a", "b"}
    assert len([e for e in events if isinstance(e, DoneEvent)]) == 2


async def test_parity_both_models_receive_identical_payload():
    """O teste mais importante do projeto: paridade byte a byte."""
    rt = FakeRuntime(scripts={"a": ["x"], "b": ["y"]})
    orch = Orchestrator(rt, _config(), ToolRegistry())

    history = [{"role": "user", "content": "antes"}, {"role": "assistant", "content": "depois"}]
    async for _ in orch.run_turn("agora", ["a", "b"], history, seed=99):
        pass

    call_a = next(c for c in rt.calls if c.model_key == "a")
    call_b = next(c for c in rt.calls if c.model_key == "b")

    assert call_a.messages == call_b.messages
    assert call_a.params == call_b.params
    assert call_a.tools == call_b.tools
    assert call_a.params.seed == 99


async def test_seed_is_applied_to_both():
    rt = FakeRuntime(scripts={"a": ["x"], "b": ["y"]})
    orch = Orchestrator(rt, _config(), ToolRegistry())
    async for _ in orch.run_turn("m", ["a", "b"], [], seed=7):
        pass
    assert all(c.params.seed == 7 for c in rt.calls)


async def test_error_in_one_model_does_not_stop_the_other():
    class HalfBroken(FakeRuntime):
        async def chat_stream(self, spec, messages, params, tools):
            if spec.key == "a":
                yield ErrorEvent(model_key="a", message="modelo A caiu")
                return
            async for event in FakeRuntime.chat_stream(self, spec, messages, params, tools):
                yield event

    rt = HalfBroken(scripts={"b": ["ok"]})
    orch = Orchestrator(rt, _config(), ToolRegistry())
    events = [e async for e in orch.run_turn("m", ["a", "b"], [], seed=1)]

    assert any(isinstance(e, ErrorEvent) and e.model_key == "a" for e in events)
    assert any(isinstance(e, TokenEvent) and e.model_key == "b" for e in events)


async def test_unexpected_single_model_failure_becomes_an_error_event():
    class Broken(FakeRuntime):
        async def chat_stream(self, spec, messages, params, tools):
            raise RuntimeError("internal details must not escape")
            yield  # pragma: no cover - keeps this an async generator

    orch = Orchestrator(Broken(scripts={}), _config(), ToolRegistry())

    events = [event async for event in orch.run_turn("m", ["a"], [], seed=1)]

    assert events == [
        ErrorEvent(model_key="a", message="Model generation failed unexpectedly.")
    ]


async def test_unknown_target_key_raises():
    rt = FakeRuntime(scripts={})
    orch = Orchestrator(rt, _config(), ToolRegistry())
    with pytest.raises(KeyError, match="z"):
        async for _ in orch.run_turn("m", ["z"], [], seed=1):
            pass


async def test_tools_are_sent_when_registry_has_active_tools():
    rt = FakeRuntime(scripts={"a": ["x"]})
    orch = Orchestrator(rt, _config(), ToolRegistry())
    async for _ in orch.run_turn("m", ["a"], [], seed=1):
        pass
    names = {s["function"]["name"] for s in rt.calls[0].tools}
    assert "searchPlans" in names


async def test_catalog_tools_are_not_advertised_without_a_readiness_signal():
    rt = FakeRuntime(scripts={"a": ["x"]})
    orch = Orchestrator(rt, _config(), _catalog_registry())

    async for _ in orch.run_turn("m", ["a"], [], seed=1):
        pass

    assert rt.calls[0].tools is None


async def test_no_tools_sent_when_all_disabled():
    rt = FakeRuntime(scripts={"a": ["x"]})
    reg = ToolRegistry()
    for tool in reg.list():
        reg.set_enabled(tool.name, False)
    orch = Orchestrator(rt, _config(), reg)
    async for _ in orch.run_turn("m", ["a"], [], seed=1):
        pass
    assert rt.calls[0].tools is None


async def test_multiple_tool_calls_keep_ids_and_one_assistant_batch():
    class TwoCallsThenAnswer(FakeRuntime):
        def __init__(self):
            super().__init__(scripts={})
            self.round = 0

        async def chat_stream(self, spec, messages, params, tools):
            self.calls.append(RecordedCall(spec.key, [dict(m) for m in messages], params, tools))
            self.round += 1
            if self.round == 1:
                yield ToolCallEvent(
                    model_key=spec.key,
                    tool_name="catalog_search",
                    arguments={"mode": "sale"},
                    call_id="call-1",
                )
                yield ToolCallEvent(
                    model_key=spec.key,
                    tool_name="catalog_search",
                    arguments={"mode": "rent"},
                    call_id="call-2",
                )
            else:
                yield TokenEvent(model_key=spec.key, text="done")
            yield DoneEvent(model_key=spec.key, timings=_T)

    class Router:
        async def execute(self, name, arguments):
            return {"mode": arguments["mode"]}

    runtime = TwoCallsThenAnswer()
    orch = Orchestrator(runtime, _config(), _catalog_registry(), router=Router())
    events = [event async for event in orch.run_turn("m", ["a"], [], seed=1)]

    results = [event for event in events if isinstance(event, ToolResultEvent)]
    assert [result.call_id for result in results] == ["call-1", "call-2"]
    assert runtime.calls[1].messages[-3:] == [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "function": {"name": "catalog_search", "arguments": {"mode": "sale"}},
                    "id": "call-1",
                },
                {
                    "function": {"name": "catalog_search", "arguments": {"mode": "rent"}},
                    "id": "call-2",
                },
            ],
        },
        {
            "role": "tool",
            "content": '{"mode": "sale"}',
            "name": "catalog_search",
            "tool_call_id": "call-1",
        },
        {
            "role": "tool",
            "content": '{"mode": "rent"}',
            "name": "catalog_search",
            "tool_call_id": "call-2",
        },
    ]


async def test_catalog_schema_availability_is_resolved_once_per_turn():
    """A capability snapshot keeps both model calls on the same contract."""
    rt = FakeRuntime(scripts={"a": ["x"], "b": ["y"]})
    calls = 0

    def unavailable() -> bool:
        nonlocal calls
        calls += 1
        return False

    orch = Orchestrator(rt, _config(), _catalog_registry(), catalog_ready=unavailable)
    async for _ in orch.run_turn("m", ["a", "b"], [], seed=1):
        pass

    assert calls == 1
    assert all(call.tools is None for call in rt.calls)


async def test_catalog_schema_is_included_when_capability_is_ready():
    rt = FakeRuntime(scripts={"a": ["x"]})
    orch = Orchestrator(rt, _config(), _catalog_registry(), catalog_ready=lambda: True)

    async for _ in orch.run_turn("m", ["a"], [], seed=1):
        pass

    assert [schema["function"]["name"] for schema in rt.calls[0].tools] == ["catalog_search"]


async def test_tool_call_triggers_mock_execution_and_continuation():
    """Loop agentico: chamada -> resultado -> resposta final."""

    class ToolThenAnswer(FakeRuntime):
        def __init__(self):
            super().__init__(scripts={})
            self.round = 0

        async def chat_stream(self, spec, messages, params, tools):
            self.calls.append(
                RecordedCall(
                    model_key=spec.key,
                    messages=[dict(m) for m in messages],
                    params=params,
                    tools=tools,
                )
            )
            self.round += 1
            if self.round == 1:
                yield ToolCallEvent(
                    model_key=spec.key, tool_name="searchPlans", arguments={"nome": "Ultra"}
                )
            else:
                yield TokenEvent(model_key=spec.key, text="Encontrei 3 imoveis.")
            yield DoneEvent(model_key=spec.key, timings=_T)

    rt = ToolThenAnswer()
    orch = Orchestrator(rt, _config(), ToolRegistry())
    events = [e async for e in orch.run_turn("busque imoveis", ["a"], [], seed=1)]

    assert any(isinstance(e, ToolCallEvent) for e in events)
    results = [e for e in events if isinstance(e, ToolResultEvent)]
    assert len(results) == 1
    # O mock FILTRA: buscar por "Ultra" devolve so o Ultra. A versao anterior
    # devolvia sempre os mesmos tres itens, e por isso um modelo que buscava
    # errado recebia o mesmo retorno de um que acertava.
    assert results[0].result["total"] == 1
    assert results[0].result["filtros_aplicados"] == {"nome": "Ultra"}
    assert any(isinstance(e, TokenEvent) and "Encontrei" in e.text for e in events)
    assert rt.round == 2


async def test_router_is_awaited_and_its_result_is_reinserted_into_history():
    class ToolThenAnswer(FakeRuntime):
        def __init__(self):
            super().__init__(scripts={})
            self.round = 0

        async def chat_stream(self, spec, messages, params, tools):
            self.calls.append(RecordedCall(spec.key, [dict(m) for m in messages], params, tools))
            self.round += 1
            if self.round == 1:
                yield ToolCallEvent(model_key=spec.key, tool_name="catalog_search", arguments={"mode": "sale"})
            else:
                yield TokenEvent(model_key=spec.key, text="done")
            yield DoneEvent(model_key=spec.key, timings=_T)

    class Router:
        def __init__(self):
            self.calls = []

        async def execute(self, name, arguments):
            self.calls.append((name, arguments))
            return {"results": [], "total_shown": 0}

    runtime = ToolThenAnswer()
    router = Router()
    orch = Orchestrator(runtime, _config(), _catalog_registry(), router=router)
    events = [event async for event in orch.run_turn("m", ["a"], [], seed=1)]

    assert router.calls == [("catalog_search", {"mode": "sale"})]
    result = next(event for event in events if isinstance(event, ToolResultEvent))
    assert result.result == {"results": [], "total_shown": 0}
    assert runtime.calls[1].messages[-1] == {
        "role": "tool",
        "content": '{"results": [], "total_shown": 0}',
        "name": "catalog_search",
    }


async def test_unexpected_router_failure_becomes_a_tool_result_and_stays_in_history():
    class ToolThenAnswer(FakeRuntime):
        def __init__(self):
            super().__init__(scripts={})
            self.round = 0

        async def chat_stream(self, spec, messages, params, tools):
            self.calls.append(RecordedCall(spec.key, [dict(m) for m in messages], params, tools))
            self.round += 1
            if self.round == 1:
                yield ToolCallEvent(model_key=spec.key, tool_name="catalog_search", arguments={})
            else:
                yield TokenEvent(model_key=spec.key, text="recovered")
            yield DoneEvent(model_key=spec.key, timings=_T)

    class BrokenRouter:
        async def execute(self, name, arguments):
            raise RuntimeError("database details must not reach SSE")

    runtime = ToolThenAnswer()
    orch = Orchestrator(runtime, _config(), _catalog_registry(), router=BrokenRouter())
    events = [event async for event in orch.run_turn("m", ["a"], [], seed=1)]

    result = next(event for event in events if isinstance(event, ToolResultEvent))
    assert result.result == {"error": "tool_execution_failed", "message": "Tool execution failed."}
    assert runtime.calls[1].messages[-1]["content"] == (
        '{"error": "tool_execution_failed", "message": "Tool execution failed."}'
    )
    assert any(isinstance(event, TokenEvent) and event.text == "recovered" for event in events)


async def test_tool_loop_stops_at_three_iterations():
    """Teto de MAX_TOOL_ITERATIONS impede laco infinito na apresentacao."""

    class AlwaysCallsTool(FakeRuntime):
        def __init__(self):
            super().__init__(scripts={})
            self.rounds = 0

        async def chat_stream(self, spec, messages, params, tools):
            self.rounds += 1
            yield ToolCallEvent(model_key=spec.key, tool_name="searchPlans", arguments={})
            yield DoneEvent(model_key=spec.key, timings=_T)

    rt = AlwaysCallsTool()
    orch = Orchestrator(rt, _config(), ToolRegistry())
    events = [e async for e in orch.run_turn("loop", ["a"], [], seed=1)]

    assert rt.rounds == 3
    assert any(isinstance(e, ErrorEvent) and "tool iterations" in e.message for e in events)


async def test_hallucinated_tool_is_reported_not_crashed():
    class CallsGhost(FakeRuntime):
        async def chat_stream(self, spec, messages, params, tools):
            yield ToolCallEvent(model_key=spec.key, tool_name="ferramenta_fantasma", arguments={})
            yield DoneEvent(model_key=spec.key, timings=_T)

    rt = CallsGhost(scripts={})
    orch = Orchestrator(rt, _config(), ToolRegistry())
    events = [e async for e in orch.run_turn("m", ["a"], [], seed=1)]

    result = next(e for e in events if isinstance(e, ToolResultEvent))
    assert result.result["error"] == "unknown_tool"
