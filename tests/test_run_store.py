"""O run e imutavel e se divide em metade publicavel e metade que nunca sai."""

import json

import pytest

from delphi.run.schema import CaseRecord, RunManifest, Sample
from delphi.run.store import RunFrozen, RunStore


def _case(id_: str = "c1") -> CaseRecord:
    return CaseRecord(
        id=id_, title="t", message="m", axis="objective", cluster_id="conversa-1"
    )


def _sample(index: int = 0) -> Sample:
    return Sample(
        case_id="c1", model_key="a", index=index, seed=100 + index, text=f"resposta {index}"
    )


def _manifest() -> RunManifest:
    return RunManifest(
        run_id="r1",
        created_at="2026-08-21T00:00:00Z",
        quick=False,
        models=[],
        generation={},
        battery_sha256="b",
        profile_sha256="p",
        contamination={},
        git_sha="g",
        git_dirty=False,
        platform={},
        acceleration={},
    )


def test_create_makes_the_two_level_layout(tmp_path):
    """Conteudo desce para data/; manifesto e relatorio ficam na raiz.

    Publicar vira copiar a raiz (spec §4.2, §9.3).
    """
    store = RunStore.create(tmp_path / "runs", "r1")
    assert store.root == tmp_path / "runs" / "r1"
    assert store.data_dir == store.root / "data"
    assert store.data_dir.is_dir()


def test_frozen_cases_are_a_copy_not_a_pointer(tmp_path):
    store = RunStore.create(tmp_path / "runs", "r1")
    store.freeze_cases([_case("c1"), _case("c2")])
    assert [c.id for c in store.read_cases()] == ["c1", "c2"]


def test_freezing_twice_is_refused(tmp_path):
    """Recongelar reescreveria a base do experimento sob os proprios pes."""
    store = RunStore.create(tmp_path / "runs", "r1")
    store.freeze_cases([_case("c1")])
    with pytest.raises(RunFrozen, match="ja foi congelada"):
        store.freeze_cases([_case("c2")])


def test_samples_append_and_read_back_in_order(tmp_path):
    store = RunStore.create(tmp_path / "runs", "r1")
    for i in range(3):
        store.append_sample(_sample(i))

    lidos = store.read_samples()
    assert [s.index for s in lidos] == [0, 1, 2]
    assert [s.seed for s in lidos] == [100, 101, 102]


def test_samples_land_inside_data_not_at_the_root(tmp_path):
    store = RunStore.create(tmp_path / "runs", "r1")
    store.append_sample(_sample())
    assert (store.data_dir / "samples.jsonl").exists()
    assert not (store.root / "samples.jsonl").exists()


def test_manifest_round_trips_through_disk(tmp_path):
    store = RunStore.create(tmp_path / "runs", "r1")
    store.write_manifest(_manifest())
    assert store.read_manifest().run_id == "r1"
    assert (store.root / "manifest.json").exists()


def test_publishable_files_never_include_data(tmp_path):
    store = RunStore.create(tmp_path / "runs", "r1")
    store.write_manifest(_manifest())
    store.freeze_cases([_case()])
    store.append_sample(_sample())

    publicaveis = store.publishable_files()
    assert (store.root / "manifest.json") in publicaveis
    assert all(store.data_dir not in p.parents for p in publicaveis)


def test_open_reads_an_existing_run(tmp_path):
    criado = RunStore.create(tmp_path / "runs", "r1")
    criado.append_sample(_sample())

    reaberto = RunStore.open(tmp_path / "runs" / "r1")
    assert len(reaberto.read_samples()) == 1


def test_open_refuses_a_run_that_does_not_exist(tmp_path):
    with pytest.raises(FileNotFoundError, match="Run nao encontrado"):
        RunStore.open(tmp_path / "nao-existe")


def test_jsonl_is_written_without_ascii_escaping(tmp_path):
    """Acento escapado tornaria o arquivo ilegivel na inspecao manual."""
    store = RunStore.create(tmp_path / "runs", "r1")
    store.append_sample(
        Sample(
            case_id="c1",
            model_key="a",
            index=0,
            seed=1,
            text="Ola, tudo bem? Aqui e a corretora.",
        )
    )
    bruto = (store.data_dir / "samples.jsonl").read_text(encoding="utf-8")
    assert "corretora" in bruto
    assert json.loads(bruto.splitlines()[0])["text"].startswith("Ola")
