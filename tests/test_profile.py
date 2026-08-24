"""O perfil: um estudo descrito por completo, sem codigo."""

from pathlib import Path

import pytest

from delphi.profile import Juror, ProfileError, load_profile

EXEMPLO = Path(__file__).resolve().parent.parent / "profiles" / "exemplo"


def _escrever(raiz: Path, corpo: str, rubrica: str | None = None) -> Path:
    raiz.mkdir(parents=True, exist_ok=True)
    (raiz / "profile.yaml").write_text(corpo, encoding="utf-8")
    if rubrica:
        (raiz / "rubrica.yaml").write_text(rubrica, encoding="utf-8")
    return raiz


def test_the_shipped_example_profile_loads():
    """O perfil de exemplo e o que faz o repo publico funcionar de saida.

    Se ele nao carrega, quem clonar o repositorio nao consegue rodar nada — e
    descobre isso so depois de escrever o proprio perfil.
    """
    p = load_profile(EXEMPLO)
    assert p.name == "exemplo"
    assert p.model_keys == ["a", "b"]
    assert p.swap is True
    assert p.n_samples >= 2
    assert p.jurors and p.jurors[0].key == "j1"


def test_the_example_rubric_has_ordered_criteria():
    """A ordem dos criterios chega ao prompt, entao entra no hash."""
    p = load_profile(EXEMPLO)
    assert p.rubric.criteria[0] == "responde ao que foi perguntado"
    assert p.rubric.sha256


def test_the_example_battery_exists_and_is_reachable():
    p = load_profile(EXEMPLO)
    assert p.battery_path.exists()


def test_a_missing_profile_says_what_it_should_contain(tmp_path):
    """Modo de falha mais provavel: copiar o exemplo e esquecer de renomear."""
    with pytest.raises(ProfileError, match="profile.yaml"):
        load_profile(tmp_path / "nao-existe")


def test_the_profile_falls_back_to_the_default_rubric(tmp_path):
    """Perfil sem rubrica.yaml usa a neutra, em vez de recusar."""
    raiz = _escrever(tmp_path / "p", "name: sem-rubrica\n")
    assert load_profile(raiz).rubric.id == "generico"


def test_a_custom_rubric_overrides_the_default(tmp_path):
    raiz = _escrever(
        tmp_path / "p",
        "name: p\n",
        "id: minha\nversion: 3\ninstructions: Julgue.\ncriteria:\n  - um\n",
    )
    r = load_profile(raiz).rubric
    assert r.id == "minha"
    assert r.criteria == ["um"]


def test_repeated_juror_keys_are_refused(tmp_path):
    """Chave repetida quebraria o roteamento das respostas por jurado."""
    raiz = _escrever(
        tmp_path / "p",
        "name: p\njurors:\n  - key: j1\n  - key: j1\n",
    )
    with pytest.raises(ProfileError, match="repetidas"):
        load_profile(raiz)


def test_the_profile_serializes_for_the_manifest(tmp_path):
    """`profile_sha256` no manifesto e o que distingue dois runs cuja unica
    diferenca foi um criterio editado."""
    p = load_profile(EXEMPLO)
    d = p.to_dict()
    assert d["name"] == "exemplo"
    assert d["rubric"]["sha256"] == p.rubric.sha256
    assert d["jurors"][0]["key"] == "j1"


def test_a_juror_never_carries_a_credential():
    """Credencial sai do ambiente. E o que permite versionar o perfil."""
    campos = Juror(key="j1").to_dict()
    assert set(campos) == {"key", "backend", "model"}
    for chave in campos:
        assert "key" not in chave or chave == "key"  # nao existe api_key aqui


def test_defaults_are_conservative(tmp_path):
    """Perfil minimo precisa produzir um run valido, nao um run degenerado."""
    raiz = _escrever(tmp_path / "p", "name: minimo\n")
    p = load_profile(raiz)
    assert p.swap is True  # nunca desligado por omissao
    assert p.n_samples >= 2  # com n=1 o bootstrap perde um nivel
    assert 0.0 < p.duplicate_threshold <= 1.0
