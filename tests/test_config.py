from pathlib import Path

import pytest

from delphi_app.config import GenerationParams, load_config


def test_generation_params_defaults_match_gguf():
    """Os defaults sao os valores gravados no GGUF do modelo A."""
    p = GenerationParams()
    assert p.temperature == 0.7
    assert p.top_p == 0.8
    assert p.top_k == 20
    assert p.num_ctx == 8192
    assert p.seed is None


def test_load_config_reads_models(tmp_path: Path):
    cfg_file = tmp_path / "models.yaml"
    cfg_file.write_text(
        "models:\n"
        "  - key: a\n"
        "    label: Sem augmentation\n"
        "    ollama_name: morada-base\n"
        "    gguf_path: /tmp/a.gguf\n"
        "  - key: b\n"
        "    label: Com augmentation\n"
        "    ollama_name: morada-aug\n"
        "    gguf_path: /tmp/b.gguf\n",
        encoding="utf-8",
    )
    cfg = load_config(cfg_file)
    assert [m.key for m in cfg.models] == ["a", "b"]
    assert cfg.models[0].label == "Sem augmentation"
    assert cfg.params.num_ctx == 8192


def test_load_config_rejects_duplicate_keys(tmp_path: Path):
    cfg_file = tmp_path / "models.yaml"
    cfg_file.write_text(
        "models:\n"
        "  - key: a\n"
        "    label: Um\n"
        "    ollama_name: x\n"
        "    gguf_path: /tmp/a.gguf\n"
        "  - key: a\n"
        "    label: Outro\n"
        "    ollama_name: y\n"
        "    gguf_path: /tmp/b.gguf\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Duplicate model key"):
        load_config(cfg_file)


def test_load_config_missing_file_gives_actionable_message(tmp_path: Path):
    with pytest.raises(FileNotFoundError, match="models.yaml.example"):
        load_config(tmp_path / "nao_existe.yaml")


def test_num_ctx_cannot_be_unset():
    """Guarda contra o bug de 36 GiB: num_ctx sempre tem valor."""
    p = GenerationParams(num_ctx=4096)
    assert p.num_ctx == 4096
    with pytest.raises(ValueError):
        GenerationParams(num_ctx=0)


def test_by_key_raises_with_available_options(tmp_path: Path):
    cfg_file = tmp_path / "models.yaml"
    cfg_file.write_text(
        "models:\n"
        "  - key: a\n"
        "    label: A\n"
        "    ollama_name: x\n"
        "    gguf_path: /tmp/a.gguf\n",
        encoding="utf-8",
    )
    cfg = load_config(cfg_file)
    assert cfg.by_key("a").label == "A"
    with pytest.raises(KeyError, match="z"):
        cfg.by_key("z")
