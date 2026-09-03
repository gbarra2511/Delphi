"""O relatorio: recomputavel, e com as recusas testadas em vez de confiadas."""

import json

import pytest

from delphi.annotation import Annotation
from delphi.analysis.preregistration import Preregistration
from delphi.run.schema import CaseRecord, RunManifest, Sample, VerdictRecord
from delphi.run.store import RunStore
from delphi.stages.analyze import QuickRunRefused, analyze, write_report

PREREG = Preregistration(
    primary_endpoint="taxa de vitoria corrigida de B sobre A",
    tie_handling="categoria-propria",
)


def _manifesto(**over) -> RunManifest:
    base = dict(
        run_id="r1", created_at="2026-08-21T00:00:00Z", quick=False, models=[],
        generation={}, battery_sha256="b", profile_sha256="p", contamination={},
        git_sha="abc", git_dirty=False, platform={},
        acceleration={"using_gpu": True, "warning": None},
    )
    base.update(over)
    m = RunManifest(**base)
    m.rubric_sha256 = "rub"
    m.protocol = {"name": "pairwise", "swap": True}
    m.jurors = [{"key": "j1"}]
    return m


def _reply(order: str, winner: str) -> dict:
    return {
        "request": {"system": "s", "user": "u", "meta": {"order": order, "juror": "j1"}},
        "judgment": {"scores": [], "winner": winner, "rationale": "x"},
        "from_cache": False,
        "error": None,
    }


def _run(
    tmp_path,
    *,
    n_clusters=6,
    quick=False,
    using_gpu=True,
    anotado=False,
    study_design="comparison",
):
    store = RunStore.create(tmp_path / "runs", "r1")
    store.write_manifest(
        _manifesto(
            quick=quick,
            acceleration={"using_gpu": using_gpu, "warning": None},
            study_design=study_design,
        )
    )
    store.freeze_cases(
        [
            CaseRecord(
                id=f"c{i}", title="t", message=f"SEGREDO_DA_CONVERSA_{i}",
                axis="conversational", cluster_id=f"conv-{i}",
            )
            for i in range(n_clusters)
        ]
    )
    for i in range(n_clusters):
        store.append_sample(
            Sample(case_id=f"c{i}", model_key="a", index=0, seed=1, text="curta")
        )
        store.append_sample(
            Sample(
                case_id=f"c{i}", model_key="b", index=0, seed=1,
                text="resposta bem mais longa que a outra, com detalhe",
            )
        )
        vencedor = "b" if i < 4 else "a"
        store.append_verdict(
            VerdictRecord(
                case_id=f"c{i}", sample_index=0, protocol="pairwise",
                verdict={
                    "winner": vencedor,
                    "position_consistent": True,
                    "replies": [
                        _reply("ab", vencedor),
                        # Na ordem invertida, o mesmo modelo vence com a letra trocada.
                        _reply("ba", "a" if vencedor == "b" else "b"),
                    ],
                },
            )
        )
        if anotado:
            for quem in ("ana", "bob"):
                store.append_annotation(
                    Annotation(
                        case_id=f"c{i}", sample_index=0, annotator=quem,
                        winner="b" if i < 4 else "a",
                    )
                )
    return store


def test_the_report_is_produced_without_gpu_or_api(tmp_path):
    r = analyze(_run(tmp_path), PREREG, seed=1, iterations=200)
    assert r["run_id"] == "r1"
    assert r["primary_endpoint"]["observed"] == 4 / 6
    assert r["primary_endpoint"]["bootstrap"]["ci_low"] < 4 / 6


def test_identity_control_report_never_names_a_winner(tmp_path):
    r = analyze(
        _run(tmp_path, study_design="identity_control"),
        PREREG,
        seed=1,
        iterations=200,
    )
    assert r["decision"] == {
        "verdict": "control",
        "fraction": None,
        "winner": None,
        "reasons": [],
    }


def test_a_quick_run_refuses_to_produce_an_article_table(tmp_path):
    """A recusa e testada, nao confiada a disciplina (spec §6.1, §10.3)."""
    with pytest.raises(QuickRunRefused, match="quick mode"):
        analyze(_run(tmp_path, quick=True), PREREG, seed=1, iterations=10)


def test_a_cpu_run_refuses_to_report_latency(tmp_path):
    """Em CPU o throughput cai ordens de grandeza; o numero mentiria (R3)."""
    r = analyze(_run(tmp_path, using_gpu=False), PREREG, seed=1, iterations=100)
    assert r["secondary_endpoints"]["latency"] is None
    assert "CPU" in r["secondary_endpoints"]["latency_suppressed_reason"]


