"""Runtime baseado no Ollama. Metal no Mac, CUDA no PC — o Ollama resolve."""

from __future__ import annotations

import asyncio
import json
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import AsyncIterator

import httpx

from delphi.backends import ollama_host

from delphi_app.config import GenerationParams, ModelSpec
from delphi_app.runtime.base import (
    DoneEvent,
    ErrorEvent,
    StreamEvent,
    Timings,
    TokenEvent,
    ToolCallEvent,
)

#: O endereco vem de `delphi.backends`, que le `OLLAMA_HOST`. Nao e reexport
#: por conveniencia: era uma constante cravada aqui, outra em `setup.py` e uma
#: terceira na tabela de provedores, e nenhuma lia a variavel de ambiente.
DEFAULT_BASE_URL = ollama_host()
KEEP_ALIVE = "30m"
# Limites finitos por operacao. O `read` e um timeout de inatividade entre
# chunks, nao um teto para toda a geracao: respostas longas continuam enquanto
# o Ollama estiver enviando dados, mas uma conexao travada nao prende a Arena.
OLLAMA_TIMEOUT = httpx.Timeout(connect=10.0, read=300.0, write=30.0, pool=10.0)


class OllamaUnavailable(RuntimeError):
    """O Ollama nao esta acessivel. A mensagem carrega o passo de correcao."""


@dataclass(frozen=True)
class AccelerationReport:
    """Se o modelo esta na GPU. `using_gpu is None` significa indeterminado."""

    using_gpu: bool | None
    warning: str | None = None


