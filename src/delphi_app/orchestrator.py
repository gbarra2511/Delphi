"""Fan-out de uma mensagem para 1 ou 2 modelos, com paridade garantida."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import AsyncIterator

from delphi_app.config import AppConfig, GenerationParams, ModelSpec
from delphi_app.conversation_intent import (
    CONSULTANT_WORKFLOW,
    explicit_search_state,
    handoff_arguments,
    render_conversation_state,
    should_search_properties,
)
from delphi_app.runtime.base import (
    DoneEvent,
    ErrorEvent,
    RuntimeAdapter,
    StreamEvent,
    Timings,
    TokenEvent,
    ToolCallEvent,
    ToolResultEvent,
)
from delphi_app.tools.execution import ToolExecutionContext, ToolExecutionRouter
from delphi_app.tools.registry import MAX_TOOL_ITERATIONS, ToolRegistry

_SENTINEL = object()
logger = logging.getLogger(__name__)


def build_messages(
    system_prompt: str,
    history: list[dict],
    message: str,
    catalog_context: str | None = None,
) -> list[dict]:
    """Monta o payload canonico de mensagens. Um so, replicado por alvo.

    Alguns templates locais so aplicam integralmente a primeira mensagem de
    sistema. Por isso politica, estado e catalogo formam UM bloco, em vez de
    mensagens ``system`` consecutivas que um modelo pode ignorar.
    """
    system_sections = [system_prompt, CONSULTANT_WORKFLOW]
    if catalog_context:
        system_sections.append(catalog_context)
    if state_context := render_conversation_state(history, message):
        system_sections.append(state_context)
    messages: list[dict] = [
        {"role": "system", "content": "\n\n".join(system_sections)}
    ]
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
    ) -> None:
        self._runtime = runtime
        self._config = config
        self._registry = registry
        # Sem executores especializados, o roteador preserva o comportamento
        # legado e delega ao ToolRegistry. API e catalogo podem injetar suas
        # implementacoes sem alterar o protocolo do orquestrador.
        self._router = router or ToolExecutionRouter(registry)

    async def run_turn(
        self,
        message: str,
        target_keys: list[str],
        history: list[dict],
        seed: int,
        *,
        history_by_model: dict[str, list[dict]] | None = None,
        catalog_context_by_model: dict[str, str | None] | None = None,
        execution_contexts: dict[str, ToolExecutionContext] | None = None,
        catalog_ready: bool = True,
    ) -> AsyncIterator[StreamEvent]:
        """Executa o turno nos alvos e multiplexa os eventos.

        O payload e montado UMA vez e replicado sem alteracao: toda diferenca
        entre as colunas deve vir do treino, nunca da configuracao.
        """
        specs = [self._config.by_key(key) for key in target_keys]

        params = self._config.params.with_seed(seed)
        messages_by_model = {
            spec.key: build_messages(
                params.system_prompt,
                (history_by_model or {}).get(spec.key, history),
                message,
                (catalog_context_by_model or {}).get(spec.key),
            )
            for spec in specs
        }
        tools = self._registry.active_schemas(catalog_ready=catalog_ready) or None

        # Search is infrastructure, not a guessing game for a 4B model.  Once
        # the user has explicitly supplied the two required slots, run the
        # same catalog query for every candidate and compare how they use the
        # same evidence.  The synthetic events keep provenance/UI identical to
        # a native tool call, while the original user text remains untouched in
        # the audit log.
        state_history = (history_by_model or {}).get(specs[0].key, history)
        state = explicit_search_state(state_history, message)
        current_catalog = (catalog_context_by_model or {}).get(specs[0].key)
        state_already_loaded = bool(
            current_catalog
            and all(f'"{key}":"{value}"' in current_catalog.casefold() for key, value in state.items())
        )
        auto_search = (
            catalog_ready
            and set(state) >= {"city", "purpose"}
            and should_search_properties(state_history, message)
            and not state_already_loaded
            and any(
                schema.get("function", {}).get("name") == "search_properties"
                for schema in tools or []
            )
        )
        if auto_search:
            for spec in specs:
                model_history = (history_by_model or {}).get(spec.key, history)
                user_messages = [
                    str(item.get("content") or "")
                    for item in [
                        *model_history,
                        {"role": "user", "content": message},
                    ]
                    if item.get("role") == "user"
                ]
                call_id = f"delphi-search-{spec.key}-{seed}"
                arguments = dict(state)
                yield ToolCallEvent(
                    model_key=spec.key,
                    tool_name="search_properties",
                    arguments=arguments,
                    call_id=call_id,
                )
                result = await self._router.execute(
                    "search_properties",
                    arguments,
                    context=(execution_contexts or {}).get(spec.key),
                    user_messages=user_messages,
                )
                yield ToolResultEvent(
                    model_key=spec.key,
                    tool_name="search_properties",
                    result=result,
                    call_id=call_id,
                )
                # Small local models follow a native tool-result turn much more
                # reliably than a prose/system summary of the same JSON.  This
                # also mirrors exactly what `_run_one` does after a model-owned
                # call, so fine-tuned tool templates see the protocol they were
                # trained on.
                messages_by_model[spec.key].extend(
                    [
                        {
                            "role": "assistant",
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": call_id,
                                    "function": {
                                        "name": "search_properties",
                                        "arguments": arguments,
                                    },
                                }
                            ],
                        },
                        {
                            "role": "tool",
                            "content": (
                                result
                                if isinstance(result, str)
                                else json.dumps(result, ensure_ascii=False)
                            ),
                            "name": "search_properties",
                            "tool_call_id": call_id,
                        },
                    ]
                )
            remaining = [
                schema
                for schema in tools or []
                if schema.get("function", {}).get("name") != "search_properties"
            ]
            tools = remaining or None

        # Um encaminhamento é uma ação operacional, não uma frase de cortesia.
        # Modelos pequenos às vezes dizem que encaminharam sem emitir a chamada.
        # Quando TODOS os contextos resolvem o imóvel sem ambiguidade, fazemos a
        # mesma chamada para cada candidato e deixamos que eles comparem como
        # comunicam o mesmo resultado real.
        handoff_by_model = {
            spec.key: handoff_arguments(
                message, (catalog_context_by_model or {}).get(spec.key)
            )
            for spec in specs
        }
        handoff_available = any(
            schema.get("function", {}).get("name") == "handoff_to_broker"
            for schema in tools or []
        )
        auto_handoff = handoff_available and all(handoff_by_model.values())
        if auto_handoff:
            for spec in specs:
                arguments = dict(handoff_by_model[spec.key] or {})
                model_history = (history_by_model or {}).get(spec.key, history)
                user_messages = [
                    str(item.get("content") or "")
                    for item in [*model_history, {"role": "user", "content": message}]
                    if item.get("role") == "user"
                ]
                call_id = f"delphi-handoff-{spec.key}-{seed}"
                yield ToolCallEvent(
                    model_key=spec.key,
                    tool_name="handoff_to_broker",
                    arguments=arguments,
                    call_id=call_id,
                )
                result = await self._router.execute(
                    "handoff_to_broker",
                    arguments,
                    context=(execution_contexts or {}).get(spec.key),
                    user_messages=user_messages,
                )
                yield ToolResultEvent(
                    model_key=spec.key,
                    tool_name="handoff_to_broker",
                    result=result,
                    call_id=call_id,
                )
                messages_by_model[spec.key].extend(
                    [
                        {
                            "role": "assistant",
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": call_id,
                                    "function": {
                                        "name": "handoff_to_broker",
                                        "arguments": arguments,
                                    },
                                }
                            ],
                        },
                        {
                            "role": "tool",
                            "content": (
                                result
                                if isinstance(result, str)
                                else json.dumps(result, ensure_ascii=False)
                            ),
                            "name": "handoff_to_broker",
                            "tool_call_id": call_id,
                        },
                    ]
                )
            tools = [
                schema
                for schema in tools or []
                if schema.get("function", {}).get("name") != "handoff_to_broker"
            ] or None

        if len(specs) == 1:
            try:
                async for event in self._run_one(
                    specs[0],
                    messages_by_model[specs[0].key],
                    params,
                    tools,
                    (execution_contexts or {}).get(specs[0].key),
                ):
                    yield event
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - mantem o contrato do stream
                logger.exception("Model stream failed for target %s", specs[0].key)
                yield ErrorEvent(
                    model_key=specs[0].key,
                    message="Model generation failed unexpectedly.",
                )
            return

        queue: asyncio.Queue = asyncio.Queue()

        async def pump(spec: ModelSpec) -> None:
            try:
                async for event in self._run_one(
                    spec,
                    messages_by_model[spec.key],
                    params,
                    tools,
                    (execution_contexts or {}).get(spec.key),
                ):
                    await queue.put(event)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - uma coluna nao derruba a outra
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
            # Consumir cancelamentos/excecoes evita tasks orfas e warnings no
            # event loop quando o cliente encerra o SSE antes do fim.
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _run_one(
        self,
        spec: ModelSpec,
        messages: list[dict],
        params: GenerationParams,
        tools: list[dict] | None,
        execution_context: ToolExecutionContext | None = None,
    ) -> AsyncIterator[StreamEvent]:
        """Executa um modelo, fechando o loop agentico ate MAX_TOOL_ITERATIONS."""
        working = [dict(m) for m in messages]
        user_messages = [
            str(item.get("content") or "")
            for item in messages
            if item.get("role") == "user"
        ]
        started = time.perf_counter()
        accumulated_timings: list[Timings] = []

        for iteration in range(MAX_TOOL_ITERATIONS):
            pending: list[ToolCallEvent] = []
            last_done: DoneEvent | None = None
            round_content: list[str] = []
            stream_error = False

            async for event in self._runtime.chat_stream(spec, working, params, tools):
                if isinstance(event, ToolCallEvent):
                    pending.append(event)
                    yield event
                elif isinstance(event, DoneEvent):
                    last_done = event
                    accumulated_timings.append(event.timings)
                else:
                    if isinstance(event, TokenEvent):
                        round_content.append(event.text)
                    elif isinstance(event, ErrorEvent):
                        stream_error = True
                    yield event

            if stream_error:
                return

            # Uma rodada interrompida nao pode executar efeitos colaterais nem
            # fingir que concluiu. O Done e a confirmacao de que o runtime
            # terminou de produzir a mensagem e seus tool calls.
            if last_done is None:
                yield ErrorEvent(
                    model_key=spec.key,
                    message="Model stream ended without completion metadata.",
                )
                return

            if not pending:
                yield DoneEvent(
                    model_key=spec.key,
                    timings=_aggregate_timings(accumulated_timings, started),
                )
                return

            results: list[tuple[ToolCallEvent, dict | str]] = []
            for call in pending:
                try:
                    result = await self._router.execute(
                        call.tool_name,
                        call.arguments,
                        context=execution_context,
                        user_messages=user_messages,
                    )
                except Exception:  # noqa: BLE001 - ferramenta nao derruba o turno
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
                )
                results.append((call, result))

            # Uma resposta do assistant pode conter texto e varias chamadas. O
            # protocolo precisa ser reinserido como uma unica mensagem; criar
            # uma mensagem por chamada altera a ordem e perde o texto anterior.
            tool_calls: list[dict] = []
            for call in pending:
                tool_call = {
                    "function": {
                        "name": call.tool_name,
                        "arguments": call.arguments,
                    }
                }
                if call.call_id is not None:
                    tool_call["id"] = call.call_id
                tool_calls.append(tool_call)

            working.append(
                {
                    "role": "assistant",
                    "content": "".join(round_content),
                    "tool_calls": tool_calls,
                }
            )

            for call, result in results:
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
                yield DoneEvent(
                    model_key=spec.key,
                    timings=_aggregate_timings(accumulated_timings, started),
                )
                return


def _aggregate_timings(values: list[Timings], started: float) -> Timings:
    """Agrega todas as rodadas de um turno com tools em uma unica medicao."""
    if not values:
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        return Timings(0.0, 0, 0, 0.0, elapsed_ms)

    wall_ms = (time.perf_counter() - started) * 1000.0
    return Timings(
        # TTFT e o tempo ate o primeiro evento da primeira geracao, nao a soma
        # das latencias de cada continuacao.
        ttft_ms=values[0].ttft_ms,
        prompt_tokens=sum(value.prompt_tokens for value in values),
        tokens_generated=sum(value.tokens_generated for value in values),
        generation_ms=sum(value.generation_ms for value in values),
        total_ms=max(wall_ms, sum(value.total_ms for value in values)),
    )
