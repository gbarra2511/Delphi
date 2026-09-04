import json

import httpx
import pytest

from delphi_app.config import GenerationParams, ModelSpec
from delphi_app.runtime.base import DoneEvent, ErrorEvent, RuntimeAdapter, TokenEvent, ToolCallEvent
from delphi_app.runtime.ollama import OLLAMA_TIMEOUT, OllamaRuntime, OllamaUnavailable

SPEC = ModelSpec(key="a", label="A", ollama_name="morada-base", gguf_path="/tmp/a.gguf")


def _ndjson(*objs) -> bytes:
    return b"".join(json.dumps(o).encode() + b"\n" for o in objs)


def _runtime(handler) -> OllamaRuntime:
    transport = httpx.MockTransport(handler)
    client = httpx.AsyncClient(transport=transport, base_url="http://localhost:11434")
    return OllamaRuntime(client=client)


async def test_chat_stream_emits_tokens_and_done():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        body = json.loads(request.content)
        assert body["model"] == "morada-base"
        assert body["stream"] is True
        assert body["think"] is False
        # num_ctx precisa ir explicito senao o Ollama honra os 262144 do GGUF
        assert body["options"]["num_ctx"] == 8192
        assert body["options"]["temperature"] == 0.7
        assert body["options"]["num_predict"] == 768
        return httpx.Response(
            200,
            content=_ndjson(
                {"message": {"content": "Ola"}, "done": False},
                {"message": {"content": " mundo"}, "done": False},
                {
                    "done": True,
                    "prompt_eval_count": 10,
                    "eval_count": 2,
                    "eval_duration": 1_000_000_000,
                    "total_duration": 1_200_000_000,
                },
            ),
        )

    rt = _runtime(handler)
    events = [e async for e in rt.chat_stream(SPEC, [], GenerationParams(), None)]

    assert [e.text for e in events if isinstance(e, TokenEvent)] == ["Ola", " mundo"]
    done = events[-1]
    assert isinstance(done, DoneEvent)
    assert done.timings.tokens_generated == 2
    assert done.timings.tokens_per_second == pytest.approx(2.0)
    assert done.timings.ttft_ms > 0


async def test_chat_stream_emits_tool_call():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=_ndjson(
                {
                    "message": {
                        "tool_calls": [
                            {
                                "id": "call-ollama-1",
                                "function": {
                                    "name": "searchPlans",
                                    "arguments": {"nome": "SP"},
                                },
                            }
                        ]
                    },
                    "done": False,
                },
                {"done": True, "eval_count": 0, "eval_duration": 1},
            ),
        )

    rt = _runtime(handler)
    events = [e async for e in rt.chat_stream(SPEC, [], GenerationParams(), None)]
    calls = [e for e in events if isinstance(e, ToolCallEvent)]
    assert len(calls) == 1
    assert calls[0].tool_name == "searchPlans"
    assert calls[0].arguments == {"nome": "SP"}
    assert calls[0].call_id == "call-ollama-1"


def test_default_ollama_client_has_finite_operation_timeouts():
    assert OLLAMA_TIMEOUT.connect == 10.0
    assert OLLAMA_TIMEOUT.read == 300.0
    assert OLLAMA_TIMEOUT.write == 30.0
    assert OLLAMA_TIMEOUT.pool == 10.0


async def test_tool_call_with_string_arguments_is_parsed():
    """Alguns modelos emitem arguments como string JSON."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=_ndjson(
                {
                    "message": {
                        "tool_calls": [
                            {"function": {"name": "buscar", "arguments": '{"q": "casa"}'}}
                        ]
                    },
                    "done": False,
                },
                {"done": True},
            ),
        )

    rt = _runtime(handler)
    events = [e async for e in rt.chat_stream(SPEC, [], GenerationParams(), None)]
    call = next(e for e in events if isinstance(e, ToolCallEvent))
    assert call.arguments == {"q": "casa"}


async def test_malformed_tool_arguments_do_not_break_the_turn():
    """Argumento invalido e dado de comparacao, nao bug da plataforma."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=_ndjson(
                {
                    "message": {
                        "tool_calls": [{"function": {"name": "buscar", "arguments": "{quebrado"}}]
                    },
                    "done": False,
                },
                {"done": True},
            ),
        )

    rt = _runtime(handler)
    events = [e async for e in rt.chat_stream(SPEC, [], GenerationParams(), None)]
    call = next(e for e in events if isinstance(e, ToolCallEvent))
    assert call.arguments == {"_raw": "{quebrado"}
    assert isinstance(events[-1], DoneEvent)


async def test_malformed_json_line_is_skipped():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b'{"message": {"content": "ok"}, "done": false}\nnao-e-json\n'
            + _ndjson({"done": True}),
        )

    rt = _runtime(handler)
    events = [e async for e in rt.chat_stream(SPEC, [], GenerationParams(), None)]
    assert [e.text for e in events if isinstance(e, TokenEvent)] == ["ok"]
    assert isinstance(events[-1], DoneEvent)


async def test_connection_error_becomes_error_event():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    rt = _runtime(handler)
    events = [e async for e in rt.chat_stream(SPEC, [], GenerationParams(), None)]
    assert isinstance(events[0], ErrorEvent)
    assert "Ollama" in events[0].message


async def test_seed_is_forwarded():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content)["options"])
        return httpx.Response(200, content=_ndjson({"done": True}))

    rt = _runtime(handler)
    async for _ in rt.chat_stream(SPEC, [], GenerationParams(seed=1234), None):
        pass
    assert seen["seed"] == 1234


async def test_tools_are_forwarded_when_provided():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(200, content=_ndjson({"done": True}))

    tools = [{"type": "function", "function": {"name": "buscar", "parameters": {}}}]
    rt = _runtime(handler)
    async for _ in rt.chat_stream(SPEC, [], GenerationParams(), tools):
        pass
    assert seen["tools"] == tools


async def test_health_check_raises_actionable_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    rt = _runtime(handler)
    with pytest.raises(OllamaUnavailable, match="ollama serve"):
        await rt.health_check()


def test_ollama_runtime_satisfies_adapter_protocol():
    assert isinstance(OllamaRuntime(client=httpx.AsyncClient()), RuntimeAdapter)


def test_build_modelfile_fixes_all_parameters():
    """O Modelfile trava num_ctx e sampling — base da paridade entre modelos."""
    rt = OllamaRuntime(client=httpx.AsyncClient())
    mf = rt.build_modelfile(SPEC, GenerationParams(system_prompt="sou o sistema"))

    assert mf.startswith("FROM /tmp/a.gguf\n")
    assert 'SYSTEM """sou o sistema"""' in mf
    assert "PARAMETER num_ctx 8192" in mf
    assert "PARAMETER temperature 0.7" in mf
    assert "PARAMETER top_p 0.8" in mf
    assert "PARAMETER top_k 20" in mf


async def test_ensure_model_reports_missing_ollama_binary(monkeypatch):
    async def boom(*args, **kwargs):
        raise FileNotFoundError("ollama")

    monkeypatch.setattr("asyncio.create_subprocess_exec", boom)
    rt = OllamaRuntime(client=httpx.AsyncClient())

    with pytest.raises(OllamaUnavailable, match="PATH"):
        await rt.ensure_model(SPEC, GenerationParams())
