"""Guarda contra vazamento de dados e pesos no repositorio publico."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return out.stdout.splitlines()


def test_no_gguf_is_tracked():
    assert [f for f in _tracked_files() if f.endswith(".gguf")] == []


def test_no_jsonl_is_tracked():
    assert [f for f in _tracked_files() if f.endswith(".jsonl")] == []


def test_no_models_yaml_is_tracked():
    """models.yaml aponta para caminhos da maquina local."""
    assert "models.yaml" not in _tracked_files()


def test_only_example_scenario_is_tracked():
    assert [f for f in _tracked_files() if f.startswith("scenarios/")] == [
        "scenarios/example.json"
    ]


def test_gitignore_blocks_the_dangerous_patterns():
    content = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for pattern in ("*.gguf", "*.jsonl", "data/", "models.yaml"):
        assert pattern in content, f"padrao ausente no .gitignore: {pattern}"


def test_readme_exists_and_mentions_ollama():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Ollama" in readme
    assert "uv" in readme


def test_gitignore_blocks_runs_and_the_morada_profile():
    """runs/ contem copias de casos, texto gerado e anotacoes humanas.

    E um vetor de vazamento que a v1 nao tinha (spec §9.3).
    """
    content = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for pattern in ("runs/", "profiles/*"):
        assert pattern in content, f"padrao ausente no .gitignore: {pattern}"


def test_no_run_artifact_is_tracked():
    assert [f for f in _tracked_files() if f.startswith("runs/")] == []


def test_only_the_reference_profile_is_tracked():
    """Perfil de estudo carrega caso derivado de dataset real.

    So o de REFERENCIA e versionado, e ele e ficticio de ponta a ponta — a
    Aurora Fibra nao existe.
    """
    perfis = [f for f in _tracked_files() if f.startswith("profiles/")]
    assert all(f.startswith("profiles/delphi/") for f in perfis), perfis


def test_no_real_client_api_surface_in_the_tree():
    """Nome de ferramenta de cliente e superficie de API dele.

    O levantamento do dataset esta em `data/`, gitignored, e diz "nao commitar,
    nao colar em issue publica". A arvore versionada segue a mesma regra —
    ferramentas de estudo real vivem no PERFIL, fora do git.
    """
    import subprocess

    # Montados em tempo de execucao de proposito: escritos literais, o proprio
    # teste apareceria no grep e reprovaria a si mesmo.
    proibidos = (
        "search" + "Properties",
        "update" + "_lead_data",
        "getProperties" + "Details",
    )
    achados = []
    for termo in proibidos:
        out = subprocess.run(
            ["git", "grep", "-l", termo, "--", "src/", "tests/", "profiles/"],
            cwd=ROOT, capture_output=True, text=True,
        )
        if out.stdout.strip():
            achados.append(f"{termo}: {out.stdout.strip()}")
    assert achados == [], "superficie de API de cliente na arvore: " + "; ".join(achados)


# ── o inverso: o que DEVERIA estar versionado e nao esta ─────────────────
#
# Os testes acima impedem vazamento. Este impede o erro oposto, que e mais
# silencioso: uma regra do .gitignore engolir codigo-fonte.
#
# Aconteceu de verdade. A linha `runs/`, sem barra inicial, casa com qualquer
# diretorio chamado `runs` em QUALQUER profundidade — e levou junto a feature
# `frontend/src/features/runs/` inteira. O `git add -A` a pulou sem dizer nada,
# os commits pareciam completos, e quem clonou recebeu um `routes.tsx`
# importando arquivos inexistentes.
#
# Nada local acusa: os arquivos estao no disco, entao `tsc`, `pytest` e
# `npm run build` passam. So um clone limpo revelaria — ou este teste.

#: Onde mora codigo-fonte. Diretorios de build e dependencia ficam de fora.
_FONTES = ("src", "frontend/src", "tests", "scripts")
_EXTENSOES = (".py", ".ts", ".tsx", ".css", ".js")
_IGNORADOS_DE_PROPOSITO = ("node_modules", "__pycache__", "dist", ".venv")


def _arquivos_de_fonte() -> list[Path]:
    saida: list[Path] = []
    for raiz in _FONTES:
        base = ROOT / raiz
        if not base.is_dir():
            continue
        for caminho in base.rglob("*"):
            if caminho.suffix not in _EXTENSOES or not caminho.is_file():
                continue
            if any(parte in _IGNORADOS_DE_PROPOSITO for parte in caminho.parts):
                continue
            saida.append(caminho)
    return saida


def test_no_source_file_is_swallowed_by_gitignore():
    """Uma regra de ignore nao pode comer codigo-fonte.

    O modo de falha e pior que um erro: e a AUSENCIA de um erro. Tudo passa
    localmente, e o repositorio publicado nao compila.
    """
    fontes = _arquivos_de_fonte()
    assert fontes, "nao achei fonte nenhuma — o teste esta olhando no lugar errado"

    relativos = [str(p.relative_to(ROOT)) for p in fontes]
    out = subprocess.run(
        ["git", "check-ignore", "--stdin"],
        cwd=ROOT,
        input="\n".join(relativos),
        capture_output=True,
        text=True,
    )
    engolidos = [linha for linha in out.stdout.splitlines() if linha.strip()]
    assert engolidos == [], (
        "arquivos de codigo ignorados pelo .gitignore:\n  "
        + "\n  ".join(engolidos)
        + "\n\nProvavelmente uma regra sem barra inicial casando em profundidade. "
        "Ancore a regra na raiz (`/runs/` em vez de `runs/`)."
    )


def test_every_source_file_is_tracked():
    """Ignorado e uma causa; nao-rastreado e o sintoma que chega ao GitHub.

    Um arquivo pode escapar do `.gitignore` e mesmo assim nunca ter sido
    adicionado. Este teste falha com o nome dele em vez de deixar a descoberta
    para o proximo `git clone`.
    """
    rastreados = set(_tracked_files())
    faltando = sorted(
        str(p.relative_to(ROOT))
        for p in _arquivos_de_fonte()
        if str(p.relative_to(ROOT)) not in rastreados
    )
    assert faltando == [], (
        "codigo-fonte fora do versionamento:\n  " + "\n  ".join(faltando)
    )
