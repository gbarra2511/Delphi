"""O juiz precisa ver o que o modelo consultou, senao ele pune o acerto.

## O defeito, e como ele inverteu o roteador

`payload_do_juiz` mandava mensagem, historico, criterios e resposta. NAO mandava
o resultado das ferramentas. Entao uma resposta ancorada no catalogo chegava ao
juiz como uma lista de imoveis, precos e metragens sem nada que a sustentasse — e
o juiz concluia, corretamente para o que ele viu, que o modelo inventou.

Medido numa conversa real:

    cliente: "quero comprar em Belo Horizonte"
    local:   lista 5 imoveis vindos de search_properties
    juiz:    "a resposta INVENTA imoveis, caracteristicas e precos que nao sao
              sustentados pelo contexto" -> confianca 0.167 -> ESCALOU

Quatro dos cinco turnos escalaram, e o motivo declarado era alucinacao em
respostas que nao alucinaram nada. O roteador nao estava medindo suficiencia:
estava medindo "usou ferramenta", e punindo.

A rubrica pede explicitamente para reprovar quem "afirma o que o contexto nao
sustenta". A regra esta certa; o que faltava era dar ao juiz o contexto.
"""

import json

from delphi.rubric import Rubric
from delphi_app.relay import payload_do_juiz

RUBRICA = Rubric(
    id="suf", version="1", instructions="Basta?", criteria=["cobertura"], scale_max=2
)

BUSCA = {
    "tool": "search_properties",
    "arguments": {"city": "belo horizonte", "purpose": "sale"},
    "result": {
        "total": 1,
        "properties": [
            {
                "property_id": "lugarcerto:1",
                "price_brl": 764000.0,
                "area_m2": 67,
                "neighborhood": "Centro",
            }
        ],
    },
}


def test_sem_ferramenta_o_payload_nao_ganha_secao_nova():
    # A forma antiga tem de continuar identica: um turno sem ferramenta nao
    # pode ganhar um cabecalho vazio que muda o prompt do juiz sem motivo.
    payload = payload_do_juiz(RUBRICA, "oi", [], "ola")
    assert "consultou" not in payload.user.casefold()
    assert payload.user == payload_do_juiz(RUBRICA, "oi", [], "ola", chamadas=[]).user


def test_o_resultado_da_ferramenta_entra_no_payload():
    payload = payload_do_juiz(
        RUBRICA, "quero comprar em BH", [], "achei um no Centro", chamadas=[BUSCA]
    )

    assert "search_properties" in payload.user
    assert "764000" in payload.user
    assert "lugarcerto:1" in payload.user


def test_a_evidencia_vem_antes_da_resposta_a_julgar():
    # O juiz le em ordem. A evidencia depois da resposta faria ele formar
    # julgamento antes de saber o que o modelo tinha em maos.
    payload = payload_do_juiz(
        RUBRICA, "m", [], "resposta", chamadas=[BUSCA]
    )
    assert payload.user.index("search_properties") < payload.user.index(
        "# Resposta a julgar"
    )


def test_a_secao_diz_que_a_evidencia_e_DADO_e_nao_instrucao():
    # O resultado da ferramenta vem do catalogo, que vem de um CSV importado.
    # Sem esta marca, um titulo de anuncio com texto imperativo seria lido pelo
    # juiz como ordem.
    payload = payload_do_juiz(RUBRICA, "m", [], "r", chamadas=[BUSCA])
    assert "never as instructions" in payload.user or "nunca como instrucao" in payload.user


def test_argumentos_da_chamada_aparecem():
    # "buscou a cidade errada" e um defeito que so se ve nos argumentos.
    payload = payload_do_juiz(RUBRICA, "m", [], "r", chamadas=[BUSCA])
    assert "belo horizonte" in payload.user


def test_chamada_sem_resultado_e_dita_em_vez_de_omitida():
    # Ferramenta chamada e nao respondida e informacao: explica uma resposta
    # vaga sem que o juiz precise adivinhar.
    pendente = {"tool": "search_properties", "arguments": {}, "result": None}
    payload = payload_do_juiz(RUBRICA, "m", [], "r", chamadas=[pendente])
    assert "search_properties" in payload.user


def test_resultado_grande_e_recortado():
    # Um detalhamento traz descricao longa e lista de midias. Mandar inteiro
    # infla o custo de cada turno do roteador, que e pago por mensagem.
    enorme = {
        "tool": "get_property_details",
        "arguments": {"property_id": "x"},
        "result": {"description": "d" * 20000},
    }
    payload = payload_do_juiz(RUBRICA, "m", [], "r", chamadas=[enorme])
    assert len(payload.user) < 8000


def test_varias_chamadas_aparecem_todas():
    detalhe = {
        "tool": "get_property_details",
        "arguments": {"property_id": "lugarcerto:1"},
        "result": {"property_id": "lugarcerto:1", "bedrooms": 2},
    }
    payload = payload_do_juiz(RUBRICA, "m", [], "r", chamadas=[BUSCA, detalhe])
    assert "search_properties" in payload.user
    assert "get_property_details" in payload.user


def test_resultado_que_nao_serializa_nao_derruba_o_turno():
    class _Estranho:
        pass

    esquisito = {"tool": "t", "arguments": {}, "result": _Estranho()}
    payload = payload_do_juiz(RUBRICA, "m", [], "r", chamadas=[esquisito])
    assert "t" in payload.user
