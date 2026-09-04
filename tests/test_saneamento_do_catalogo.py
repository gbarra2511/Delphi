from decimal import Decimal
from pathlib import Path

import pytest

from delphi_app.store.catalog.importer import (
    _cidade_canonica,
    _linha_insegura,
    parse_csv,
)


def test_regioes_administrativas_do_df_viram_brasilia():
    for bruto in (
        "Brasília/Plano Piloto",
        "Águas Claras",
        "Taguatinga",
        "Samambaia",
        "Guará",
        "Sobradinho",
        "Ceilândia",
        "Gama",
        "Cruzeiro",
        "Candangolândia",
        "Núcleo Bandeirante",
    ):
        assert _cidade_canonica(bruto, "DF") == "Brasília"


def test_brasilia_permanece_brasilia():
    assert _cidade_canonica("Brasília", "DF") == "Brasília"


def test_cidade_fora_do_df_nao_e_tocada():
    # Cruzeiro tambem e municipio de SP: a normalizacao e por UF, nao por nome.
    assert _cidade_canonica("Cruzeiro", "SP") == "Cruzeiro"
    assert _cidade_canonica("Guarulhos", "SP") == "Guarulhos"
    assert _cidade_canonica("Belo Horizonte", "MG") == "Belo Horizonte"


@pytest.mark.parametrize(
    "titulo",
    [
        "Conjunto de Salas para alugar, Mirandópolis - São Paulo, SP - 15m² - ID 352620953",
        "Casa Comercial para alugar, Pinheiros - São Paulo, SP - 8m² - ID 352620734",
        "Loja para alugar, Centro - Belo Horizonte, MG - 40m²",
        "Galpão para alugar, Distrito Industrial - Contagem, MG",
        "Terreno à venda, Alphaville - Barueri, SP",
        "Sala Comercial à venda, Savassi - Belo Horizonte, MG",
    ],
)
def test_titulo_comercial_e_quarentenado(titulo):
    assert _linha_insegura(titulo, "casa", Decimal("40"), 2, 1) is not None


def test_area_minuscula_com_varios_quartos_e_quarentenada():
    # 8 m² com 3 quartos e fisicamente impossivel; era o pior registro de SP.
    motivo = _linha_insegura("Casa à venda, Pinheiros", "casa", Decimal("8"), 3, 2)
    assert motivo is not None


def test_vagas_absurdas_sao_quarentenadas():
    # 19 vagas num imovel de 15 m2 e anuncio comercial disfarcado.
    motivo = _linha_insegura(
        "Casa para alugar, Mirandópolis", "casa", Decimal("15"), None, 19
    )
    assert motivo is not None


def test_residencial_sem_quartos_e_quarentenado():
    motivo = _linha_insegura(
        "Apartamento para alugar, Sé", "apartamento", Decimal("36"), None, 1
    )
    assert motivo is not None


def test_apartamento_legitimo_passa():
    titulo = "Apartamento 2 quartos para alugar, Vila Clementino - São Paulo, SP - 60m²"
    assert _linha_insegura(titulo, "apartamento", Decimal("60"), 2, 2) is None


def test_casa_legitima_sem_vaga_passa():
    assert _linha_insegura(
        "Casa 3 quartos à venda, Savassi", "casa", Decimal("120"), 3, 0
    ) is None


def test_campos_ausentes_nao_quarentenam():
    # Dado faltando nao e dado errado: area desconhecida nao pode derrubar a linha.
    assert _linha_insegura(
        "Apartamento 1 quarto à venda, Sé", "apartamento", None, 1, None
    ) is None


def test_csv_real_perde_os_comerciais_e_mantem_a_maioria():
    csv = Path(__file__).resolve().parents[1] / "catalogo_imoveis.csv"
    if not csv.exists():
        pytest.skip("catalogo_imoveis.csv nao esta neste checkout")

    catalogo = parse_csv(csv)
    titulos = [linha.title.casefold() for linha in catalogo.rows]

    assert not [t for t in titulos if "conjunto de salas" in t]
    assert not [t for t in titulos if "casa comercial" in t]
    # O saneamento nao pode esvaziar o catalogo: e filtro, nao truncagem.
    assert len(catalogo.rows) > 400
    assert catalogo.sanity_rejected_count > 0
