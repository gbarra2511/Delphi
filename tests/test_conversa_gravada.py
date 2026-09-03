"""O turno que a pessoa acabou de ter chega na tela de Conversations.

O destino tinha sido construido inteiro — schema, dois backends, suite de
contrato, API, tela — e **o call site nunca foi trocado**. A Arena gravava em
`sessions/*.json` por um `SessionStore` que nenhuma rota lia, o roteador nao
gravava nada, e a tela ficava vazia para sempre. Sao 41 arquivos em `sessions/`
que o produto nunca conseguiu mostrar.

Os testes daqui atravessam a rota INTEIRA — HTTP, SSE, store, e de volta por
`/api/conversations` — porque o defeito nao estava em nenhuma das pecas: estava
no fio entre elas, e um teste de unidade em qualquer uma continuaria verde com a
tela vazia.

Os dois que carregam mais decisao:

`test_o_segundo_turno_cai_na_MESMA_conversa` fixa o contrato do id. O cliente
inventava `s${Date.now()}`; agora o servidor cria e o cliente adota. Sem este
teste, "grava" e "grava na conversa certa" passariam a ser a mesma afirmacao — e
elas nao sao: um id novo por turno gravaria tudo e mostraria uma conversa de um
turno so, N vezes.

`test_falha_ao_gravar_NAO_derruba_o_stream` guarda a troca que nao pode
acontecer: perder a resposta que ja esta na tela porque o Postgres caiu seria
trocar um problema pequeno por um grande.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from delphi.judge_schema import PointwiseJudgment, PointwiseScore
from delphi_app.api import create_app
from delphi_app.config import AppConfig, GenerationParams, ModelSpec
from delphi_app.runtime.ollama import AccelerationReport
from delphi_app.store.conversations.filesystem import FsConversationStore
from delphi_app.store.runtime import StoreRuntime
from delphi_app.store.settings import StoreSettings
from delphi_app.tools.registry import ToolRegistry
from tests.fakes import FakeRuntime

_ROOT = Path(__file__).resolve().parent.parent

#: O perfil REAL do repositorio. E ele que tem `rubrica-suficiencia.yaml`, e sem
#: ela `/api/relay` recusa com 422 — apontar para um temporario vazio testaria o
#: caso que nao acontece.
PERFIL = _ROOT / "profiles" / "delphi"

MODELO_A = ModelSpec(key="a", label="A", ollama_name="m-a", gguf_path="/tmp/a.gguf")
MODELO_B = ModelSpec(key="b", label="B", ollama_name="m-b", gguf_path="/tmp/b.gguf")


class RuntimeDeArena(FakeRuntime):
    """FakeRuntime + `detect_acceleration`, exigido por `/api/health`."""

    async def detect_acceleration(self):
        return AccelerationReport(using_gpu=True)


class StoreQueNaoGrava(FsConversationStore):
    """Cria a conversa e recusa o turno — o Postgres caindo no meio do stream.

    Falha em `gravar_turno` e nao em `criar` de proposito: e a janela pior, a que
    deixa a conversa existindo e o turno nao. Ver a nota de `gravar_conversa`
    sobre por que o id NAO e devolvido ao cliente nesse caso.
    """

    async def gravar_turno(self, *args, **kwargs):
        raise RuntimeError("connection to server was lost")


class RuntimeSemEscrita(StoreRuntime):
    def _construir_conversations(self):
        return StoreQueNaoGrava(self._settings.conversations_dir)


def _store_runtime(tmp_path: Path, classe=StoreRuntime):
    # Sem URL: backend em disco, estado `filesystem`. E modo suportado e nao
    # degradacao, e e o padrao com que o Delphi sobe.
    return classe(StoreSettings(conversations_dir=tmp_path / "conversations"))


def _cliente(tmp_path: Path, *, store_runtime="disco", scripts=None) -> TestClient:
    cfg = AppConfig(models=[MODELO_A, MODELO_B], params=GenerationParams())
    app = create_app(
        cfg,
        RuntimeDeArena(scripts=scripts or {"a": ["Ola"], "b": ["Oi"]}),
        ToolRegistry(),
        tmp_path / "cenarios.json",
        runs_dir=tmp_path / "runs",
        models_yaml=tmp_path / "models.yaml",
        profile_path=PERFIL,
        store_runtime=(
            _store_runtime(tmp_path) if store_runtime == "disco" else store_runtime
        ),
    )
    return TestClient(app)


def _quadros(client: TestClient, rota: str, corpo: dict) -> list[dict]:
    """Os frames SSE, ja desembrulhados. Consome o stream inteiro."""
    with client.stream("POST", rota, json=corpo) as resp:
        assert resp.status_code == 200, resp.read()
        bruto = "".join(resp.iter_text())
    return [
        json.loads(quadro[6:])
        for quadro in bruto.strip().split("\n\n")
        if quadro.startswith("data: ")
    ]


def _do_tipo(quadros: list[dict], tipo: str) -> list[dict]:
    return [q for q in quadros if q["type"] == tipo]


# ── a Arena ─────────────────────────────────────────────────────────────────


def test_um_turno_da_arena_aparece_em_conversations(tmp_path: Path):
    """O fio que nunca existiu: a Arena escreve onde a tela le.

    Ela gravava em `sessions/<id>.json`, que nenhuma rota lia. Tudo funcionava —
    o turno ia para o disco, a requisicao respondia 200 — e a tela ficava vazia
    para sempre, porque os dois lados falavam de armazenamentos diferentes.
    """
    with _cliente(tmp_path) as client:
        _quadros(client, "/api/chat", {"message": "oi", "targets": ["a", "b"]})

        conversas = client.get("/api/conversations").json()["conversations"]
        assert len(conversas) == 1, "o turno nao chegou na tela de Conversations"
        assert conversas[0]["kind"] == "arena"
        assert conversas[0]["turns"] == 1

        turnos = client.get(
            f"/api/conversations/{conversas[0]['id']}/turns"
        ).json()["turns"]

    assert turnos[0]["question"] == "oi"
    assert [r["role"] for r in turnos[0]["answers"]] == ["a", "b"]
    assert [r["text"] for r in turnos[0]["answers"]] == ["Ola", "Oi"]


def test_as_DUAS_respostas_vao_no_MESMO_turno(tmp_path: Path):
    """A Arena manda para dois modelos, e `answers` e uma lista.

    Gravar um turno por modelo pareceria mais simples e destruiria a tela: a
    pergunta apareceria duas vezes, e as respostas deixariam de estar alinhadas —
    que e a unica coisa que a Arena existe para mostrar.

    `model` guarda o nome RESOLVIDO (`m-a`) e nao a chave (`a`): a chave aponta
    para outro peso no dia em que o `models.yaml` mudar, e a conversa passaria a
    dizer "nao sei quem respondeu".
    """
    with _cliente(tmp_path) as client:
        _quadros(client, "/api/chat", {"message": "oi", "targets": ["a", "b"]})
        conversa = client.get("/api/conversations").json()["conversations"][0]
        turnos = client.get(f"/api/conversations/{conversa['id']}/turns").json()["turns"]

    assert len(turnos) == 1
    assert len(turnos[0]["answers"]) == 2
    assert [r["model"] for r in turnos[0]["answers"]] == ["m-a", "m-b"]


def test_o_segundo_turno_cai_na_MESMA_conversa(tmp_path: Path):
    """O contrato do id, e ele e o que separa "grava" de "grava no lugar certo".

    O cliente inventava `s${Date.now()}` e mandava; o store novo gera o proprio
    em `criar()`. Agora o servidor emite o id no frame `conversation` e o cliente
    o devolve no turno seguinte.

    Sem isso cada turno criaria uma conversa nova: tudo gravado, e a tela
    mostrando N conversas de um turno em vez de uma conversa de N.
    """
    with _cliente(tmp_path) as client:
        primeiro = _quadros(client, "/api/chat", {"message": "um", "targets": ["a"]})
        criada = _do_tipo(primeiro, "conversation")
        assert criada, "o servidor nao devolveu o id da conversa no stream"
        conversa_id = criada[0]["id"]

        segundo = _quadros(
            client,
            "/api/chat",
            {"message": "dois", "targets": ["a"], "conversation_id": conversa_id},
        )
        assert _do_tipo(segundo, "conversation")[0]["id"] == conversa_id

        conversas = client.get("/api/conversations").json()["conversations"]
        turnos = client.get(f"/api/conversations/{conversa_id}/turns").json()["turns"]

    assert len(conversas) == 1, "o segundo turno abriu uma conversa nova"
    assert [t["ordinal"] for t in turnos] == [1, 2]
    assert [t["question"] for t in turnos] == ["um", "dois"]


# ── o roteador ──────────────────────────────────────────────────────────────


class JuizFalso:
    """Sempre insuficiente. O turno escala, que e o caminho com mais dado."""

    label = "juiz falso"
    model = "j"
    nota = 0

    def judge(self, payload, schema=None):
        return PointwiseJudgment(
            label="insuficiente" if self.nota == 0 else "suficiente",
            rationale="faltou o preco",
            scores=[PointwiseScore(criterion="c", score=self.nota)],
        )


class JuizSatisfeito(JuizFalso):
    """Nota cheia. O turno fica local, e no modo `antes` o remoto nunca corre."""

    nota = 2


class RemotoFalso:
    label = "remoto falso"
    model = "modelo-remoto"

    def generate(self, payload, *, max_tokens=1024):
        return "resposta do remoto"


def _trocar_o_roteador(monkeypatch, juiz) -> None:
    """Juiz e remoto falsos, sem rede e sem credencial.

    Trocados em `delphi.backends` e nao em `delphi_app.api` porque a rota importa
    os dois DENTRO da funcao — o perfil e relido a cada turno de proposito, e a
    resolucao do remoto junto.
    """
    from delphi import backends

    info_juiz = backends.BackendInfo(
        backend=juiz, label="juiz falso", model="j", provider="anthropic"
    )
    info_remoto = backends.BackendInfo(
        backend=RemotoFalso(),
        label="remoto falso",
        model="modelo-remoto",
        provider="anthropic",
    )
    monkeypatch.setattr(backends, "detect_backend", lambda *a, **k: info_juiz)
    monkeypatch.setattr(backends, "resolver_remoto", lambda *a, **k: info_remoto)


@pytest.fixture
def roteador_de_mentira(monkeypatch):
    _trocar_o_roteador(monkeypatch, JuizFalso())


@pytest.fixture
def roteador_satisfeito(monkeypatch):
    _trocar_o_roteador(monkeypatch, JuizSatisfeito())


def test_um_turno_do_roteador_grava_route_e_delivered_by(
    tmp_path: Path, roteador_de_mentira
):
    """Os dois campos que sao a razao de o roteamento existir.

    `route` carrega a nota de suficiencia, e e ela que torna o limiar
    RETROATIVO: mover o corte vira `nota < limiar` sobre o que ja esta em disco.
    Sem ela gravada, mexer no limiar exigiria gerar e julgar tudo de novo — e
    gerar de novo custa GPU e chamada paga.

    `delivered_by` diz qual das duas respostas ENTROU no historico do turno
    seguinte. Sem ele, `historico_entregue` cai na primeira resposta valida e
    devolveria a local num turno que escalou — a conversa deixaria de ser
    reproduzivel, porque o modelo teria lido outra coisa.

    `kind` continua `relay` mesmo com a tela chamando-se Routing: e o valor do
    `CHECK` do schema e o filtro de `/api/conversations?kind=`.
    """
    with _cliente(tmp_path, scripts={"a": ["resposta local"]}) as client:
        _quadros(client, "/api/relay", {"message": "quanto custa?", "threshold": 0.9})

        conversas = client.get("/api/conversations").json()["conversations"]
        assert len(conversas) == 1, "o turno do roteador nao foi gravado"
        assert conversas[0]["kind"] == "relay"

        turno = client.get(
            f"/api/conversations/{conversas[0]['id']}/turns"
        ).json()["turns"][0]

    assert turno["route"] is not None, "sem a nota nao ha limiar retroativo"
    assert turno["route"]["escalate"] is True
    assert turno["route"]["confidence"] == 0.0
    assert turno["route"]["threshold"] == 0.9
    # `predicted` distingue nota MEDIDA de nota PREVISTA. Reaplicar um limiar
    # sobre as duas misturadas afirmaria uma precisao que so metade tem.
    assert turno["route"]["predicted"] is False

    assert turno["delivered_by"] == "remote"
    assert [r["role"] for r in turno["answers"]] == ["local", "remote"]
    assert turno["answers"][0]["text"] == "resposta local"
    assert turno["answers"][1]["text"] == "resposta do remoto"


def test_o_roteador_grava_a_resposta_LOCAL_mesmo_tendo_entregue_a_remota(
    tmp_path: Path, roteador_de_mentira
):
    """As duas ficam. A descartada e o que torna a decisao auditavel.

    So o que foi entregue entra no historico — isso e `delivered_by`. Mas gravar
    apenas a entregue apagaria a evidencia: quem quiser conferir por que o juiz
    achou a local insuficiente precisa da local, e ela nao existe em lugar
    nenhum depois que o stream fecha.
    """
    with _cliente(tmp_path, scripts={"a": ["resposta local"]}) as client:
        _quadros(client, "/api/relay", {"message": "quanto custa?", "threshold": 0.9})
        conversa = client.get("/api/conversations").json()["conversations"][0]
        turno = client.get(
            f"/api/conversations/{conversa['id']}/turns"
        ).json()["turns"][0]

    entregue = next(r for r in turno["answers"] if r["role"] == turno["delivered_by"])
    descartada = next(r for r in turno["answers"] if r["role"] != turno["delivered_by"])
    assert entregue["text"] == "resposta do remoto"
    assert descartada["text"] == "resposta local"


def test_o_segundo_turno_do_roteador_cai_na_MESMA_conversa(
    tmp_path: Path, roteador_de_mentira
):
    """Mesmo contrato de id da Arena, e ele nao pode divergir entre as duas telas.

    Duas regras de identidade — uma por tela — dariam duas formas de a conversa
    se partir ao meio, e so uma delas estaria coberta.
    """
    with _cliente(tmp_path, scripts={"a": ["resposta local"]}) as client:
        primeiro = _quadros(client, "/api/relay", {"message": "um", "threshold": 0.9})
        conversa_id = _do_tipo(primeiro, "conversation")[0]["id"]

        _quadros(
            client,
            "/api/relay",
            {"message": "dois", "threshold": 0.9, "conversation_id": conversa_id},
        )

        conversas = client.get("/api/conversations").json()["conversations"]
        turnos = client.get(f"/api/conversations/{conversa_id}/turns").json()["turns"]

    assert len(conversas) == 1
    assert [t["ordinal"] for t in turnos] == [1, 2]


def test_no_momento_ANTES_a_unica_geracao_do_turno_e_gravada(
    tmp_path: Path, roteador_satisfeito
):
    """O modo `antes` tem outro caminho de codigo, e ele perdia a resposta.

    No `depois` o texto local ja era acumulado, para o juiz poder le-lo. No
    `antes` o juiz decide ANTES de haver resposta, entao o texto era so
    retransmitido para a tela e esquecido — e essa e a UNICA geracao do turno.
    Gravar dali sem acumular deixaria a conversa com a pergunta e nenhuma
    resposta, e a tela mostraria o turno vazio.

    `predicted: true` no que se grava e o que separa aposta de medicao. Um limiar
    reaplicado depois sobre as duas misturadas afirmaria uma precisao que so
    metade dos turnos tem.
    """
    with _cliente(tmp_path, scripts={"a": ["resposta local"]}) as client:
        _quadros(
            client,
            "/api/relay",
            {"message": "quanto custa?", "threshold": 0.5, "moment": "antes"},
        )
        conversa = client.get("/api/conversations").json()["conversations"][0]
        turno = client.get(
            f"/api/conversations/{conversa['id']}/turns"
        ).json()["turns"][0]

    assert turno["route"]["escalate"] is False
    assert turno["route"]["predicted"] is True
    assert turno["delivered_by"] == "local"
    assert [r["text"] for r in turno["answers"]] == ["resposta local"]


# ── quando o armazenamento falha, ou nao existe ─────────────────────────────


def test_falha_ao_gravar_NAO_derruba_o_stream(tmp_path: Path):
    """A troca que nao pode acontecer.

    A pessoa esta conversando e a resposta ja esta na tela. Deixar a excecao do
    store subir pelo gerador do SSE cortaria o stream no meio: o cliente perderia
    a resposta que acabou de ler para nao perder o registro dela — um problema
    pequeno virando um grande.

    E a falha nao pode ser silenciosa. Sem o frame `storage`, o unico sintoma
    seria a conversa nao existir depois do F5, que e o momento em que ja nao ha
    o que fazer.
    """
    with _cliente(tmp_path, store_runtime=_store_runtime(tmp_path, RuntimeSemEscrita)) as client:
        quadros = _quadros(client, "/api/chat", {"message": "oi", "targets": ["a"]})

    assert [q["text"] for q in _do_tipo(quadros, "token")] == ["Ola"], (
        "o stream perdeu tokens quando a gravacao falhou"
    )
    assert _do_tipo(quadros, "done"), "o stream nao chegou ao fim"

    avisos = _do_tipo(quadros, "storage")
    assert avisos, "a falha de gravacao passou em silencio"
    assert "connection to server was lost" in avisos[0]["message"]

    # E NENHUM id foi entregue: o id que o cliente guarda tem de nomear uma
    # conversa que contem aquele turno. Devolve-lo aqui faria o turno 2
    # aterrissar numa conversa cujo turno 1 nunca existiu.
    assert not _do_tipo(quadros, "conversation")


def test_sem_armazenamento_a_conversa_ainda_responde(tmp_path: Path):
    """`conversations()` devolvendo `None` e capability desligada, nao defeito.

    O app sobe sem banco por decisao registrada (`DB-LIFE-001`), e mesmo o disco
    pode estar indisponivel. Nesse estado a conversa continua funcionando — ela
    so nao sobrevive ao F5 —, e transformar isso em erro na tela mandaria a
    pessoa procurar defeito onde ha configuracao.
    """
    with _cliente(tmp_path, store_runtime=None) as client:
        quadros = _quadros(client, "/api/chat", {"message": "oi", "targets": ["a"]})
        # A tela de Conversations diz 503 com o estado — nao 404, que seria
        # indistinguivel de "esta versao nao tem essa tela".
        assert client.get("/api/conversations").status_code == 503

    assert [q["text"] for q in _do_tipo(quadros, "token")] == ["Ola"]
    assert _do_tipo(quadros, "done")
    assert not _do_tipo(quadros, "conversation")
    assert not _do_tipo(quadros, "storage"), (
        "capability desligada virou aviso de falha; sao coisas diferentes"
    )
