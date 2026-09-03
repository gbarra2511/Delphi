"""Registro de ferramentas com executores mockados deterministicos."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

# Teto do loop agentico. Impede que um modelo em laco trave a demo.
MAX_TOOL_ITERATIONS = 3


@dataclass
class ToolDefinition:
    """Uma ferramenta: schema enviado ao modelo + como o mock responde."""

    name: str
    description: str
    parameters: dict
    #: Resposta fixa, usada quando nao ha handler. Simples e suficiente para a
    #: maioria das ferramentas.
    mock_result: dict | str
    #: Nome de um handler registrado em `mocks.HANDLERS`. Quando presente, o
    #: mock passa a ser FUNCAO DOS ARGUMENTOS.
    #:
    #: E o nome, nao a funcao: `ToolDefinition` e serializado para JSON
    #: (`asdict` no save, `ToolDefinition(**t)` no load), e callable nao
    #: serializa. Ferramenta criada pela interface fica sem handler e usa
    #: `mock_result` — o comportamento anterior, intacto.
    mock_handler: str | None = None
    #: Dados do handler, quando ele precisa de catalogo. Vem do perfil.
    mock_data: dict = field(default_factory=dict)
    #: Oculta a ferramenta enquanto o catalogo nao estiver disponivel.
    requires_catalog: bool = False
    #: Operacao declarada pelo perfil para o dispatcher generico de catalogo.
    catalog_operation: str | None = None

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

    _tools: dict[str, ToolDefinition] | None = None
    _enabled: dict[str, bool] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self._tools is None:
            self._tools = {}
            from delphi_app.tools.seeds import SEED_TOOLS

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

    def active_definitions(self, *, catalog_ready: bool = True) -> list[ToolDefinition]:
        """Ferramentas habilitadas que podem ser oferecidas ao modelo."""
        return [
            tool
            for tool in self._tools.values()
            if self.is_enabled(tool.name) and (catalog_ready or not tool.requires_catalog)
        ]

    def active_schemas(self, *, catalog_ready: bool = True) -> list[dict]:
        """Schemas das ferramentas ativas. Identico para todos os modelos."""
        return [
            tool.to_ollama_schema()
            for tool in self.active_definitions(catalog_ready=catalog_ready)
        ]

    def execute(self, name: str, arguments: dict) -> dict | str:
        """Executa o mock.

        **Deterministico significa "mesmos argumentos, mesmo resultado" — nao
        "resultado constante".** A versao anterior confundia as duas coisas e
        ignorava os argumentos, o que fazia um modelo que chamava a ferramenta
        com argumentos errados receber exatamente o mesmo retorno de um que
        acertou. O erro ficava invisivel no resto do turno, que e justamente a
        diferenca que a avaliacao existe para capturar.

        Ferramenta desconhecida e alucinacao do modelo — reportada, nao
        mascarada.
        """
        if name not in self._tools:
            return {
                "error": "unknown_tool",
                "message": f"A ferramenta '{name}' nao existe no registro.",
            }

        tool = self._tools[name]
        if tool.mock_handler:
            from delphi_app.tools.mocks import HANDLERS

            handler = HANDLERS.get(tool.mock_handler)
            if handler is None:
                return {
                    "error": "unknown_handler",
                    "message": (
                        f"A ferramenta '{name}' declara o handler "
                        f"'{tool.mock_handler}', que nao esta registrado."
                    ),
                }
            return handler(arguments or {}, tool.mock_data)

        return tool.mock_result

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "tools": [asdict(t) for t in self._tools.values()],
            "enabled": self._enabled,
        }
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def from_profile(cls, tools: list[dict]) -> ToolRegistry:
        """Materializa as ferramentas declaradas num perfil.

        Confere o `mock_handler` AQUI e nao no carregamento do perfil: os
        handlers vivem na aplicacao, e `delphi` nao pode importa-la. Conferir na
        montagem faz um handler inexistente falhar ao subir, e nao na terceira
        mensagem de uma bateria de duas horas.
        """
        from delphi_app.tools.mocks import HANDLERS

        # Um dicionario explicito, inclusive vazio, representa exatamente as
        # ferramentas do perfil. So `ToolRegistry()` sem argumentos carrega as
        # sementes legadas.
        materializadas: dict[str, ToolDefinition] = {}
        ligadas: dict[str, bool] = {}
        for bruto in tools:
            handler = bruto.get("mock_handler")
            if handler and handler not in HANDLERS:
                raise ValueError(
                    f"A ferramenta '{bruto['name']}' declara o handler "
                    f"'{handler}', que nao existe. Disponiveis: "
                    f"{', '.join(sorted(HANDLERS))}."
                )
            tool = ToolDefinition(
                name=bruto["name"],
                description=bruto.get("description", ""),
                parameters=bruto.get("parameters") or {},
                mock_result=bruto.get("mock_result", {}),
                mock_handler=handler,
                mock_data=bruto.get("mock_data") or {},
                requires_catalog=bool(bruto.get("requires_catalog", False)),
                catalog_operation=bruto.get("catalog_operation"),
            )
            materializadas[tool.name] = tool
            ligadas[tool.name] = bruto.get("enabled", True)

        return cls(_tools=materializadas, _enabled=ligadas)

    @classmethod
    def load(cls, path: Path) -> ToolRegistry:
        """Carrega do disco. Arquivo ausente devolve registro com as sementes."""
        if not path.exists():
            return cls()

        raw = json.loads(path.read_text(encoding="utf-8"))
        tools = {t["name"]: ToolDefinition(**t) for t in raw.get("tools", [])}
        enabled = raw.get("enabled", {})
        # Construir com dicionario vazio acionaria `__post_init__` e ressuscitaria
        # as ferramentas-semente depois que a pessoa apagou todas pela tela.
        reg = cls()
        reg._tools = tools
        reg._enabled = enabled
        for name in tools:
            reg._enabled.setdefault(name, True)
        return reg
