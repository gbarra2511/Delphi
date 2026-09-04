"""O bairro para onde a preposicao seguinte começa, e "em" faltava na lista.

## O defeito, encontrado numa conversa de demonstracao

    cliente: "quero foto de imoveis no bairro centro em belo horizonte"
    cliente: "comprar"
    modelo:  "nao ha imoveis disponiveis para venda no bairro Centro"
             Catalogue data · 0 properties found

O Centro de Belo Horizonte tem 11 imoveis de venda no catalogo. A busca devolveu
zero porque o filtro foi `neighborhood="centro em belo horizonte"`: a regex
terminava em `com|por|ate|de`, pontuacao ou fim de frase, e "em" nao estava la —
entao ela engoliu a cidade junto com o bairro.

Com virgula funcionava ("centro, em belo horizonte"), o que torna o defeito
intermitente por pontuacao — o pior tipo para descobrir ao vivo.

## Por que tambem corta no nome da cidade

A lista de preposicoes resolve o caso comum e nao resolve "no bairro centro belo
horizonte" (sem preposicao nenhuma). Cortar no nome de uma cidade CONHECIDA
cobre isso, e usa o mesmo registro que o extrator de cidade ja consulta — nao ha
segunda fonte de verdade sobre quais cidades existem.
"""

import pytest

from delphi_app.conversation_intent import explicit_search_state, registrar_cidades


@pytest.fixture(autouse=True)
def catalogo():
    registrar_cidades(["Belo Horizonte", "São Paulo", "Manaus"])
    yield
    registrar_cidades([])


def _bairro(mensagem: str) -> str | None:
    return explicit_search_state([], mensagem).get("neighborhood")


def test_em_termina_o_bairro():
    assert _bairro("quero foto de imoveis no bairro centro em belo horizonte") == "centro"


def test_a_cidade_continua_sendo_extraida():
    estado = explicit_search_state(
        [], "quero comprar um apartamento no bairro centro em belo horizonte"
    )
    assert estado["neighborhood"] == "centro"
    assert estado["city"] == "belo horizonte"
    assert estado["purpose"] == "sale"


def test_cidade_logo_depois_do_bairro_sem_preposicao():
    # "no bairro centro belo horizonte" nao tem preposicao para cortar.
    assert _bairro("quero comprar no bairro centro belo horizonte") == "centro"


def test_bairro_de_duas_palavras_sobrevive():
    # O corte nao pode ser ganancioso ao contrario: "barro preto" e um bairro.
    assert _bairro("quero comprar no bairro barro preto em belo horizonte") == "barro preto"
    assert _bairro("quero alugar no bairro cidade nova") == "cidade nova"


def test_as_terminacoes_que_ja_funcionavam_continuam():
    assert _bairro("quero comprar no bairro savassi") == "savassi"
    assert _bairro("no bairro centro, em belo horizonte") == "centro"
    assert _bairro("no bairro savassi com 3 quartos") == "savassi"
    assert _bairro("no bairro savassi ate 500 mil") == "savassi"


def test_para_e_perto_tambem_terminam():
    assert _bairro("quero no bairro centro para comprar") == "centro"
    assert _bairro("quero no bairro centro perto do metro") == "centro"


def test_sem_a_palavra_bairro_nao_extrai():
    # A regra exige a palavra "bairro": sem ela, "no centro" e ambiguo com
    # "no centro da cidade", e adivinhar filtraria a busca por conta propria.
    assert _bairro("quero comprar no centro de belo horizonte") is None


def test_troca_de_cidade_limpa_o_bairro():
    # Comportamento que ja existia e nao pode regredir: Savassi nao vaza para
    # Sao Paulo.
    historico = [{"role": "user", "content": "quero comprar no bairro savassi em belo horizonte"}]
    estado = explicit_search_state(historico, "agora em Sao Paulo")
    assert estado["city"] == "são paulo"
    assert "neighborhood" not in estado
