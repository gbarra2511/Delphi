"""Os tres comandos do roteamento. Nenhum teste toca rede.

`route` nao chama backend nenhum — e o que permite varrer o limiar a vontade,
e o que estes testes exercitam de verdade.
"""

import json
from dataclasses import dataclass, field

import pytest

from delphi_app.cli import build_parser, cmd_label, cmd_remote, cmd_route
from delphi.contamination import ContaminationReport
from delphi.protocols.base import JudgeRequest
from delphi.run.provenance import build_manifest
from delphi.run.schema import CaseRecord, ModelFingerprint, Sample, VerdictRecord
from delphi.run.store import RunStore

SUF, INS = "suficiente", "insuficiente"


class _Args:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def _perfil(tmp_path, *, com_remoto=True, com_suficiencia=True):
    raiz = tmp_path / "perfil"
    raiz.mkdir(exist_ok=True)
    corpo = "name: teste\nmodel_keys: [base, tuned]\n"
    if com_remoto:
        corpo += (
            "remote:\n  key: remoto\n  backend: anthropic\n  model: m\n"
            "  price:\n    input_per_mtok: 3.0\n    output_per_mtok: 15.0\n"
            "    source: tabela\n    retrieved_at: '2026-08-24'\n"
        )
    (raiz / "profile.yaml").write_text(corpo, encoding="utf-8")
    if com_suficiencia:
        (raiz / "rubrica-suficiencia.yaml").write_text(
            "id: suficiencia\nversion: 1\ninstructions: Diga se basta.\n"
            "criteria:\n  - atende\n",
            encoding="utf-8",
        )
    return raiz


def _reply(modelo: str) -> dict:
    return {
        "request": JudgeRequest(
            system="s", user="u", meta={"model": modelo, "juror": "j1", "order": "unica"}
        ).to_dict(),
        "judgment": None,
        "from_cache": False,
        "error": None,
    }


