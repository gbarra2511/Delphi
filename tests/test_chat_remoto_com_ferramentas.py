"""O destino remoto chamando ferramenta, e as duas traducoes que isso exige.

O remoto fazia UMA chamada de texto sem `tools`, e respondia "no momento nao
consigo consultar o catalogo" — medido contra o endpoint de verdade. Todo turno
que escalava por pergunta de catalogo entregava resposta PIOR que a local, que e
justamente o tipo de pergunta que escala.

O laco agentico nao precisa ser reescrito: `Orchestrator._run_one` ja fecha o
ciclo pedido -> executa -> devolve -> repete. O que falta e o transporte falar
`tools`, e para isso ha duas traducoes de dialeto:

* **na ida** — `_run_one` monta `tool_calls` com `arguments` em DICIONARIO
  (dialeto do Ollama). A OpenAI exige `arguments` como STRING JSON e um campo
  `type: "function"`. Mandar dicionario devolve 400.
* **na volta** — a OpenAI devolve `arguments` como string JSON. Repassar a string
  faria a ferramenta receber texto onde espera objeto.

`json.loads` sempre, nunca casamento de string: o mesmo modelo escapa unicode e
barra de formas diferentes entre chamadas.
"""

import json

import httpx
import pytest

from delphi.backends import (
    JudgeError,
    OpenAICompatBackend,
    RemoteToolCall,
    _ferramentas_chamadas,
    _mensagens_para_openai,
)

ERRO_MAX_TOKENS = json.dumps(
    {
        "error": {
            "message": (
                "Unsupported parameter: 'max_tokens' is not supported with this "
                "model. Use 'max_completion_tokens' instead."
            ),
            "param": "max_tokens",
            "code": "unsupported_parameter",
        }
    }
)


class _Transporte:
    def __init__(self, *respostas):
        self._respostas = list(respostas)
        self.corpos: list[dict] = []

    def __call__(self, url, *, json=None, headers=None, timeout=None):
        self.corpos.append(json)
        status, texto = self._respostas.pop(0) if self._respostas else (200, "")
        return httpx.Response(
            status_code=status, text=texto, request=httpx.Request("POST", url)
        )


def _resposta(*, content="", tool_calls=None, finish="stop", usage=None):
    mensagem: dict = {"role": "assistant", "content": content}
    if tool_calls is not None:
        mensagem["tool_calls"] = tool_calls
    return (
        200,
        json.dumps(
            {
                "choices": [{"message": mensagem, "finish_reason": finish}],
                "usage": usage or {"prompt_tokens": 10, "completion_tokens": 5},
            }
        ),
    )


@pytest.fixture
def backend():
    return OpenAICompatBackend(
        base_url="https://exemplo.openai.azure.com/openai/v1",
        api_key="k",
        model="gpt-5.6-sol",
    )


# ── traducao na IDA ──────────────────────────────────────────────────────


def test_argumentos_de_dicionario_viram_string_json():
    entrada = [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "c1",
                    "function": {
                        "name": "search_properties",
                        "arguments": {"city": "belo horizonte", "purpose": "rent"},
                    },
                }
            ],
        }
    ]
    saida = _mensagens_para_openai(entrada)
    chamada = saida[0]["tool_calls"][0]

    assert chamada["type"] == "function"
    assert chamada["id"] == "c1"
    assert json.loads(chamada["function"]["arguments"]) == {
        "city": "belo horizonte",
        "purpose": "rent",
    }


def test_argumentos_que_ja_sao_string_nao_sao_reserializados():
    # Reserializar transformaria '{"a":1}' em '"{\\"a\\":1}"'.
    entrada = [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"function": {"name": "t", "arguments": '{"a":1}'}}
            ],
        }
    ]
    saida = _mensagens_para_openai(entrada)
    assert saida[0]["tool_calls"][0]["function"]["arguments"] == '{"a":1}'


def test_chamada_sem_id_recebe_um():
    # `tool_call_id` e obrigatorio na resposta da ferramenta; sem id na chamada,
    # o par nao fecha e a OpenAI recusa a mensagem seguinte.
    entrada = [
        {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "t", "arguments": {}}}]}
    ]
    chamada = _mensagens_para_openai(entrada)[0]["tool_calls"][0]
    assert chamada["id"]


def test_mensagem_comum_atravessa_intacta():
    entrada = [
        {"role": "system", "content": "s"},
        {"role": "user", "content": "u"},
        {"role": "tool", "content": "r", "name": "t", "tool_call_id": "c1"},
    ]
    assert _mensagens_para_openai(entrada) == entrada


def test_a_traducao_nao_muta_a_entrada():
    # `_run_one` reusa `working` entre rodadas; mutar aqui corromperia o laco.
    entrada = [
        {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "t", "arguments": {"a": 1}}}]}
    ]
    _mensagens_para_openai(entrada)
    assert entrada[0]["tool_calls"][0]["function"]["arguments"] == {"a": 1}


# ── traducao na VOLTA ────────────────────────────────────────────────────


