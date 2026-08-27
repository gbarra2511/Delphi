"""O juri AO VIVO: um par, N jurados, os vereditos chegando um a um.

Cada teste aqui guarda uma forma de a sala mentir. A pior nao e um erro na tela —
e a sala mostrar tres assentos acesos, todos da mesma familia, com um numero de
concordancia alto que saiu da construcao do painel e nao do acordo entre jurados.
"""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from delphi.judge_schema import CriterionScore, Judgment


class BackendFalso:
    """Um jurado que responde o que o teste mandar."""

    name = "falso"

    def __init__(self, label, model, vencedor="A", erro=None, registro=None):
        self.label = label
        self.model = model
        self._vencedor = vencedor
        self._erro = erro
        self._registro = registro

    def judge(self, payload, schema=Judgment):
        if self._registro is not None:
            self._registro.append(("entrou", self.label))
        if self._erro:
            raise RuntimeError(self._erro)
        if self._registro is not None:
            self._registro.append(("saiu", self.label))
        return Judgment(
            winner=self._vencedor,
            rationale="porque sim",
            scores=[CriterionScore(criterion="clareza", a=2, b=1)],
        )

    def generate(self, payload, *, max_tokens=1024):
        return ""


def _app(construir, rubrica):
    from delphi_app.jury_api import create_jury_router

    app = FastAPI()
    app.include_router(create_jury_router(rubrica, construir_backend=construir))
    return TestClient(app)


@pytest.fixture
def rubrica(tmp_path):
    caminho = tmp_path / "rubrica.yaml"
    caminho.write_text(
        "id: teste\n"
        "version: 1\n"
        "instructions: |\n"
        "  Compare as duas respostas.\n"
        "criteria:\n"
        "  - clareza\n"
        "scale_max: 2\n",
        encoding="utf-8",
    )
    return caminho


def _eventos(resp) -> list[dict]:
    return [
        json.loads(bloco[6:])
        for bloco in resp.text.strip().split("\n\n")
        if bloco.startswith("data: ")
    ]


PAR = {
    "message": "Meu pedido atrasou.",
    "responses": {"a": "Vou verificar agora.", "b": "Aguarde."},
}


def test_o_painel_e_ANUNCIADO_antes_de_qualquer_chamada(rubrica):
    """O primeiro evento diz quem senta e quantas chamadas vai custar.

    Antes de gastar, e nao depois: um juri de tres com swap sao SEIS chamadas, e
    a pessoa tem direito de saber disso enquanto ainda pode desistir. Descobrir
    o custo pela conta do provedor e o desfecho que este evento evita.
    """
    cliente = _app(lambda p, model=None: BackendFalso(p, model or "m"), rubrica)
    resp = cliente.post(
        "/api/jury",
        json={
            **PAR,
            "jurors": [
                {"provider": "anthropic"},
                {"provider": "openai"},
                {"provider": "gemini"},
            ],
        },
    )
    assert resp.status_code == 200
    eventos = _eventos(resp)

    assert eventos[0]["type"] == "panel", "o painel nao veio primeiro"
    assert eventos[0]["requests"] == 6, "3 jurados x 2 ordens"
    assert eventos[0]["holds"] is True
    assert [a["family"] for a in eventos[0]["seats"]] == ["anthropic", "openai", "google"]

    primeiro_pedido = next(i for i, e in enumerate(eventos) if e["type"] == "asked")
    assert primeiro_pedido > 0, "houve chamada antes de anunciar o painel"


def test_painel_que_NAO_se_sustenta_julga_mesmo_assim_e_o_veredito_DIZ(rubrica):
    """Nunca recusar, sempre etiquetar.

    Recusar bloquearia o caso mais comum — uma chave so —, e um juiz unico e
    instrumento legitimo. O que nao pode acontecer e o veredito sair parecendo
    painel: `panel_holds` viaja com ele, e o motivo tambem, para que nada a
    jusante possa afirmar concordancia entre jurados que nao existe.
    """
    cliente = _app(lambda p, model=None: BackendFalso(p, model or "m"), rubrica)
    resp = cliente.post(
        "/api/jury",
        json={**PAR, "jurors": [{"provider": "anthropic"}, {"provider": "anthropic"}]},
    )
    eventos = _eventos(resp)

    painel = eventos[0]
    assert painel["holds"] is False
    assert "mesma familia" in painel["reason"].lower()

    veredito = next(e for e in eventos if e["type"] == "verdict")
    assert veredito["panel_holds"] is False
    assert veredito["panel_reason"]
    assert veredito["winner"], "julgou de todo jeito"


