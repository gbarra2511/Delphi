"""Runtime falso para testes. Nao depende de GPU nem de rede."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import AsyncIterator

from morada_arena.config import GenerationParams, ModelSpec
from morada_arena.runtime.base import (
    DoneEvent,
    ErrorEvent,
    StreamEvent,
    Timings,
    TokenEvent,
)


@dataclass
class RecordedCall:
    """Registro do que o runtime recebeu — base do teste de paridade."""

    model_key: str
    messages: list[dict]
    params: GenerationParams
    tools: list[dict] | None


@dataclass
class FakeRuntime:
    """Reproduz roteiros de eventos.

    `scripts` mapeia model_key -> lista de itens. Um `str` vira TokenEvent;
    qualquer outro item e emitido como esta.
    """

    scripts: dict[str, list] = field(default_factory=dict)
    fail_with: str | None = None
    calls: list[RecordedCall] = field(default_factory=list)
    ensured: list[str] = field(default_factory=list)
    unloaded: list[str] = field(default_factory=list)

    async def ensure_model(self, spec: ModelSpec, params: GenerationParams) -> None:
        self.ensured.append(spec.key)

    async def unload(self, spec: ModelSpec) -> None:
        self.unloaded.append(spec.key)

    async def chat_stream(
        self,
        spec: ModelSpec,
        messages: list[dict],
        params: GenerationParams,
        tools: list[dict] | None,
    ) -> AsyncIterator[StreamEvent]:
        self.calls.append(
            RecordedCall(
                model_key=spec.key,
                messages=[dict(m) for m in messages],
                params=params,
                tools=tools,
            )
        )

        if self.fail_with is not None:
            yield ErrorEvent(model_key=spec.key, message=self.fail_with)
            return

        script = self.scripts.get(spec.key, [])
        token_count = 0
        for item in script:
            if isinstance(item, str):
                token_count += 1
                yield TokenEvent(model_key=spec.key, text=item)
            else:
                yield item

        yield DoneEvent(
            model_key=spec.key,
            timings=Timings(
                ttft_ms=10.0,
                prompt_tokens=5,
                tokens_generated=token_count,
                generation_ms=100.0,
                total_ms=150.0,
            ),
        )