class OllamaRuntime:
    """Implementacao de RuntimeAdapter sobre a API HTTP do Ollama."""

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url
        self._client = client
        self._injected = client is not None
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def _http(self) -> httpx.AsyncClient:
        """Client preso ao loop corrente.

        O bootstrap roda sob `asyncio.run`, que fecha o loop ao terminar; o
        uvicorn abre outro em seguida. Um client criado no construtor ficaria
        amarrado ao loop morto e toda requisicao falharia com
        "Event loop is closed". Criar sob demanda resolve.
        """
        if self._injected:
            return self._client  # type: ignore[return-value]

        loop = asyncio.get_running_loop()
        if self._client is None or self._loop is not loop:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                timeout=OLLAMA_TIMEOUT,
            )
            self._loop = loop
        return self._client

    async def health_check(self) -> list[str]:
        """Retorna os modelos registrados. Levanta OllamaUnavailable se offline."""
        try:
            resp = await self._http.get("/api/tags")
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise OllamaUnavailable(
                "Could not reach Ollama at "
                f"{self._base_url}.\n"
                "Check that it is installed and running:\n"
                "  1. Install: https://ollama.com/download\n"
                "  2. Start:   ollama serve"
            ) from exc
        return [m["name"] for m in resp.json().get("models", [])]

    async def detect_acceleration(self) -> AccelerationReport:
        """Detecta fallback para CPU comparando tamanho total e residente em VRAM.

        Importa porque rodar em CPU derruba o throughput em uma ordem de
        grandeza — as metricas exibidas ficariam sem sentido.
        """
        try:
            resp = await self._http.get("/api/ps")
            resp.raise_for_status()
        except httpx.HTTPError:
            return AccelerationReport(
                using_gpu=None,
                warning="Could not determine whether inference is using the GPU.",
            )

        loaded = resp.json().get("models") or []
        if not loaded:
            return AccelerationReport(using_gpu=None)

        for model in loaded:
            total = int(model.get("size", 0) or 0)
            in_vram = int(model.get("size_vram", 0) or 0)
            name = model.get("name", "?")

            if total > 0 and in_vram == 0:
                return AccelerationReport(
                    using_gpu=False,
                    warning=(
                        f"Model '{name}' is running on CPU, with no GPU acceleration. "
                        "Generation is orders of magnitude slower, and the tokens/s "
                        "shown here do not represent real performance."
                    ),
                )
            if total > 0 and in_vram < total:
                pct = round(100 * in_vram / total)
                return AccelerationReport(
                    using_gpu=False,
                    warning=(
                        f"Model '{name}' is partially offloaded to the GPU ({pct}% in VRAM). "
                        "The tokens/s figures come out below expected performance."
                    ),
                )

        return AccelerationReport(using_gpu=True)

    def build_modelfile(self, spec: ModelSpec, params: GenerationParams) -> str:
        """Modelfile com os parametros fixados — identico para todos os modelos."""
        return (
            f"FROM {spec.gguf_path}\n"
            f'SYSTEM """{params.system_prompt}"""\n'
            f"PARAMETER num_ctx {params.num_ctx}\n"
            f"PARAMETER temperature {params.temperature}\n"
            f"PARAMETER top_p {params.top_p}\n"
            f"PARAMETER top_k {params.top_k}\n"
        )

    async def ensure_model(self, spec: ModelSpec, params: GenerationParams) -> None:
        """Registra o modelo a partir do GGUF local.

        Usa o CLI `ollama create` em vez de POST /api/create: a rota HTTP so
        aceita nomes do registry ou blobs previamente enviados, enquanto o CLI
        importa um arquivo do disco diretamente. O binario acompanha qualquer
        instalacao do Ollama, entao nao e dependencia nova.
        """
        modelfile = self.build_modelfile(spec, params)

        with tempfile.NamedTemporaryFile(
            "w", suffix=".Modelfile", delete=False, encoding="utf-8"
        ) as fh:
            fh.write(modelfile)
            modelfile_path = fh.name

        try:
            proc = await asyncio.create_subprocess_exec(
                "ollama",
                "create",
                spec.ollama_name,
                "-f",
                modelfile_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            stdout, _ = await proc.communicate()
        except FileNotFoundError as exc:
            raise OllamaUnavailable(
                "The 'ollama' executable was not found on PATH.\n"
                "It ships with the Ollama install: https://ollama.com/download"
            ) from exc
        finally:
            Path(modelfile_path).unlink(missing_ok=True)

        if proc.returncode != 0:
            detail = (stdout or b"").decode("utf-8", "replace").strip()
            raise OllamaUnavailable(
                f"Failed to register model '{spec.ollama_name}' with Ollama.\n"
                f"Check that the file exists: {spec.gguf_path}\n"
                f"Detail: {detail}"
            )

    async def unload(self, spec: ModelSpec) -> None:
        """Descarrega o modelo (keep_alive 0)."""
        try:
            await self._http.post(
                "/api/generate",
                json={"model": spec.ollama_name, "keep_alive": 0},
            )
        except httpx.HTTPError:
            pass  # descarregar e best-effort

    async def chat_stream(
        self,
        spec: ModelSpec,
        messages: list[dict],
        params: GenerationParams,
        tools: list[dict] | None,
    ) -> AsyncIterator[StreamEvent]:
        payload: dict = {
            "model": spec.ollama_name,
            "messages": messages,
            "stream": True,
            # Qwen3 otherwise spends hundreds of hidden reasoning tokens before
            # a two-line customer-service answer.  The Arena compares answers,
            # not private chains of thought, and needs interactive latency.
            "think": False,
            "keep_alive": KEEP_ALIVE,
            "options": params.to_ollama_options(),
        }
        if tools:
            payload["tools"] = tools

        started = time.perf_counter()
        ttft_ms: float | None = None

        try:
            async with self._http.stream("POST", "/api/chat", json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue  # linha corrompida: ignora, nao derruba o turno

                    message = chunk.get("message") or {}

                    for call in message.get("tool_calls") or []:
                        fn = call.get("function") or {}
                        yield ToolCallEvent(
                            model_key=spec.key,
                            tool_name=fn.get("name", "<sem-nome>"),
                            arguments=_parse_arguments(fn.get("arguments")),
                            call_id=call.get("id"),
                        )

                    content = message.get("content")
                    if content:
                        if ttft_ms is None:
                            ttft_ms = (time.perf_counter() - started) * 1000.0
                        yield TokenEvent(model_key=spec.key, text=content)

                    if chunk.get("done"):
                        if ttft_ms is None:
                            ttft_ms = (time.perf_counter() - started) * 1000.0
                        yield DoneEvent(
                            model_key=spec.key,
                            timings=Timings.from_ollama(chunk, ttft_ms=ttft_ms),
                        )
                        return
        except httpx.HTTPError as exc:
            yield ErrorEvent(
                model_key=spec.key,
                message=(
                    f"Falha ao gerar com '{spec.ollama_name}'. "
                    f"O Ollama respondeu com erro ou ficou indisponivel. Detalhe: {exc}"
                ),
            )


def _parse_arguments(raw) -> dict:
    """Normaliza argumentos de tool call. Nunca levanta excecao."""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return {"_raw": raw}
        return parsed if isinstance(parsed, dict) else {"_raw": raw}
    if raw is None:
        return {}
    return {"_raw": str(raw)}
