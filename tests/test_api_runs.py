"""As rotas de leitura de run.

Dois grupos de teste, e o primeiro e o que importa: a API nao pode devolver
conteudo de `data/`. A regra "publicar e copiar a raiz" so vale se o servidor
tambem a respeitar.
"""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from delphi.annotation import Annotation
from delphi.run.schema import (
    CaseRecord,
    ModelFingerprint,
    RunManifest,
    Sample,
    VerdictRecord,
)
from delphi.run.store import RunStore
from delphi_app.runs_api import create_runs_router

SEGREDO_CASO = "TEXTO_DO_CASO_QUE_VEIO_DO_DATASET"
SEGREDO_GERADO = "TEXTO_GERADO_SOBRE_CONVERSA_REAL"


def _manifest(run_id: str, **overrides) -> RunManifest:
    base = dict(
        run_id=run_id,
        created_at="2026-08-24T14:03:11Z",
        quick=False,
        models=[
            ModelFingerprint(
                key="a", label="Sem augmentation", ollama_name="delphi-a",
                gguf_path="/tmp/a.gguf", sha256="aa", quantization="Q4_K_M",
            ),
            ModelFingerprint(
                key="b", label="Com augmentation", ollama_name="delphi-b",
                gguf_path="/tmp/b.gguf", sha256="bb", quantization="Q4_K_M",
            ),
        ],
        generation={"temperature": 0.7, "seed": 1, "n_samples": 2},
        battery_sha256="b1",
        profile_sha256="p1",
        contamination={"excluded_by_id": [], "kept": 2},
        git_sha="abc123",
        git_dirty=False,
        platform={"os": "Darwin"},
        acceleration={"using_gpu": True, "warning": None},
    )
    base.update(overrides)
    return RunManifest(**base)


def _povoa(store: RunStore) -> None:
    store.freeze_cases(
        [
            CaseRecord(id=f"c{i}", title="t", message=SEGREDO_CASO, axis="conversational")
            for i in range(2)
        ]
    )
    for i in range(2):
        for modelo in ("a", "b"):
            store.append_sample(
                Sample(case_id=f"c{i}", model_key=modelo, index=0, seed=1, text=SEGREDO_GERADO)
            )
    store.append_verdict(
        VerdictRecord(case_id="c0", sample_index=0, protocol="pairwise", verdict={"winner": "b"})
    )


@pytest.fixture
def runs(tmp_path):
    raiz = tmp_path / "runs"

    completo = RunStore.create(raiz, "2026-08-24T14-03-11--completo")
    _povoa(completo)
    completo.write_manifest(_manifest("2026-08-24T14-03-11--completo"))
    (completo.root / "report.json").write_text(
        json.dumps({"run_id": "completo", "primary_endpoint": {"observed": 0.62}}),
        encoding="utf-8",
    )

    parcial = RunStore.create(raiz, "2026-08-20T09-00-00--so-gerado")
    _povoa(parcial)
    (parcial.data_dir / "verdicts.jsonl").unlink()
    parcial.write_manifest(_manifest("2026-08-20T09-00-00--so-gerado"))

    # Diretorio de run interrompido antes do manifesto. Existe para provar que
    # ele nao derruba a listagem dos outros dois.
    (raiz / "2026-08-19T00-00-00--quebrado").mkdir()

    return raiz


@pytest.fixture
def client(runs):
    app = FastAPI()
    app.include_router(create_runs_router(runs))
    return TestClient(app)


# ── o que nao pode sair ──────────────────────────────────────────────────


def test_the_listing_never_leaks_dataset_text(client):
    bruto = client.get("/api/runs").text
    assert SEGREDO_CASO not in bruto
    assert SEGREDO_GERADO not in bruto


def test_the_detail_never_leaks_dataset_text(client):
    bruto = client.get("/api/runs/2026-08-24T14-03-11--completo").text
    assert SEGREDO_CASO not in bruto
    assert SEGREDO_GERADO not in bruto


def test_counts_come_through_even_though_content_does_not(client):
    """Contagem nao e conteudo: e o que deixa a tela dimensionar o run."""
    corpo = client.get("/api/runs").json()
    completo = next(r for r in corpo if r["run_id"].endswith("completo"))
    assert completo["counts"] == {
        "cases": 2, "samples": 4, "verdicts": 1, "annotations": 0, "decisions": 0,
    }
    assert completo["contamination_checked"] is False
    assert completo["decision_verdict"] is None


