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
