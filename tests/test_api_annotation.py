"""As rotas de anotacao. O que importa e o que a resposta NAO carrega."""

from dataclasses import dataclass

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from delphi.run.schema import (
    CaseRecord,
    ModelFingerprint,
    RunManifest,
    Sample,
    VerdictRecord,
)
from delphi.run.store import RunStore
from delphi_app.annotation_api import create_annotation_router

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
                expect={"criteria": ["criterio do caso"]},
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


def test_the_assignment_carries_the_frozen_case_criteria(runs):
    app = FastAPI()
    app.include_router(create_annotation_router(runs, annotators=ANOTADORES, seed=1))
    corpo = TestClient(app).get(
        "/api/annotate/r1/next", params={"annotator": "ana"}
    ).json()
    assert corpo["assignment"]["criteria"] == ["criterio do caso"]


def test_legacy_case_criteria_are_not_mixed_between_assignments(runs):
    store = RunStore.create(runs, "r2")
    store.freeze_cases(
        [
            CaseRecord(
                id=f"c{i}",
                title="t",
                message=f"pergunta {i}",
                axis="conversational",
                expect={"criteria": [f"somente c{i}"]},
            )
            for i in range(3)
        ]
    )
    for i in range(3):
        for modelo in ("a", "b"):
            store.append_sample(
                Sample(
                    case_id=f"c{i}",
                    model_key=modelo,
                    index=0,
                    seed=1,
                    text=f"resposta {modelo} {i}",
                )
            )

    app = FastAPI()
    app.include_router(create_annotation_router(runs, annotators=["ana"], seed=1))
    cliente = TestClient(app)

    vistos = {}
    for _ in range(3):
        corpo = cliente.get("/api/annotate/r2/next", params={"annotator": "ana"}).json()
        atribuicao = corpo["assignment"]
        vistos[atribuicao["message"]] = atribuicao["criteria"]
        cliente.post(
            "/api/annotate/r2/submit",
            json={"assignment_id": atribuicao["assignment_id"], "winner": "empate"},
        )

    assert vistos == {
        "pergunta 0": ["somente c0"],
        "pergunta 1": ["somente c1"],
        "pergunta 2": ["somente c2"],
    }


def test_the_queue_applies_the_frozen_gold_fraction(runs):
    store = RunStore.create(runs, "r-gold")
    store.freeze_cases(
        [
            CaseRecord(
                id=f"c{i}",
                title="t",
                message=f"pergunta {i}",
                axis="conversational",
                cluster_id=f"conv-{i}",
            )
            for i in range(8)
        ]
    )
    for i in range(8):
        for indice in range(3):
            for modelo in ("a", "b"):
                store.append_sample(
                    Sample(
                        case_id=f"c{i}",
                        model_key=modelo,
                        index=indice,
                        seed=indice,
                        text=f"resposta {modelo} {i} {indice}",
                    )
                )
    store.write_manifest(
        RunManifest(
            run_id="r-gold",
            created_at="2026-09-03T00:00:00Z",
            quick=False,
            models=[
                ModelFingerprint("a", "A", "a", "/a", "aa"),
                ModelFingerprint("b", "B", "b", "/b", "bb"),
            ],
            generation={"n_samples": 3},
            battery_sha256="battery",
            profile_sha256="profile",
            contamination={"checked_against": 8},
            git_sha="git",
            git_dirty=False,
            platform={"os": "test"},
            acceleration={"using_gpu": True},
            protocol={"gold_fraction": 0.25},
        )
    )

    app = FastAPI()
    app.include_router(
        create_annotation_router(
            runs, annotators=["ana"], seed=7, retest_fraction=0.0
        )
    )
    cliente = TestClient(app)

    vistos = set()
    for _ in range(2):
        corpo = cliente.get(
            "/api/annotate/r-gold/next", params={"annotator": "ana"}
        ).json()
        assert corpo["total"] == 2  # 8 casos × 25%, não 24 pares gerados
        vistos.add(corpo["assignment"]["message"])
        cliente.post(
            "/api/annotate/r-gold/submit",
            json={"assignment_id": corpo["assignment"]["assignment_id"], "winner": "empate"},
        )

    fim = cliente.get(
        "/api/annotate/r-gold/next", params={"annotator": "ana"}
    ).json()
    assert fim == {"done": True, "completed": 2, "total": 2}
    assert len(vistos) == 2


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


