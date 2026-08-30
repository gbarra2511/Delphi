"""Dois defeitos que nao levantavam, nao apareciam em teste, e mentiam.

Os dois foram encontrados por um agente que trabalhava noutra coisa, e os dois
tem a mesma assinatura: nada quebra, um numero sai, e o numero esta errado numa
direcao que ninguem questiona.
"""

from __future__ import annotations

import json
from pathlib import Path

from delphi.run.schema import CaseRecord, ModelFingerprint, Sample, VerdictRecord
from delphi.run.store import RunStore


def _run_com_par_e_pontual(tmp_path: Path, chaves: tuple[str, str]) -> RunStore:
    """Um run que rodou `judge` E `label` — o pipeline do roteamento."""
    store = RunStore.create(tmp_path / "runs", "r1")
    a, b = chaves
    store.freeze_cases(
        [CaseRecord(id="c1", title="t", message="m", axis="conversational")]
    )
    for chave in (a, b):
        store.append_sample(
            Sample(case_id="c1", model_key=chave, index=0, seed=1, text=f"resposta {chave}")
        )
    # O veredito PAREADO: quem venceu.
    store.append_verdict(
        VerdictRecord(case_id="c1", sample_index=0, protocol="pairwise",
                      verdict={"winner": "b", "position_consistent": True})
    )
    # E o veredito PONTUAL, que `delphi label` grava no MESMO arquivo, com a
    # mesma chave e outro vocabulario.
    store.append_verdict(
        VerdictRecord(case_id="c1", sample_index=0, protocol="pointwise",
                      verdict={"winner": "suficiente"})
    )
    return store


def test_o_veredito_PONTUAL_nao_se_passa_por_vencedor_de_par(tmp_path):
    """`verdicts.jsonl` e um arquivo so, e guarda dois vocabularios.

    `delphi label` grava suficiencia com a MESMA chave `(case_id, sample_index)`
    do veredito pareado. Quem monta um dicionario por chave sem filtrar fica com
    o ultimo lido — tipicamente o pontual — e passa a comparar `suficiente`
    contra `a`.

    O efeito ia para o lado errado: o relatorio dizia que o JUIZ e pessimo,
    quando o que houve foi mistura de vocabulario. Numero ruim que confirma a
    suspeita que ja se tinha nao levanta suspeita nenhuma.
    """
    from delphi.stages.analyze import _vereditos_de_par

    store = _run_com_par_e_pontual(tmp_path, ("a", "b"))
    vereditos = _vereditos_de_par(store)

    assert vereditos == {("c1", 0): "b"}, (
        "o veredito pontual sobrescreveu o pareado — o kappa do juiz colapsa"
    )
    assert "suficiente" not in vereditos.values()


def test_a_fila_de_anotacao_NAO_exige_que_as_chaves_sejam_a_e_b(tmp_path):
    """`["a","b"]` estava cravado, e `model_keys` e configuravel.

    Um estudo com `model_keys: [base, tuned]` produzia fila VAZIA: `pair_samples`
    nao achava par nenhum e a tela dizia "nada para anotar", sem erro.

    Na pratica o gold set humano so existia em run cujas chaves fossem
    literalmente `a` e `b`. E o silencio e pior que erro: com a fila vazia a
    rota devolve `{"done": true, "total": 0}` — a tela diz **"voce terminou"**
    para quem nao anotou nada.

    A primeira versao deste teste afirmava `resp.json() is not None` e passava
    com o defeito de volta, porque `{"done": true}` tambem nao e `None`.
    Detector que nao pega o caso que o motivou nao vale nada.
    """
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from delphi_app.annotation_api import create_annotation_router

    store = _run_com_par_e_pontual(tmp_path, ("base", "tuned"))
    # Manifesto COMPLETO: `read_manifest` levanta com campo faltando, e o
    # fallback engoliria a excecao — o teste passaria exercitando o caminho
    # errado, que foi o que aconteceu na primeira versao.
    manifesto = dict(
        run_id="r1",
        created_at="2026-08-30T00:00:00Z",
        quick=False,
        generation={},
        contamination={},
        git_sha="0" * 40,
        git_dirty=False,
        platform={},
        acceleration={},
        models=[
            ModelFingerprint(key="base", label="Base", ollama_name="m", gguf_path="/g", sha256="0"*64).to_dict(),
            ModelFingerprint(key="tuned", label="Tuned", ollama_name="m", gguf_path="/g", sha256="1"*64).to_dict(),
        ],
    )
    (store.root / "manifest.json").write_text(json.dumps(manifesto), encoding="utf-8")

    app = FastAPI()
    app.include_router(
        create_annotation_router(tmp_path / "runs", annotators=["ana"], allow_any_annotator=True)
    )
    resp = TestClient(app).get("/api/annotate/r1/next?annotator=ana")

    assert resp.status_code == 200
    corpo = resp.json()
    assert corpo["total"] == 1, (
        f'fila com {corpo["total"]} pares para chaves base/tuned — '
        "com as chaves cravadas ela vem vazia e a tela diz que acabou"
    )
    assert corpo["done"] is False, "a tela diria 'voce terminou' sem nada anotado"
    assert corpo["assignment"]["first"] and corpo["assignment"]["second"]


def test_com_chaves_a_e_b_a_fila_continua_funcionando(tmp_path):
    """O caso historico nao pode regredir por causa do conserto."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from delphi_app.annotation_api import create_annotation_router

    _run_com_par_e_pontual(tmp_path, ("a", "b"))
    app = FastAPI()
    app.include_router(
        create_annotation_router(tmp_path / "runs", annotators=["ana"], allow_any_annotator=True)
    )
    corpo = TestClient(app).get("/api/annotate/r1/next?annotator=ana").json()
    assert corpo["done"] is False and corpo["total"] == 1
