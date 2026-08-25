"""As regras de dependencia do frontend, verificadas.

`frontend/ARCHITECTURE.md` afirma que as tres regras "sao verificaveis com um
grep, e um grep que falha e um erro de arquitetura, nao uma questao de gosto".
Uma afirmacao dessas so vale se alguem rodar o grep — e disciplina nao roda
grep. Estes testes rodam.

Sao baratos (leem alguns kB de texto), nao compilam nada e nao precisam de
Node instalado, entao cabem na suite de Python sem pesar.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "frontend" / "src"

#: Qualquer forma de importacao/reexportacao com caminho relativo.
_IMPORT = re.compile(r"""from\s+["']([^"']+)["']""")


def _fontes(subdir: str) -> list[Path]:
    raiz = SRC / subdir
    if not raiz.is_dir():
        return []
    return [p for p in raiz.rglob("*") if p.suffix in (".ts", ".tsx")]


def _alvos(arquivo: Path) -> list[Path]:
    """Para onde cada importacao relativa deste arquivo aponta, resolvido."""
    texto = arquivo.read_text(encoding="utf-8")
    saida = []
    for destino in _IMPORT.findall(texto):
        if not destino.startswith("."):
            continue  # pacote npm
        saida.append((arquivo.parent / destino).resolve())
    return saida


def _dentro_de(caminho: Path, subdir: str) -> bool:
    return str(caminho).startswith(str((SRC / subdir).resolve()))


def test_shared_does_not_import_from_features():
    """Um componente do design system que conhece `RunListing` deixou de ser
    design system."""
    infracoes = [
        f"{arquivo.relative_to(SRC)} -> {alvo}"
        for arquivo in _fontes("shared")
        for alvo in _alvos(arquivo)
        if _dentro_de(alvo, "features")
    ]
    assert infracoes == []


def test_shared_does_not_import_from_app():
    """`app/` compoe a aplicacao; ninguem importa de la."""
    infracoes = [
        f"{arquivo.relative_to(SRC)} -> {alvo}"
        for arquivo in _fontes("shared")
        for alvo in _alvos(arquivo)
        if _dentro_de(alvo, "app")
    ]
    assert infracoes == []


def test_a_feature_does_not_import_from_a_sibling_feature():
    """Se duas features precisam da mesma coisa, ela sobe para `shared/`.

    E a regra que mais e violada na pratica, porque violar resolve o problema
    imediato: basta importar o tipo do vizinho. O custo aparece depois, quando
    apagar uma feature quebra outra que ninguem lembrava que dependia dela.
    """
    raiz_features = (SRC / "features").resolve()
    infracoes = []

    for arquivo in _fontes("features"):
        dona = arquivo.resolve().relative_to(raiz_features).parts[0]
        for alvo in _alvos(arquivo):
            if not _dentro_de(alvo, "features"):
                continue
            vizinha = alvo.relative_to(raiz_features).parts[0]
            if vizinha != dona:
                infracoes.append(f"{arquivo.relative_to(SRC)} -> features/{vizinha}")

    assert infracoes == []


def test_no_layout_class_travels_as_a_prop():
    """A regua lateral e importada, nao recebida.

    `rail` como prop era uma primitiva de layout viajando como dado — o
    sintoma de que o componente de layout nao existia. Agora existe
    (`PageContainer`), e a constante `RAIL` cobre as duas telas que nao rolam
    como pagina.
    """
    ofensores = [
        str(arquivo.relative_to(SRC))
        for arquivo in _fontes("features") + _fontes("app") + _fontes("shared")
        if re.search(r"\brail\s*[,?:]", arquivo.read_text(encoding="utf-8"))
    ]
    assert ofensores == []


def _engole(linha: str) -> bool:
    """A linha engole um erro — descontando comentario que FALA do padrao.

    Sem esta distincao o teste acusaria a propria documentacao que explica por
    que o padrao e ruim, que e o incentivo errado: ninguem escreveria o
    comentario.
    """
    nua = linha.strip()
    if nua.startswith(("*", "//", "/*")) or "`" in nua:
        return False
    return ".catch(() => undefined)" in nua


def test_no_screen_swallows_an_error_silently():
    """`.catch(() => undefined)` esvazia a tela sem dizer por que.

    A excecao sao os dois recursos ACESSORIOS da arena — cenarios e o aviso de
    aceleracao —, cuja ausencia nao impede conversar. Eles ficam nomeados aqui
    para que a lista seja uma decisao, e nao um efeito colateral.
    """
    permitidos = {"features/arena/ArenaPage.tsx"}
    ofensores = {
        str(arquivo.relative_to(SRC))
        for arquivo in _fontes("features") + _fontes("app")
        if any(_engole(linha) for linha in arquivo.read_text(encoding="utf-8").splitlines())
    }
    assert ofensores <= permitidos, f"engolindo erro em silencio: {sorted(ofensores)}"


def test_the_legacy_vanilla_frontend_is_gone():
    """`web/` servia a aplicacao ERRADA quando `dist/` faltava."""
    assert not (ROOT / "web").exists()
