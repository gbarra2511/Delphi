"""Proveniencia: sem ela o resultado nao e reproduzivel."""

import struct
import subprocess

from delphi.contamination import ContaminationReport
from delphi.run.provenance import (
    build_manifest,
    check_model_compatibility,
    fingerprint_model,
    git_state,
    platform_info,
    sha256_path,
    sha256_text,
)
from delphi.run.schema import ModelFingerprint, RunManifest


def _gguf_bytes(arch: str, file_type: int, template: str) -> bytes:
    def s(v: str) -> bytes:
        b = v.encode("utf-8")
        return struct.pack("<Q", len(b)) + b

    pares = (
        s("general.architecture")
        + struct.pack("<I", 8)
        + s(arch)
        + s("general.file_type")
        + struct.pack("<I", 4)
        + struct.pack("<I", file_type)
        + s("tokenizer.chat_template")
        + struct.pack("<I", 8)
        + s(template)
    )
    return b"GGUF" + struct.pack("<I", 3) + struct.pack("<Q", 0) + struct.pack("<Q", 3) + pares


def _git_repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=tmp_path, check=True)
    (tmp_path / "a.txt").write_text("um")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "inicial"], cwd=tmp_path, check=True)
    return tmp_path


def _fp(key: str, **overrides) -> ModelFingerprint:
    base = dict(
        key=key,
        label=key.upper(),
        ollama_name=f"m-{key}",
        gguf_path=f"/tmp/{key}.gguf",
        sha256=f"sha-{key}",
        architecture="qwen3",
        quantization="Q4_K_M",
        chat_template_sha256="t",
    )
    base.update(overrides)
    return ModelFingerprint(**base)


def _manifest(repo, **overrides) -> RunManifest:
    base = dict(
        run_id="r1",
        models=[_fp("a")],
        generation={"seed": 1, "n_samples": 2},
        battery_sha256="b1",
        profile_sha256="p1",
        contamination=ContaminationReport(kept=1),
        acceleration={"using_gpu": True, "warning": None},
        repo=repo,
    )
    base.update(overrides)
    return build_manifest(**base)


def test_git_state_on_a_clean_tree(tmp_path):
    sha, sujo = git_state(_git_repo(tmp_path))
    assert len(sha) == 40
    assert sujo is False


def test_git_state_flags_a_dirty_tree(tmp_path):
    """Run produzido de codigo nao commitado nao e reproduzivel (spec §9.1)."""
    repo = _git_repo(tmp_path)
    (repo / "a.txt").write_text("dois")
    _sha, sujo = git_state(repo)
    assert sujo is True


def test_git_state_outside_a_repo_degrades_instead_of_crashing(tmp_path):
    sha, sujo = git_state(tmp_path / "nao-e-repo")
    assert sha == ""
    assert sujo is True


def test_platform_info_has_what_the_manifest_needs():
    info = platform_info()
    assert info["os"]
    assert info["python"].startswith("3.")


def test_sha256_text_is_stable():
    assert sha256_text("abc") == sha256_text("abc")
    assert sha256_text("abc") != sha256_text("abd")


def test_sha256_of_a_directory_ignores_file_order(tmp_path):
    """Hash de perfil nao pode mudar porque o sistema listou noutra ordem."""
    a = tmp_path / "a"
    a.mkdir()
    (a / "z.txt").write_text("z")
    (a / "b.txt").write_text("b")

    b = tmp_path / "b"
    b.mkdir()
    (b / "b.txt").write_text("b")
    (b / "z.txt").write_text("z")

    assert sha256_path(a) == sha256_path(b)


def test_sha256_of_a_directory_notices_a_renamed_file(tmp_path):
    """O caminho relativo entra no hash junto com o conteudo.

    Sem isso, renomear um arquivo de perfil nao mudaria o hash — e dois
    perfis diferentes se declarariam identicos.
    """
    a = tmp_path / "a"
    a.mkdir()
    (a / "rubrica.md").write_text("mesmo conteudo")

    b = tmp_path / "b"
    b.mkdir()
    (b / "criterios.md").write_text("mesmo conteudo")

    assert sha256_path(a) != sha256_path(b)


