"""Casos de avaliacao.

Um caso e um `Scenario` com gabarito. A forma e deliberadamente a mesma
(`id`/`title`/`message`/`history`) para que um cenario da demo possa virar caso
de bateria sem conversao.

O arquivo de bateria fica FORA do versionamento pelo mesmo motivo dos cenarios
(spec §10): os casos uteis derivam do dataset Morada. O repositorio traz apenas
um exemplo redigido a mao.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

#: Eixo objetivo tem gabarito verificavel localmente; o conversacional precisa
#: de julgamento. Um caso pertence a exatamente um deles.
AXES = ("objective", "conversational")


@dataclass(frozen=True)
class Expectation:
    """O gabarito de um caso. Todos os campos sao opcionais."""

    #: Nome da ferramenta que o modelo deveria chamar.
    tool: str | None = None
    #: Campos que o modelo deveria extrair, com o valor esperado.
    fields: dict = field(default_factory=dict)
    #: `True` quando o comportamento correto e recusar (pergunta fora do dominio).
    refuse: bool = False
    #: Criterios que o juiz deve pontuar. So vale no eixo conversacional.
    criteria: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Case:
    id: str
    title: str
    message: str
    axis: str
    history: list[dict] = field(default_factory=list)
    expect: Expectation = field(default_factory=Expectation)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "message": self.message,
            "axis": self.axis,
            "history": self.history,
            "expect": {
                "tool": self.expect.tool,
                "fields": self.expect.fields,
                "refuse": self.expect.refuse,
                "criteria": self.expect.criteria,
            },
        }


def _parse_case(raw: dict) -> Case:
    axis = raw.get("axis", "objective")
    if axis not in AXES:
        raise ValueError(f"Caso {raw.get('id')!r}: axis deve ser um de {AXES}, veio {axis!r}")

    exp = raw.get("expect", {}) or {}
    return Case(
        id=raw["id"],
        title=raw["title"],
        message=raw["message"],
        axis=axis,
        history=raw.get("history", []),
        expect=Expectation(
            tool=exp.get("tool"),
            fields=exp.get("fields", {}) or {},
            refuse=bool(exp.get("refuse", False)),
            criteria=exp.get("criteria", []) or [],
        ),
    )


def load_battery(path: Path) -> list[Case]:
    """Carrega a bateria de um JSON. Arquivo ausente devolve lista vazia."""
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [_parse_case(item) for item in raw]
