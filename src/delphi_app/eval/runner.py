"""Execucao da bateria.

Roda cada caso em MODO SINGLE, um modelo por vez, com seed fixa. Nao e detalhe
de implementacao: e o procedimento que o R8 da spec exige de qualquer afirmacao
avaliativa. No modo Ambos os dois modelos disputam a GPU, a ordem de reducao em
ponto flutuante muda e as colunas divergem por ruido numerico — o que
invalidaria a comparacao que a bateria existe para fazer.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import AsyncIterator

from delphi_app.config import AppConfig
from delphi.battery import Case
from delphi.backends import JudgeError
from delphi_app.eval.judge import JudgeCache, render_payload
from delphi.judge_schema import Judgment
from delphi.objective import CheckResult, score_objective
from delphi_app.orchestrator import Orchestrator
from delphi_app.runtime.base import DoneEvent, ErrorEvent, TokenEvent, ToolCallEvent

#: Seed padrao da bateria. Fixa e arbitraria: o que importa e ser a MESMA em
#: todas as execucoes e em todos os modelos.
DEFAULT_SEED = 20260817


@dataclass
class Answer:
    model_key: str
    text: str = ""
    tool_calls: list[dict] = field(default_factory=list)
    error: str | None = None
    tokens_per_second: float | None = None
    score: float | None = None
    checks: list[CheckResult] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "model_key": self.model_key,
            "text": self.text,
            "tool_calls": self.tool_calls,
            "error": self.error,
            "tokens_per_second": self.tokens_per_second,
            "score": self.score,
            "checks": [
                {"name": c.name, "passed": c.passed, "expected": c.expected, "got": c.got}
                for c in self.checks
            ],
        }


@dataclass
class CaseResult:
    case: Case
    answers: dict[str, Answer]
    judgment: Judgment | None = None
    judged_from_cache: bool = False
    judge_error: str | None = None

    def to_dict(self) -> dict:
        return {
            "case": self.case.to_dict(),
            "answers": {k: a.to_dict() for k, a in self.answers.items()},
            "judgment": self.judgment.model_dump() if self.judgment else None,
            "judged_from_cache": self.judged_from_cache,
            "judge_error": self.judge_error,
        }


async def _run_one(orchestrator: Orchestrator, case: Case, model_key: str, seed: int) -> Answer:
    """Roda um caso em UM modelo e coleta o que a pontuacao precisa."""
    answer = Answer(model_key=model_key)
    inicio = time.perf_counter()

    async for event in orchestrator.run_turn(case.message, [model_key], case.history, seed):
        if isinstance(event, TokenEvent):
            answer.text += event.text
        elif isinstance(event, ToolCallEvent):
            answer.tool_calls.append({"tool": event.tool_name, "arguments": event.arguments})
        elif isinstance(event, DoneEvent):
            gerados = event.timings.tokens_generated
            duracao = event.timings.generation_ms / 1000 or None
            answer.tokens_per_second = round(gerados / duracao, 1) if duracao else None
        elif isinstance(event, ErrorEvent):
            answer.error = event.message

    if answer.tokens_per_second is None and answer.text:
        # Fallback grosseiro quando o runtime nao devolveu timings.
        decorrido = time.perf_counter() - inicio
        answer.tokens_per_second = round(len(answer.text.split()) / decorrido, 1) if decorrido else None

    return answer


async def run_battery(
    orchestrator: Orchestrator,
    config: AppConfig,
    cases: list[Case],
    *,
    use_judge: bool = False,
    judge_cache: JudgeCache | None = None,
    seed: int = DEFAULT_SEED,
) -> AsyncIterator[dict]:
    """
    Executa a bateria e emite eventos de progresso.

    Eventos: `{"type": "start", ...}`, `{"type": "case", ...}` por caso
    concluido e `{"type": "done", ...}` no fim com o agregado.
    """
    model_keys = [m.key for m in config.models]
    total = len(cases)

    yield {
        "type": "start",
        "total": total,
        "seed": seed,
        "models": model_keys,
        "judge": use_judge,
    }

    resultados: list[CaseResult] = []

    for indice, case in enumerate(cases):
        answers: dict[str, Answer] = {}

        # Um modelo por vez. Sequencial de proposito — ver o docstring do modulo.
        for key in model_keys:
            answer = await _run_one(orchestrator, case, key, seed)
            if case.axis == "objective":
                nota, checks = score_objective(case, answer.text, answer.tool_calls)
                answer.score, answer.checks = nota, checks
            answers[key] = answer

        resultado = CaseResult(case=case, answers=answers)

        if use_judge and case.axis == "conversational" and len(model_keys) >= 2:
            a, b = model_keys[0], model_keys[1]
            payload = render_payload(
                case.title,
                case.message,
                answers[a].text,
                answers[b].text,
                case.expect.criteria,
            )
            try:
                resultado.judgment, resultado.judged_from_cache = _judge(payload, judge_cache)
            except JudgeError as exc:
                resultado.judge_error = str(exc)

        resultados.append(resultado)
        yield {"type": "case", "index": indice, "total": total, "result": resultado.to_dict()}

    yield {"type": "done", "summary": summarize(resultados, model_keys)}


def _judge(payload, cache) -> tuple[Judgment, bool]:
    """Isolado para o teste poder substituir sem tocar em rede."""
    from delphi_app.eval.judge import judge_pair

    return judge_pair(payload, cache)


def summarize(resultados: list[CaseResult], model_keys: list[str]) -> dict:
    """
    Agrega a bateria.

    O eixo objetivo vira media de nota; o conversacional vira contagem de
    vitorias. **Nao somamos os dois numa nota unica** — seriam grandezas
    diferentes, e um numero so esconderia qual eixo produziu a diferenca, que e
    exatamente o que se quer ver.
    """
    objetivos = [r for r in resultados if r.case.axis == "objective"]
    conversacionais = [r for r in resultados if r.case.axis == "conversational"]

    media: dict[str, float | None] = {}
    for key in model_keys:
        notas = [
            r.answers[key].score
            for r in objetivos
            if key in r.answers and r.answers[key].score is not None
        ]
        media[key] = round(sum(notas) / len(notas), 3) if notas else None

    vitorias = {key: 0 for key in model_keys}
    empates = 0
    for r in conversacionais:
        if not r.judgment:
            continue
        vencedor = r.judgment.winner.lower()
        if vencedor == "empate":
            empates += 1
        elif vencedor in ("a", "b"):
            indice = 0 if vencedor == "a" else 1
            if indice < len(model_keys):
                vitorias[model_keys[indice]] += 1

    return {
        "objective": {"cases": len(objetivos), "mean_score": media},
        "conversational": {
            "cases": len(conversacionais),
            "judged": sum(1 for r in conversacionais if r.judgment),
            # QUANTOS FALHARAM, e nao so quantos julgaram.
            #
            # `judged == 0` acontece de dois modos: o juiz estava DESLIGADO, ou
            # estava ligado e todas as chamadas falharam. Sem esta contagem a
            # tela nao tem como distinguir, e afirmava "o juiz estava desligado"
            # nos dois — mandando a pessoa procurar um interruptor em vez da
            # credencial.
            "judge_errors": sum(1 for r in conversacionais if r.judge_error),
            "wins": vitorias,
            "ties": empates,
        },
    }
