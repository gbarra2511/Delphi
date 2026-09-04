"""O CLI. Sem ele nada do framework e executavel.

Nenhum teste aqui toca GPU, rede ou API — o que se verifica e o PARSER, as
recusas e o encaixe dos estagios. Executar `generate` de verdade exige Ollama e
fica no smoke E2E, fora do CI.
"""

from pathlib import Path

import pytest

from delphi_app.cli import build_parser, cmd_analyze, cmd_judge
from delphi.contamination import ContaminationReport
from delphi.run.provenance import build_manifest
from delphi.run.schema import CaseRecord, ModelFingerprint, Sample, VerdictRecord
from delphi.run.store import RunStore

EXEMPLO = Path(__file__).resolve().parent.parent / "profiles" / "delphi"


# ── parser ───────────────────────────────────────────────────────────────


def test_the_three_stages_are_separate_commands():
    """Custos diferentes: gerar custa GPU, julgar custa dinheiro, analisar nao
    custa nada. Um comando unico obrigaria a pagar os tres para refazer o
    terceiro."""
    p = build_parser()
    for cmd in ("generate", "judge", "analyze"):
        assert p.parse_args([cmd, *_minimo(cmd)]).cmd == cmd


def _minimo(cmd: str) -> list[str]:
    return {
        "generate": ["--profile", "p"],
        "judge": ["--run", "r", "--profile", "p"],
        "analyze": ["--run", "r"],
    }[cmd]


def test_a_command_is_required():
    with pytest.raises(SystemExit):
        build_parser().parse_args([])


def test_generate_requires_a_profile():
    with pytest.raises(SystemExit):
        build_parser().parse_args(["generate"])


def test_swap_is_not_a_cli_flag():
    """Desligar swap e decisao de PERFIL, nao de linha de comando.

    Como flag, alguem desliga para "rodar rapido" e o numero sai sem que o run
    registre que saiu sem swap. No perfil, fica versionado e entra no hash.
    """
    with pytest.raises(SystemExit):
        build_parser().parse_args(["generate", "--profile", "p", "--no-swap"])


def test_quick_and_force_are_explicit_opt_ins():
    args = build_parser().parse_args(["generate", "--profile", "p", "--quick", "--force"])
    assert args.quick is True
    assert args.force is True
    padrao = build_parser().parse_args(["generate", "--profile", "p"])
    assert padrao.quick is False
    assert padrao.force is False


def test_contamination_check_is_on_by_default():
    """`--allow-uncontaminated` tem que ser pedido, nunca assumido."""
    assert build_parser().parse_args(["generate", "--profile", "p"]).allow_uncontaminated is False


# ── recusas ──────────────────────────────────────────────────────────────


def _run_pronto(tmp_path, *, quick=False, com_vereditos=False) -> RunStore:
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
                for k in ("a", "b")
            ],
            generation={"seed": 1, "n_samples": 1},
            battery_sha256="b",
            profile_sha256="p",
            contamination=ContaminationReport(kept=4),
            acceleration={"using_gpu": True, "warning": None},
            repo=tmp_path,
            quick=quick,
        )
    )
    store.freeze_cases(
        [
            CaseRecord(
                id=f"c{i}", title="t", message="m", axis="conversational",
                cluster_id=f"conv-{i}",
            )
            for i in range(4)
        ]
    )
    for i in range(4):
        for modelo in ("a", "b"):
            store.append_sample(
                Sample(case_id=f"c{i}", model_key=modelo, index=0, seed=1, text=f"r{modelo}")
            )
        if com_vereditos:
            store.append_verdict(
                VerdictRecord(
                    case_id=f"c{i}", sample_index=0, protocol="pairwise",
                    verdict={"winner": "b" if i < 3 else "a", "position_consistent": True,
                             "replies": []},
                )
            )
    return store


class _Args:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def test_analyze_refuses_without_a_preregistration(tmp_path, capsys):
    """O desfecho primario tem que estar fixado antes de ver o resultado."""
    store = _run_pronto(tmp_path, com_vereditos=True)
    codigo = cmd_analyze(
        _Args(run=str(store.root), preregistration=None, exploratory=False,
              seed=1, iterations=50)
    )
    assert codigo == 1
    assert "--preregistration" in capsys.readouterr().err


def test_analyze_accepts_an_explicitly_exploratory_cut(tmp_path):
    """Corte exploratorio e legitimo — desde que se declare como tal."""
    store = _run_pronto(tmp_path, com_vereditos=True)
    codigo = cmd_analyze(
        _Args(run=str(store.root), preregistration=None, exploratory=True,
              seed=1, iterations=50)
    )
    assert codigo == 0
    assert (store.root / "report.json").exists()


