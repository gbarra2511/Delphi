"""O imovel que a conversa esta tratando AGORA, e nao so os cinco da busca.

## O defeito, e por que ele nao era do modelo

Roteiro: "quero comprar em Belo Horizonte" -> "me mostra as fotos do primeiro"
-> "quero agendar uma visita". No ultimo turno os dois modelos de 4B pediam
"qual imovel voce quer visitar?" em 4 de 4 execucoes, mesmo com instrucao
explicita no system prompt e na regra de fluxo.

E o comportamento estava CERTO. O workspace de catalogo carrega os cinco
`property_id` da ultima busca, todos com o mesmo peso. Um pedido de visita sem
referente, com cinco candidatos e nenhuma marca de qual e o assunto, e
genuinamente ambiguo — um corretor humano tambem perguntaria.

O que faltava era o fato: a conversa acabou de tratar do primeiro. `advance`
guardava a BUSCA e jogava fora o detalhamento, que e justamente o evento que diz
"agora estamos falando deste".

## Por que sai de `get_property_details` e nao do texto

O texto do modelo cita bairro e preco, nao identificador. Inferir o imovel de
prosa exigiria casar nome de bairro com o catalogo — e dois imoveis no mesmo
bairro tornariam a inferencia errada em silencio. A chamada de ferramenta traz o
`property_id` exato que o modelo escolheu.
"""

import pytest

from delphi_app.conversation_context import (
    ConversationContextPolicy,
    render_catalog_context,
)

BUSCA = {
    "tool": "search_properties",
    "arguments": {"city": "belo horizonte", "purpose": "sale"},
    "result": {
        "properties": [
            {"property_id": "lugarcerto:1", "city": "Belo Horizonte"},
            {"property_id": "lugarcerto:2", "city": "Belo Horizonte"},
        ]
    },
}


def _detalhe(property_id: str, erro: str | None = None) -> dict:
    resultado = {"error": erro} if erro else {"property_id": property_id, "title": "t"}
    return {
        "tool": "get_property_details",
        "arguments": {"property_id": property_id},
        "result": resultado,
    }


@pytest.fixture
def politica():
    return ConversationContextPolicy()


def test_detalhar_um_imovel_poe_ele_em_foco(politica):
    snap = politica.advance(None, "a", "quero comprar em BH", "achei dois", [BUSCA])
    snap = politica.advance(
        snap, "a", "fotos do primeiro", "aqui estao", [_detalhe("lugarcerto:1")]
    )
    compilado = politica.compile(snap, "a", None)

    assert compilado.property_id_em_foco == "lugarcerto:1"


def test_sem_detalhamento_nao_ha_foco(politica):
    snap = politica.advance(None, "a", "quero comprar em BH", "achei dois", [BUSCA])
    assert politica.compile(snap, "a", None).property_id_em_foco is None


def test_o_foco_aparece_no_contexto_que_vai_ao_modelo(politica):
    snap = politica.advance(None, "a", "q", "r", [BUSCA])
    snap = politica.advance(snap, "a", "q2", "r2", [_detalhe("lugarcerto:2")])
    contexto = politica.compile(snap, "a", None).catalog_context

    assert "lugarcerto:2" in contexto
    # A marca tem de ser legivel: o modelo precisa entender que ESTE e o assunto.
    assert "in focus" in contexto.casefold() or "em foco" in contexto.casefold()


def test_detalhar_outro_imovel_troca_o_foco(politica):
    snap = politica.advance(None, "a", "q", "r", [BUSCA])
    snap = politica.advance(snap, "a", "q2", "r2", [_detalhe("lugarcerto:1")])
    snap = politica.advance(snap, "a", "q3", "r3", [_detalhe("lugarcerto:2")])

    assert politica.compile(snap, "a", None).property_id_em_foco == "lugarcerto:2"


def test_um_turno_sem_ferramenta_nao_apaga_o_foco(politica):
    # "esse imovel aceita pet?" nao chama ferramenta, e continua sendo sobre ele.
    snap = politica.advance(None, "a", "q", "r", [BUSCA])
    snap = politica.advance(snap, "a", "q2", "r2", [_detalhe("lugarcerto:1")])
    snap = politica.advance(snap, "a", "aceita pet?", "nao sei", [])

    assert politica.compile(snap, "a", None).property_id_em_foco == "lugarcerto:1"


def test_uma_busca_NOVA_apaga_o_foco(politica):
    # Buscar de novo troca o assunto: manter o foco antigo faria um pedido de
    # visita apontar para um imovel que nao esta mais na lista.
    snap = politica.advance(None, "a", "q", "r", [BUSCA])
    snap = politica.advance(snap, "a", "q2", "r2", [_detalhe("lugarcerto:1")])
    snap = politica.advance(snap, "a", "agora em Sao Paulo", "achei", [BUSCA])

    assert politica.compile(snap, "a", None).property_id_em_foco is None


def test_detalhamento_que_falhou_nao_entra_em_foco(politica):
    # `property_not_found` significa que o modelo errou o id; poe-lo em foco
    # faria o erro se propagar para o turno seguinte.
    snap = politica.advance(None, "a", "q", "r", [BUSCA])
    snap = politica.advance(
        snap, "a", "q2", "r2", [_detalhe("inventado", erro="property_not_found")]
    )

    assert politica.compile(snap, "a", None).property_id_em_foco is None


def test_foco_fora_da_busca_ativa_e_ignorado(politica):
    # Id que nao esta entre os resultados projetados nao pode ser afirmado como
    # foco: ele nao passou pela allowlist que o resto do contexto respeita.
    snap = politica.advance(None, "a", "q", "r", [BUSCA])
    snap = politica.advance(snap, "a", "q2", "r2", [_detalhe("lugarcerto:99")])

    assert politica.compile(snap, "a", None).property_id_em_foco is None


def test_render_sem_foco_continua_igual():
    # A assinatura ganhou parametro opcional; quem nao passa nada nao muda.
    resultados = [{"position": 1, "property_id": "x"}]
    assert render_catalog_context(resultados) == render_catalog_context(
        resultados, em_foco=None
    )


def test_render_ignora_foco_que_nao_esta_na_lista():
    resultados = [{"position": 1, "property_id": "lugarcerto:1"}]
    contexto = render_catalog_context(resultados, em_foco="lugarcerto:99")

    assert "lugarcerto:99" not in contexto
    assert "in focus" not in contexto.casefold()
