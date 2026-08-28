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
    with pytest.raises(ValueError, match="primary endpoint"):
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
    with pytest.raises(PreregistrationMissing, match="Analysis plan not found"):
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


def test_um_juri_de_UM_jurado_e_recusado_no_perfil():
    """Ele produz `inconsistente` em TODO par, e o estudo sai inteiro nulo.

    ## O defeito, achado ao vivo e confirmado no lote

    `JuryProtocol.aggregate` exige `QUORUM_MINIMO = 2` consistentes. Com um
    assento so, `len(consistentes)` nunca alcanca dois, entao o veredito e
    sempre `inconsistente` — inclusive quando aquele juiz concordou consigo
    mesmo nas duas ordens de apresentacao.

    Conferido: um jurado coerente, sozinho, devolve
    `winner='inconsistente', position_consistent=False`.

    A constante esta certa e o motivo dela esta escrito: "com um voto nao existe
    maioria, e chamar o voto unico de veredito do juri esconderia que os outros
    assentos falharam". Ela e sobre um painel que PERDEU assentos. O que faltava
    era recusar a CONFIGURACAO que so pode produzir nada.

    Recusar na carga, e nao no meio do lote: `delphi generate` gasta GPU por
    minutos antes de chegar no julgamento, e descobrir la que nenhum par vai
    valer e descobrir depois de pagar.

    A sala ao vivo trata o caso de outro jeito — com um assento ela usa o
    veredito DAQUELE juiz e etiqueta "nao e painel" —, porque la a pessoa esta
    olhando um par e nao produzindo um artefato.
    """
    import pytest

    from delphi.profile import ProfileError, _validate_jurors, Juror

    with pytest.raises(ProfileError, match="dois|two|painel|panel"):
        _validate_jurors([Juror(key="j1", backend="anthropic")])


def test_um_juri_de_dois_passa():
    """Meta: a recusa nao pode barrar o painel minimo."""
    from delphi.profile import _validate_jurors, Juror

    _validate_jurors(
        [Juror(key="j1", backend="anthropic"), Juror(key="j2", backend="openai")]
    )


def test_perfil_SEM_jurado_nenhum_continua_permitido():
    """Perfil so de geracao existe: `delphi generate` nao precisa de juri.

    Recusar lista vazia impediria configurar um estudo em duas etapas, com os
    jurados definidos depois.
    """
    from delphi.profile import _validate_jurors

    _validate_jurors([])