def test_an_exploratory_run_is_marked_in_the_report(tmp_path):
    store = _run_pronto(tmp_path, com_vereditos=True)
    cmd_analyze(
        _Args(run=str(store.root), preregistration=None, exploratory=True,
              seed=1, iterations=50)
    )
    import json

    relatorio = json.loads((store.root / "report.json").read_text(encoding="utf-8"))
    assert "EXPLORATORY" in relatorio["primary_endpoint"]["definition"]


def test_every_analysis_run_is_logged(tmp_path):
    """Se dez cortes foram rodados, os dez estao no run (spec §8.6)."""
    from delphi.analysis.preregistration import read_analyses

    store = _run_pronto(tmp_path, com_vereditos=True)
    for seed in (1, 2, 3):
        cmd_analyze(
            _Args(run=str(store.root), preregistration=None, exploratory=True,
                  seed=seed, iterations=50)
        )
    assert len(read_analyses(store)) == 3


def test_analyze_refuses_a_quick_run(tmp_path, capsys):
    """A recusa e testada, nao confiada a disciplina."""
    store = _run_pronto(tmp_path, quick=True, com_vereditos=True)
    codigo = cmd_analyze(
        _Args(run=str(store.root), preregistration=None, exploratory=True,
              seed=1, iterations=50)
    )
    assert codigo == 1
    assert "quick mode" in capsys.readouterr().err


def test_judge_refuses_a_profile_without_jurors(tmp_path, capsys):
    store = _run_pronto(tmp_path)
    perfil = tmp_path / "perfil"
    perfil.mkdir()
    (perfil / "profile.yaml").write_text("name: sem-jurado\n", encoding="utf-8")

    codigo = cmd_judge(
        _Args(run=str(store.root), profile=str(perfil), cache=str(tmp_path / "c.json"),
              concurrency=1)
    )
    assert codigo == 1
    assert "no jurors" in capsys.readouterr().err


def test_judge_refuses_a_missing_profile(tmp_path, capsys):
    store = _run_pronto(tmp_path)
    codigo = cmd_judge(
        _Args(run=str(store.root), profile=str(tmp_path / "nada"),
              cache=str(tmp_path / "c.json"), concurrency=1)
    )
    assert codigo == 1
    assert "Profile not found" in capsys.readouterr().err


# ── despacho do ponto de entrada ─────────────────────────────────────────


def test_the_entry_point_still_serves_without_a_subcommand(monkeypatch):
    """Quem so quer conversar com os modelos nao precisa saber de subcomando."""
    import delphi_app.__main__ as entrada

    chamou = {"serve": False, "cli": False}
    monkeypatch.setattr(entrada, "serve", lambda: chamou.__setitem__("serve", True) or 0)
    monkeypatch.setattr(entrada.sys, "argv", ["delphi"])
    entrada.main()
    assert chamou["serve"] is True


def test_the_entry_point_dispatches_pipeline_subcommands(monkeypatch):
    import delphi_app.__main__ as entrada
    import delphi_app.cli as cli

    visto = {}
    monkeypatch.setattr(cli, "main", lambda argv: visto.setdefault("argv", argv) or 0)
    monkeypatch.setattr(entrada.sys, "argv", ["delphi", "analyze", "--run", "r1"])
    entrada.main()
    assert visto["argv"] == ["analyze", "--run", "r1"]


def test_a_missing_run_is_an_actionable_message_not_a_stacktrace(tmp_path, capsys):
    """Regra do projeto: toda falha resolve em mensagem acionavel.

    Run inexistente e o erro mais provavel de quem digita o comando a mao, e
    stacktrace ali nao diz o que fazer.
    """
    codigo = cmd_analyze(
        _Args(run=str(tmp_path / "nao-existe"), preregistration=None,
              exploratory=True, seed=1, iterations=10)
    )
    assert codigo == 1
    erro = capsys.readouterr().err
    assert "Run not found" in erro
    assert "delphi generate" in erro  # diz o proximo passo


def test_a_run_without_manifest_is_actionable_too(tmp_path, capsys):
    """Diretorio existe mas nao e um run — acontece com pasta criada a mao."""
    (tmp_path / "runs" / "meio-run").mkdir(parents=True)
    perfil = tmp_path / "perfil"
    perfil.mkdir()
    # DOIS jurados, e nao um: o perfil aqui e incidental — este teste e sobre o
    # run sem manifesto —, mas um juri de um assento e recusado na carga, porque
    # o quorum garante que ele produziria `inconsistente` em todo par. A fixture
    # precisa representar uma configuracao que existe.
    (perfil / "profile.yaml").write_text(
        "name: p\njurors:\n  - key: j1\n  - key: j2\n", encoding="utf-8"
    )

    codigo = cmd_judge(
        _Args(run=str(tmp_path / "runs" / "meio-run"), profile=str(perfil),
              cache=str(tmp_path / "c.json"), concurrency=1)
    )
    assert codigo == 1
    assert "delphi generate" in capsys.readouterr().err


