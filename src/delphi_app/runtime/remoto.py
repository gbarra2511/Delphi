"""O destino remoto como `RuntimeAdapter`, para herdar o laco que ja existe.

## Por que um runtime e nao um laco novo

O remoto fazia UMA chamada de texto sem `tools` (`relay.py`), e respondia "no
momento nao consigo consultar o catalogo" — medido contra o endpoint de verdade.
Todo turno que escalava por pergunta de catalogo entregava resposta PIOR que a
local, que e justamente o tipo de pergunta que escala.

A tentacao era escrever um laco de ferramenta para o remoto. Nao precisa:
`Orchestrator._run_one` ja fecha o ciclo pedido -> executa -> devolve -> repete,
com teto de iteracoes, emparelhamento de resultado e emissao de eventos. E
`RuntimeAdapter` (`runtime/base.py`) existe exatamente para "trocar Ollama por
outra coisa e implementar isto".

Entao o remoto entra pela porta que ja estava aberta. Um segundo laco conviveria
com o primeiro e divergiria dele na primeira correcao aplicada so a um.

## Uma volta, nao o laco

`chat_stream` faz UMA ida ao provedor e emite os eventos daquela volta. Quem
repete e `_run_one`. Confundir os dois faria o teto de `MAX_TOOL_ITERATIONS`
contar voltas de dois laços aninhados.

## Nao streama, e isso e dito na medicao

`chat/completions` sem `stream: true` devolve a resposta inteira de uma vez.
Emitir um `TokenEvent` unico e honesto; fatiar em pedacos falsos daria a
impressao de streaming que nao houve e faria a leitura de tok/s ser inventada.
Por isso `ttft_ms` recebe o tempo total da chamada: foi quando o primeiro (e
unico) pedaco chegou.
"""

from __future__ import annotations

import asyncio
import time
from typing import AsyncIterator

from delphi_app.config import GenerationParams, ModelSpec
from delphi_app.runtime.base import (
    DoneEvent,
    ErrorEvent,
    StreamEvent,
    Timings,
    TokenEvent,
    ToolCallEvent,
)

__all__ = ["RemoteRuntime"]

#: Teto de tokens de cada volta do remoto.
#:
#: Generoso de proposito: nos modelos de raciocinio os tokens de raciocinio
#: contam no mesmo teto, e um teto curto produz `finish_reason: "length"` com
#: conteudo VAZIO — a resposta remota chegaria em branco no meio da demonstracao.
#: Medido: 103 a 137 tokens de raciocinio numa resposta curta de catalogo.
MAX_TOKENS_POR_VOLTA = 4096


class RemoteRuntime:
    """`RuntimeAdapter` que fala com o backend remoto em vez do Ollama.

    `spec` e aceito para cumprir a interface e o `spec.key` viaja nos eventos,
    mas o MODELO vem do backend: quem responde e o deployment configurado, nao
    um peso no disco desta maquina.
    """

    def __init__(self, backend, *, max_tokens: int = MAX_TOKENS_POR_VOLTA) -> None:
        self._backend = backend
        self._max_tokens = max_tokens

    async def ensure_model(self, spec: ModelSpec, params: GenerationParams) -> None:
        """Nada a garantir: o modelo remoto nao e carregado por nos."""
        return None

    async def unload(self, spec: ModelSpec) -> None:
        """Nada a descarregar, pela mesma razao."""
        return None

    async def chat_stream(
        self,
        spec: ModelSpec,
        messages: list[dict],
        params: GenerationParams,
        tools: list[dict] | None,
    ) -> AsyncIterator[StreamEvent]:
        inicio = time.perf_counter()
        try:
            # `chat` e sincrono (httpx bloqueante). Chama-lo direto aqui
            # travaria o event loop durante toda a ida ao provedor, e com ele o
            # SSE de qualquer outra conversa aberta.
            turno = await asyncio.to_thread(
                self._backend.chat,
                messages,
                tools=tools,
                max_tokens=self._max_tokens,
            )
        except Exception as exc:  # noqa: BLE001 - fronteira do provedor
            yield ErrorEvent(model_key=spec.key, message=str(exc))
            return

        decorrido_ms = (time.perf_counter() - inicio) * 1000.0

        if turno.text:
            yield TokenEvent(model_key=spec.key, text=turno.text)

        for chamada in turno.tool_calls:
            yield ToolCallEvent(
                model_key=spec.key,
                tool_name=chamada.name,
                arguments=chamada.arguments,
                call_id=chamada.id,
            )

        # Teto estourado SEM texto e sem ferramenta e o pior resultado possivel:
        # o laco veria uma volta valida e vazia, e a conversa terminaria em
        # branco sem nada explicando por que. Dizer e melhor que entregar nada.
        if turno.finish_reason == "length" and not turno.text and not turno.tool_calls:
            yield ErrorEvent(
                model_key=spec.key,
                message=(
                    f"The remote model hit the {self._max_tokens}-token ceiling "
                    "before producing an answer."
                ),
            )
            return

        yield DoneEvent(
            model_key=spec.key,
            timings=Timings(
                # Sem streaming nao existe "tempo ate o primeiro token" menor que
                # o tempo total: o primeiro pedaco E a resposta inteira.
                ttft_ms=decorrido_ms,
                prompt_tokens=turno.prompt_tokens,
                tokens_generated=turno.completion_tokens,
                generation_ms=decorrido_ms,
                total_ms=decorrido_ms,
            ),
        )
