"""Fan-out de uma mensagem para 1 ou 2 modelos, com paridade garantida."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from typing import AsyncIterator

from delphi_app.config import AppConfig, GenerationParams, ModelSpec
from delphi_app.runtime.base import (
    DoneEvent,
    ErrorEvent,
    RuntimeAdapter,
    StreamEvent,
    ToolCallEvent,
    ToolResultEvent,
)
from delphi_app.tools.registry import MAX_TOOL_ITERATIONS, ToolRegistry
from delphi_app.tools.execution import ToolExecutionRouter

_SENTINEL = object()


def build_messages(
    system_prompt: str,
    history: list[dict],
    message: str,
    *,
    catalog_context: str | None = None,
) -> list[dict]:
    """Monta o payload canonico de mensagens. Um so, replicado por alvo."""
    messages: list[dict] = [{"role": "system", "content": system_prompt}]
    if catalog_context:
        messages.append({"role": "system", "content": catalog_context})
    messages.extend({"role": m["role"], "content": m["content"]} for m in history)
    messages.append({"role": "user", "content": message})
    return messages


class Orchestrator:
    """Coordena a execucao de um turno em um ou mais modelos."""

    def __init__(
        self,
        runtime: RuntimeAdapter,
        config: AppConfig,
        registry: ToolRegistry,
        router: ToolExecutionRouter | None = None,
        catalog_ready: Callable[[], bool] | None = None,
    ) -> None:
        self._runtime = runtime
        self._config = config
        self._registry = registry
        # O registro legado continua funcionando sem infraestrutura de catalogo:
        # o roteador padrao delega as ferramentas nao dependentes ao registro.
        self._router = router or ToolExecutionRouter(registry)
        self._catalog_ready = catalog_ready or (lambda: True)

    async def run_turn(
        self,
        message: str,
        target_keys: list[str],
        history: list[dict],
        seed: int,
        catalog_context: str | None = None,
    ) -> AsyncIterator[StreamEvent]:
        """Executa o turno nos alvos e multiplexa os eventos.

        O payload e montado UMA vez e replicado sem alteracao: toda diferenca
        entre as colunas deve vir do treino, nunca da configuracao.
        """
        specs = [self._config.by_key(key) for key in target_keys]

        params = self._config.params.with_seed(seed)
        messages = build_messages(
            params.system_prompt,
            history,
            message,
            catalog_context=catalog_context,
        )
        # Calculado uma vez por turno: os dois modelos recebem o MESMO conjunto
        # de schemas, e uma eventual mudanca de disponibilidade so vale no
        # proximo turno.
        tools = self._registry.active_schemas(catalog_ready=self._catalog_ready()) or None

        if len(specs) == 1:
            async for event in self._run_one(specs[0], messages, params, tools):
                yield event
            return

        queue: asyncio.Queue = asyncio.Queue()

        async def pump(spec: ModelSpec) -> None:
            try:
                async for event in self._run_one(spec, messages, params, tools):
                    await queue.put(event)
            finally:
                await queue.put(_SENTINEL)

        tasks = [asyncio.create_task(pump(spec)) for spec in specs]
        remaining = len(tasks)
        try:
            while remaining > 0:
                item = await queue.get()
                if item is _SENTINEL:
                    remaining -= 1
                    continue
                yield item
        finally:
            for task in tasks:
                task.cancel()

    async def _run_one(
        self,
        spec: ModelSpec,
        messages: list[dict],
        params: GenerationParams,
        tools: list[dict] | None,
    ) -> AsyncIterator[StreamEvent]:
        """Executa um modelo, fechando o loop agentico ate MAX_TOOL_ITERATIONS."""
        working = [dict(m) for m in messages]

        for iteration in range(MAX_TOOL_ITERATIONS):
            pending: list[ToolCallEvent] = []
            last_done: DoneEvent | None = None

            async for event in self._runtime.chat_stream(spec, working, params, tools):
                if isinstance(event, ToolCallEvent):
                    pending.append(event)
                    yield event
                elif isinstance(event, DoneEvent):
                    last_done = event
                else:
                    yield event

            if not pending:
                if last_done is not None:
                    yield last_done
                return

            for call in pending:
                try:
                    result = await self._router.execute(call.tool_name, call.arguments)
                except Exception:  # noqa: BLE001 - SSE must survive tool failures.
                    result = {
                        "error": "tool_execution_failed",
                        "message": "Tool execution failed.",
                    }
                yield ToolResultEvent(
                    model_key=spec.key,
                    tool_name=call.tool_name,
                    result=result,
                )
                working.append(
                    {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {"function": {"name": call.tool_name, "arguments": call.arguments}}
                        ],
                    }
                )
                working.append(
                    {
                        "role": "tool",
                        # Texto vai CRU. No dataset real varias ferramentas
                        # devolvem texto formatado, e os modelos foram
                        # fine-tunados nesse formato — embrulhar em JSON mudaria
                        # o que eles viram no treino.
                        "content": (
                            result
                            if isinstance(result, str)
                            else json.dumps(result, ensure_ascii=False)
                        ),
                        "name": call.tool_name,
                    }
                )

            if iteration == MAX_TOOL_ITERATIONS - 1:
                yield ErrorEvent(
                    model_key=spec.key,
                    message=(
                        f"The model hit the ceiling of {MAX_TOOL_ITERATIONS} tool "
                        f"iterations this turn. Stopped so the session does not hang."
                    ),
                )
                if last_done is not None:
                    yield last_done
                return
