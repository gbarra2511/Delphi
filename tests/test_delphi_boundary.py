"""O nucleo nao pode conhecer a aplicacao.

Esta e a fronteira que torna `delphi` reutilizavel (spec §3, §4.1). Um import
de `delphi_app` dentro de `delphi` faria o framework carregar a aplicacao
junto — servidor HTTP, adaptador do Ollama, registro de ferramentas —, e o
proximo projeto que tentasse usar so o nucleo descobriria isso tarde.

O teste le o FONTE em vez de importar: um import que funciona nao prova
ausencia de dependencia, prova so que ela resolveu.
"""

import ast
from pathlib import Path

DELPHI = Path(__file__).resolve().parent.parent / "src" / "delphi"


def _imported_modules(source: str) -> set[str]:
    arvore = ast.parse(source)
    nomes: set[str] = set()
    for node in ast.walk(arvore):
        if isinstance(node, ast.Import):
            nomes.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            nomes.add(node.module)
    return nomes


def test_delphi_never_imports_the_application():
    ofensores: list[str] = []
    for arquivo in DELPHI.rglob("*.py"):
        importados = _imported_modules(arquivo.read_text(encoding="utf-8"))
        if any(m == "delphi_app" or m.startswith("delphi_app.") for m in importados):
            ofensores.append(str(arquivo.relative_to(DELPHI.parent.parent)))
    assert ofensores == [], f"delphi importando a aplicacao: {ofensores}"


def test_delphi_package_exists():
    assert (DELPHI / "__init__.py").exists()
    assert (DELPHI / "battery.py").exists()
    assert (DELPHI / "objective.py").exists()
