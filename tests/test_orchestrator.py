import pytest

from delphi_app.config import AppConfig, GenerationParams, ModelSpec
from delphi_app.conversation_intent import (
    explicit_search_state,
    should_search_properties,
)
from delphi_app.orchestrator import Orchestrator, build_messages
from delphi_app.runtime.base import (
    DoneEvent,
    ErrorEvent,
    Timings,
    TokenEvent,
    ToolCallEvent,
    ToolResultEvent,
)
from delphi_app.tools.registry import ToolRegistry
from delphi_app.tools.execution import ToolExecutionRouter
from delphi_app.tools.registry import ToolDefinition
from tests.fakes import FakeRuntime, RecordedCall

MODEL_A = ModelSpec(key="a", label="A", ollama_name="morada-base", gguf_path="/tmp/a.gguf")
MODEL_B = ModelSpec(key="b", label="B", ollama_name="morada-aug", gguf_path="/tmp/b.gguf")

_T = Timings(ttft_ms=1, prompt_tokens=1, tokens_generated=1, generation_ms=10, total_ms=20)


def _config() -> AppConfig:
    return AppConfig(models=[MODEL_A, MODEL_B], params=GenerationParams())


def test_build_messages_puts_system_first():
    msgs = build_messages("sou o sistema", [], "oi")
    assert msgs[0]["role"] == "system"
    assert msgs[0]["content"].startswith("sou o sistema\n\n")
    assert msgs[-1] == {"role": "user", "content": "oi"}


def test_build_messages_preserves_history_order():
    history = [
        {"role": "user", "content": "primeira"},
        {"role": "assistant", "content": "resposta"},
    ]
    msgs = build_messages("sys", history, "segunda")
    conversational = [m for m in msgs if m["role"] != "system"]
    assert [m["content"] for m in conversational] == ["primeira", "resposta", "segunda"]


def test_build_messages_carries_explicit_search_slots_across_short_followups():
    history = [
        {"role": "user", "content": "me mostre imóveis em São Paulo"},
        {"role": "assistant", "content": "Você quer comprar ou alugar?"},
    ]

    msgs = build_messages("sys", history, "comprar")

    state = msgs[0]["content"]
    assert "city=são paulo" in state
    assert "purpose=sale" in state
    assert "não peça que o cliente os repita" in state


def test_latest_explicit_city_replaces_the_previous_city():
    history = [
        {"role": "user", "content": "quero comprar em BH"},
        {"role": "assistant", "content": "certo"},
    ]

    msgs = build_messages("sys", history, "agora procure em São Paulo")

    state = msgs[0]["content"]
    assert "city=são paulo" in state
    assert "city=belo horizonte" not in state
    assert "purpose=sale" in state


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


async def test_complete_search_followup_is_executed_for_both_models():
    class Catalog:
        def __init__(self):
            self.calls = []

        async def run(self, arguments):
            self.calls.append(arguments)
            return {
                "properties": [
                    {
                        "property_id": "sp-1",
                        "city": "São Paulo",
                        "purpose": "sale",
                        "price_brl": 400_000,
                    }
                ]
            }

    registry = ToolRegistry()
    for definition in list(registry.list()):
        registry.delete(definition.name)
    registry.upsert(
        ToolDefinition(
            name="search_properties",
            description="Search",
            parameters={},
            mock_result={},
            requires_catalog=True,
            catalog_operation="search",
        )
    )
    catalog = Catalog()
    runtime = FakeRuntime(scripts={"a": ["A"], "b": ["B"]})
    orchestrator = Orchestrator(
        runtime,
        _config(),
        registry,
        ToolExecutionRouter(
            registry,
            catalog_executors={"search": catalog},
        ),
    )
    history = [
        {"role": "user", "content": "me mostre imóveis em São Paulo"},
        {"role": "assistant", "content": "Você quer comprar ou alugar?"},
    ]

    events = [
        event
        async for event in orchestrator.run_turn(
            "comprar", ["a", "b"], history, seed=7
        )
    ]

    calls = [event for event in events if isinstance(event, ToolCallEvent)]
    results = [event for event in events if isinstance(event, ToolResultEvent)]
    assert [(event.model_key, event.arguments) for event in calls] == [
        ("a", {"city": "são paulo", "purpose": "sale"}),
        ("b", {"city": "são paulo", "purpose": "sale"}),
    ]
    assert len(results) == 2
    assert catalog.calls == [
        {"city": "São Paulo", "purpose": "sale"},
        {"city": "São Paulo", "purpose": "sale"},
    ]
    assert all(
        any(message["role"] == "tool" and "sp-1" in message["content"] for message in call.messages)
        for call in runtime.calls
    )
    assert all(call.tools is None for call in runtime.calls)


