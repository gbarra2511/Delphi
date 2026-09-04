"""Fan-out de uma mensagem para 1 ou 2 modelos, com paridade garantida."""

from __future__ import annotations

import asyncio
import json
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

_SENTINEL = object()


def build_messages(system_prompt: str, history: list[dict], message: str) -> list[dict]:
    """Monta o payload canonico de mensagens. Um so, replicado por alvo."""
    messages: list[dict] = [{"role": "system", "content": system_prompt}]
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
    ) -> None:
        self._runtime = runtime
        self._config = config
        self._registry = registry

    async def run_turn(
        self,
        message: str,
        target_keys: list[str],
        history: list[dict],
        seed: int,
    ) -> AsyncIterator[StreamEvent]:
        """Executa o turno nos alvos e multiplexa os eventos.

        O payload e montado UMA vez e replicado sem alteracao: toda diferenca
        entre as colunas deve vir do treino, nunca da configuracao.
        """
        specs = [self._config.by_key(key) for key in target_keys]

        params = self._config.params.with_seed(seed)
        messages = build_messages(params.system_prompt, history, message)
        tools = self._registry.active_schemas() or None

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
        user_messages = [
            str(item.get("content") or "")
            for item in messages
            if item.get("role") == "user"
        ]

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
                result = self._registry.execute(
                    call.tool_name,
                    call.arguments,
                    user_messages=user_messages,
                )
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
