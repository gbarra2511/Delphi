"""O destino remoto como runtime: os eventos que o laco existente espera.

`Orchestrator._run_one` tem um contrato estreito e nao documentado num tipo:
sem `DoneEvent` ele encerra a volta com "Model stream ended without completion
metadata", e `ToolCallEvent` e o unico jeito de dizer "o modelo pediu uma
ferramenta". Um runtime que emita os eventos na forma errada nao quebra alto —
ele faz o remoto responder texto e nunca chamar nada.
"""

import pytest

from delphi.backends import RemoteToolCall, RemoteTurn
from delphi_app.config import GenerationParams, ModelSpec
from delphi_app.runtime.base import (
    DoneEvent,
    ErrorEvent,
    TokenEvent,
    ToolCallEvent,
)
from delphi_app.runtime.remoto import RemoteRuntime

SPEC = ModelSpec(key="remoto", label="Remoto", ollama_name="", gguf_path="")
PARAMS = GenerationParams()


class _Backend:
    """Devolve turnos preparados e grava o que recebeu."""

    def __init__(self, *turnos):
        self._turnos = list(turnos)
        self.chamadas: list[dict] = []

    def chat(self, mensagens, *, tools=None, max_tokens=1024):
        self.chamadas.append(
            {"mensagens": mensagens, "tools": tools, "max_tokens": max_tokens}
        )
        return self._turnos.pop(0)


class _BackendQueExplode:
    def chat(self, mensagens, *, tools=None, max_tokens=1024):
        raise RuntimeError("gpt-5.6-sol devolveu erro 400: parametro invalido")


async def _eventos(backend, *, tools=None, mensagens=None):
    runtime = RemoteRuntime(backend)
    return [
        e
        async for e in runtime.chat_stream(
            SPEC, mensagens or [{"role": "user", "content": "oi"}], PARAMS, tools
        )
    ]


@pytest.mark.asyncio
async def test_texto_vira_um_token_e_um_done():
    eventos = await _eventos(_Backend(RemoteTurn(text="ola", completion_tokens=3)))

    assert isinstance(eventos[0], TokenEvent)
    assert eventos[0].text == "ola"
    assert isinstance(eventos[-1], DoneEvent)
    assert eventos[-1].timings.tokens_generated == 3


@pytest.mark.asyncio
async def test_done_sempre_existe_mesmo_sem_texto():
    # Sem `DoneEvent` o laco encerra a volta com "stream ended without
    # completion metadata" e o turno morre sem resposta.
    eventos = await _eventos(_Backend(RemoteTurn(text="")))
    assert any(isinstance(e, DoneEvent) for e in eventos)
    assert not any(isinstance(e, TokenEvent) for e in eventos)


@pytest.mark.asyncio
async def test_chamada_de_ferramenta_vira_tool_call_event():
    turno = RemoteTurn(
        text="",
        tool_calls=(
            RemoteToolCall(
                name="search_properties",
                arguments={"city": "belo horizonte", "purpose": "rent"},
                id="c1",
            ),
        ),
        finish_reason="tool_calls",
    )
    eventos = await _eventos(_Backend(turno))

    chamadas = [e for e in eventos if isinstance(e, ToolCallEvent)]
    assert len(chamadas) == 1
    assert chamadas[0].tool_name == "search_properties"
    assert chamadas[0].arguments["city"] == "belo horizonte"
    assert chamadas[0].call_id == "c1"
    assert chamadas[0].model_key == "remoto"
    # O Done vem DEPOIS da chamada: e ele que confirma o fim da volta.
    assert isinstance(eventos[-1], DoneEvent)


@pytest.mark.asyncio
async def test_texto_e_ferramenta_na_mesma_volta():
    # Uma resposta pode dizer algo E pedir ferramenta. Perder o texto faria a
    # conversa gravada ter a pergunta e nenhuma fala do modelo.
    turno = RemoteTurn(
        text="Vou verificar no catalogo.",
        tool_calls=(RemoteToolCall(name="t", arguments={}),),
    )
    eventos = await _eventos(_Backend(turno))

    assert [type(e).__name__ for e in eventos] == [
        "TokenEvent", "ToolCallEvent", "DoneEvent"
    ]


@pytest.mark.asyncio
async def test_varias_ferramentas_na_mesma_volta():
    turno = RemoteTurn(
        text="",
        tool_calls=(
            RemoteToolCall(name="a", arguments={}, id="1"),
            RemoteToolCall(name="b", arguments={}, id="2"),
        ),
    )
    eventos = await _eventos(_Backend(turno))
    assert [e.tool_name for e in eventos if isinstance(e, ToolCallEvent)] == ["a", "b"]


@pytest.mark.asyncio
async def test_ferramentas_sao_repassadas_ao_backend():
    backend = _Backend(RemoteTurn(text="ok"))
    ferramentas = [{"type": "function", "function": {"name": "t"}}]
    await _eventos(backend, tools=ferramentas)

    assert backend.chamadas[0]["tools"] == ferramentas


@pytest.mark.asyncio
async def test_falha_do_provedor_vira_error_event_e_nao_excecao():
    # Excecao aqui subiria pelo `async for` do orquestrador e derrubaria o SSE;
    # o laco espera poder terminar a volta e seguir.
    eventos = await _eventos(_BackendQueExplode())

    assert len(eventos) == 1
    assert isinstance(eventos[0], ErrorEvent)
    assert "400" in eventos[0].message


@pytest.mark.asyncio
async def test_teto_estourado_sem_resposta_e_dito_em_vez_de_entregue_em_branco():
    turno = RemoteTurn(text="", tool_calls=(), finish_reason="length")
    eventos = await _eventos(_Backend(turno))

    assert isinstance(eventos[0], ErrorEvent)
    assert "ceiling" in eventos[0].message
    # E NAO emite Done: a volta nao produziu nada que o laco possa continuar.
    assert not any(isinstance(e, DoneEvent) for e in eventos)


@pytest.mark.asyncio
async def test_teto_estourado_COM_texto_nao_e_erro():
    # Resposta truncada ainda e resposta. Trata-la como erro descartaria o que o
    # modelo conseguiu dizer.
    eventos = await _eventos(
        _Backend(RemoteTurn(text="parte da resposta", finish_reason="length"))
    )
    assert not any(isinstance(e, ErrorEvent) for e in eventos)
    assert isinstance(eventos[-1], DoneEvent)


@pytest.mark.asyncio
async def test_ensure_e_unload_nao_fazem_nada_e_nao_quebram():
    runtime = RemoteRuntime(_Backend())
    assert await runtime.ensure_model(SPEC, PARAMS) is None
    assert await runtime.unload(SPEC) is None


@pytest.mark.asyncio
async def test_cumpre_o_protocolo_do_runtime():
    from delphi_app.runtime.base import RuntimeAdapter

    assert isinstance(RemoteRuntime(_Backend()), RuntimeAdapter)
