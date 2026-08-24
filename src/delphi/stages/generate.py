"""Estagio de geracao: o caro em GPU.

Roda UM modelo por vez, com seed fixa por amostra. Nao e detalhe de
implementacao: e o procedimento que o R8 exige. Com os modelos disputando a
GPU, a ordem de reducao em ponto flutuante muda e as saidas divergem por ruido
numerico — o que contaminaria a comparacao que a bateria existe para fazer.

Escreve incrementalmente e retoma de onde parou. Uma bateria de centenas de
casos vai ser interrompida; perder as geracoes ja feitas seria perder horas de
GPU por um Ctrl-C.
"""

from __future__ import annotations

from typing import AsyncIterator, Protocol

from delphi.run.schema import Sample
from delphi.run.store import RunStore


class TurnRunner(Protocol):
    """O contrato minimo que a geracao precisa da aplicacao.

    Protocolo estrutural de proposito: `delphi` nao importa o orquestrador da
    aplicacao, e o orquestrador nao precisa saber que `delphi` existe.
    """

    def run_turn(
        self, message: str, model_keys: list[str], history: list[dict], seed: int
    ) -> AsyncIterator: ...


def sample_seed(base_seed: int, index: int) -> int:
    """Seed da amostra `index`.

    Deslocamento simples e suficiente e tem a propriedade que importa: e
    deterministico dado `(base_seed, index)`, entao o run e reproduzivel, e
    difere entre amostras, entao a variancia que o bootstrap mede existe de
    fato. Uma seed unica para todas as amostras faria as n saidas identicas e
    a variancia medida seria zero por construcao (spec §8.3).
    """
    return base_seed + index


async def generate(
    store: RunStore,
    runner: TurnRunner,
    model_keys: list[str],
    n_samples: int,
    base_seed: int,
) -> AsyncIterator[dict]:
    """Gera `n_samples` por (caso, modelo) e grava incrementalmente.

    Emite `{"type": "start"}`, um `{"type": "sample"}` por amostra nova e
    `{"type": "done"}` no fim.
    """
    cases = store.read_cases()
    total = len(cases) * len(model_keys) * n_samples

    # O que ja esta em disco nao e refeito.
    ja_feitas = {
        (s.case_id, s.model_key, s.index) for s in store.read_samples()
    }

    yield {
        "type": "start",
        "total": total,
        "already_done": len(ja_feitas),
        "models": list(model_keys),
        "n_samples": n_samples,
        "base_seed": base_seed,
    }

    feitas = 0
    for case in cases:
        for model_key in model_keys:
            for index in range(n_samples):
                if (case.id, model_key, index) in ja_feitas:
                    continue

                seed = sample_seed(base_seed, index)
                sample = await _run_one(runner, case, model_key, index, seed)
                store.append_sample(sample)
                feitas += 1

                yield {
                    "type": "sample",
                    "case_id": case.id,
                    "model_key": model_key,
                    "index": index,
                    "done": feitas,
                    "total": total,
                }

    yield {"type": "done", "generated": feitas, "total": total}


async def _run_one(
    runner: TurnRunner, case, model_key: str, index: int, seed: int
) -> Sample:
    """Roda um caso em UM modelo. Um por vez, nunca concorrente (R8)."""
    texto = ""
    tool_calls: list[dict] = []
    erro: str | None = None
    timings: dict | None = None

    async for evento in runner.run_turn(case.message, [model_key], case.history, seed):
        # Duck typing por atributo: o estagio nao importa os tipos de evento da
        # aplicacao, o que manteria a fronteira de `delphi` quebrada.
        if getattr(evento, "text", None):
            texto += evento.text
        elif getattr(evento, "tool_name", None) is not None:
            tool_calls.append(
                {"tool": evento.tool_name, "arguments": getattr(evento, "arguments", {})}
            )
        elif getattr(evento, "timings", None) is not None:
            timings = evento.timings.to_dict()
        elif getattr(evento, "message", None) is not None:
            erro = evento.message

    return Sample(
        case_id=case.id,
        model_key=model_key,
        index=index,
        seed=seed,
        text=texto,
        tool_calls=tool_calls,
        error=erro,
        timings=timings,
    )