def test_jurado_da_familia_do_CANDIDATO_e_apontado_no_painel(rubrica):
    """Auto-preferencia de familia e o vies que o painel existe para separar."""
    cliente = _app(lambda p, model=None: BackendFalso(p, model or "m"), rubrica)
    resp = cliente.post(
        "/api/jury",
        json={
            **PAR,
            "jurors": [{"provider": "anthropic"}, {"provider": "openai"}],
            "candidates": [
                {"provider": "ollama", "model": "claude-ish", "family": "anthropic"}
            ],
        },
    )
    painel = _eventos(resp)[0]
    assert painel["holds"] is False
    assert "candidato" in painel["reason"].lower()


def test_cada_jurado_e_perguntado_nas_DUAS_ordens(rubrica):
    """O swap e por jurado, e e a camada de protocolo que o monta.

    Se a sala montasse o proprio prompt, ela mediria coisa diferente do lote — e
    o numero que ela mostra deixaria de ter relacao com o numero do relatorio.
    """
    cliente = _app(lambda p, model=None: BackendFalso(p, model or "m"), rubrica)
    resp = cliente.post(
        "/api/jury",
        json={**PAR, "jurors": [{"provider": "anthropic"}, {"provider": "openai"}]},
    )
    respondidos = [(e["juror"], e["order"]) for e in _eventos(resp) if e["type"] == "replied"]
    assert sorted(respondidos) == [
        ("anthropic", "ab"),
        ("anthropic", "ba"),
        ("openai", "ab"),
        ("openai", "ba"),
    ]


def test_o_vencedor_chega_JA_DESINVERTIDO_no_stream(rubrica):
    """A ordem `ba` apresenta as respostas trocadas, e a tela nao pode desfazer isso.

    Na segunda ordem, "Resposta A" no prompt e o texto do modelo B — entao um
    juiz que responde `A` esta dizendo que B ganhou. A traducao e `unswap`, e ela
    mora no servidor, num lugar so.

    Deixar a tela desinverter poria a regra em duas linguagens, e com o SINAL
    invertido numa delas todo jurado consistente pareceria inconsistente e
    vice-versa. Nao ha erro, nao ha teste vermelho: sai um vies de posicao
    perfeito com numeros plausiveis.

    `winner` continua sendo a palavra crua do juiz, para a tela poder mostrar o
    que ele de fato disse; `winner_model` e quem ganhou.
    """
    # O falso responde sempre "A". Em `ab` isso e o modelo a; em `ba`, o b.
    cliente = _app(lambda p, model=None: BackendFalso(p, model or "m"), rubrica)
    resp = cliente.post(
        "/api/jury", json={**PAR, "jurors": [{"provider": "anthropic"}]}
    )
    por_ordem = {
        e["order"]: e for e in _eventos(resp) if e["type"] == "replied"
    }

    assert por_ordem["ab"]["winner"] == "A", "a palavra crua do juiz nao mudou"
    assert por_ordem["ba"]["winner"] == "A"

    assert por_ordem["ab"]["winner_model"] == "a"
    assert por_ordem["ba"]["winner_model"] == "b", (
        "o vencedor da ordem invertida saiu do stream sem desinverter"
    )


def test_empate_nao_e_invertido(rubrica):
    """Empate na ordem `ba` continua empate. Inverter daria um vencedor do nada."""
    cliente = _app(
        lambda p, model=None: BackendFalso(p, model or "m", vencedor="empate"),
        rubrica,
    )
    resp = cliente.post(
        "/api/jury", json={**PAR, "jurors": [{"provider": "anthropic"}]}
    )
    modelos = {
        e["order"]: e["winner_model"]
        for e in _eventos(resp)
        if e["type"] == "replied"
    }
    assert modelos == {"ab": "empate", "ba": "empate"}


def test_jurado_que_falha_e_ABSTENCAO_e_nao_empate(rubrica):
    """Falha de provedor empurrada para o meio esconderia quantos julgaram.

    O `JudgeReply` ja trata `judgment=None` como abstencao; o que este teste
    guarda e que a rota nao inventa um veredito no lugar do erro.
    """

    def construir(p, model=None):
        if p == "openai":
            return BackendFalso(p, "m", erro="429 sem cota")
        return BackendFalso(p, "m")

    cliente = _app(construir, rubrica)
    resp = cliente.post(
        "/api/jury",
        json={**PAR, "jurors": [{"provider": "anthropic"}, {"provider": "openai"}]},
    )
    eventos = _eventos(resp)

    falhos = [e for e in eventos if e["type"] == "replied" and e["error"]]
    assert len(falhos) == 2, "as duas ordens do jurado que caiu"
    assert "429" in falhos[0]["error"]

    veredito = next(e for e in eventos if e["type"] == "verdict")
    assert veredito["abstentions"] == 2
    assert veredito["winner"] != "empate"


