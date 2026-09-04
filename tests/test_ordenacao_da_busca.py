from delphi_app.store.catalog.postgres import _clausula_de_ordenacao


def test_preco_vem_antes_de_foto():
    ordem = _clausula_de_ordenacao(prefer_with_media=True)
    assert ordem.index("price_centavos") < ordem.index("media_count")


def test_sem_preferencia_por_midia_a_foto_sai_da_ordem():
    ordem = _clausula_de_ordenacao(prefer_with_media=False)
    assert "media_count" not in ordem


def test_a_ordem_e_sempre_determinista():
    # Sem desempate final por id, duas buscas iguais podem devolver ordens
    # diferentes, e a demo mostraria listas que mudam sozinhas.
    for preferir in (True, False):
        assert _clausula_de_ordenacao(
            prefer_with_media=preferir
        ).rstrip().endswith("p.id ASC")
