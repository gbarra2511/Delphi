"""Pre-registro: a reanalise gratuita e a virtude do desenho e o seu risco."""

import pytest

from delphi.analysis.preregistration import (
    Preregistration,
    PreregistrationMissing,
    load_preregistration,
    log_analysis,
    read_analyses,
)
from delphi.run.store import RunStore

DESFECHO = "taxa de vitoria corrigida de B sobre A no eixo conversacional"


def _prereg(**over) -> Preregistration:
    base = dict(primary_endpoint=DESFECHO, tie_handling="categoria-propria")
    base.update(over)
    return Preregistration(**base)


def test_the_hash_is_stable():
    assert _prereg().sha256 == _prereg().sha256


def test_changing_the_primary_endpoint_changes_the_hash():
    """Trocar o desfecho depois do resultado fica visivel no relatorio."""
    assert _prereg().sha256 != _prereg(primary_endpoint="outra coisa").sha256


def test_changing_tie_handling_changes_the_hash():
    """A escolha muda o numero, entao precisa estar fixada antes."""
    assert _prereg().sha256 != _prereg(tie_handling="excluir").sha256


def test_a_preregistration_without_a_primary_endpoint_is_refused():
    with pytest.raises(ValueError, match="desfecho primario"):
        _prereg(primary_endpoint="   ")


def test_an_unknown_tie_handling_is_refused():
    with pytest.raises(ValueError, match="tie_handling"):
        _prereg(tie_handling="inventado")


def test_null_result_is_acceptable_by_default():
    """Declarar isso antes remove a pressao que produz analise torturada — e
    com dois modelos da mesma base e desfecho plausivel."""
    assert _prereg().null_result_acceptable is True


def test_load_from_yaml(tmp_path):
    caminho = tmp_path / "prereg.yaml"
    caminho.write_text(
        "primary_endpoint: taxa corrigida\n"
        "tie_handling: excluir\n"
        "secondary_endpoints:\n  - latencia\n",
        encoding="utf-8",
    )
    p = load_preregistration(caminho)
    assert p.primary_endpoint == "taxa corrigida"
    assert p.secondary_endpoints == ["latencia"]


def test_a_missing_preregistration_is_actionable(tmp_path):
    """O relatorio nao e gerado sem ele."""
    with pytest.raises(PreregistrationMissing, match="Plano de analise nao encontrado"):
        load_preregistration(tmp_path / "nao-existe.yaml")


def test_every_analysis_run_is_logged_even_the_discarded_ones(tmp_path):
    store = RunStore.create(tmp_path / "runs", "r1")
    for i in range(3):
        log_analysis(store, "sha", {"corte": i}, timestamp=f"2026-08-21T0{i}:00:00Z")

    registros = read_analyses(store)
    assert len(registros) == 3
    assert [r["params"]["corte"] for r in registros] == [0, 1, 2]


def test_the_log_carries_the_preregistration_hash(tmp_path):
    store = RunStore.create(tmp_path / "runs", "r1")
    log_analysis(store, "sha-abc", {}, timestamp="2026-08-21T00:00:00Z")
    assert read_analyses(store)[0]["preregistration_sha256"] == "sha-abc"


def test_an_unanalysed_run_has_an_empty_log(tmp_path):
    store = RunStore.create(tmp_path / "runs", "r1")
    assert read_analyses(store) == []
