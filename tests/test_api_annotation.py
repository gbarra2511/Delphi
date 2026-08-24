"""As rotas de anotacao. O que importa e o que a resposta NAO carrega."""

from dataclasses import dataclass

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from delphi.run.schema import CaseRecord, Sample, VerdictRecord
from delphi.run.store import RunStore
from morada_arena.annotation_api import create_annotation_router

ANOTADORES = ["ana", "bob"]


@pytest.fixture
def runs(tmp_path):
    """Um run gerado, com um veredito de juiz ja gravado."""
    raiz = tmp_path / "runs"
    store = RunStore.create(raiz, "r1")
    store.freeze_cases(
        [
            CaseRecord(
                id=f"c{i}", title="t", message=f"pergunta {i}",
                axis="conversational", cluster_id=f"conv-{i}",
            )
            for i in range(3)
        ]
    )
    for i in range(3):
        for modelo in ("a", "b"):
            store.append_sample(
                Sample(
                    case_id=f"c{i}", model_key=modelo, index=0, seed=1,
                    text=f"SEGREDO_DO_MODELO_{modelo.upper()}_caso_{i}",
                )
            )
    store.append_verdict(
        VerdictRecord(
            case_id="c0", sample_index=0, protocol="pairwise",
            verdict={"winner": "b", "position_consistent": True},
        )
    )
    return raiz


@pytest.fixture
def client(runs):
    app = FastAPI()
    app.include_router(create_annotation_router(runs, annotators=ANOTADORES, seed=1))
    return TestClient(app)


def test_the_assignment_never_returns_the_model_key(client):
    """Saber qual modelo e qual contaminaria o rotulo por preferencia previa."""
    corpo = client.get("/api/annotate/r1/next", params={"annotator": "ana"}).json()
    atrib = corpo["assignment"]
    assert "model_key" not in atrib
    assert "presented_order" not in atrib
    assert set(atrib) == {"assignment_id", "message", "first", "second", "criteria"}


def test_the_screen_cannot_see_the_judge_verdict(client):
    """Ancoragem: ver o veredito antes de anotar faria o kappa medir
    concordancia induzida em vez de concordancia genuina."""
    bruto = client.get("/api/annotate/r1/next", params={"annotator": "ana"}).text
    assert "winner" not in bruto
    assert "position_consistent" not in bruto


def test_the_screen_cannot_see_whether_a_pair_is_a_retest(client):
    corpo = client.get("/api/annotate/r1/next", params={"annotator": "ana"}).json()
    assert "is_retest" not in corpo["assignment"]
    assert "retest" not in str(corpo).lower()


def test_submitting_lands_in_the_run(client, runs):
    corpo = client.get("/api/annotate/r1/next", params={"annotator": "ana"}).json()
    resposta = client.post(
        "/api/annotate/r1/submit",
        json={
            "assignment_id": corpo["assignment"]["assignment_id"],
            "winner": "first",
            "scores": {"clareza": {"a": 2, "b": 1}},
            "confidence": "alta",
        },
    )
    assert resposta.status_code == 200
    anotacoes = RunStore.open(runs / "r1").read_annotations()
    assert len(anotacoes) == 1
    assert anotacoes[0].annotator == "ana"
    assert anotacoes[0].winner in ("a", "b")


def test_the_stored_winner_is_in_model_space_not_screen_space(client, runs):
    """A tela fala 'first'; o run precisa guardar 'a' ou 'b' desinvertido.

    Se guardasse a posicao crua, a verdade fundamental herdaria a
    aleatorizacao de ordem e a correcao do juiz apontaria na direcao do erro.
    """
    corpo = client.get("/api/annotate/r1/next", params={"annotator": "ana"}).json()
    aid = corpo["assignment"]["assignment_id"]
    client.post(
        "/api/annotate/r1/submit",
        json={"assignment_id": aid, "winner": "first", "confidence": "media"},
    )
    anot = RunStore.open(runs / "r1").read_annotations()[0]
    esperado = "a" if anot.presented_order == "ab" else "b"
    assert anot.winner == esperado


def test_the_queue_advances_after_submitting(client):
    primeiro = client.get("/api/annotate/r1/next", params={"annotator": "ana"}).json()
    client.post(
        "/api/annotate/r1/submit",
        json={"assignment_id": primeiro["assignment"]["assignment_id"], "winner": "empate"},
    )
    segundo = client.get("/api/annotate/r1/next", params={"annotator": "ana"}).json()
    assert segundo["assignment"]["assignment_id"] != primeiro["assignment"]["assignment_id"]
    assert segundo["completed"] == 1


def test_each_annotator_has_an_independent_queue(client):
    """E o que permite medir concordancia entre eles."""
    ana = client.get("/api/annotate/r1/next", params={"annotator": "ana"}).json()
    client.post(
        "/api/annotate/r1/submit",
        json={"assignment_id": ana["assignment"]["assignment_id"], "winner": "first"},
    )
    bob = client.get("/api/annotate/r1/next", params={"annotator": "bob"}).json()
    assert bob["completed"] == 0


def test_an_unknown_annotator_is_refused(client):
    assert client.get("/api/annotate/r1/next", params={"annotator": "ninguem"}).status_code == 400


def test_an_unknown_run_is_a_404(client):
    assert client.get("/api/annotate/inexistente/next", params={"annotator": "ana"}).status_code == 404


def test_an_invalid_winner_is_refused(client):
    corpo = client.get("/api/annotate/r1/next", params={"annotator": "ana"}).json()
    resposta = client.post(
        "/api/annotate/r1/submit",
        json={"assignment_id": corpo["assignment"]["assignment_id"], "winner": "talvez"},
    )
    assert resposta.status_code == 400


def test_an_invalid_confidence_is_refused(client):
    corpo = client.get("/api/annotate/r1/next", params={"annotator": "ana"}).json()
    resposta = client.post(
        "/api/annotate/r1/submit",
        json={
            "assignment_id": corpo["assignment"]["assignment_id"],
            "winner": "first",
            "confidence": "mais ou menos",
        },
    )
    assert resposta.status_code == 400


def test_progress_reports_both_annotators_without_revealing_retests(client):
    corpo = client.get("/api/annotate/r1/progress").json()
    assert {a["annotator"] for a in corpo["annotators"]} == {"ana", "bob"}
    assert "retest" not in str(corpo).lower()
