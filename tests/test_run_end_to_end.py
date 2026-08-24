"""O fio completo: contaminacao -> congelamento -> manifesto -> geracao.

Sem GPU, sem rede. Prova que as pecas das tarefas 1-8 se encaixam e que um
run so nasce se a proveniencia estiver completa.
"""

import subprocess
from dataclasses import dataclass, field

import pytest

from delphi.contamination import (
    ContaminationReport,
    exclude_by_similarity,
    exclude_by_training_ids,
)
from delphi.run.provenance import build_manifest
from delphi.run.schema import CaseRecord, ManifestIncomplete, ModelFingerprint
from delphi.run.store import RunStore
from delphi.stages.generate import generate


def _git_repo(tmp_path):
    """build_manifest colhe git de `repo`.

    Fora de um repositorio o SHA vem vazio e `validate()` recusa o run — que e
    o comportamento correto, mas nao e o que ESTE teste quer exercitar.
    """
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=tmp_path, check=True)
    (tmp_path / "a.txt").write_text("um")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "inicial"], cwd=tmp_path, check=True)
    return tmp_path


@dataclass
class _Evento:
    text: str = ""


@dataclass
class FakeTurnRunner:
    chamadas: list = field(default_factory=list)

    async def run_turn(self, message, model_keys, history, seed):
        self.chamadas.append((model_keys[0], seed))
        yield _Evento(text=f"resposta de {model_keys[0]}")


def _fingerprint(key: str) -> ModelFingerprint:
    return ModelFingerprint(
        key=key,
        label=key.upper(),
        ollama_name=f"m-{key}",
        gguf_path=f"/tmp/{key}.gguf",
        sha256=f"sha-{key}",
        architecture="qwen3",
        quantization="Q4_K_M",
        chat_template_sha256="t",
    )


async def _drain(gerador) -> list[dict]:
    return [evento async for evento in gerador]


async def test_a_complete_run_is_produced_and_reread(tmp_path):
    repo = _git_repo(tmp_path)

    casos = [
        CaseRecord(id="c1", title="t", message="Quero um apto", axis="objective", cluster_id="conv-1"),
        CaseRecord(id="c2", title="t", message="Qual o preco?", axis="objective", cluster_id="conv-2"),
        CaseRecord(id="c3", title="t", message="Tem garagem?", axis="objective", cluster_id="conv-treino"),
    ]

    # 1. Contaminacao por id: o caso vindo de conversa de treino sai.
    limpos, removidos = exclude_by_training_ids(casos, {"conv-treino"})
    assert removidos == ["c3"]

    # 2. Contaminacao por similaridade contra o corpus aumentado.
    limpos, quase_dup = exclude_by_similarity(
        limpos, [("aug-1", "Texto totalmente diferente do corpus")], threshold=0.8
    )
    assert quase_dup == []

    relatorio = ContaminationReport(
        excluded_by_id=removidos,
        excluded_by_similarity=quase_dup,
        threshold=0.8,
        kept=len(limpos),
        checked_against=1,
    )

    # 3. Congelar a bateria dentro do run.
    store = RunStore.create(tmp_path / "runs", "r1")
    store.freeze_cases(limpos)

    # 4. Manifesto com proveniencia completa.
    manifesto = build_manifest(
        run_id="r1",
        models=[_fingerprint("a"), _fingerprint("b")],
        generation={"temperature": 0.7, "num_ctx": 8192, "seed": 1000, "n_samples": 2},
        battery_sha256="b1",
        profile_sha256="p1",
        contamination=relatorio,
        acceleration={"using_gpu": True, "warning": None},
        repo=repo,
        quick=False,
    )
    manifesto.validate()
    store.write_manifest(manifesto)

    # 5. Gerar.
    eventos = await _drain(
        generate(store, FakeTurnRunner(), ["a", "b"], n_samples=2, base_seed=1000)
    )
    assert eventos[-1]["type"] == "done"

    # 6. Reabrir do zero devolve tudo.
    reaberto = RunStore.open(tmp_path / "runs" / "r1")
    assert [c.id for c in reaberto.read_cases()] == ["c1", "c2"]
    assert len(reaberto.read_samples()) == 2 * 2 * 2  # casos x modelos x amostras
    assert reaberto.read_manifest().models[0].quantization == "Q4_K_M"
    assert reaberto.read_manifest().contamination["excluded_by_id"] == ["c3"]


async def test_a_run_without_provenance_is_refused(tmp_path):
    """Manifesto incompleto falha o run em vez de gravar campo vazio."""
    repo = _git_repo(tmp_path)
    manifesto = build_manifest(
        run_id="r1",
        models=[],  # sem modelos: run invalido
        generation={"seed": 1},
        battery_sha256="b",
        profile_sha256="p",
        contamination=ContaminationReport(kept=0),
        acceleration={"using_gpu": True},
        repo=repo,
        quick=False,
    )
    with pytest.raises(ManifestIncomplete, match="models"):
        manifesto.validate()


async def test_generation_is_resumable_across_a_crash(tmp_path):
    """Bateria interrompida nao regera o que ja esta em disco.

    E a propriedade que torna uma bateria de centenas de casos operavel: um
    Ctrl-C no caso 180 nao custa as 179 geracoes anteriores.
    """
    store = RunStore.create(tmp_path / "runs", "r1")
    store.freeze_cases(
        [CaseRecord(id="c1", title="t", message="m", axis="objective", cluster_id="conv-1")]
    )

    primeiro = FakeTurnRunner()
    await _drain(generate(store, primeiro, ["a"], n_samples=2, base_seed=1000))
    assert len(primeiro.chamadas) == 2

    segundo = FakeTurnRunner()
    await _drain(generate(store, segundo, ["a"], n_samples=2, base_seed=1000))
    assert segundo.chamadas == []
    assert len(store.read_samples()) == 2


async def test_publishing_a_run_never_carries_dataset_content(tmp_path):
    """A divisao publicavel/nao publicavel e estrutural (spec §4.2, §9.3)."""
    repo = _git_repo(tmp_path)
    store = RunStore.create(tmp_path / "runs", "r1")
    store.freeze_cases(
        [CaseRecord(id="c1", title="t", message="texto real", axis="objective", cluster_id="c")]
    )
    store.write_manifest(
        build_manifest(
            run_id="r1",
            models=[_fingerprint("a")],
            generation={"seed": 1},
            battery_sha256="b",
            profile_sha256="p",
            contamination=ContaminationReport(kept=1),
            acceleration={"using_gpu": True},
            repo=repo,
        )
    )
    await _drain(generate(store, FakeTurnRunner(), ["a"], n_samples=1, base_seed=1))

    publicaveis = store.publishable_files()
    assert publicaveis, "o manifesto deveria ser publicavel"
    for caminho in publicaveis:
        conteudo = caminho.read_text(encoding="utf-8")
        assert "texto real" not in conteudo
        assert "resposta de a" not in conteudo
