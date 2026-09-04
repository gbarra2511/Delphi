"""O dialeto do endpoint compativel: quem recusa `max_tokens` e `temperature`.

Nenhum teste toca a rede. `httpx.post` e substituido, e o que se afirma e a
NEGOCIACAO: o backend manda o corpo canonico, le a recusa do provedor, reescreve
e repete — uma vez so, porque o ajuste fica guardado na instancia.

Os corpos de erro aqui sao os que o Azure devolveu de verdade para
`gpt-5.6-sol`, copiados sem editar. Um teste escrito contra um erro imaginado
passa e nao protege de nada.
"""

import json

import httpx
import pytest

from delphi.backends import (
    JudgeError,
    OpenAICompatBackend,
    _ajuste_para,
    _com_ajustes,
)

#: O 400 real do Azure quando `max_tokens` vai para um modelo de raciocinio.
ERRO_MAX_TOKENS = json.dumps(
    {
        "error": {
            "message": (
                "Unsupported parameter: 'max_tokens' is not supported with this "
                "model. Use 'max_completion_tokens' instead."
            ),
            "type": "invalid_request_error",
            "param": "max_tokens",
            "code": "unsupported_parameter",
        }
    }
)

#: O 400 real quando `temperature: 0` vai para o mesmo modelo.
ERRO_TEMPERATURE = json.dumps(
    {
        "error": {
            "message": (
                "Unsupported value: 'temperature' does not support 0 with this "
                "model. Only the default (1) value is supported."
            ),
            "type": "invalid_request_error",
            "param": "temperature",
            "code": "unsupported_value",
        }
    }
)

RESPOSTA_OK = {"choices": [{"message": {"content": "ok"}}]}


class _Transporte:
    """Substitui `httpx.post` e grava cada corpo que saiu."""

    def __init__(self, *respostas):
        #: `(status, texto)` por chamada, na ordem.
        self._respostas = list(respostas)
        self.corpos: list[dict] = []

    def __call__(self, url, *, json=None, headers=None, timeout=None):
        self.corpos.append(json)
        status, texto = self._respostas.pop(0) if self._respostas else (200, "")
        return httpx.Response(
            status_code=status,
            text=texto,
            request=httpx.Request("POST", url),
        )


@pytest.fixture
def backend():
    return OpenAICompatBackend(
        base_url="https://exemplo.openai.azure.com/openai/v1",
        api_key="k",
        model="gpt-5.6-sol",
    )


def _ok() -> tuple[int, str]:
    return (200, json.dumps(RESPOSTA_OK))


# ── as duas funcoes puras ────────────────────────────────────────────────


def test_reconhece_o_pedido_de_renomear_max_tokens():
    assert _ajuste_para(ERRO_MAX_TOKENS) == "max_completion_tokens"


def test_reconhece_a_recusa_de_temperature():
    assert _ajuste_para(ERRO_TEMPERATURE) == "sem_temperature"


def test_um_400_qualquer_nao_vira_ajuste():
    # Sem isto, um 400 de modelo inexistente entraria em laco de reescrita.
    erro = json.dumps({"error": {"message": "The model 'gpt-9' does not exist."}})
    assert _ajuste_para(erro) is None


def test_renomear_preserva_o_valor():
    corpo = {"model": "m", "max_tokens": 2000, "temperature": 0}
    saida = _com_ajustes(corpo, {"max_completion_tokens"})
    assert saida["max_completion_tokens"] == 2000
    assert "max_tokens" not in saida
    # Um ajuste nao pode aplicar o outro por tabela.
    assert saida["temperature"] == 0


def test_remover_temperature_nao_toca_no_teto():
    saida = _com_ajustes({"max_tokens": 10, "temperature": 0}, {"sem_temperature"})
    assert "temperature" not in saida
    assert saida["max_tokens"] == 10


def test_ajustar_nao_muda_o_corpo_original():
    # `judge` e `generate` montam o corpo uma vez; mutar em `_post` faria a
    # segunda chamada sair diferente da primeira sem ninguem ter pedido.
    corpo = {"max_tokens": 10, "temperature": 0}
    _com_ajustes(corpo, {"max_completion_tokens", "sem_temperature"})
    assert corpo == {"max_tokens": 10, "temperature": 0}


