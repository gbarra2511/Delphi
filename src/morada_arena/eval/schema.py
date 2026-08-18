"""Formas compartilhadas entre o juiz e seus backends.

Modulo proprio para quebrar o ciclo: `judge` importa `backends`, e `backends`
precisa do `Judgment` — se ele morasse em `judge`, os dois se importariam.
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, Field


class CriterionScore(BaseModel):
    criterion: str = Field(description="O criterio avaliado, copiado do enunciado")
    a: int = Field(ge=0, le=2, description="Nota da resposta A")
    b: int = Field(ge=0, le=2, description="Nota da resposta B")


class Judgment(BaseModel):
    """O veredito estruturado — o mesmo em todos os backends."""

    scores: list[CriterionScore]
    winner: str = Field(description='"a", "b" ou "empate"')
    rationale: str = Field(description="No maximo duas frases")

    def total(self, key: str) -> int:
        return sum(getattr(s, key) for s in self.scores)


@dataclass(frozen=True)
class JudgePayload:
    """Exatamente o que sai da maquina. Existe para ser mostrado antes."""

    system: str
    user: str

    def to_dict(self) -> dict:
        return {"system": self.system, "user": self.user}
