"""A rubrica e versionada por HASH, nao por disciplina humana."""

import pytest

from delphi.rubric import DEFAULT_RUBRIC, Rubric, load_rubric


def _rubrica(**over) -> Rubric:
    base = dict(
        id="conversacional",
        version="1",
        instructions="Julgue APENAS o que foi pedido nos criterios.",
        criteria=["clareza", "aderencia ao pedido"],
    )
    base.update(over)
    return Rubric(**base)


def test_sha256_is_stable_across_instances():
    assert _rubrica().sha256 == _rubrica().sha256


def test_editing_the_text_changes_the_hash():
    """E o ponto do modulo: editar sem incrementar a versao nao passa batido.

    Com a versao mantida a mao, um texto editado reaproveitaria o cache da
    rubrica antiga e o relatorio afirmaria uma comparacao que nao houve.
    """
    assert _rubrica().sha256 != _rubrica(instructions="outra coisa").sha256


def test_reordering_criteria_changes_the_hash():
    """Ordem de criterio chega ao prompt, entao muda o julgamento."""
    assert _rubrica(criteria=["x", "y"]).sha256 != _rubrica(criteria=["y", "x"]).sha256


def test_changing_the_version_alone_changes_the_hash():
    assert _rubrica(version="1").sha256 != _rubrica(version="2").sha256


def test_render_criteria_is_a_bullet_list():
    assert _rubrica().render_criteria() == "- clareza\n- aderencia ao pedido"


def test_a_rubric_without_criteria_is_refused():
    """Rubrica sem criterio julga "qualidade geral", que nao e criterio."""
    with pytest.raises(ValueError, match="ao menos um criterio"):
        _rubrica(criteria=[])


def test_scale_max_below_two_is_refused():
    with pytest.raises(ValueError, match="scale_max"):
        _rubrica(scale_max=1)


def test_empty_instructions_are_refused():
    with pytest.raises(ValueError, match="sem instrucoes"):
        _rubrica(instructions="   ")


def test_load_rubric_from_yaml(tmp_path):
    caminho = tmp_path / "rubrica.yaml"
    caminho.write_text(
        "id: teste\nversion: 2\ninstructions: Julgue.\ncriteria:\n  - um\n  - dois\n",
        encoding="utf-8",
    )
    r = load_rubric(caminho)
    assert r.id == "teste"
    assert r.version == "2"  # normalizado para str mesmo vindo como int do YAML
    assert r.criteria == ["um", "dois"]


def test_load_rubric_missing_file_is_actionable(tmp_path):
    with pytest.raises(FileNotFoundError, match="Rubrica nao encontrada"):
        load_rubric(tmp_path / "sumida.yaml")


def test_default_rubric_is_valid_and_domain_neutral():
    """O nucleo nao conhece dominio (spec §3).

    A rubrica da v1 falava em "assistentes imobiliarios brasileiros". Esse
    texto pertence ao PERFIL Morada, nao ao framework — senao o proximo estudo
    herda o dominio do anterior.
    """
    assert DEFAULT_RUBRIC.criteria
    assert DEFAULT_RUBRIC.sha256
    texto = DEFAULT_RUBRIC.instructions.lower()
    for termo in ("imobiliar", "imovel", "corretor", "lead"):
        assert termo not in texto, f"dominio vazando no nucleo: {termo}"


def test_to_dict_carries_the_hash():
    assert _rubrica().to_dict()["sha256"] == _rubrica().sha256