def test_explicit_neighborhood_is_kept_in_automatic_search_state():
    msgs = build_messages(
        "sys",
        [{"role": "user", "content": "quais você tem em BH?"}],
        "comprar no barro Savassi",
    )

    assert "neighborhood=savassi" in msgs[0]["content"]


def test_purchase_with_neighborhood_completes_the_existing_search_request():
    history = [
        {"role": "user", "content": "quero agendar uma visita no imóvel x em bh"},
        {"role": "assistant", "content": "qual imóvel?"},
        {"role": "user", "content": "quais você tem?"},
        {"role": "assistant", "content": "quer comprar ou alugar?"},
    ]

    assert should_search_properties(history, "comprar no barro Savassi") is True


def test_new_city_clears_a_neighborhood_from_the_previous_city():
    history = [
        {"role": "user", "content": "quero comprar em BH"},
        {"role": "assistant", "content": "qual bairro?"},
        {"role": "user", "content": "no bairro Savassi"},
        {"role": "assistant", "content": "encontrei opções"},
    ]

    assert explicit_search_state(history, "agora mostre imóveis em São Paulo") == {
        "city": "são paulo",
        "purpose": "sale",
    }


async def test_property_details_followup_does_not_repeat_the_search():
    registry = ToolRegistry()
    runtime = FakeRuntime(scripts={"a": ["detalhes"]})
    orchestrator = Orchestrator(runtime, _config(), registry)
    history = [
        {"role": "user", "content": "imóveis em São Paulo"},
        {"role": "assistant", "content": "comprar ou alugar?"},
        {"role": "user", "content": "comprar"},
        {"role": "assistant", "content": "encontrei opções"},
    ]

    events = [
        event
        async for event in orchestrator.run_turn(
            "mostre os detalhes da primeira opção", ["a"], history, seed=8
        )
    ]

    assert not any(isinstance(event, ToolCallEvent) for event in events)


async def test_no_tools_sent_when_all_disabled():
    rt = FakeRuntime(scripts={"a": ["x"]})
    reg = ToolRegistry()
    for tool in reg.list():
        reg.set_enabled(tool.name, False)
    orch = Orchestrator(rt, _config(), reg)
    async for _ in orch.run_turn("m", ["a"], [], seed=1):
        pass
    assert rt.calls[0].tools is None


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


async def test_tool_guard_receives_only_the_users_conversation():
    class ToolThenAnswer(FakeRuntime):
        def __init__(self):
            super().__init__(scripts={})
            self.round = 0

        async def chat_stream(self, spec, messages, params, tools):
            self.round += 1
            if self.round == 1:
                yield ToolCallEvent(
                    model_key=spec.key,
                    tool_name="searchPlans",
                    arguments={"nome": "Ultra"},
                )
            else:
                yield TokenEvent(model_key=spec.key, text="ok")
            yield DoneEvent(model_key=spec.key, timings=_T)

    class RecordingRegistry(ToolRegistry):
        received_user_messages: list[str] | None = None

        def execute(self, name, arguments, *, user_messages=None):
            self.received_user_messages = user_messages
            return super().execute(
                name, arguments, user_messages=user_messages
            )

    registry = RecordingRegistry()
    runtime = ToolThenAnswer()
    orchestrator = Orchestrator(runtime, _config(), registry)
    history = [
        {"role": "user", "content": "quero um apartamento"},
        {"role": "assistant", "content": "Em qual cidade?"},
    ]

    async for _ in orchestrator.run_turn("Em São Paulo", ["a"], history, seed=1):
        pass

    assert registry.received_user_messages == [
        "quero um apartamento",
        "Em São Paulo",
    ]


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
