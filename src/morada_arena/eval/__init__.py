"""Bateria de avaliacao: casos com gabarito + juiz opcional na nuvem."""

from morada_arena.eval.battery import Case, Expectation, load_battery
from morada_arena.eval.objective import CheckResult, score_objective
from morada_arena.eval.backends import JudgeError, detect_backend
from morada_arena.eval.judge import JudgeCache, JudgeUnavailable, judge_pair, render_payload
from morada_arena.eval.schema import Judgment, JudgePayload

__all__ = [
    "Case",
    "Expectation",
    "load_battery",
    "CheckResult",
    "score_objective",
    "JudgeUnavailable",
    "JudgeError",
    "JudgePayload",
    "detect_backend",
    "render_payload",
    "Judgment",
    "JudgeCache",
    "judge_pair",
]
