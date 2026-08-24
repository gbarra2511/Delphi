"""Gerar e julgar, de ponta a ponta, sem GPU e sem rede.

Prova que os dois estagios se encaixam com os protocolos reais — pareado com
swap e juri de tres — e que o manifesto de um run julgado exige a proveniencia
que permite refazer o julgamento.
"""

import subprocess
from dataclasses import dataclass, field

import pytest

from delphi.contamination import ContaminationReport
from delphi.judge_schema import CriterionScore, Judgment
from delphi.protocols.jury import JuryProtocol
from delphi.protocols.pairwise import PairwiseProtocol
from delphi.run.provenance import build_manifest
from delphi.run.schema import CaseRecord, ManifestIncomplete, ModelFingerprint
from delphi.run.store import RunStore
from delphi.rubric import Rubric
from delphi.stages.generate import generate
from delphi.stages.judge import VerdictCache, judge


def _git_repo(tmp_path):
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
    """Gera textos distintos por modelo para o juiz ter o que comparar."""

    async def run_turn(self, message, model_keys, history, seed):
        modelo = model_keys[0]
        extra = " com bastante detalhe adicional" if modelo == "b" else ""
        yield _Evento(text=f"Resposta do modelo {modelo}{extra}")


@dataclass
class FakeBackend:
    """Devolve sempre o mesmo LADO DA APRESENTACAO, ou o mesmo modelo."""

    model: str = "juiz"
    name: str = "fake"
    #: `"primeiro"` simula vies de posicao puro; `"a"`/`"b"` simula preferencia
    #: consistente por um dos modelos.
    modo: str = "b"
    chamadas: list = field(default_factory=list)

    def judge(self, payload):
        self.chamadas.append(payload)
        if self.modo == "primeiro":
            vencedor = "a"  # sempre quem foi apresentado primeiro
        else:
            # Preferencia consistente: descobre onde o texto do modelo B caiu.
            b_primeiro = payload.user.index("modelo b") < payload.user.index("modelo a")
            vencedor = "a" if b_primeiro else "b"
        return Judgment(
            scores=[CriterionScore(criterion="clareza", a=1, b=2)],
            winner=vencedor,
            rationale="teste",
        )


def _rubrica() -> Rubric:
    return Rubric(id="r", version="1", instructions="Julgue.", criteria=["clareza"])


def _fingerprint(key: str) -> ModelFingerprint:
    return ModelFingerprint(
        key=key, label=key.upper(), ollama_name=f"m-{key}", gguf_path=f"/tmp/{key}.gguf",
        sha256=f"sha-{key}", architecture="qwen3", quantization="Q4_K_M",
        chat_template_sha256="t",
    )


def _manifesto(repo, rubrica, protocolo, jurados, **over):
    m = build_manifest(
        run_id="r1",
        models=[_fingerprint("a"), _fingerprint("b")],
        generation={"seed": 1000, "n_samples": 2},
        battery_sha256="b1",
        profile_sha256="p1",
        contamination=ContaminationReport(kept=2),
        acceleration={"using_gpu": True, "warning": None},
        repo=repo,
        **over,
    )
    m.rubric_id = rubrica.id
    m.rubric_sha256 = rubrica.sha256
    m.protocol = protocolo
    m.jurors = jurados
    return m


async def _drain(g):
    return [e async for e in g]


async def _run_completo(tmp_path, protocolo, backends, n_casos=2, n_amostras=2):
    store = RunStore.create(tmp_path / "runs", "r1")
    store.freeze_cases(
        [
            CaseRecord(
                id=f"c{i}", title="t", message=f"pergunta {i}",
                axis="conversational", cluster_id=f"conv-{i}",
            )
            for i in range(n_casos)
        ]
    )
    await _drain(
        generate(store, FakeTurnRunner(), ["a", "b"], n_samples=n_amostras, base_seed=1000)
    )
    eventos = await _drain(
        judge(store, protocolo, backends, model_keys=["a", "b"], rubric_sha="sha")
    )
    return store, eventos


async def test_generate_then_judge_with_a_real_pairwise_protocol(tmp_path):
    store, eventos = await _run_completo(
        tmp_path, PairwiseProtocol(_rubrica(), juror="j1"), {"j1": FakeBackend()}
    )
    assert eventos[-1]["type"] == "done"

    vereditos = store.read_verdicts()
    assert len(vereditos) == 4  # 2 casos x 2 amostras
    assert all(v.protocol == "pairwise" for v in vereditos)


async def test_a_consistent_judge_survives_the_swap(tmp_path):
    """Preferencia pelo mesmo MODELO nas duas ordens e consistencia."""
    store, _ = await _run_completo(
        tmp_path, PairwiseProtocol(_rubrica(), juror="j1"), {"j1": FakeBackend(modo="b")}
    )
    for v in store.read_verdicts():
        assert v.verdict["position_consistent"] is True
        assert v.verdict["winner"] == "b"


async def test_a_judge_that_always_picks_the_first_is_caught(tmp_path):
    """E o ponto do swap: vies de posicao puro vira `inconsistente`, nao vitoria.

    Sem swap, este juiz produziria 100% de vitoria para o modelo que calhasse
    de ocupar o primeiro assento — um resultado limpo e completamente falso.
    """
    store, _ = await _run_completo(
        tmp_path, PairwiseProtocol(_rubrica(), juror="j1"), {"j1": FakeBackend(modo="primeiro")}
    )
    for v in store.read_verdicts():
        assert v.verdict["winner"] == "inconsistente"
        assert v.verdict["position_consistent"] is False


