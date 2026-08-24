"""Ponte de compatibilidade para o pacote `delphi`.

Os modulos independentes de dominio migraram para `delphi` (spec §4.1). Este
modulo reexporta o que a aplicacao ja consumia, para que a migracao nao
obrigue a tocar em `api.py` e `runner.py` no mesmo commit.

Codigo NOVO deve importar de `delphi` diretamente.
"""

from delphi.backends import JudgeError, detect_backend
from delphi.battery import Case, Expectation, load_battery
from delphi.judge_schema import JudgePayload, Judgment
from delphi.objective import CheckResult, score_objective
from morada_arena.eval.judge import (
    JudgeCache,
    JudgeUnavailable,
    judge_pair,
    render_payload,
)

__all__ = [
    "Case",
    "CheckResult",
    "Expectation",
    "JudgeCache",
    "JudgeError",
    "JudgePayload",
    "JudgeUnavailable",
    "Judgment",
    "detect_backend",
    "judge_pair",
    "load_battery",
    "render_payload",
    "score_objective",
]