def test_retest_is_served_and_recorded_without_being_revealed(runs):
    """O par repetido mede confiabilidade; ele nao pode sumir com o original."""
    app = FastAPI()
    app.include_router(
        create_annotation_router(
            runs,
            annotators=["ana"],
            seed=1,
            retest_fraction=0.5,
        )
    )
    cliente = TestClient(app)

    totais = set()
    for _ in range(4):  # 3 pares + floor(3 * 0.5) reteste
        corpo = cliente.get(
            "/api/annotate/r1/next", params={"annotator": "ana"}
        ).json()
        assert corpo["done"] is False
        assert "retest" not in str(corpo).lower()
        totais.add(corpo["total"])
        resposta = cliente.post(
            "/api/annotate/r1/submit",
            json={
                "assignment_id": corpo["assignment"]["assignment_id"],
                "winner": "empate",
            },
        )
        assert resposta.status_code == 200

    fim = cliente.get(
        "/api/annotate/r1/next", params={"annotator": "ana"}
    ).json()
    assert totais == {4}
    assert fim == {"done": True, "completed": 4, "total": 4}
    anotacoes = RunStore.open(runs / "r1").read_annotations()
    assert sum(a.is_retest for a in anotacoes) == 1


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


def test_the_stored_scores_are_unswapped_along_with_the_winner(client, runs):
    """Notas e vencedor tem que sair no MESMO espaco.

    A tela pontua por posicao ("first"/"second"); o run guarda por modelo
    ("a"/"b"). Se so o vencedor fosse desinvertido, o kappa por criterio
    passaria a medir posicao em vez de qualidade.
    """
    corpo = client.get("/api/annotate/r1/next", params={"annotator": "ana"}).json()
    aid = corpo["assignment"]["assignment_id"]
    client.post(
        "/api/annotate/r1/submit",
        json={
            "assignment_id": aid,
            "winner": "first",
            "scores": {"clareza": {"first": 2, "second": 0}},
            "confidence": "alta",
        },
    )
    anot = RunStore.open(runs / "r1").read_annotations()[0]
    # Quem recebeu 2 e o mesmo modelo declarado vencedor.
    vencedor = anot.winner
    assert anot.scores["clareza"][vencedor] == 2
    assert set(anot.scores["clareza"]) == {"a", "b"}


def test_scores_in_the_reversed_order_are_flipped(client, runs):
    """Percorre a fila ate achar uma atribuicao apresentada em ordem invertida
    e confirma que a nota da PRIMEIRA posicao foi para o modelo B."""
    vistos = 0
    while vistos < 6:
        corpo = client.get("/api/annotate/r1/next", params={"annotator": "ana"}).json()
        if corpo.get("done"):
            break
        aid = corpo["assignment"]["assignment_id"]
        client.post(
            "/api/annotate/r1/submit",
            json={
                "assignment_id": aid,
                "winner": "first",
                "scores": {"clareza": {"first": 2, "second": 0}},
            },
        )
        vistos += 1

    anotacoes = RunStore.open(runs / "r1").read_annotations()
    invertidas = [a for a in anotacoes if a.presented_order == "ba"]
    assert invertidas, "a fila deveria conter ao menos uma ordem invertida"
    for a in invertidas:
        assert a.scores["clareza"]["b"] == 2  # a primeira posicao era o modelo B
        assert a.winner == "b"


