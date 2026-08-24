"""Delphi — framework de avaliacao de modelos de linguagem por julgamento.

O nome carrega as duas metades do problema. Em engenharia de software, um
**test oracle** e o mecanismo que decide se um resultado esta certo quando nao
ha igualdade trivial para comparar — o papel de um LLM-as-a-judge. E o **metodo
Delphi** e a tecnica de agregacao em que um painel emite julgamentos
independentes, combinados ate convergirem — a arquitetura do juri.

O nucleo nao conhece dominio nenhum: rubrica, criterios, casos e jurados entram
por perfil declarativo. Ver `.superpowers/specs/2026-08-21-delphi-design.md`.
"""

from delphi.backends import JudgeBackend, JudgeError, detect_backend
from delphi.battery import Case, Expectation, load_battery
from delphi.judge_schema import CriterionScore, JudgePayload, Judgment
from delphi.objective import CheckResult, score_objective

__all__ = [
    "Case",
    "CheckResult",
    "CriterionScore",
    "Expectation",
    "JudgeBackend",
    "JudgeError",
    "JudgePayload",
    "Judgment",
    "detect_backend",
    "load_battery",
    "score_objective",
]