async def test_a_jury_of_three_dispatches_to_three_backends(tmp_path):
    membros = [PairwiseProtocol(_rubrica(), juror=f"j{i}") for i in (1, 2, 3)]
    backends = {f"j{i}": FakeBackend(model=f"juiz-{i}") for i in (1, 2, 3)}
    store, _ = await _run_completo(tmp_path, JuryProtocol(membros), backends, n_casos=1, n_amostras=1)

    # 1 par x 3 jurados x 2 ordens
    assert sum(len(b.chamadas) for b in backends.values()) == 6
    v = store.read_verdicts()[0]
    assert v.protocol == "jury"
    assert v.verdict["juror_agreement"] == 1.0


async def test_the_cache_survives_a_second_run_of_the_same_questions(tmp_path):
    """Julgamento custa dinheiro; a mesma pergunta nao se paga duas vezes."""
    cache = VerdictCache(tmp_path / "cache.json")
    backend = FakeBackend()
    store = RunStore.create(tmp_path / "runs", "r1")
    store.freeze_cases(
        [CaseRecord(id="c0", title="t", message="p", axis="conversational", cluster_id="k")]
    )
    await _drain(generate(store, FakeTurnRunner(), ["a", "b"], n_samples=1, base_seed=1))

    protocolo = PairwiseProtocol(_rubrica(), juror="j1")
    await _drain(judge(store, protocolo, {"j1": backend}, model_keys=["a", "b"],
                       rubric_sha="sha", cache=cache))
    depois_da_primeira = len(backend.chamadas)

    store2 = RunStore.create(tmp_path / "runs2", "r1")
    store2.freeze_cases(
        [CaseRecord(id="c0", title="t", message="p", axis="conversational", cluster_id="k")]
    )
    await _drain(generate(store2, FakeTurnRunner(), ["a", "b"], n_samples=1, base_seed=1))
    await _drain(judge(store2, protocolo, {"j1": backend}, model_keys=["a", "b"],
                       rubric_sha="sha", cache=cache))

    assert len(backend.chamadas) == depois_da_primeira


async def test_changing_the_rubric_invalidates_the_cached_verdicts(tmp_path):
    """Mudou a rubrica, refaz o julgamento — por construcao, nao por lembranca."""
    cache = VerdictCache(tmp_path / "cache.json")
    backend = FakeBackend()
    store = RunStore.create(tmp_path / "runs", "r1")
    store.freeze_cases(
        [CaseRecord(id="c0", title="t", message="p", axis="conversational", cluster_id="k")]
    )
    await _drain(generate(store, FakeTurnRunner(), ["a", "b"], n_samples=1, base_seed=1))
    protocolo = PairwiseProtocol(_rubrica(), juror="j1")

    await _drain(judge(store, protocolo, {"j1": backend}, model_keys=["a", "b"],
                       rubric_sha="sha-v1", cache=cache))
    antes = len(backend.chamadas)

    store2 = RunStore.create(tmp_path / "runs2", "r1")
    store2.freeze_cases(
        [CaseRecord(id="c0", title="t", message="p", axis="conversational", cluster_id="k")]
    )
    await _drain(generate(store2, FakeTurnRunner(), ["a", "b"], n_samples=1, base_seed=1))
    await _drain(judge(store2, protocolo, {"j1": backend}, model_keys=["a", "b"],
                       rubric_sha="sha-v2", cache=cache))

    assert len(backend.chamadas) > antes


# ── manifesto do run julgado ─────────────────────────────────────────────


def test_a_judged_run_carries_rubric_protocol_and_jurors(tmp_path):
    repo = _git_repo(tmp_path)
    m = _manifesto(repo, _rubrica(), {"name": "pairwise", "swap": True},
                   [{"key": "j1", "backend": "anthropic", "model": "claude"}])
    m.validate_for_judge()
    assert m.rubric_sha256
    assert m.protocol["swap"] is True


def test_validate_for_judge_rejects_a_run_without_jurors(tmp_path):
    repo = _git_repo(tmp_path)
    m = _manifesto(repo, _rubrica(), {"name": "pairwise"}, [])
    with pytest.raises(ManifestIncomplete, match="jurors"):
        m.validate_for_judge()


def test_validate_for_judge_rejects_a_run_without_rubric(tmp_path):
    repo = _git_repo(tmp_path)
    m = _manifesto(repo, _rubrica(), {"name": "pairwise"}, [{"key": "j1"}])
    m.rubric_sha256 = None
    with pytest.raises(ManifestIncomplete, match="rubric_sha256"):
        m.validate_for_judge()


def test_generate_validation_still_passes_on_an_unjudged_run(tmp_path):
    """Um run so gerado e valido — o julgamento e um estagio a mais, nao um
    requisito retroativo."""
    repo = _git_repo(tmp_path)
    m = build_manifest(
        run_id="r1", models=[_fingerprint("a")], generation={"seed": 1},
        battery_sha256="b", profile_sha256="p",
        contamination=ContaminationReport(kept=1),
        acceleration={"using_gpu": True}, repo=repo,
    )
    m.validate()
    with pytest.raises(ManifestIncomplete):
        m.validate_for_judge()
