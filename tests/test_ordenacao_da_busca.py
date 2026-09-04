"""A ordem dos resultados da busca, e o que ela NAO tinha culpa.

## O diagnostico errado que essa ordem ja carregou

Uma busca por Sao Paulo / aluguel devolvia "Conjunto de Salas" e "Casa
Comercial" nos tres primeiros lugares, com 19 vagas de garagem e 8 m2 com tres
quartos. A leitura foi que `media_count DESC` na frente estava subindo o lixo.

Nao estava. Nenhum imovel de Sao Paulo tem foto — os 6 fotografados do catalogo
inteiro sao de Belo Horizonte e de venda —, entao `media_count` era 0 em todos e
nao desempatava nada. O lixo estava no topo por ser o mais BARATO, e a ordem por
preco crescente e o que um comprador espera.

A causa era o dado, e ela foi corrigida na quarentena do importador. Depois
dela, a mesma busca devolve cinco apartamentos legitimos.

## Por que `prefer_with_media` volta a preferir midia

Tirar a foto da frente "para nao subir lixo" nao consertava o lixo e tornava
imagem indemonstravel: com preco na frente, os 6 imoveis fotografados afundam e
`get_property_details` nunca tem foto para mostrar. A flag se chama
`prefer_with_media` e existe para as superficies que precisam de imagem; honrar
o nome e o comportamento certo agora que a quarentena cuida da qualidade.
"""

from delphi_app.store.catalog.postgres import _clausula_de_ordenacao


def test_com_preferencia_a_foto_vem_na_frente():
    ordem = _clausula_de_ordenacao(prefer_with_media=True)
    assert ordem.index("media_count") < ordem.index("price_centavos")


def test_sem_preferencia_por_midia_a_foto_sai_da_ordem():
    ordem = _clausula_de_ordenacao(prefer_with_media=False)
    assert "media_count" not in ordem


def test_sem_preferencia_o_preco_manda():
    ordem = _clausula_de_ordenacao(prefer_with_media=False)
    assert ordem.index("quality_score") < ordem.index("price_centavos")


def test_a_ordem_e_sempre_determinista():
    # Sem desempate final por id, duas buscas iguais podem devolver ordens
    # diferentes, e a demo mostraria listas que mudam sozinhas.
    for preferir in (True, False):
        assert _clausula_de_ordenacao(
            prefer_with_media=preferir
        ).rstrip().endswith("p.id ASC")


def test_o_preco_crescente_continua_valendo_nos_dois_modos():
    # Preco decrescente mostraria o mais caro primeiro para quem quer comprar.
    for preferir in (True, False):
        assert "p.price_centavos ASC" in _clausula_de_ordenacao(
            prefer_with_media=preferir
        )