def test_provedor_desconhecido_e_422_ANTES_de_gastar(rubrica):
    """Erro de nome de provedor nao pode custar meia bateria de chamadas."""
    cliente = _app(lambda p, model=None: BackendFalso(p, model or "m"), rubrica)
    resp = cliente.post(
        "/api/jury", json={**PAR, "jurors": [{"provider": "inventado"}]}
    )
    assert resp.status_code == 422
    assert "inventado" in resp.text


def test_o_par_precisa_ter_exatamente_duas_respostas(rubrica):
    cliente = _app(lambda p, model=None: BackendFalso(p, model or "m"), rubrica)
    resp = cliente.post(
        "/api/jury",
        json={
            "message": "oi",
            "responses": {"a": "uma"},
            "jurors": [{"provider": "anthropic"}],
        },
    )
    assert resp.status_code == 422


def test_dois_jurados_LOCAIS_nao_disputam_a_VRAM(rubrica):
    """Dois modelos locais nao ficam residentes ao mesmo tempo num notebook.

    Sem serializar, o Ollama descarrega um para carregar o outro a cada chamada:
    seis chamadas viram seis trocas de modelo, e cada troca custa mais que a
    inferencia. O sintoma nao e erro — e uma sala que leva minutos onde levaria
    segundos, e a conclusao de quem esta olhando e que juri local nao presta.

    Jurado remoto nao pega a tranca: ele nao ocupa VRAM nenhuma.
    """
    registro: list[tuple[str, str]] = []

    def construir(p, model=None):
        return BackendFalso(f"{p}:{model}", model or "m", registro=registro)

    cliente = _app(construir, rubrica)
    resp = cliente.post(
        "/api/jury",
        json={
            **PAR,
            "jurors": [
                {"provider": "ollama", "model": "llama3.2:3b", "family": "llama"},
                {"provider": "ollama", "model": "gemma3:4b", "family": "gemma"},
            ],
        },
    )
    assert resp.status_code == 200

    # Nenhum "entrou" de um modelo enquanto o outro nao tinha "saido".
    dentro: set[str] = set()
    for acao, quem in registro:
        if acao == "entrou":
            outros = {d for d in dentro if d != quem}
            assert not outros, f"'{quem}' entrou com '{outros}' dentro: dois modelos na VRAM"
            dentro.add(quem)
        else:
            dentro.discard(quem)

    # E as chamadas do MESMO jurado ficam juntas.
    #
    # Nao basta nao sobrepor: intercalar `base-ab, aug-ab, base-ba, aug-ba`
    # tambem nao sobrepoe e da QUATRO trocas de modelo em vez de duas. O
    # agrupamento vem de duas coisas que precisam continuar verdadeiras — a
    # tranca do asyncio e FIFO, e `JuryProtocol.render` concatena por jurado.
    # Se alguem embaralhar as requisicoes, o thrashing volta em silencio e o
    # sintoma e so lentidao.
    ordem = [quem for acao, quem in registro if acao == "entrou"]
    blocos = [ordem[0]]
    for quem in ordem[1:]:
        if quem != blocos[-1]:
            blocos.append(quem)
    assert len(blocos) == len(set(blocos)), (
        f"as chamadas dos jurados foram intercaladas ({ordem}): cada volta a um "
        "modelo ja usado e uma recarga de VRAM"
    )


def test_nenhuma_credencial_atravessa_o_stream(rubrica, monkeypatch):
    """A regra que sobreviveu a mudanca da regra, aplicada a mais uma rota."""
    SEGREDO = "sk-ESTA-CHAVE-NAO-PODE-VAZAR"
    monkeypatch.setenv("ANTHROPIC_API_KEY", SEGREDO)

    cliente = _app(lambda p, model=None: BackendFalso(p, model or "m"), rubrica)
    resp = cliente.post(
        "/api/jury",
        json={**PAR, "jurors": [{"provider": "anthropic"}, {"provider": "openai"}]},
    )
    assert SEGREDO not in resp.text
