import pytest

from delphi_app.conversation_intent import explicit_search_state, registrar_cidades


@pytest.fixture(autouse=True)
def _catalogo():
    registrar_cidades(["Belo Horizonte", "Recife"])
    yield
    registrar_cidades([])


def test_busca_preserva_tipo_quartos_minimos_e_limite():
    estado = explicit_search_state(
        [],
        "Quero comprar um apartamento em Belo Horizonte com pelo menos "
        "2 quartos. Mostre até 3 opções do catálogo.",
    )

    assert estado == {
        "city": "belo horizonte",
        "purpose": "sale",
        "property_type": "apartamento",
        "min_bedrooms": 2,
        "limit": 3,
    }


def test_busca_preserva_orcamento_banheiros_area_e_vaga():
    estado = explicit_search_state(
        [],
        "Quero comprar casa em Recife por até 800 mil, com 2 banheiros, "
        "pelo menos 1 vaga e no mínimo 80 m².",
    )

    assert estado == {
        "city": "recife",
        "purpose": "sale",
        "property_type": "casa",
        "max_price_brl": 800_000,
        "bathrooms": 2,
        "min_parking_spaces": 1,
        "min_area_m2": 80,
    }


def test_numero_de_opcoes_nao_vira_preco():
    estado = explicit_search_state(
        [], "Mostre até 3 opções de apartamento para alugar em Recife"
    )

    assert estado["limit"] == 3
    assert "max_price_brl" not in estado


def test_nao_inventa_filtro_que_o_cliente_nao_declarou():
    estado = explicit_search_state([], "Quero comprar em Belo Horizonte")

    assert estado == {"city": "belo horizonte", "purpose": "sale"}
