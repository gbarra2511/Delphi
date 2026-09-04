"""O caminho do MVP, ponta a ponta, em CONTRATOS.

## Por que este arquivo existe, separado dos outros

Os outros testes guardam propriedades — que a credencial nao vaza, que o painel
nao mente, que o comando nao passa por shell. Este guarda uma coisa mais burra e
mais facil de perder: **que o caminho inteiro continua alcancavel**.

O modo de falha que ele pega e o de uma rota que ninguem monta. Cada peca
funciona no teste dela — `create_jury_router` tem quinze testes —, e a aplicacao
sobe sem ela porque alguem esqueceu um `include_router`, ou renomeou um prefixo,
ou mudou a assinatura de `create_app`. Nenhum teste de unidade ve isso, e o
sintoma so aparece com o servidor no ar e alguem clicando.

E o custo de descobrir tarde e alto: e sempre no meio de uma demonstracao.

## O que ele NAO faz

Nao chama rede, nao gera token, nao gasta GPU. Ele monta a aplicacao de verdade
— com o mesmo `create_app` que `uv run delphi` usa — e confere que cada passo do
caminho responde com a FORMA que a tela espera. Verificar o comportamento e
trabalho dos outros arquivos.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from delphi.battery import load_battery
from delphi_app.api import create_app
from delphi_app.config import AppConfig, GenerationParams, ModelSpec
from delphi_app.runtime.ollama import AccelerationReport
from delphi_app.tools.registry import ToolRegistry
from tests.fakes import FakeRuntime

RAIZ = Path(__file__).resolve().parent.parent

MODELO_A = ModelSpec(key="a", label="Sem aug", ollama_name="m-a", gguf_path="/tmp/a.gguf")
MODELO_B = ModelSpec(key="b", label="Com aug", ollama_name="m-b", gguf_path="/tmp/b.gguf")


class RuntimeDeArena(FakeRuntime):
    async def detect_acceleration(self):
        return AccelerationReport(using_gpu=True)


@pytest.fixture
def app(tmp_path):
    """A aplicacao REAL, com os perfis do repositorio.

    Os perfis vem do repositorio de proposito: o plano do estudo sai do perfil
    que existe no disco, e apontar para um temporario vazio testaria o caso que
    nao acontece na demonstracao.
    """
    cfg = AppConfig(models=[MODELO_A, MODELO_B], params=GenerationParams())
    return TestClient(
        create_app(
            cfg,
            RuntimeDeArena(scripts={"a": ["oi"], "b": ["ola"]}),
            ToolRegistry(),
            tmp_path / "cenarios.json",
            runs_dir=tmp_path / "runs",
            models_yaml=tmp_path / "models.yaml",
        )
    )


#: Cada passo do caminho, com a tela que ele sustenta.
#:
#: `GET` so, e sem corpo: o que se verifica aqui e que a rota EXISTE e responde
#: com a forma esperada. Disparar as rotas que gastam — `/api/chat`,
#: `/api/jury`, `/api/study/run` — e trabalho dos arquivos delas.
CAMINHO = [
    ("configurar o Ollama", "/api/setup/status", ("ollama", "ready")),
    ("escolher modelo instalado", "/api/setup/ollama-models", None),
    ("ver o que baixar", "/api/setup/suggestions", None),
    ("configurar credencial", "/api/credentials", None),
    ("saber onde a chave nasce", "/api/credentials/catalog", ("checked_at", "providers")),
    ("ver o slot compativel", "/api/credentials/compat", ("configured",)),
    ("conversar na Arena", "/api/models", None),
    ("ver o roteador", "/api/relay/status", ("ready", "judge")),
    ("montar o comando do estudo", "/api/study/plan", ("profile", "steps")),
    ("ler os runs", "/api/runs", None),
    ("rotular a mao", "/api/annotate/runs", None),
    ("ver o juiz", "/api/aptitude/judge", ("available", "providers")),
]


@pytest.mark.parametrize("passo,rota,campos", CAMINHO, ids=[c[0] for c in CAMINHO])
def test_cada_passo_do_caminho_responde(app, passo, rota, campos):
    """A rota existe, esta montada, e devolve a forma que a tela espera.

    404 aqui significa `include_router` esquecido ou prefixo trocado; 500
    significa que a rota levanta com a aplicacao recem-montada, que e o estado em
    que toda demonstracao comeca.
    """
    resp = app.get(rota)
    assert resp.status_code == 200, (
        f"o passo '{passo}' quebrou em {rota}: HTTP {resp.status_code}\n"
        f"{resp.text[:300]}"
    )
    if campos:
        corpo = resp.json()
        for campo in campos:
            assert campo in corpo, f"{rota} nao devolveu {campo!r}"


def test_o_plano_do_estudo_sai_do_perfil_que_EXISTE_no_repositorio(app):
    """Nao de um caminho cravado na tela.

    `panorama.ts` cravava `--profile profiles/delphi`, e quem tivesse outro
    perfil recebia instrucao para rodar algo que nao existe no disco dele.

    O perfil vai EXPLICITO no pedido. Antes nao ia, e o teste passava por um
    motivo que ninguem escreveu: o repositorio versionava UM perfil so, e
    `_resolver` escolhe sozinho quando ha um. Com dois ele devolve `None` de
    proposito — escolher em ordem alfabetica gastaria GPU no estudo errado.

    Quem quebrou foi a suposicao do teste, nao a rota. Um teste que depende de
    quantos perfis o repositorio versiona nao esta testando o que diz testar.
    """
    plano = app.get("/api/study/plan?profile=delphi").json()
    assert plano["profile"] == "delphi"
    assert (RAIZ / "profiles" / plano["profile"]).is_dir()
    assert [p["name"] for p in plano["steps"]] == ["generate", "judge", "analyze"]


def test_com_varios_perfis_a_leitura_nao_adivinha_qual(app):
    """O caminho ambiguo, que o teste de cima deixou de cobrir.

    Ele existe porque a correcao acima passou a mandar o perfil explicito. Sem
    este, ninguem mais exercitaria o caso de varios perfis — e ele e o caso
    normal a partir de `profiles/morada/`.

    `steps` vazio e deliberado: comando incompleto na tela convida a copiar e
    colar algo que nao roda.
    """
    plano = app.get("/api/study/plan").json()
    assert sorted(plano["available"]) == [
        "delphi",
        "morada",
        "morada-controle",
        "morada-demo",
        "morada-poc",
    ]
    assert plano["profile"] is None
    assert plano["steps"] == []


def test_a_bateria_da_poc_entrega_uma_fila_representativa():
    """A PoC nao pode voltar silenciosamente a uma unica pergunta.

    Um run antigo continua imutavel e pode ter um par; uma rodada NOVA do
    perfil ao vivo precisa exercitar tanto fatos sustentados quanto limites e
    transferencia humana.
    """
    casos = load_battery(RAIZ / "profiles" / "morada-poc" / "bateria.json")

    assert len(casos) == 8
    assert len({caso.id for caso in casos}) == 8
    assert {caso.category for caso in casos} == {
        "listing-and-price",
        "grounding",
        "human-handoff",
    }
    assert all(caso.expect.criteria for caso in casos)


def test_o_juri_recusa_provedor_desconhecido_ANTES_de_gastar(app):
    """A rota do juri esta montada, e a validacao acontece antes do stream.

    Aqui o que se verifica e a MONTAGEM: `create_jury_router` tem os proprios
    testes, mas nenhum deles falha se o `include_router` sumir de `create_app`.
    """
    resp = app.post(
        "/api/jury",
        json={
            "message": "oi",
            "responses": {"a": "uma", "b": "outra"},
            "jurors": [{"provider": "provedor-que-nao-existe"}],
        },
    )
    assert resp.status_code == 422
    assert "provedor-que-nao-existe" in resp.text


def test_nenhuma_credencial_atravessa_NENHUM_passo_do_caminho(app, monkeypatch):
    """A regra que sobreviveu a mudanca da regra, varrida no caminho inteiro.

    Os testes por rota ja guardam isto onde ele importa mais. Aqui a varredura e
    do CAMINHO: uma rota nova entra nesta lista e herda a checagem, em vez de
    depender de alguem lembrar de escrever o teste.
    """
    SEGREDO = "sk-ESTA-CHAVE-NAO-PODE-ATRAVESSAR-NADA"
    for nome in (
        "ANTHROPIC_API_KEY",
        "OPENAI_API_KEY",
        "GEMINI_API_KEY",
        "JUDGE_API_KEY",
    ):
        monkeypatch.setenv(nome, SEGREDO)

    vazaram = []
    for passo, rota, _ in CAMINHO:
        resp = app.get(rota)
        if SEGREDO in resp.text:
            vazaram.append(f"{passo} ({rota})")

    assert vazaram == [], f"credencial atravessou: {', '.join(vazaram)}"
