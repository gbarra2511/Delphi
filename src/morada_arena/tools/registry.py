"""Registro de ferramentas com executores mockados deterministicos."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

# Teto do loop agentico. Impede que um modelo em laco trave a demo.
MAX_TOOL_ITERATIONS = 3


@dataclass
class ToolDefinition:
    """Uma ferramenta: schema enviado ao modelo + resultado mockado fixo."""

    name: str
    description: str
    parameters: dict
    mock_result: dict

    def to_ollama_schema(self) -> dict:
        """Schema no formato que o Ollama espera. Nao vaza o mock_result."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters or {"type": "object", "properties": {}},
            },
        }


@dataclass
class ToolRegistry:
    """CRUD de ferramentas, toggles e execucao mockada."""

    _tools: dict[str, ToolDefinition] = field(default_factory=dict)
    _enabled: dict[str, bool] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self._tools:
            from morada_arena.tools.seeds import SEED_TOOLS

            for tool in SEED_TOOLS:
                self._tools[tool.name] = tool
                self._enabled.setdefault(tool.name, True)

    def list(self) -> list[ToolDefinition]:
        return list(self._tools.values())

    def get(self, name: str) -> ToolDefinition:
        if name not in self._tools:
            raise KeyError(f"Ferramenta '{name}' nao registrada")
        return self._tools[name]

    def upsert(self, tool: ToolDefinition) -> None:
        self._tools[tool.name] = tool
        self._enabled.setdefault(tool.name, True)

    def delete(self, name: str) -> None:
        self._tools.pop(name, None)
        self._enabled.pop(name, None)

    def is_enabled(self, name: str) -> bool:
        return self._enabled.get(name, False)

    def set_enabled(self, name: str, enabled: bool) -> None:
        if name not in self._tools:
            raise KeyError(f"Ferramenta '{name}' nao registrada")
        self._enabled[name] = enabled

    def active_schemas(self) -> list[dict]:
        """Schemas das ferramentas ativas. Identico para todos os modelos."""
        return [t.to_ollama_schema() for t in self._tools.values() if self.is_enabled(t.name)]

    def execute(self, name: str, arguments: dict) -> dict:
        """Executa o mock. Deterministico: ignora os argumentos de proposito.

        Resultado variavel tornaria a comparacao entre modelos invalida.
        Ferramenta desconhecida e alucinacao do modelo — reportada, nao mascarada.
        """
        if name not in self._tools:
            return {
                "error": "unknown_tool",
                "message": f"A ferramenta '{name}' nao existe no registro.",
            }
        return self._tools[name].mock_result

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "tools": [asdict(t) for t in self._tools.values()],
            "enabled": self._enabled,
        }
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> ToolRegistry:
        """Carrega do disco. Arquivo ausente devolve registro com as sementes."""
        if not path.exists():
            return cls()

        raw = json.loads(path.read_text(encoding="utf-8"))
        tools = {t["name"]: ToolDefinition(**t) for t in raw.get("tools", [])}
        enabled = raw.get("enabled", {})
        reg = cls(_tools=tools, _enabled=enabled)
        for name in tools:
            reg._enabled.setdefault(name, True)
        return reg
