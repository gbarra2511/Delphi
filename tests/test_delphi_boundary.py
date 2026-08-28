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


# ── a fronteira do banco ────────────────────────────────────────────────────

APP = Path(__file__).resolve().parent.parent / "src" / "delphi_app"

#: O pacote de armazenamento e o unico lugar que pode conhecer o driver.
STORE = APP / "store"


def test_delphi_never_imports_the_database_driver():
    """O nucleo nao conhece Psycopg, e por isso continua reutilizavel.

    O manifesto e a bateria sao dados puros. No dia em que `provenance.py`
    importasse o driver para "ler os ativos do banco", o nucleo passaria a
    exigir um Postgres para montar um manifesto — e a inversao correta e a
    oposta: quem coleta os digests e o chamador em `delphi_app`, e passa lista de
    strings.
    """
    ofensores: list[str] = []
    for arquivo in DELPHI.rglob("*.py"):
        importados = _imported_modules(arquivo.read_text(encoding="utf-8"))
        if any(m.split(".")[0] in {"psycopg", "psycopg_pool"} for m in importados):
            ofensores.append(str(arquivo.relative_to(DELPHI.parent.parent)))
    assert ofensores == [], f"nucleo importando driver de banco: {ofensores}"


def test_only_the_store_package_knows_the_driver():
    """`DB-MOD-001`: nenhum modulo cria pool proprio.

    Sem este teste, a primeira tool que precisar de banco abre o seu — e o
    Postgres estoura `max_connections` com o servidor achando que tem um pool de
    dez conexoes.
    """
    ofensores: list[str] = []
    for arquivo in APP.rglob("*.py"):
        if STORE in arquivo.parents or arquivo.parent == STORE:
            continue
        importados = _imported_modules(arquivo.read_text(encoding="utf-8"))
        if any(m.split(".")[0] in {"psycopg", "psycopg_pool"} for m in importados):
            ofensores.append(str(arquivo.relative_to(APP.parent.parent)))
    assert ofensores == [], f"driver de banco fora de store/: {ofensores}"


def test_the_pool_is_only_built_in_one_place():
    """`AsyncConnectionPool` aparece so em `store/pool.py`.

    Construir pool em outro lugar burlaria os limites configurados, o
    `statement_timeout` e o `dict_row` — e o desvio so apareceria em producao,
    como consulta sem timeout segurando conexao.
    """
    ofensores: list[str] = []
    for arquivo in APP.rglob("*.py"):
        if arquivo.name == "pool.py" and arquivo.parent == STORE:
            continue
        if "AsyncConnectionPool(" in arquivo.read_text(encoding="utf-8"):
            ofensores.append(str(arquivo.relative_to(APP.parent.parent)))
    assert ofensores == [], f"pool construido fora de store/pool.py: {ofensores}"


def test_the_store_never_opens_the_pool_in_the_constructor():
    """`open=True` no construtor esta deprecado para pool assincrono.

    O `psycopg_pool` emite `RuntimeWarning` e o default do parametro vai virar
    `False`. O padrao para ASGI e construir fechado e abrir no `lifespan`, que
    tambem e o que queremos: a falha de conexao acontece no boot, com estado
    publicado, e nao na primeira requisicao como um 500 sem contexto.
    """
    fonte = (STORE / "pool.py").read_text(encoding="utf-8")
    assert "open=False" in fonte
    assert "open=True" not in fonte