def test_a_gpu_run_does_not_suppress_latency(tmp_path):
    r = analyze(_run(tmp_path), PREREG, seed=1, iterations=100)
    assert r["secondary_endpoints"]["latency_suppressed_reason"] is None


def test_secondary_endpoints_are_labelled_exploratory(tmp_path):
    """Desfecho primario unico dispensa correcao para comparacoes multiplas."""
    r = analyze(_run(tmp_path), PREREG, seed=1, iterations=100)
    assert r["secondary_endpoints"]["status"] == "exploratorio"


def test_the_report_carries_both_provenance_hashes(tmp_path):
    r = analyze(_run(tmp_path), PREREG, seed=1, iterations=100)
    assert r["preregistration_sha256"] == PREREG.sha256
    assert r["rubric_sha256"] == "rub"
    assert r["manifest_git_sha"] == "abc"


def test_judge_health_reconstructs_the_order_table_from_raw_replies(tmp_path):
    """A tabela vem das replies, nao do veredito agregado — o agregado ja
    colapsou as duas ordens, e e a diferenca entre elas que se mede."""
    r = analyze(_run(tmp_path), PREREG, seed=1, iterations=100)
    tabela = r["judge_health"]["order_table"]
    assert tabela["n_bb"] == 4  # B venceu em conteudo nas duas ordens
    assert tabela["n_aa"] == 2
    assert tabela["n_ab"] == 0 and tabela["n_ba"] == 0


def test_a_consistent_judge_has_zero_inconsistency(tmp_path):
    r = analyze(_run(tmp_path), PREREG, seed=1, iterations=100)
    assert r["judge_health"]["inconsistency"]["rate"] == 0.0


def test_verbosity_is_measured_against_the_verdict(tmp_path):
    """B e sempre a resposta mais longa e vence 4 de 6 — associacao positiva."""
    r = analyze(_run(tmp_path), PREREG, seed=1, iterations=100)
    v = r["judge_health"]["verbosity"]
    assert v is not None
    assert v["n"] == 6


def test_human_calibration_appears_when_annotations_exist(tmp_path):
    r = analyze(_run(tmp_path, anotado=True), PREREG, seed=1, iterations=200)
    cal = r["human_calibration"]
    assert cal["annotators"] == 2
    assert cal["adjudicated"] == 6
    assert cal["judge_kappa"] is not None
    assert r["gold_set"]["n"] == 6


def test_without_annotations_calibration_is_empty_not_fabricated(tmp_path):
    r = analyze(_run(tmp_path), PREREG, seed=1, iterations=100)
    assert r["human_calibration"]["alpha"] is None
    assert r["gold_set"]["n"] == 0


def test_no_dataset_text_leaks_into_the_report(tmp_path):
    """report.json e publicavel (spec §4.2); nao pode carregar conversa real."""
    store = _run(tmp_path, anotado=True)
    r = analyze(store, PREREG, seed=1, iterations=100)
    write_report(store, r)

    bruto = (store.root / "report.json").read_text(encoding="utf-8")
    assert "SEGREDO_DA_CONVERSA" not in bruto
    assert "resposta bem mais longa" not in bruto


def test_the_report_lands_at_the_root_not_inside_data(tmp_path):
    """Publicar e copiar a raiz; data/ nunca sai."""
    store = _run(tmp_path)
    write_report(store, analyze(store, PREREG, seed=1, iterations=100))
    assert (store.root / "report.json").exists()
    assert not (store.data_dir / "report.json").exists()
    assert (store.root / "report.json") in store.publishable_files()


def test_the_report_round_trips_as_json(tmp_path):
    """Se nao serializa, nao e recomputavel — e o ponto inteiro se perde."""
    store = _run(tmp_path, anotado=True)
    r = analyze(store, PREREG, seed=1, iterations=100)
    write_report(store, r)
    relido = json.loads((store.root / "report.json").read_text(encoding="utf-8"))
    assert relido["primary_endpoint"]["observed"] == r["primary_endpoint"]["observed"]


def test_the_same_seed_reproduces_the_report(tmp_path):
    store = _run(tmp_path)
    a = analyze(store, PREREG, seed=7, iterations=300)
    b = analyze(store, PREREG, seed=7, iterations=300)
    assert a["primary_endpoint"]["bootstrap"] == b["primary_endpoint"]["bootstrap"]
