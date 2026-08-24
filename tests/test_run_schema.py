"""O artefato precisa sobreviver a ida e volta do disco sem perder nada."""

import pytest

from delphi.battery import Case, Expectation
from delphi.run.schema import (
    CaseRecord,
    ManifestIncomplete,
    ModelFingerprint,
    RunManifest,
    Sample,
)


def _fingerprint() -> ModelFingerprint:
    return ModelFingerprint(
        key="a",
        label="Sem augmentation",
        ollama_name="morada-base",
        gguf_path="/tmp/a.gguf",
        sha256="deadbeef",
        architecture="qwen3",
        quantization="Q4_K_M",
        chat_template_sha256="cafe",
    )


def _manifest(**overrides) -> RunManifest:
    base = dict(
        run_id="2026-08-21T14-03-11--teste",
        created_at="2026-08-21T14:03:11Z",
        quick=False,
        models=[_fingerprint()],
        generation={
            "temperature": 0.7,
            "top_p": 0.8,
            "top_k": 20,
            "num_ctx": 8192,
            "seed": 20260817,
            "n_samples": 3,
        },
        battery_sha256="b1",
        profile_sha256="p1",
        contamination={
            "excluded_by_id": [],
            "excluded_by_similarity": [],
            "threshold": 0.8,
            "kept": 10,
        },
        git_sha="abc123",
        git_dirty=False,
        platform={"os": "Darwin", "python": "3.12.0"},
        acceleration={"using_gpu": True, "warning": None},
    )
    base.update(overrides)
    return RunManifest(**base)


def test_case_record_round_trip_preserves_everything():
    original = CaseRecord(
        id="c1",
        title="Lead pede imovel",
        message="Quero um apto de 2 quartos",
        axis="objective",
        history=[{"role": "user", "content": "oi"}],
        expect={
            "tool": "searchProperties",
            "fields": {"cidade": "Belo Horizonte"},
            "refuse": False,
            "criteria": [],
        },
        cluster_id="conversa-77",
    )
    assert CaseRecord.from_dict(original.to_dict()) == original


def test_case_record_from_case_carries_the_cluster():
    """O cluster de origem alimenta o ajuste de erro-padrao (spec §8.3)."""
    caso = Case(
        id="c1",
        title="t",
        message="m",
        axis="conversational",
        expect=Expectation(criteria=["clareza"]),
    )
    registro = CaseRecord.from_case(caso, cluster_id="conversa-77")
    assert registro.cluster_id == "conversa-77"
    assert registro.expect["criteria"] == ["clareza"]


def test_sample_round_trip_preserves_everything():
    original = Sample(
        case_id="c1",
        model_key="a",
        index=2,
        seed=20260819,
        text="Claro, posso ajudar.",
        tool_calls=[{"tool": "searchProperties", "arguments": {"cidade": "BH"}}],
        error=None,
        timings={"tokens_per_second": 42.9},
    )
    assert Sample.from_dict(original.to_dict()) == original


def test_manifest_round_trip_preserves_the_fingerprint():
    original = _manifest()
    voltou = RunManifest.from_dict(original.to_dict())
    assert voltou == original
    assert voltou.models[0].quantization == "Q4_K_M"


def test_manifest_validate_accepts_a_complete_manifest():
    _manifest().validate()  # nao levanta


def test_manifest_validate_rejects_missing_provenance():
    """Proveniencia ausente falha o run, nao vira campo vazio (spec §10.3)."""
    with pytest.raises(ManifestIncomplete, match="git_sha"):
        _manifest(git_sha="").validate()


def test_manifest_validate_rejects_a_run_without_models():
    with pytest.raises(ManifestIncomplete, match="models"):
        _manifest(models=[]).validate()


def test_validate_does_not_reject_legitimate_false_booleans():
    """`quick=False` e `git_dirty=False` sao valores validos, nao ausencia.

    Se entrassem na checagem de preenchimento, todo run limpo e completo
    falharia — o modo de falha mais idiota possivel.
    """
    _manifest(quick=False, git_dirty=False).validate()
