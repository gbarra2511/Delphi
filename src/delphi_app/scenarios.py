"""Cenarios de demonstracao: conversas prontas para disparar com um clique."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

_ACTOR_TO_ROLE = {"user": "user", "assistant": "assistant"}


@dataclass
class Scenario:
    """Um caso de teste conversacional."""

    id: str
    title: str
    message: str
    history: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "message": self.message,
            "history": self.history,
        }


def load_scenarios(path: Path) -> list[Scenario]:
    """Carrega cenarios de um JSON. Arquivo ausente devolve lista vazia."""
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [
        Scenario(
            id=item["id"],
            title=item["title"],
            message=item["message"],
            history=item.get("history", []),
        )
        for item in raw
    ]


def extract_from_dataset(jsonl_path: Path, limit: int) -> list[Scenario]:
    """Extrai cenarios do dataset Morada/UFMG.

    Mantem apenas conversas que terminam em mensagem de usuario — sao as que
    permitem pedir uma resposta ao modelo. Atores `system` e `function` sao
    descartados por nao terem equivalente no chat template.

    A saida NAO deve ser versionada.
    """
    scenarios: list[Scenario] = []

    with jsonl_path.open(encoding="utf-8") as fh:
        for line in fh:
            if len(scenarios) >= limit:
                break
            line = line.strip()
            if not line:
                continue
            try:
                conv = json.loads(line)
            except json.JSONDecodeError:
                continue

            turns = [
                {"role": _ACTOR_TO_ROLE[m["actor"]], "content": m["content"]}
                for m in conv.get("messages", [])
                if m.get("actor") in _ACTOR_TO_ROLE and (m.get("content") or "").strip()
            ]

            if len(turns) < 2 or turns[-1]["role"] != "user":
                continue

            last = turns[-1]["content"]
            scenarios.append(
                Scenario(
                    id=conv.get("conversation_id", f"conv-{len(scenarios)}"),
                    title=last[:60] + ("..." if len(last) > 60 else ""),
                    message=last,
                    history=turns[:-1],
                )
            )

    return scenarios