def test_fingerprint_model_reads_the_header(tmp_path):
    caminho = tmp_path / "a.gguf"
    caminho.write_bytes(_gguf_bytes("qwen3", 15, "<|im_start|>"))

    fp = fingerprint_model("a", "Sem augmentation", "morada-base", caminho)
    assert fp.architecture == "qwen3"
    assert fp.quantization == "Q4_K_M"
    assert len(fp.sha256) == 64
    assert len(fp.chat_template_sha256) == 64


def test_compatible_models_report_no_divergence():
    assert check_model_compatibility([_fp("a"), _fp("b")]) == []


def test_a_single_model_has_nothing_to_compare():
    assert check_model_compatibility([_fp("a")]) == []


def test_divergent_quantization_is_reported_by_name():
    """R9: quantizacao diferente faz a comparacao medir compressao, nao treino."""
    problemas = check_model_compatibility([_fp("a"), _fp("b", quantization="Q6_K")])
    assert len(problemas) == 1
    assert "quantizacao" in problemas[0]
    assert "Q4_K_M" in problemas[0] and "Q6_K" in problemas[0]


def test_divergent_chat_template_is_reported():
    problemas = check_model_compatibility([_fp("a"), _fp("b", chat_template_sha256="t2")])
    assert any("chat template" in p for p in problemas)


def test_divergent_architecture_is_reported():
    problemas = check_model_compatibility([_fp("a"), _fp("b", architecture="llama")])
    assert any("arquitetura" in p for p in problemas)


def test_assets_are_ordered_and_deduplicated(tmp_path):
    """A lista responde QUAIS ativos a rodada podia mostrar (spec §21).

    Sem ordenar, dois runs com os mesmos ativos teriam manifestos diferentes
    conforme a ordem em que o chamador colheu; sem deduplicar, um ativo
    mostrado em tres casos apareceria tres vezes e a lista viraria contagem.
    """
    manifesto = _manifest(_git_repo(tmp_path), assets=["ddd", "aaa", "ddd", "ccc"])
    assert manifesto.assets == ["aaa", "ccc", "ddd"]


def test_a_run_without_assets_is_a_complete_manifest(tmp_path):
    """`assets` fora dos REQUIRED_*: rodada sem imagem e o caso comum.

    `_require` reprova `[]` como vazio. Se `assets` entrasse na lista de
    obrigatorios, todo run que nao mostra imagem — a maioria — seria recusado
    como manifesto incompleto.
    """
    manifesto = _manifest(_git_repo(tmp_path))
    assert manifesto.assets == []
    manifesto.validate()  # nao levanta
    manifesto.rubric_sha256 = "r1"
    manifesto.protocol = {"kind": "pairwise"}
    manifesto.jurors = [{"key": "j1"}]
    manifesto.validate_for_judge()  # nao levanta


def test_a_manifest_written_before_assets_existed_stays_readable(tmp_path):
    """Manifesto ja gravado em disco nao precisa de migracao de formato.

    `from_dict` usa `d.get`, entao a chave ausente vira lista vazia em vez de
    KeyError — os runs de `runs/*/manifest.json` continuam sendo relidos.
    """
    antigo = _manifest(_git_repo(tmp_path)).to_dict()
    del antigo["assets"]

    voltou = RunManifest.from_dict(antigo)
    assert voltou.assets == []
    voltou.validate()


def test_assets_survive_the_round_trip(tmp_path):
    """Digest perdido na ida e volta e uma imagem que o relatorio nao pode citar."""
    original = _manifest(_git_repo(tmp_path), assets=["aaa", "bbb"])
    assert RunManifest.from_dict(original.to_dict()) == original