def _run(tmp_path, *, n=8, quick=False, com_remoto=True, com_rotulos=True):
    store = RunStore.create(tmp_path / "runs", "r1")
    store.write_manifest(
        build_manifest(
            run_id="r1",
            models=[
                ModelFingerprint(
                    key=k, label=k, ollama_name=k, gguf_path=f"/tmp/{k}",
                    sha256=f"s{k}", architecture="qwen3", quantization="Q4_K_M",
                    chat_template_sha256="t",
                )
                for k in ("base", "tuned")
            ],
            generation={"seed": 1, "n_samples": 1},
            battery_sha256="b", profile_sha256="p",
            contamination=ContaminationReport(kept=n),
            acceleration={"using_gpu": True, "warning": None},
            repo=tmp_path, quick=quick,
        )
    )
    store.freeze_cases(
        [
            CaseRecord(
                id=f"m{i}", title="t", message=f"msg {i}",
                axis="conversational", cluster_id=f"conv-{i}",
            )
            for i in range(n)
        ]
    )
    for i in range(n):
        for modelo in ("base", "tuned"):
            store.append_sample(
                Sample(case_id=f"m{i}", model_key=modelo, index=0, seed=1,
                       text=f"local {modelo}",
                       timings={"prompt_tokens": 100, "tokens_generated": 50, "total_ms": 900.0})
            )
        if com_remoto:
            store.append_sample(
                Sample(case_id=f"m{i}", model_key="remoto", index=0, seed=0,
                       text="remoto", timings={"total_ms": 400.0})
            )
        if com_rotulos:
            # metade das mensagens o local resolve; o remoto resolve todas
            for modelo, rotulo in (
                ("base", SUF if i < n // 2 else INS),
                ("tuned", SUF if i < n * 3 // 4 else INS),
                *(( ("remoto", SUF),) if com_remoto else ()),
            ):
                store.append_verdict(
                    VerdictRecord(
                        case_id=f"m{i}", sample_index=0, protocol="pointwise",
                        verdict={
                            "winner": rotulo, "position_consistent": True,
                            "scores": {modelo: {"atende": 2.0 if rotulo == SUF else 0.0}},
                            "replies": [_reply(modelo)],
                        },
                    )
                )
    return store


# ── parser ───────────────────────────────────────────────────────────────


def test_the_three_routing_commands_exist():
    p = build_parser()
    for cmd in ("label", "remote", "route"):
        assert p.parse_args([cmd, "--run", "r", "--profile", "p"]).cmd == cmd


def test_route_defaults_to_a_thirty_percent_budget():
    args = build_parser().parse_args(["route", "--run", "r", "--profile", "p"])
    assert args.budget == 0.30


# ── recusas ──────────────────────────────────────────────────────────────


def test_label_requires_a_sufficiency_rubric(tmp_path, capsys):
    store = _run(tmp_path)
    perfil = _perfil(tmp_path, com_suficiencia=False)
    codigo = cmd_label(
        _Args(run=str(store.root), profile=str(perfil), cache=str(tmp_path / "c.json"),
              concurrency=1)
    )
    assert codigo == 1
    assert "rubrica-suficiencia" in capsys.readouterr().err


def test_remote_requires_a_remote_target(tmp_path, capsys):
    store = _run(tmp_path)
    perfil = _perfil(tmp_path, com_remoto=False)
    codigo = cmd_remote(
        _Args(run=str(store.root), profile=str(perfil), concurrency=1,
              max_tokens=100, system="s")
    )
    assert codigo == 1
    assert "remote" in capsys.readouterr().err


def test_route_refuses_without_sufficiency_labels(tmp_path, capsys):
    """Sem rotulo nao ha curva. A mensagem diz qual comando rodar."""
    store = _run(tmp_path, com_rotulos=False)
    codigo = cmd_route(_ROUTE(store, _perfil(tmp_path)))
    assert codigo == 1
    assert "delphi label" in capsys.readouterr().err


def test_route_refuses_without_remote_labels(tmp_path, capsys):
    """Sem eles, todo baseline que escala fica sem resposta para entregar — e
    assumir que o remoto sempre resolve inflaria a curva."""
    store = _run(tmp_path, com_remoto=False)
    codigo = cmd_route(_ROUTE(store, _perfil(tmp_path)))
    assert codigo == 1
    assert "delphi remote" in capsys.readouterr().err


def test_route_refuses_a_quick_run(tmp_path, capsys):
    store = _run(tmp_path, quick=True)
    codigo = cmd_route(_ROUTE(store, _perfil(tmp_path)))
    assert codigo == 1
    assert "modo rapido" in capsys.readouterr().err


def test_route_accepts_a_quick_run_when_explicitly_exploratory(tmp_path):
    store = _run(tmp_path, quick=True)
    assert cmd_route(_ROUTE(store, _perfil(tmp_path), exploratory=True)) == 0


def _ROUTE(store, perfil, **over):
    base = dict(
        run=str(store.root), profile=str(perfil), local="base", budget=0.3,
        seed=1, iterations=100, exploratory=False,
    )
    base.update(over)
    return _Args(**base)


# ── a curva ──────────────────────────────────────────────────────────────


def test_route_produces_the_curve_file(tmp_path):
    store = _run(tmp_path)
    assert cmd_route(_ROUTE(store, _perfil(tmp_path))) == 0
    curva = json.loads((store.root / "deferral.json").read_text(encoding="utf-8"))
    assert curva["local"] == "base"
    assert curva["remote"] == "remoto"


def test_the_curve_carries_every_baseline(tmp_path):
    store = _run(tmp_path)
    cmd_route(_ROUTE(store, _perfil(tmp_path)))
    curva = json.loads((store.root / "deferral.json").read_text(encoding="utf-8"))
    for nome in ("sempre-local", "sempre-remoto", "aleatorio", "oraculo"):
        assert nome in curva["policies"]


def test_route_is_free_and_repeatable(tmp_path):
    """Nao chama backend nenhum: e o que permite varrer o limiar a vontade."""
    store = _run(tmp_path)
    for _ in range(3):
        assert cmd_route(_ROUTE(store, _perfil(tmp_path))) == 0


def test_the_reported_decisions_are_persisted(tmp_path):
    """Grava a configuracao REPORTADA, nao cada ponto da varredura: varrer
    produz centenas de conjuntos e nenhum deles e o que se audita."""
    store = _run(tmp_path)
    cmd_route(_ROUTE(store, _perfil(tmp_path)))
    decisoes = store.read_decisions()
    assert decisoes
    assert {d["policy"] for d in decisoes} >= {"sempre-local", "oraculo"}
    assert all(d["reason"] for d in decisoes)


def test_the_oracle_never_loses_to_always_local(tmp_path):
    """Invariante: o oraculo so escala o que ajuda, entao nunca fica abaixo do
    piso. Se ficar, ha bug no oraculo ou na contagem de qualidade."""
    store = _run(tmp_path)
    cmd_route(_ROUTE(store, _perfil(tmp_path)))
    curva = json.loads((store.root / "deferral.json").read_text(encoding="utf-8"))
    piso = curva["policies"]["sempre-local"]["points"][0]["quality"]
    oraculo = curva["policies"]["oraculo"]["points"][0]["quality"]
    assert oraculo >= piso


def test_choosing_the_other_local_model_changes_the_curve(tmp_path):
    """As curvas de 'com' e 'sem' DA saem de runs do mesmo comando, mudando
    apenas --local. E a comparacao que a spec 3 persegue."""
    store = _run(tmp_path)
    cmd_route(_ROUTE(store, _perfil(tmp_path), local="base"))
    base = json.loads((store.root / "deferral.json").read_text(encoding="utf-8"))
    cmd_route(_ROUTE(store, _perfil(tmp_path), local="tuned"))
    tuned = json.loads((store.root / "deferral.json").read_text(encoding="utf-8"))

    piso_base = base["policies"]["sempre-local"]["points"][0]["quality"]
    piso_tuned = tuned["policies"]["sempre-local"]["points"][0]["quality"]
    assert piso_tuned > piso_base  # tuned resolve 3/4, base resolve 1/2
