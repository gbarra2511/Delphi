"""Registro de ferramentas com executores mockados deterministicos."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile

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
    #: Operacao executavel generica. `catalog_operation` continua aceito para
    #: nao invalidar perfis e arquivos escritos por versoes anteriores.
    operation: str | None = None
    #: A execucao real precisa do backend PostgreSQL. O schema ainda pode ser
    #: oferecido em dry-run, portanto isto nao equivale a `requires_catalog`.
    requires_database: bool = False
    #: `none` para leitura/mock, `write` para efeito persistente.
    side_effect: str = "none"

    @property
    def executable_operation(self) -> str | None:
        """Return the canonical operation while preserving catalog aliases."""
        return self.operation or self.catalog_operation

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
        serializado = json.dumps(payload, indent=2, ensure_ascii=False)
        # Escrever no mesmo diretorio e substituir e atomico nos filesystems
        # suportados. Uma queda no meio nao pode truncar o unico catalogo de
        # ferramentas nem deixar memoria e disco descrevendo registros distintos.
        temporario: Path | None = None
        try:
            with NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=path.parent,
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as arquivo:
                arquivo.write(serializado)
                arquivo.flush()
                os.fsync(arquivo.fileno())
                temporario = Path(arquivo.name)
            os.replace(temporario, path)
        finally:
            if temporario is not None and temporario.exists():
                temporario.unlink()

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
                operation=bruto.get("operation"),
                requires_database=bool(bruto.get("requires_database", False)),
                side_effect=_side_effect(bruto.get("side_effect", "none")),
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
        tools = {
            t["name"]: ToolDefinition(**_normalizar_definition(t))
            for t in raw.get("tools", [])
        }
        enabled = raw.get("enabled", {})
        # Construir com dicionario vazio acionaria `__post_init__` e ressuscitaria
        # as ferramentas-semente depois que a pessoa apagou todas pela tela.
        reg = cls()
        reg._tools = tools
        reg._enabled = enabled
        for name in tools:
            reg._enabled.setdefault(name, True)
        return reg


def _side_effect(value: object) -> str:
    """Normalize the two persisted representations used by Delphi releases."""
    if isinstance(value, bool):
        return "write" if value else "none"
    if value in {None, "none", "read"}:
        return "none"
    if value == "write":
        return "write"
    raise ValueError("Tool side_effect must be 'none' or 'write'.")


def _normalizar_definition(bruto: dict) -> dict:
    """Read old and new tool files into the current explicit contract."""
    permitidos = {
        "name",
        "description",
        "parameters",
        "mock_result",
        "mock_handler",
        "mock_data",
        "requires_catalog",
        "catalog_operation",
        "operation",
        "requires_database",
        "side_effect",
    }
    normalizado = {k: v for k, v in bruto.items() if k in permitidos}
    normalizado.setdefault("description", "")
    normalizado.setdefault("parameters", {})
    normalizado.setdefault("mock_result", {})
    normalizado["side_effect"] = _side_effect(normalizado.get("side_effect", "none"))
    # Perfis de catalogo antigos declaravam a capability em campos proprios.
    # Mantemos ambos: serializar de novo nao destrói o contrato que os carregou.
    if normalizado.get("requires_catalog"):
        normalizado.setdefault("requires_database", True)
    if normalizado.get("catalog_operation"):
        normalizado.setdefault("operation", normalizado["catalog_operation"])
    # O primeiro contrato executavel usava apenas os tres campos genericos para
    # catalogo. Escritas (`lead_update`) nao podem cair nessa traducao.
    if (
        normalizado.get("requires_database")
        and normalizado["side_effect"] == "none"
        and normalizado.get("operation")
        and "requires_catalog" not in normalizado
    ):
        normalizado["requires_catalog"] = True
        normalizado.setdefault("catalog_operation", normalizado["operation"])
    return normalizado