def test_argumentos_string_voltam_como_dicionario():
    mensagem = {
        "tool_calls": [
            {
                "id": "c1",
                "function": {
                    "name": "get_property_details",
                    "arguments": '{"property_id":"lugarcerto:353363177"}',
                },
            }
        ]
    }
    assert _ferramentas_chamadas(mensagem) == (
        RemoteToolCall(
            name="get_property_details",
            arguments={"property_id": "lugarcerto:353363177"},
            id="c1",
        ),
    )


def test_argumentos_invalidos_viram_dicionario_vazio_em_vez_de_quebrar():
    # Um argumento malformado nao pode derrubar o turno: a ferramenta recusa e o
    # modelo tenta de novo, que e o comportamento do laco.
    mensagem = {"tool_calls": [{"function": {"name": "t", "arguments": "{nao json"}}]}
    assert _ferramentas_chamadas(mensagem)[0].arguments == {}


def test_argumentos_ausentes_viram_dicionario_vazio():
    mensagem = {"tool_calls": [{"function": {"name": "t"}}]}
    assert _ferramentas_chamadas(mensagem)[0].arguments == {}


def test_chamada_sem_nome_e_descartada():
    mensagem = {"tool_calls": [{"function": {"arguments": "{}"}}, {"function": {"name": "t", "arguments": "{}"}}]}
    chamadas = _ferramentas_chamadas(mensagem)
    assert [c.name for c in chamadas] == ["t"]


def test_sem_tool_calls_devolve_vazio():
    assert _ferramentas_chamadas({"content": "texto"}) == ()


# ── o metodo `chat` ──────────────────────────────────────────────────────


def test_chat_manda_as_ferramentas_e_devolve_o_texto(backend, monkeypatch):
    transporte = _Transporte(_resposta(content="ola"))
    monkeypatch.setattr(httpx, "post", transporte)

    ferramentas = [{"type": "function", "function": {"name": "t", "parameters": {}}}]
    turno = backend.chat(
        [{"role": "user", "content": "oi"}], tools=ferramentas, max_tokens=512
    )

    assert turno.text == "ola"
    assert turno.tool_calls == ()
    assert turno.finish_reason == "stop"
    assert transporte.corpos[0]["tools"] == ferramentas


def test_chat_sem_ferramentas_nao_manda_a_chave(backend, monkeypatch):
    # `tools: []` e diferente de ausente: alguns provedores recusam a lista vazia.
    transporte = _Transporte(_resposta(content="ola"))
    monkeypatch.setattr(httpx, "post", transporte)

    backend.chat([{"role": "user", "content": "oi"}], tools=None)
    assert "tools" not in transporte.corpos[0]


def test_chat_devolve_as_chamadas_de_ferramenta(backend, monkeypatch):
    transporte = _Transporte(
        _resposta(
            tool_calls=[
                {
                    "id": "c1",
                    "type": "function",
                    "function": {
                        "name": "search_properties",
                        "arguments": '{"city":"belo horizonte","purpose":"rent"}',
                    },
                }
            ],
            finish="tool_calls",
        )
    )
    monkeypatch.setattr(httpx, "post", transporte)

    turno = backend.chat([{"role": "user", "content": "oi"}], tools=[{"x": 1}])

    assert turno.finish_reason == "tool_calls"
    assert len(turno.tool_calls) == 1
    assert turno.tool_calls[0].name == "search_properties"
    assert turno.tool_calls[0].arguments["city"] == "belo horizonte"


def test_chat_reporta_os_tokens_para_a_medicao(backend, monkeypatch):
    transporte = _Transporte(
        _resposta(content="x", usage={"prompt_tokens": 326, "completion_tokens": 169})
    )
    monkeypatch.setattr(httpx, "post", transporte)

    turno = backend.chat([{"role": "user", "content": "oi"}])
    assert turno.prompt_tokens == 326
    assert turno.completion_tokens == 169


def test_chat_atravessa_a_negociacao_de_dialeto(backend, monkeypatch):
    transporte = _Transporte((400, ERRO_MAX_TOKENS), _resposta(content="ok"))
    monkeypatch.setattr(httpx, "post", transporte)

    assert backend.chat([{"role": "user", "content": "oi"}], max_tokens=1024).text == "ok"
    assert transporte.corpos[-1]["max_completion_tokens"] == 1024


def test_chat_traduz_o_historico_de_ferramenta_na_ida(backend, monkeypatch):
    transporte = _Transporte(_resposta(content="ok"))
    monkeypatch.setattr(httpx, "post", transporte)

    backend.chat(
        [
            {"role": "user", "content": "oi"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{"id": "c1", "function": {"name": "t", "arguments": {"a": 1}}}],
            },
            {"role": "tool", "content": "{}", "name": "t", "tool_call_id": "c1"},
        ]
    )

    enviado = transporte.corpos[0]["messages"]
    assert enviado[1]["tool_calls"][0]["function"]["arguments"] == '{"a": 1}'


def test_resposta_fora_do_formato_levanta_com_o_rotulo(backend, monkeypatch):
    transporte = _Transporte((200, json.dumps({"sem": "choices"})))
    monkeypatch.setattr(httpx, "post", transporte)

    with pytest.raises(JudgeError, match="chat/completions"):
        backend.chat([{"role": "user", "content": "oi"}])
