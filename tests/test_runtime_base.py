import pytest

from morada_arena.config import GenerationParams, ModelSpec
from morada_arena.runtime.base import (
    DoneEvent,
    ErrorEvent,
    Timings,
    TokenEvent,
    ToolCallEvent,
)
from tests.fakes import FakeRuntime

SPEC = ModelSpec(key="a", label="A", ollama_name="morada-base", gguf_path="/tmp/a.gguf")


def test_timings_computes_tokens_per_second():
    t = Timings(
        ttft_ms=120.0,
        prompt_tokens=50,
        tokens_generated=100,
        generation_ms=2000.0,
        total_ms=2500.0,
    )
    assert t.tokens_per_second == pytest.approx(50.0)


def test_timings_zero_duration_does_not_divide_by_zero():
    t = Timings(
        ttft_ms=0.0,
        prompt_tokens=0,
        tokens_generated=0,
        generation_ms=0.0,
        total_ms=0.0,
    )
    assert t.tokens_per_second == 0.0


def test_timings_from_ollama_payload_converts_nanoseconds():
    """O Ollama devolve duracoes em nanossegundos."""
    payload = {
        "prompt_eval_count": 50,
        "prompt_eval_duration": 500_000_000,
        "eval_count": 100,
        "eval_duration": 2_000_000_000,
        "total_duration": 2_600_000_000,
    }
    t = Timings.from_ollama(payload, ttft_ms=120.0)
    assert t.prompt_tokens == 50
    assert t.tokens_generated == 100
    assert t.generation_ms == pytest.approx(2000.0)
    assert t.total_ms == pytest.approx(2600.0)
    assert t.tokens_per_second == pytest.approx(50.0)


def test_timings_from_ollama_tolerates_missing_fields():
    t = Timings.from_ollama({}, ttft_ms=10.0)
    assert t.tokens_generated == 0
    assert t.tokens_per_second == 0.0


async def test_fake_runtime_streams_tokens_then_done():
    rt = FakeRuntime(scripts={"a": ["Ola", " mundo"]})
    events = [e async for e in rt.chat_stream(SPEC, [], GenerationParams(), None)]

    assert isinstance(events[0], TokenEvent)
    assert events[0].text == "Ola"
    assert events[0].model_key == "a"
    assert isinstance(events[-1], DoneEvent)
    assert events[-1].timings.tokens_generated == 2


async def test_fake_runtime_can_emit_tool_call():
    rt = FakeRuntime(
        scripts={"a": [ToolCallEvent(model_key="a", tool_name="buscar", arguments={"q": "x"})]}
    )
    events = [e async for e in rt.chat_stream(SPEC, [], GenerationParams(), None)]
    assert isinstance(events[0], ToolCallEvent)
    assert events[0].tool_name == "buscar"


async def test_fake_runtime_can_emit_error():
    rt = FakeRuntime(scripts={"a": []}, fail_with="conexao recusada")
    events = [e async for e in rt.chat_stream(SPEC, [], GenerationParams(), None)]
    assert isinstance(events[0], ErrorEvent)
    assert "conexao recusada" in events[0].message


async def test_fake_runtime_records_params_received():
    """Necessario para o teste de paridade do orquestrador."""
    rt = FakeRuntime(scripts={"a": ["x"]})
    params = GenerationParams(seed=42)
    async for _ in rt.chat_stream(SPEC, [{"role": "user", "content": "oi"}], params, None):
        pass
    assert rt.calls[0].params.seed == 42
    assert rt.calls[0].messages == [{"role": "user", "content": "oi"}]
