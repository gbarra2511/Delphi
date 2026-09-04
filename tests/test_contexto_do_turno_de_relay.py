"""No Routing, quem RESPONDEU e quem CHAMOU A FERRAMENTA nao sao o mesmo.

Um turno do Routing tem ate duas respostas — 'local' e 'remote' — e
`delivered_by` diz qual o cliente leu. O texto tem de sair dessa. O trace de
ferramenta, nao: hoje so o local tem ferramentas, entao um turno que escalou tem
o texto no remoto e a busca no local.

Tirar os dois da resposta entregue devolvia trace vazio, o workspace de catalogo
nunca nascia, e o turno seguinte inventava `property_id`. Encontrado rodando o
Routing de verdade contra o banco, depois de a correcao ja estar escrita — a
leitura do codigo nao teria mostrado.
"""

from dataclasses import dataclass, field

from delphi_app.api import contexto_do_turno_de_relay


@dataclass
class _Resposta:
    role: str
    text: str
    tool_calls: list = field(default_factory=list)


@dataclass
class _Turno:
    question: str
    answers: list
    delivered_by: str | None = None


BUSCA = {
    "tool": "search_properties",
    "arguments": {"city": "belo horizonte", "purpose": "rent"},
    "result": {"properties": [{"property_id": "lugarcerto:353363177"}]},
}


def test_turno_que_escalou_pega_texto_do_remoto_e_busca_do_local():
    turno = _Turno(
        question="quero alugar na Savassi",
        answers=[
            _Resposta("local", "achei dois", [BUSCA]),
            _Resposta("remote", "Perfeito: apartamento na Savassi", []),
        ],
        delivered_by="remote",
    )
    texto, trace = contexto_do_turno_de_relay(turno)

    assert texto == "Perfeito: apartamento na Savassi"
    assert trace == [BUSCA]


def test_turno_que_ficou_local_usa_o_local_nos_dois():
    turno = _Turno(
        question="quero alugar na Savassi",
        answers=[_Resposta("local", "achei dois", [BUSCA])],
        delivered_by="local",
    )
    texto, trace = contexto_do_turno_de_relay(turno)

    assert texto == "achei dois"
    assert trace == [BUSCA]


def test_a_busca_de_quem_respondeu_fica_por_ultimo():
    # `_latest_successful_search` varre de tras para frente. Quando os dois
    # tiverem feito busca — que e o que acontece quando o remoto ganhar
    # ferramentas —, a de quem respondeu tem de ganhar.
    busca_do_remoto = {
        "tool": "search_properties",
        "arguments": {},
        "result": {"properties": [{"property_id": "lugarcerto:999"}]},
    }
    turno = _Turno(
        question="q",
        answers=[
            _Resposta("local", "local", [BUSCA]),
            _Resposta("remote", "remoto", [busca_do_remoto]),
        ],
        delivered_by="remote",
    )
    _, trace = contexto_do_turno_de_relay(turno)

    assert trace[-1] == busca_do_remoto


def test_sem_delivered_by_cai_na_primeira_resposta():
    # Turno gravado antes de `delivered_by` existir, ou que morreu no meio.
    turno = _Turno(question="q", answers=[_Resposta("local", "texto", [BUSCA])])
    texto, trace = contexto_do_turno_de_relay(turno)

    assert texto == "texto"
    assert trace == [BUSCA]


def test_delivered_by_apontando_para_resposta_ausente_nao_quebra():
    # O remoto falhou e nao gravou resposta, mas `delivered_by` ficou 'remote'.
    turno = _Turno(
        question="q",
        answers=[_Resposta("local", "so o local", [BUSCA])],
        delivered_by="remote",
    )
    texto, trace = contexto_do_turno_de_relay(turno)

    assert texto == "so o local"
    assert trace == [BUSCA]


def test_turno_sem_resposta_nenhuma_devolve_vazio():
    texto, trace = contexto_do_turno_de_relay(_Turno(question="q", answers=[]))
    assert texto == ""
    assert trace == []


def test_o_trace_nao_e_duplicado_quando_a_entregue_e_a_unica():
    turno = _Turno(
        question="q",
        answers=[_Resposta("local", "t", [BUSCA])],
        delivered_by="local",
    )
    _, trace = contexto_do_turno_de_relay(turno)
    assert len(trace) == 1
