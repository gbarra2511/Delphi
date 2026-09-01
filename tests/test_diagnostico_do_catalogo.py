"""O criterio dos avisos do catalogo, com cada defeito reintroduzido.

O modulo que ele exercita explica POR QUE o criterio e pequeno; este arquivo e o
que impede que ele cresca sem querer. Os dois lados sao igualmente importantes:

- a lista de FRACAS pega o defeito caro do dominio — uma categoria que nao
  descreve nao quebra nada, so faz a rodada medir a sorte do modelo;
- a lista de BOAS e a que guarda o aviso contra si mesmo. `Sacada` tem uma
  palavra, `Planta 3.5` tem ponto, `Foto aerea do condominio` comeca com uma
  generica — e reprovar qualquer um dos tres seria o alarme falso que ensina a
  ignorar o aviso, e ai ele custa mais do que valia.
"""

from __future__ import annotations

import pytest

from delphi_app.store.assets.diagnostico import (
    BURACO_NA_SEQUENCIA,
    CATEGORIA_FRACA,
    avisos_do_catalogo,
    categoria_fraca,
    ordens_faltando,
)


@pytest.mark.parametrize(
    "categoria",
    [
        "",
        "   ",
        "foto",
        "Fotos",
        "IMAGEM",
        "img",
        "IMG_2043",
        "imagem 2",
        "foto-3",
        "media",
        "sem categoria",
        "n/a",
        "teste",
        "1",
        "2043",
        # Acento: `midia` e `mídia` sao a mesma palavra digitada por duas
        # pessoas, e uma lista que so pega uma das grafias reprova metade.
        "mídia",
        # O nome do arquivo colado no campo. Ele ja viaja em `filename`, e
        # repeti-lo no indice nao acrescenta uma palavra descritiva.
        "roteador.png",
        "planta baixa.PDF",
    ],
)
def test_a_categoria_que_NAO_serve_de_indice_de_busca(categoria):
    assert categoria_fraca(categoria) is True


@pytest.mark.parametrize(
    "categoria",
    [
        "Fachada",
        "Sacada",
        "foto da fachada",
        "Foto aerea do condominio",
        "Planta 3.5",
        "Quarto 2",
        "Vista da sala de estar",
        "Area de lazer com piscina",
        # `fotovoltaica` COMECA com `foto`, e a comparacao e por igualdade e
        # nunca por substring — este e o caso que uma checagem por `startswith`
        # reprovaria.
        "Placa fotovoltaica",
    ],
)
def test_a_categoria_que_DESCREVE_passa(categoria):
    assert categoria_fraca(categoria) is False


@pytest.mark.parametrize(
    "ordens, faltando",
    [
        ([1, 2, 3], []),
        ([1, 3], [2]),
        ([3], [1, 2]),
        # Comeca em 1 e nao na menor presente: um catalogo que comeca no 2
        # TAMBEM tem furo. Quem curou quase certamente quis dizer 1, 2.
        ([2, 3], [1]),
        ([], []),
        # Fora de ordem na entrada nao pode mudar a resposta: o catalogo chega
        # ordenado do store hoje, e depender disso e depender de um acidente.
        ([4, 1], [2, 3]),
    ],
)
def test_as_ordens_que_faltam_entre_1_e_a_maior(ordens, faltando):
    assert ordens_faltando(ordens) == faltando


def _midia(ordem: int, categoria: str) -> dict:
    return {
        "ordem": ordem,
        "tipo": "foto",
        "categoria": categoria,
        "asset_sha": "0" * 64,
    }


def test_um_catalogo_sem_defeito_nao_produz_aviso_nenhum():
    midias = [_midia(1, "Fachada"), _midia(2, "Sala")]
    assert avisos_do_catalogo(midias) == []


def test_o_aviso_do_IMOVEL_vem_antes_dos_avisos_de_linha():
    """A ordem e estavel, e isso nao e estetica.

    Sem ela a lista mudaria de ordem entre dois GETs identicos e a tela piscaria
    os avisos de lugar a cada salvamento.
    """
    midias = [_midia(1, "img"), _midia(3, "Sala")]
    assert avisos_do_catalogo(midias) == [
        {"code": BURACO_NA_SEQUENCIA, "missing": [2]},
        {"code": CATEGORIA_FRACA, "ordem": 1},
    ]


def test_cada_linha_fraca_traz_a_ORDEM_e_nao_um_indice():
    """A tela casa o aviso com a linha pela ordem.

    Devolver a posicao na lista faria o aviso apontar para a mídia errada assim
    que o catalogo tivesse um furo — que e exatamente quando ele mais aparece.
    """
    midias = [_midia(1, "Fachada"), _midia(2, "foto"), _midia(3, "IMG_9")]
    avisos = avisos_do_catalogo(midias)
    assert [a["ordem"] for a in avisos] == [2, 3]
    assert all(a["code"] == CATEGORIA_FRACA for a in avisos)


def test_o_aviso_nunca_traz_a_frase_pronta():
    """Codigo e dados, como em `Prontidao`: sentenca montada no servidor nao tem
    como ser traduzida, e o painel apareceria em ingles numa tela em portugues."""
    avisos = avisos_do_catalogo([_midia(2, "foto")])
    for aviso in avisos:
        assert set(aviso) <= {"code", "ordem", "missing"}