def test_generate_gives_the_orchestrator_the_full_config(monkeypatch, tmp_path):
    """O orquestrador resolve modelo por chave (`by_key`), o que exige o
    AppConfig inteiro.

    Passar `config.params` rendia AttributeError na primeira mensagem — e o
    erro so aparecia com Ollama rodando, porque ate ali nada tinha chamado
    `run_turn`. Este teste o pega sem GPU.
    """
    import inspect

    from delphi_app.orchestrator import Orchestrator

    from delphi_app.cli import cmd_generate

    fonte = inspect.getsource(cmd_generate)
    assert "Orchestrator(runtime, config, registry)" in fonte
    # E o contrato do outro lado: o orquestrador anota AppConfig, nao params.
    # A anotacao vem como STRING por causa de `from __future__ import annotations`.
    anotacao = inspect.signature(Orchestrator.__init__).parameters["config"].annotation
    assert str(anotacao) == "AppConfig"


def test_the_profile_generation_params_override_models_yaml(tmp_path):
    """O models.yaml aponta ARQUIVOS; o perfil descreve o ESTUDO.

    Este bug so apareceu com modelo real: o manifesto gravava o system prompt
    do perfil enquanto o runtime usava o do models.yaml, e o modelo respondia
    como outra coisa sem ninguem notar.
    """
    from delphi_app.cli import _config_com_perfil
    from delphi_app.config import AppConfig, GenerationParams, ModelSpec
    from delphi.profile import load_profile

    config = AppConfig(
        models=[ModelSpec(key="a", label="A", ollama_name="a", gguf_path="/tmp/a")],
        params=GenerationParams(temperature=0.1, system_prompt="do models.yaml"),
    )
    perfil = load_profile(EXEMPLO)
    misturado = _config_com_perfil(config, perfil)

    assert misturado.params.system_prompt != "do models.yaml"
    assert "Aurora" in misturado.params.system_prompt
    assert misturado.params.temperature == perfil.generation["temperature"]
    # Os modelos continuam vindo do models.yaml — e o que ele existe para dizer.
    assert misturado.models == config.models


def test_comparison_refuses_two_copies_of_the_same_weights():
    from delphi_app.cli import _validate_model_weights

    modelos = [
        ModelFingerprint(
            key=key,
            label=key,
            ollama_name=f"tag-{key}",
            gguf_path=f"/different/{key}.gguf",
            sha256="same-bytes",
            architecture="qwen3",
            quantization="Q4_K_M",
            chat_template_sha256="template",
        )
        for key in ("a", "b")
    ]

    assert "same model weights" in _validate_model_weights(modelos, "comparison")
    assert _validate_model_weights(modelos, "identity_control") is None


def test_a_profile_without_generation_params_leaves_the_config_alone(tmp_path):
    from delphi_app.cli import _config_com_perfil
    from delphi_app.config import AppConfig, GenerationParams
    from delphi.profile import load_profile

    raiz = tmp_path / "p"
    raiz.mkdir()
    (raiz / "profile.yaml").write_text("name: p\n", encoding="utf-8")
    config = AppConfig(models=[], params=GenerationParams(system_prompt="original"))
    assert _config_com_perfil(config, load_profile(raiz)).params.system_prompt == "original"


def test_the_server_profile_can_be_selected_by_name(monkeypatch):
    from delphi_app import __main__ as servidor

    monkeypatch.setenv("DELPHI_PROFILE", "morada-poc")

    assert servidor._perfil_ativo() == servidor.ROOT / "profiles" / "morada-poc"


def test_the_server_profile_rejects_an_arbitrary_path(monkeypatch, tmp_path):
    from delphi_app import __main__ as servidor

    invasor = tmp_path / "perfil"
    invasor.mkdir()
    (invasor / "profile.yaml").write_text("name: fora\n", encoding="utf-8")
    monkeypatch.setenv("DELPHI_PROFILE", str(invasor))

    with pytest.raises(SystemExit, match="does not exist"):
        servidor._perfil_ativo()


def test_the_server_profile_rejects_a_typo_instead_of_using_another_study(monkeypatch):
    from delphi_app import __main__ as servidor

    monkeypatch.setenv("DELPHI_PROFILE", "morada-pocc")

    with pytest.raises(SystemExit, match="morada-pocc"):
        servidor._perfil_ativo()
