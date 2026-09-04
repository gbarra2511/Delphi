"""Uma mensagem com cidade E finalidade e um pedido de busca completo.

## O defeito, e como ele se disfarcou de outro

"quero comprar em Belo Horizonte" traz os dois filtros obrigatorios e nao
disparava busca nenhuma: `should_search_properties` exigia uma palavra de busca
("imovel", "apartamento", "casa"...) ou um turno anterior que a tivesse. O
resultado foi uma conversa de tres turnos rodando SEM imovel nenhum — e o
sintoma apareceu tres perguntas adiante, como "o modelo nao chama
handoff_to_broker", que era verdade e nao era a causa.

A guarda de `_DETAIL_WORDS` continua sendo o que impede rebuscar quando o
cliente pede detalhe ou foto. O que sobrava era exigir vocabulario de busca de
quem ja disse tudo que a busca precisa.

## Por que isto nao rebusca a cada turno

`auto_search` (em `orchestrator.py`) so executa quando os filtros do turno NAO
estao ja no contexto do catalogo (`state_already_loaded`). Um turno seguinte com
a mesma cidade e a mesma finalidade nao repete a busca — foi verificado assim
antes desta mudanca e continua valendo depois dela.
"""

import pytest

from delphi_app.conversation_intent import registrar_cidades, should_search_properties


@pytest.fixture
def catalogo():
    """As cidades do catalogo ativo, como o servidor registra a cada turno.

    Manaus e Sao Luis nao estao na lista fixa de apelidos — elas existem porque
    o catalogo as tem. Sem registrar, o gatilho nao reconhece a cidade e o teste
    mediria a lista fixa em vez do comportamento real.
    """
    registrar_cidades(["Belo Horizonte", "São Paulo", "Manaus", "São Luís", "Recife"])
    yield
    registrar_cidades([])


def test_cidade_e_finalidade_na_mesma_mensagem_disparam_busca(catalogo):
    assert should_search_properties([], "quero comprar em Belo Horizonte")
    assert should_search_properties([], "alugar em Sao Paulo")


def test_cidade_que_vem_do_catalogo_tambem_dispara(catalogo):
    # Manaus tem 44 imoveis e nao esta na lista fixa de apelidos. Sem o registro
    # dinamico, quem pede Manaus nao dispara busca nenhuma.
    assert should_search_properties([], "quero alugar em Manaus")
    assert should_search_properties([], "quero comprar em Sao Luis")


def test_cidade_fora_do_catalogo_nao_dispara():
    # Sem registro, nenhuma cidade do catalogo e reconhecida — e o gatilho nao
    # pode inventar que reconheceu.
    registrar_cidades([])
    assert not should_search_properties([], "quero alugar em Manaus")


def test_palavra_de_busca_continua_disparando():
    assert should_search_properties([], "quero um apartamento em Belo Horizonte")
    assert should_search_properties([], "mostre imoveis em Recife para alugar")


def test_so_a_cidade_nao_dispara():
    # Sem finalidade a busca nao pode acontecer: o schema exige as duas, e
    # escolher "venda" por conta propria e exatamente o que a instrucao proibe.
    assert not should_search_properties([], "estou em Belo Horizonte")


def test_so_a_finalidade_nao_dispara_sem_turno_anterior():
    assert not should_search_properties([], "quero comprar")


def test_finalidade_completa_a_busca_do_turno_anterior():
    # O comportamento que ja existia: "comprar" sozinho fecha a pergunta que o
    # assistente acabou de fazer.
    historico = [{"role": "user", "content": "quero um apartamento em Belo Horizonte"}]
    assert should_search_properties(historico, "comprar")


def test_pedido_de_detalhe_nao_rebusca():
    # A guarda que importa: depois da lista, "me mostra as fotos do primeiro"
    # tem de virar detalhamento, nunca uma busca nova.
    historico = [{"role": "user", "content": "quero comprar em Belo Horizonte"}]
    assert not should_search_properties(historico, "me mostra as fotos do primeiro")
    assert not should_search_properties(historico, "detalhes do segundo")


def test_pedido_de_detalhe_ganha_de_cidade_e_finalidade_na_mesma_frase():
    # "quero as fotos do apartamento que vou comprar em Belo Horizonte" tem os
    # dois filtros E e um pedido de detalhe. Detalhe manda.
    assert not should_search_properties(
        [], "quero as fotos do apartamento que vou comprar em Belo Horizonte"
    )


def test_pedido_de_visita_nao_dispara_busca():
    # Sem isto, "quero agendar uma visita" com cidade e finalidade ainda no
    # estado da conversa viraria uma busca em vez de um encaminhamento.
    historico = [{"role": "user", "content": "quero comprar em Belo Horizonte"}]
    assert not should_search_properties(historico, "quero agendar uma visita")
