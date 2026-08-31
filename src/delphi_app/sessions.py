"""Persistencia de sessoes em JSON. Sem banco de dados."""

from __future__ import annotations

import json
import re
from pathlib import Path

_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")


class SessionStore:
    """Grava turnos de conversa em arquivos JSON, um por sessao."""

    def __init__(self, directory: Path) -> None:
        self._dir = directory

    def _path(self, session_id: str) -> Path:
        if not _SAFE_ID.match(session_id):
            raise ValueError(
                f"Identificador de sessao invalido: '{session_id}'. "
                "Use apenas letras, numeros, hifen e sublinhado."
            )
        return self._dir / f"{session_id}.json"

    def _context_path(self, session_id: str) -> Path:
        """Caminho do estado compacto, sob a mesma validacao do log."""
        self._path(session_id)
        return self._dir / f"{session_id}.context.json"

    def load(self, session_id: str) -> list[dict]:
        path = self._path(session_id)
        if not path.exists():
            return []
        return json.loads(path.read_text(encoding="utf-8"))

    def append_turn(self, session_id: str, record: dict) -> None:
        path = self._path(session_id)
        turns = self.load(session_id)
        turns.append(record)
        self._dir.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(turns, indent=2, ensure_ascii=False), encoding="utf-8")

    def load_context(self, session_id: str) -> dict | None:
        """Le o snapshot compacto; estado invalido nao impede a conversa."""
        path = self._context_path(session_id)
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(raw, dict) or raw.get("version") != 1:
            return None
        return raw

    def save_context(self, session_id: str, snapshot: dict) -> None:
        """Grava o snapshot por substituicao para nunca expor JSON parcial."""
        path = self._context_path(session_id)
        self._dir.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f"{path.name}.tmp")
        temporary.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)