@pytest.mark.parametrize("run_id", ["%2E%2E", ".oculto", "..%2F..%2Fetc"])
def test_a_run_id_with_traversal_is_refused(client, run_id):
    """`run_id` vem da URL; sem checagem, `..` leria manifesto de fora.

    Os pontos vao percent-encodados de proposito. Um `..` literal e normalizado
    pelo cliente HTTP antes de sair, entao ele testaria o httpx e nao a rota —
    e um cliente que nao normalize e exatamente quem tentaria isto.
    """
    assert client.get(f"/api/runs/{run_id}").status_code in (400, 404)


# ── o que a tela precisa ─────────────────────────────────────────────────


def test_a_directory_without_a_manifest_does_not_take_down_the_listing(client):
    """Run interrompido no meio da escrita e comum, e ele nao pode esconder
    os que estao inteiros."""
    ids = [r["run_id"] for r in client.get("/api/runs").json()]
    assert len(ids) == 2
    assert not any("quebrado" in i for i in ids)


def test_the_listing_is_newest_first(client):
    ids = [r["run_id"] for r in client.get("/api/runs").json()]
    assert ids == sorted(ids, reverse=True)


def test_the_stage_is_derived_from_what_exists_on_disk(client):
    """Um run interrompido nao tem como gravar que parou; um campo de estado
    mentiria justamente no caso em que a informacao importa."""
    por_id = {r["run_id"]: r for r in client.get("/api/runs").json()}
    assert por_id["2026-08-24T14-03-11--completo"]["stage"] == "analyzed"
    assert por_id["2026-08-20T09-00-00--so-gerado"]["stage"] == "generated"


def test_the_detail_carries_manifest_and_report(client):
    corpo = client.get("/api/runs/2026-08-24T14-03-11--completo").json()
    assert corpo["manifest"]["git_sha"] == "abc123"
    assert [m["key"] for m in corpo["manifest"]["models"]] == ["a", "b"]
    assert corpo["report"]["primary_endpoint"]["observed"] == 0.62


def test_a_run_without_analysis_reports_a_null_report(client):
    """`null` e "a analise nao rodou", que nao e o mesmo que "rodou e nao
    achou efeito" — a tela precisa distinguir os dois."""
    corpo = client.get("/api/runs/2026-08-20T09-00-00--so-gerado").json()
    assert corpo["report"] is None
    assert corpo["summary"]["stage"] == "generated"


def test_an_unknown_run_is_a_404(client):
    assert client.get("/api/runs/nao-existe").status_code == 404


def test_annotations_are_counted_but_not_returned(runs, client):
    store = RunStore.open(runs / "2026-08-24T14-03-11--completo")
    store.append_annotation(
        Annotation(
            case_id="c0", sample_index=0, annotator="ana", winner="b",
            scores={}, confidence="alta", presented_order="ab", is_retest=False,
            note="NOTA_PRIVADA_DA_ANOTADORA",
        )
    )
    corpo = client.get("/api/runs").json()
    completo = next(r for r in corpo if r["run_id"].endswith("completo"))
    assert completo["counts"]["annotations"] == 1
    assert "NOTA_PRIVADA_DA_ANOTADORA" not in client.get("/api/runs").text


# ── curva de deferral ────────────────────────────────────────────────────


def test_a_run_without_a_curve_says_which_command_produces_one(runs, client):
    """404 que ENSINA. "Nao encontrado" manda a pessoa procurar na doc."""
    resposta = client.get("/api/runs/2026-08-24T14-03-11--completo/deferral")
    assert resposta.status_code == 404
    assert "delphi route" in resposta.json()["detail"]


def test_the_curve_is_served_from_the_run_root(runs, client):
    """`deferral.json` fica na raiz, ao lado do relatorio: e publicavel pelo
    mesmo motivo — numeros agregados, sem uma linha do dataset dentro."""
    alvo = runs / "2026-08-24T14-03-11--completo"
    (alvo / "deferral.json").write_text(
        json.dumps(
            {
                "local": "a",
                "remote": "remoto",
                "policies": {"aleatorio": {"points": [], "auc": 0.5}},
            }
        ),
        encoding="utf-8",
    )
    corpo = client.get("/api/runs/2026-08-24T14-03-11--completo/deferral").json()
    assert corpo["local"] == "a"
    assert "aleatorio" in corpo["policies"]


def test_the_listing_reports_whether_a_curve_exists(runs, client):
    """Roteamento e um eixo independente: um run pode ter relatorio e nao ter
    curva, e vice-versa. Por isso nao entra em `stage`."""
    corpo = client.get("/api/runs").json()
    assert all("has_deferral" in r for r in corpo)
    assert not any(r["has_deferral"] for r in corpo)
