"""O progresso da rotulagem reporta QUEM ROTULOU, e nao quem foi configurado.

## O defeito

`progresso` iterava a lista de anotadores CONFIGURADA. Quando ninguem configura
nada — o caso normal desta plataforma, porque o nome digitado na tela define a
fila — essa lista e `["*"]`, um curinga de PERMISSAO. Nenhuma anotacao tem
`annotator == "*"`, entao:

- `completed` saia 0 para o curinga, sempre;
- `total` saia 0 para qualquer pessoa real, porque a fila era construida para
  `"*"`;
- e o trabalho ja feito ficava INVISIVEL.

Encontrado num run de demonstracao com 60 anotacoes de `ana` e `bruno` no disco:
a tela dizia "0 de 82".

## O principio

Numa ferramenta local, a lista configurada nao e a verdade — o DISCO e. Quem
rotulou esta escrito em `annotations.jsonl`, e e de la que o progresso sai. A
lista configurada continua entrando, para que alguem convidado e que ainda nao
comecou apareca com zero em vez de nao existir.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from delphi.run.schema import CaseRecord, ModelFingerprint, RunManifest, Sample
from delphi.run.store import RunStore
from delphi_app.annotation_api import create_annotation_router


RUN_ID = "2026-01-01T00-00-00--rotulagem"


def _run_vazio(raiz):
    """Um run com casos e amostras, sem anotacao nenhuma."""
    store = RunStore.create(raiz, RUN_ID)
    store.write_manifest(
        RunManifest(
            run_id=RUN_ID,
            created_at="2026-01-01T00:00:00Z",
            quick=False,
            models=[
                ModelFingerprint(
                    key=k, label=k.upper(), ollama_name=k,
                    gguf_path=f"/tmp/{k}.gguf", sha256="aa", quantization="Q4_K_M",
                )
                for k in ("a", "b")
            ],
            generation={"seed": 1},
            battery_sha256="b", profile_sha256="p", contamination={},
            git_sha="abc", git_dirty=False, platform={"os": "Darwin"},
            acceleration={"using_gpu": True},
        )
    )
    store.freeze_cases(
        [
            CaseRecord(
                id=f"c{i}", title=f"t{i}", message=f"m{i}",
                axis="conversational", cluster_id=f"conv-{i}",
            )
            for i in range(4)
        ]
    )
    for i in range(4):
        for modelo in ("a", "b"):
            store.append_sample(
                Sample(
                    case_id=f"c{i}", model_key=modelo, index=0, seed=1,
                    text=f"resposta {modelo} do caso {i}",
                )
            )
    return store


@pytest.fixture
def cliente(tmp_path):
    store = _run_vazio(tmp_path)
    # Duas pessoas ja rotularam, e NINGUEM foi configurado: e o caso normal.
    from delphi.annotation import Annotation

    for quem, n in (("ana", 3), ("bruno", 1)):
        for i in range(n):
            store.append_annotation(
                Annotation(
                    case_id=f"c{i}", sample_index=0, annotator=quem, winner="a",
                    scores={}, confidence="alta", presented_order="ab",
                    is_retest=False, note=None,
                )
            )

    app = FastAPI()
    app.include_router(
        create_annotation_router(tmp_path, annotators=["*"], allow_any_annotator=True)
    )
    return TestClient(app), RUN_ID


def test_o_progresso_mostra_quem_ROTULOU_e_nao_o_curinga(cliente):
    """O curinga e permissao, nao pessoa."""
    c, run = cliente
    corpo = c.get(f"/api/annotate/{run}/progress").json()
    por_nome = {a["annotator"]: a for a in corpo["annotators"]}

    assert "*" not in por_nome, (
        "o curinga aparecia como anotador com 0 de N, e o trabalho real ficava "
        "invisivel atras dele"
    )
    assert por_nome["ana"]["completed"] == 3
    assert por_nome["bruno"]["completed"] == 1


def test_o_TOTAL_de_cada_pessoa_e_a_fila_DELA(cliente):
    """A fila era construida para o curinga, entao o total de todos saia 0.

    Sem isso a tela mostrava "3 de 0", que nao e uma fracao — e sugere que a
    pessoa fez mais do que existia.
    """
    c, run = cliente
    corpo = c.get(f"/api/annotate/{run}/progress").json()
    for a in corpo["annotators"]:
        assert a["total"] > 0, f"{a['annotator']} ficou com total 0"
        assert a["completed"] <= a["total"], (
            f"{a['annotator']}: {a['completed']} de {a['total']} nao e fracao"
        )


def test_quem_foi_CONVIDADO_e_nao_comecou_aparece_com_zero(tmp_path):
    """Lista configurada continua entrando: convidado sem trabalho existe.

    Sumir com ele faria a tela nao ter como dizer "falta a Carla comecar".
    """
    _run_vazio(tmp_path)
    app = FastAPI()
    app.include_router(
        create_annotation_router(
            tmp_path, annotators=["carla", "diego"], allow_any_annotator=False
        )
    )
    c = TestClient(app)

    corpo = c.get(f"/api/annotate/{RUN_ID}/progress").json()
    nomes = {a["annotator"] for a in corpo["annotators"]}
    assert nomes == {"carla", "diego"}
    assert all(a["completed"] == 0 for a in corpo["annotators"])
