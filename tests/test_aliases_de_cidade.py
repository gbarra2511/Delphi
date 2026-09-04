import pytest

from delphi_app.conversation_intent import (
    cidades_conhecidas,
    explicit_search_state,
    registrar_cidades,
)


@pytest.fixture(autouse=True)
def _limpa():
    registrar_cidades([])
    yield
    registrar_cidades([])


def test_cidade_do_catalogo_passa_a_ser_reconhecida():
    assert explicit_search_state([], "quero alugar em Manaus") == {"purpose": "rent"}
    registrar_cidades(["Manaus", "São Luís", "Guarulhos"])
    estado = explicit_search_state([], "quero alugar em Manaus")
    assert estado["city"] == "manaus"
    assert estado["purpose"] == "rent"


def test_acento_e_caixa_nao_importam():
    registrar_cidades(["São Luís"])
    assert explicit_search_state([], "comprar em sao luis")["city"] == "são luís"


def test_apelidos_fixos_continuam_valendo():
    registrar_cidades(["Belo Horizonte"])
    assert explicit_search_state([], "quero comprar em BH")["city"] == "belo horizonte"
    assert explicit_search_state([], "alugar em sampa")["city"] == "são paulo"


def test_registrar_de_novo_substitui_em_vez_de_acumular():
    registrar_cidades(["Manaus"])
    registrar_cidades(["Recife"])
    assert "Manaus" not in cidades_conhecidas()
    assert "Recife" in cidades_conhecidas()


def test_nome_vazio_ou_invalido_e_ignorado():
    registrar_cidades(["", "   ", None, "Recife"])  # type: ignore[list-item]
    assert cidades_conhecidas() == ("Recife",)
