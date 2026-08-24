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