def test_the_annotation_routes_are_mounted_on_the_real_app(tmp_path):
    """Integracao: o router precisa estar no app que o servidor sobe.

    Testar o router isolado passaria mesmo se ninguem o tivesse montado — e
    esse e justamente o jeito de a tela subir quebrada em producao.
    """
    from delphi_app.api import create_app
    from delphi_app.config import AppConfig, GenerationParams, ModelSpec
    from delphi_app.tools.registry import ToolRegistry

    app = create_app(
        AppConfig(
            models=[ModelSpec(key="a", label="A", ollama_name="a", gguf_path="/tmp/a")],
            params=GenerationParams(),
        ),
        runtime=None,
        registry=ToolRegistry(),
        scenarios_path=tmp_path / "cenarios.json",
        runs_dir=tmp_path / "runs",
    )
    # Pelo schema OpenAPI, nao por app.routes: um router incluido aparece la
    # como objeto sem `.path`, e o schema e o que o cliente de fato ve.
    caminhos = set(app.openapi()["paths"])
    assert "/api/annotate/runs" in caminhos
    assert "/api/annotate/{run_id}/next" in caminhos
    assert "/api/annotate/{run_id}/submit" in caminhos


def test_runs_are_listed_newest_first(runs):
    """Depois de importar perguntas, a rodada nova deve ser a selecao padrao.

    A interface usa o primeiro item quando ainda nao ha run na URL. A ordem
    crescente anterior reabria a demo velha de um par e fazia o lote recem
    gerado parecer ausente.
    """
    for run_id, criado_em in (
        ("antigo", "2026-09-01T10:00:00+00:00"),
        ("novo", "2026-09-03T10:00:00+00:00"),
    ):
        store = RunStore.create(runs, run_id)
        store.freeze_cases(
            [
                CaseRecord(
                    id="c1",
                    title="t",
                    message="m",
                    axis="conversational",
                    cluster_id="k",
                )
            ]
        )
        for modelo in ("a", "b"):
            store.append_sample(
                Sample(
                    case_id="c1",
                    model_key=modelo,
                    index=0,
                    seed=1,
                    text=f"resp {modelo}",
                )
            )
        store.write_manifest(
            RunManifest(
                run_id=run_id,
                created_at=criado_em,
                quick=True,
                models=[
                    ModelFingerprint("a", "A", "a", "/a", "aa"),
                    ModelFingerprint("b", "B", "b", "/b", "bb"),
                ],
                generation={"n_samples": 1},
                battery_sha256="battery",
                profile_sha256="profile",
                contamination={"checked_against": 1},
                git_sha="git",
                git_dirty=False,
                platform={"os": "test"},
                acceleration={"using_gpu": True},
                protocol={"gold_fraction": 1.0},
            )
        )

    app = FastAPI()
    app.include_router(create_annotation_router(runs, annotators=["ana"], seed=1))
    ids = [item["run_id"] for item in TestClient(app).get("/api/annotate/runs").json()]

    assert ids.index("novo") < ids.index("antigo")


def test_any_annotator_name_is_accepted_by_default(tmp_path):
    """Isto roda em localhost e a protecao que importa e o CEGAMENTO.

    Travar a lista obrigaria a reiniciar o servidor para acrescentar alguem, e
    o custo disso e a pessoa anotar numa planilha por fora — o pior resultado
    possivel.
    """
    raiz = tmp_path / "runs"
    store = RunStore.create(raiz, "r1")
    store.freeze_cases(
        [CaseRecord(id="c1", title="t", message="m", axis="conversational", cluster_id="k")]
    )
    for modelo in ("a", "b"):
        store.append_sample(
            Sample(case_id="c1", model_key=modelo, index=0, seed=1, text=f"resp {modelo}")
        )

    app = FastAPI()
    app.include_router(
        create_annotation_router(raiz, annotators=["*"], allow_any_annotator=True)
    )
    cliente = TestClient(app)
    resp = cliente.get("/api/annotate/r1/next", params={"annotator": "quem-quiser"})
    assert resp.status_code == 200
    assert resp.json()["assignment"]["first"]
