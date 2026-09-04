"""Contrato do runtime de inferencia e tipos de evento do stream."""

from __future__ import annotations

from dataclasses import dataclass
from typing import AsyncIterator, Protocol, runtime_checkable

from delphi_app.config import GenerationParams, ModelSpec

NS_PER_MS = 1_000_000


@dataclass(frozen=True)
class Timings:
    """Metricas de uma resposta. Duracoes em milissegundos."""

    ttft_ms: float
    prompt_tokens: int
    tokens_generated: int
    generation_ms: float
    total_ms: float

    @property
    def tokens_per_second(self) -> float:
        if self.generation_ms <= 0:
            return 0.0
        return self.tokens_generated / (self.generation_ms / 1000.0)

    @classmethod
    def from_ollama(cls, payload: dict, ttft_ms: float) -> Timings:
        """Constroi a partir do payload final do Ollama (duracoes em ns)."""
        return cls(
            ttft_ms=ttft_ms,
            prompt_tokens=int(payload.get("prompt_eval_count", 0) or 0),
            tokens_generated=int(payload.get("eval_count", 0) or 0),
            generation_ms=float(payload.get("eval_duration", 0) or 0) / NS_PER_MS,
            total_ms=float(payload.get("total_duration", 0) or 0) / NS_PER_MS,
        )

    def to_dict(self) -> dict:
        return {
            "ttft_ms": round(self.ttft_ms, 1),
            "prompt_tokens": self.prompt_tokens,
            "tokens_generated": self.tokens_generated,
            "generation_ms": round(self.generation_ms, 1),
            "total_ms": round(self.total_ms, 1),
            "tokens_per_second": round(self.tokens_per_second, 1),
        }


@dataclass(frozen=True)
class TokenEvent:
    model_key: str
    text: str


@dataclass(frozen=True)
class ToolCallEvent:
    model_key: str
    tool_name: str
    arguments: dict
    call_id: str | None = None


@dataclass(frozen=True)
class ToolResultEvent:
    model_key: str
    tool_name: str
    #: `str` quando o mock devolve texto formatado, como varias ferramentas do
    #: dataset real fazem.
    result: dict | str
    call_id: str | None = None
    #: Metadados aditivos para interfaces de auditoria. O resultado continua
    #: sendo o payload reinserido no protocolo nativo do modelo.
    outcome: str | None = None
    proposal_id: str | None = None
    lead_context_id: str | None = None


@dataclass(frozen=True)
class DoneEvent:
    model_key: str
    timings: Timings


@dataclass(frozen=True)
class ErrorEvent:
    model_key: str
    message: str


StreamEvent = TokenEvent | ToolCallEvent | ToolResultEvent | DoneEvent | ErrorEvent


@runtime_checkable
class RuntimeAdapter(Protocol):
    """Interface do runtime. Trocar Ollama por llama.cpp e implementar isto."""

    async def ensure_model(self, spec: ModelSpec, params: GenerationParams) -> None:
        """Garante que o modelo esta registrado e pronto para receber chat."""
        ...

    def chat_stream(
        self,
        spec: ModelSpec,
        messages: list[dict],
        params: GenerationParams,
        tools: list[dict] | None,
    ) -> AsyncIterator[StreamEvent]:
        """Streama a resposta do modelo como eventos."""
        ...

    async def unload(self, spec: ModelSpec) -> None:
        """Descarrega o modelo da memoria."""
        ...
