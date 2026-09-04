"""Fan-out de uma mensagem para 1 ou 2 modelos, com paridade garantida."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable
from typing import AsyncIterator

from delphi_app.config import AppConfig, GenerationParams, ModelSpec
from delphi_app.runtime.base import (
    DoneEvent,
    ErrorEvent,
    RuntimeAdapter,
    StreamEvent,
    Timings,
    ToolCallEvent,
    ToolResultEvent,
    TokenEvent,
)
from delphi_app.tools.registry import MAX_TOOL_ITERATIONS, ToolRegistry
from delphi_app.tools.execution import (
    ToolExecutionContext,
    ToolExecutionRouter,
    ToolPolicy,
)

_SENTINEL = object()
logger = logging.getLogger(__name__)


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
        # Sem sinal explicito, o caminho seguro e nao anunciar catalogo: o CLI
        # nao compoe executor de banco e nao deve oferecer uma ferramenta que
        # inevitavelmente responderia indisponivel.
        self._catalog_ready = catalog_ready or (lambda: False)

    async def run_turn(
        self,
        message: str,
        target_keys: list[str],
        history: list[dict],
        seed: int,
        catalog_context: str | None = None,
        tool_policy: ToolPolicy | None = None,
        turn_id: str | None = None,
        lead_context_id: str | None = None,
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
            contexto = self._contexto(
                specs[0], tool_policy, turn_id, lead_context_id
            )
            try:
                async for event in self._run_one(
                    specs[0], messages, params, tools, contexto
                ):
                    yield event
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - keep the SSE contract alive
                logger.exception("Model stream failed for target %s", specs[0].key)
                yield ErrorEvent(
                    model_key=specs[0].key,
                    message="Model generation failed unexpectedly.",
                )
            return

        queue: asyncio.Queue = asyncio.Queue()

        async def pump(spec: ModelSpec) -> None:
            try:
                contexto = self._contexto(spec, tool_policy, turn_id, lead_context_id)
                async for event in self._run_one(
                    spec, messages, params, tools, contexto
                ):
                    await queue.put(event)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - isolate one Arena column
                logger.exception("Model stream failed for target %s", spec.key)
                await queue.put(
                    ErrorEvent(
                        model_key=spec.key,
                        message="Model generation failed unexpectedly.",
                    )
                )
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
            await asyncio.gather(*tasks, return_exceptions=True)

    @staticmethod
    def _contexto(
        spec: ModelSpec,
        policy: ToolPolicy | None,
        turn_id: str | None,
        lead_context_id: str | None,
    ) -> ToolExecutionContext | None:
        if policy is None:
            return None
        if turn_id is None or lead_context_id is None:
            raise ValueError("Tool policy requires server-owned turn and lead ids.")
        return ToolExecutionContext(
            model_key=spec.key,
            turn_id=turn_id,
            policy=policy,
            lead_context_id=lead_context_id,
        )

    async def _run_one(
        self,
        spec: ModelSpec,
        messages: list[dict],
        params: GenerationParams,
        tools: list[dict] | None,
        context: ToolExecutionContext | None = None,
    ) -> AsyncIterator[StreamEvent]:
        """Executa um modelo, fechando o loop agentico ate MAX_TOOL_ITERATIONS."""
        working = [dict(m) for m in messages]
        inicio = time.perf_counter()
        acumulados: list[Timings] = []

        for iteration in range(MAX_TOOL_ITERATIONS):
            pending: list[ToolCallEvent] = []
            last_done: DoneEvent | None = None
            round_content: list[str] = []

            async for event in self._runtime.chat_stream(spec, working, params, tools):
                if isinstance(event, ToolCallEvent):
                    pending.append(event)
                    yield event
                elif isinstance(event, DoneEvent):
                    last_done = event
                    acumulados.append(event.timings)
                else:
                    if isinstance(event, TokenEvent):
                        round_content.append(event.text)
                    yield event

            if not pending:
                if last_done is not None:
                    yield DoneEvent(
                        model_key=spec.key,
                        timings=_aggregate_timings(acumulados, inicio),
                    )
                else:
                    yield ErrorEvent(
                        model_key=spec.key,
                        message="Model stream ended without completion metadata.",
                    )
                return

            resultados: list[tuple[ToolCallEvent, dict | str]] = []
            for call in pending:
                try:
                    if context is None:
                        result = await self._router.execute(
                            call.tool_name, call.arguments
                        )
                    else:
                        result = await self._router.execute(
                            call.tool_name, call.arguments, context=context
                        )
                except Exception:  # noqa: BLE001 - SSE must survive tool failures.
                    logger.exception(
                        "Tool execution failed for %s on target %s",
                        call.tool_name,
                        spec.key,
                    )
                    result = {
                        "error": "tool_execution_failed",
                        "message": "Tool execution failed.",
                    }
                yield ToolResultEvent(
                    model_key=spec.key,
                    tool_name=call.tool_name,
                    result=result,
                    call_id=call.call_id,
                    outcome=(result.get("status") if isinstance(result, dict) else None),
                    proposal_id=(
                        result.get("proposal_id") if isinstance(result, dict) else None
                    ),
                    lead_context_id=(
                        result.get("lead_context_id") if isinstance(result, dict) else None
                    ),
                )

                resultados.append((call, result))

            chamadas = []
            for call in pending:
                chamada = {
                    "function": {
                        "name": call.tool_name,
                        "arguments": call.arguments,
                    }
                }
                if call.call_id is not None:
                    chamada["id"] = call.call_id
                chamadas.append(chamada)
            working.append(
                {
                    "role": "assistant",
                    "content": "".join(round_content),
                    "tool_calls": chamadas,
                }
            )

            for call, result in resultados:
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
                if call.call_id is not None:
                    working[-1]["tool_call_id"] = call.call_id

            if iteration == MAX_TOOL_ITERATIONS - 1:
                yield ErrorEvent(
                    model_key=spec.key,
                    message=(
                        f"The model hit the ceiling of {MAX_TOOL_ITERATIONS} tool "
                        f"iterations this turn. Stopped so the session does not hang."
                    ),
                )
                if last_done is not None:
                    yield DoneEvent(
                        model_key=spec.key,
                        timings=_aggregate_timings(acumulados, inicio),
                    )
                return


def _aggregate_timings(values: list[Timings], started: float) -> Timings:
    """One public measurement for a possibly multi-round native tool loop."""
    if not values:
        return Timings(0.0, 0, 0, 0.0, (time.perf_counter() - started) * 1000)
    wall_ms = (time.perf_counter() - started) * 1000
    return Timings(
        ttft_ms=values[0].ttft_ms,
        prompt_tokens=sum(value.prompt_tokens for value in values),
        tokens_generated=sum(value.tokens_generated for value in values),
        generation_ms=sum(value.generation_ms for value in values),
        total_ms=max(wall_ms, sum(value.total_ms for value in values)),
    )