# ── a negociacao ─────────────────────────────────────────────────────────


def test_endpoint_que_aceita_o_corpo_canonico_nao_e_reescrito(backend, monkeypatch):
    # O Ollama fala `/v1` e aceita `max_tokens`. Reescrever para todo mundo
    # quebraria o assento local do juri para consertar o Azure.
    transporte = _Transporte(_ok())
    monkeypatch.setattr(httpx, "post", transporte)

    backend._post({"model": "m", "max_tokens": 700, "temperature": 0})

    assert len(transporte.corpos) == 1
    assert transporte.corpos[0]["max_tokens"] == 700
    assert transporte.corpos[0]["temperature"] == 0


def test_renomeia_e_repete_quando_o_provedor_recusa(backend, monkeypatch):
    transporte = _Transporte((400, ERRO_MAX_TOKENS), _ok())
    monkeypatch.setattr(httpx, "post", transporte)

    assert backend._post({"model": "m", "max_tokens": 2000}) == RESPOSTA_OK

    assert len(transporte.corpos) == 2
    assert transporte.corpos[0]["max_tokens"] == 2000
    assert transporte.corpos[1]["max_completion_tokens"] == 2000
    assert "max_tokens" not in transporte.corpos[1]


def test_resolve_os_dois_parametros_em_sequencia(backend, monkeypatch):
    # O 400 so reporta UM parametro por vez: o corpo do juiz manda os dois, e
    # corrigir so o primeiro deixaria a chamada morrendo no segundo.
    transporte = _Transporte(
        (400, ERRO_MAX_TOKENS), (400, ERRO_TEMPERATURE), _ok()
    )
    monkeypatch.setattr(httpx, "post", transporte)

    assert backend._post({"model": "m", "max_tokens": 2000, "temperature": 0}) == RESPOSTA_OK

    assert len(transporte.corpos) == 3
    ultimo = transporte.corpos[-1]
    assert ultimo["max_completion_tokens"] == 2000
    assert "temperature" not in ultimo


def test_o_ajuste_e_lembrado_entre_chamadas(backend, monkeypatch):
    # Sem memoria, TODA chamada do lote pagaria um 400 antes de funcionar — e
    # numa bateria de 117 casos isso e 117 requisicoes desperdicadas.
    transporte = _Transporte((400, ERRO_MAX_TOKENS), _ok(), _ok())
    monkeypatch.setattr(httpx, "post", transporte)

    backend._post({"model": "m", "max_tokens": 2000})
    backend._post({"model": "m", "max_tokens": 2000})

    assert len(transporte.corpos) == 3
    assert transporte.corpos[2]["max_completion_tokens"] == 2000


def test_400_que_nao_sabemos_ajustar_sobe_com_o_corpo(backend, monkeypatch):
    erro = json.dumps({"error": {"message": "The model 'gpt-9' does not exist."}})
    transporte = _Transporte((400, erro))
    monkeypatch.setattr(httpx, "post", transporte)

    with pytest.raises(JudgeError) as exc:
        backend._post({"model": "gpt-9", "max_tokens": 10})

    assert len(transporte.corpos) == 1
    assert "does not exist" in str(exc.value)


def test_401_continua_sendo_credencial_e_nao_dialeto(backend, monkeypatch):
    transporte = _Transporte((401, "no"))
    monkeypatch.setattr(httpx, "post", transporte)

    with pytest.raises(JudgeError, match="invalid credential"):
        backend._post({"model": "m", "max_tokens": 10})

    assert len(transporte.corpos) == 1


def test_generate_atravessa_a_negociacao(backend, monkeypatch):
    # A prova de ponta: `generate` monta o corpo com `max_tokens` e nao sabe
    # nada de dialeto. Se a negociacao nao estivesse no transporte, cada
    # chamador teria de repetir a regra.
    from delphi.judge_schema import JudgePayload

    transporte = _Transporte((400, ERRO_MAX_TOKENS), _ok())
    monkeypatch.setattr(httpx, "post", transporte)

    texto = backend.generate(JudgePayload(system="s", user="u"), max_tokens=1024)

    assert texto == "ok"
    assert transporte.corpos[-1]["max_completion_tokens"] == 1024
