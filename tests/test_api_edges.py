"""Casos de BORDA por tela, no ponto em que a tela toca a realidade.

Nao ha runner de JS aqui, e a fronteira que decide se uma tela mente e a API:
e dela que vem `null` onde a tela espera numero, lista vazia onde ela espera
item, e o 500 que a tela desenha como "erro desconhecido".

Tres destes testes nasceram de bugs ACHADOS sondando o servidor com entrada
degenerada, e cada um tem o sintoma escrito no docstring — o valor de um teste
de borda esta em dizer o que aconteceu, nao em existir.
"""

import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from delphi.run.schema import ModelFingerprint, RunManifest
from delphi.run.store import RunStore
from delphi_app.annotation_api import create_annotation_router
from delphi_app.api import create_app
from delphi_app.config import AppConfig, GenerationParams, ModelSpec
from delphi_app.runs_api import create_runs_router
from delphi_app.runtime.base import Timings
from delphi_app.runtime.ollama import AccelerationReport
from delphi_app.tools.registry import ToolDefinition, ToolRegistry
from tests.fakes import FakeRuntime

MODELO = ModelSpec(key="a", label="A", ollama_name="m-a", gguf_path="/tmp/a.gguf")


class RuntimeDaBorda(FakeRuntime):
    async def detect_acceleration(self):
        return AccelerationReport(using_gpu=True)


@pytest.fixture
def app_cliente(tmp_path):
    registry = ToolRegistry()
    registry.upsert(
        ToolDefinition(name="busca", description="d", parameters={}, mock_result={})
    )
    # NOMEADOS, e a troca corrige um defeito que estava embarcado aqui.
    #
    # Eram sete caminhos posicionais e havia UM A MAIS — `tmp_path / "sessoes"`,
    # resto de um parametro que a aplicacao perdeu quando as conversas mudaram
    # de dono. Com ele na fila, tudo depois deslocou uma posicao: `runs_dir`
    # recebia `cache.json`, `models_yaml` recebia o diretorio `runs`,
    # `profile_path` recebia `models.yaml`, e `annotators` — que espera
    # `list[str] | None` — recebia um `Path`, o que desligou
    # `allow_any_annotator` em silencio.
    #
    # Nada falhou, porque nenhum teste deste arquivo toca os caminhos que
    # sairam trocados. E o modo de falha classico de argumento posicional em
    # fila: o erro nao esta no tipo nem na contagem, esta no SIGNIFICADO.
    app = create_app(
        AppConfig(models=[MODELO], params=GenerationParams()),
        RuntimeDaBorda(scripts={"a": ["ok"]}),
        registry,
        scenarios_path=tmp_path / "sem_cenarios.json",
        runs_dir=tmp_path / "runs",
        models_yaml=tmp_path / "models.yaml",
        profile_path=tmp_path / "perfil_inexistente",
    )
    return TestClient(app), registry


@pytest.fixture
def runs_cliente(tmp_path):
    app = FastAPI()
    app.include_router(create_runs_router(tmp_path))
    return TestClient(app), tmp_path


def _manifesto(run_id: str, **extra) -> RunManifest:
    base = dict(
        run_id=run_id,
        created_at="2026-08-24T14:03:11Z",
        quick=False,
        models=[
            ModelFingerprint(
                key="a", label="A", ollama_name="a", gguf_path="/tmp/a.gguf",
                sha256="aa", quantization="Q4_K_M",
            )
        ],
        generation={"seed": 1},
        battery_sha256="b1",
        profile_sha256="p1",
        contamination={},
        git_sha="abc123",
        git_dirty=False,
        platform={"os": "Darwin"},
        acceleration={"using_gpu": True},
    )
    base.update(extra)
    return RunManifest(**base)


# ── Rodadas ──────────────────────────────────────────────────────────────


def test_a_run_id_longer_than_the_filesystem_allows_is_a_404_not_a_500(runs_cliente):
    """ACHADO SONDANDO: um id de 300 caracteres devolvia 500.

    `Path.is_dir()` LEVANTA `OSError: [Errno 63] File name too long` em vez de
    devolver `False`, e o erro subia como Internal Server Error. A tela desenha
    500 como "o servidor quebrou"; o que houve foi um id que nao existe — e um
    nome que o disco nao consegue nomear e exatamente isso.
    """
    cliente, _ = runs_cliente
    resp = cliente.get("/api/runs/" + "a" * 300)
    assert resp.status_code == 404, resp.text


def test_a_run_id_with_a_null_byte_does_not_reach_the_filesystem(runs_cliente):
    """Byte nulo em caminho levanta `ValueError` no `open`, nao `OSError`."""
    cliente, _ = runs_cliente
    resp = cliente.get("/api/runs/" + "ab%00cd")
    assert resp.status_code in (400, 404), resp.text


def test_a_run_with_zero_cases_reports_zero_and_not_an_error(runs_cliente):
    """Rodada vazia e um estado legitimo, nao um defeito.

    Acontece quando a checagem de contaminacao exclui todos os casos. A lista
    tem que mostra-la — some-la faria a rodada desaparecer sem ninguem saber
    por que.
    """
    cliente, raiz = runs_cliente
    store = RunStore.create(raiz, "2026-01-01T00-00-00--vazio")
    store.write_manifest(_manifesto("2026-01-01T00-00-00--vazio"))

    listagem = cliente.get("/api/runs").json()
    assert len(listagem) == 1
    # `decisions` entra junto: a listagem serve as cinco contagens que as telas
    # leem, e afirmar as cinco e o que faz este teste falhar se uma sumir.
    assert listagem[0]["counts"] == {
        "cases": 0, "samples": 0, "verdicts": 0, "annotations": 0, "decisions": 0,
    }


def test_a_run_id_that_starts_with_a_dot_is_refused(runs_cliente):
    """Id comecando com ponto e recusado pela guarda de travessia.

    `.` e `..` sozinhos NAO chegam aqui: o cliente HTTP normaliza a URL antes de
    enviar, e `/api/runs/.` vira `/api/runs/` — a rota de listagem. Testa-los
    mediria o normalizador do httpx, nao a guarda; o que se pode testar e o que
    de fato atravessa.
    """
    cliente, _ = runs_cliente
    for suspeito in ("...", ".oculto", ".git"):
        resp = cliente.get(f"/api/runs/{suspeito}")
        assert resp.status_code in (400, 404), f"{suspeito}: {resp.status_code}"


# ── Anotação ─────────────────────────────────────────────────────────────


def test_an_annotation_run_id_too_long_is_a_404_not_a_500(tmp_path):
    """A mesma armadilha do `is_dir()`, no roteador de anotacao.

    Os dois roteadores montam caminho a partir da URL, e corrigir um so deixaria
    o outro devolvendo 500 pela mesma razao.
    """
    app = FastAPI()
    app.include_router(create_annotation_router(tmp_path, annotators=["*"], allow_any_annotator=True))
    cliente = TestClient(app)
    resp = cliente.get("/api/annotate/" + "b" * 300 + "/next", params={"annotator": "x"})
    assert resp.status_code == 404, resp.text


# ── Arena e Relay: o histórico ───────────────────────────────────────────


@pytest.mark.parametrize(
    "historico",
    [
        [{"papel": "user", "content": "oi"}],   # sem `role`
        [{"role": "user"}],                     # sem `content`
        [{"role": "", "content": "oi"}],        # `role` vazio
        ["nao e objeto"],
        [None],
    ],
)
def test_a_malformed_history_is_refused_at_the_door_not_mid_stream(app_cliente, historico):
    """ACHADO SONDANDO: `KeyError: 'role'` DENTRO do gerador do stream.

    `build_messages` fazia `m["role"]` num dicionario cru. Com a chave errada o
    endpoint respondia **200**, abria o `text/event-stream`, e morria no meio:
    o cliente recebia um stream truncado, sem evento de erro, e a tela ficava
    esperando token para sempre.

    Falhar com 422 e a mesma recusa, no lugar onde da para ler.
    """
    cliente, _ = app_cliente
    resp = cliente.post(
        "/api/chat",
        json={"message": "oi", "targets": ["a"], "history": historico},
    )
    assert resp.status_code == 422, resp.text


def test_a_well_formed_history_still_gets_through(app_cliente):
    """Meta: a validacao nao pode recusar o caso normal.

    Sem este par, o teste acima passaria com um endpoint que recusa TUDO.
    """
    cliente, _ = app_cliente
    resp = cliente.post(
        "/api/chat",
        json={
            "message": "oi",
            "targets": ["a"],
            "history": [{"role": "user", "content": "antes"}],
        },
    )
    assert resp.status_code == 200, resp.text


def test_an_empty_message_is_refused(app_cliente):
    """Turno sem pergunta gera resposta a nada. `min_length=1` recusa."""
    cliente, _ = app_cliente
    resp = cliente.post("/api/chat", json={"message": "", "targets": ["a"]})
    assert resp.status_code == 422


def test_a_message_of_whitespace_only_reaches_the_model(app_cliente):
    """DOCUMENTA o limite: `min_length` nao vê espaço em branco.

    Nao e o comportamento ideal, e o teste existe para registrar qual e — a
    alternativa (aparar no servidor) mudaria o que o modelo recebe, e o cliente
    ja apara antes de enviar.
    """
    cliente, _ = app_cliente
    resp = cliente.post("/api/chat", json={"message": "   ", "targets": ["a"]})
    assert resp.status_code == 200


# ── Ferramentas ──────────────────────────────────────────────────────────


def test_deleting_a_tool_that_does_not_exist_is_a_404_not_an_ok(app_cliente):
    """ACHADO SONDANDO: apagar o inexistente devolvia `{"status": "ok"}`.

    A tela mostrava "removida" para uma ferramenta que nunca existiu — o mesmo
    desenho que esconde um erro de digitacao no nome. `toggle` ja recusava, e a
    diferenca entre os dois era acidente.
    """
    cliente, _ = app_cliente
    assert cliente.delete("/api/tools/nunca-existiu").status_code == 404


def test_deleting_a_tool_that_exists_still_works(app_cliente):
    """Meta do teste acima: a guarda nao pode quebrar o caminho normal."""
    cliente, registry = app_cliente
    antes = {t.name for t in registry.list()}
    assert "busca" in antes
    assert cliente.delete("/api/tools/busca").status_code == 200
    # `ToolRegistry()` nasce semeado com as ferramentas do perfil de referencia,
    # entao a assercao e sobre a DIFERENCA e nao sobre a lista ficar vazia.
    assert {t.name for t in registry.list()} == antes - {"busca"}


def test_a_tool_with_a_non_object_schema_is_refused(app_cliente):
    """`parameters` e o que o modelo le para saber como chamar.

    String no lugar do schema produziria uma ferramenta que o Ollama recusa —
    e a recusa apareceria como "o modelo nao chamou a ferramenta".
    """
    cliente, _ = app_cliente
    resp = cliente.put(
        "/api/tools/nova",
        json={"description": "d", "parameters": "nao e objeto", "mock_result": {}},
    )
    assert resp.status_code == 422


# ── Parâmetros ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "campo,valor,esperado",
    [
        ("temperature", 0.0, 200),    # deterministico e valido
        ("temperature", 2.0, 200),    # topo da faixa
        ("temperature", 2.01, 422),
        ("temperature", -0.01, 422),
        ("top_p", 1.0, 200),
        ("top_p", 0.0, 422),          # zero nao amostra nada
        ("top_k", 0, 200),            # zero = desligado
        ("top_k", -1, 422),
        ("num_ctx", 1, 200),
        ("num_ctx", 0, 422),
        ("seed", 0, 200),
    ],
)
def test_the_parameter_bounds_are_the_declared_ones(app_cliente, campo, valor, esperado):
    """Os limites dos parametros, um por um.

    Nao e zelo: `temperature` fora da faixa e aceita pelo Ollama e muda a
    saida, entao um valor invalido que passasse produziria uma rodada cuja
    geracao nao se reproduz a partir do manifesto.
    """
    cliente, _ = app_cliente
    resp = cliente.put("/api/config", json={campo: valor})
    assert resp.status_code == esperado, f"{campo}={valor}: {resp.text}"


# ── Relay ────────────────────────────────────────────────────────────────


def test_relay_status_says_what_is_missing_instead_of_failing(app_cliente):
    """Perfil inexistente NAO derruba a tela.

    O `app_cliente` aponta para um perfil que nao existe de proposito. A tela
    precisa abrir e dizer o que falta — se ela quebrar, a pessoa nao tem onde
    ler qual e o conserto.
    """
    cliente, _ = app_cliente
    corpo = cliente.get("/api/relay/status").json()
    assert corpo["ready"] is False
    assert corpo["reason"], "recusou sem dizer por que"
    assert corpo["default_threshold"] == pytest.approx(0.5)


def test_relay_refuses_a_moment_it_does_not_know(app_cliente):
    """Momento e um par fechado. Um terceiro valor cairia num `else` implicito
    e rodaria o modo `depois` sem ninguem ter pedido."""
    cliente, _ = app_cliente
    resp = cliente.post(
        "/api/relay", json={"message": "oi", "moment": "quando-der"}
    )
    assert resp.status_code == 422


@pytest.mark.parametrize("limiar,esperado", [(-0.01, 422), (0.0, 503), (1.0, 503), (1.01, 422)])
def test_the_relay_threshold_bounds(app_cliente, limiar, esperado):
    """0 e 1 sao limiares VALIDOS — as duas pontas da curva de deferral.

    0 e "nunca escala", 1 e "sempre escala", e os dois sao baselines que o
    estudo precisa. Recusa-los truncaria a varredura. Aqui eles passam da
    validacao e param no 503 do perfil ausente, que e o que este `app` tem.
    """
    cliente, _ = app_cliente
    resp = cliente.post(
        "/api/relay", json={"message": "oi", "threshold": limiar}
    )
    assert resp.status_code == esperado, resp.text


# ── o Bench saiu, e os dois testes de borda dele com ele ─────────────────
#
# Eram "bateria ausente nao derruba a tela" e "preview do payload sem caso
# conversacional diz que nao ha payload". As duas rotas — `/api/eval/battery` e
# `/api/eval/preview-judge` — sairam junto com o segundo pipeline, e nao ha
# equivalente a preservar: a sonda de aptidao nao le bateria nenhuma.
#
# As bordas da sonda ficam em `tests/test_sonda.py`, com o sondador injetado.
# Aqui elas exigiriam Ollama no ar — e teste que toca rede e a excecao nomeada
# deste repositorio, reservada ao Postgres.


# ── travessia de caminho, e a metade da guarda que nao foi copiada ─────────


def test_annotation_routes_reject_a_traversing_run_id(tmp_path):
    """`/api/annotate/../...` e 400, igual a `/api/runs/..`.

    O defeito: `runs_api._store` tinha DUAS guardas — travessia de caminho e
    nome longo demais — e `annotation_api._store` copiou so a segunda, com um
    comentario dizendo "ver a nota em `runs_api._store`". A metade nao copiada
    era a que importava.

    O resultado ficou no ar: `/api/annotate/%2e%2e/progress` devolvia 200
    enquanto `/api/runs/%2e%2e` devolvia 400, para o MESMO id. E anotacao e a
    unica familia de rotas que ESCREVE no disco — `append_annotation` faz
    `mkdir(parents=True)` antes de gravar, entao um `submit` com `..` criaria
    `data/annotations.jsonl` fora do diretorio de runs.

    Hoje as duas rotas chamam `run_lookup.abrir_run`. Este teste existe para o
    dia em que alguem "simplificar" uma delas de volta.
    """
    from fastapi.testclient import TestClient

    from delphi_app.annotation_api import create_annotation_router
    from fastapi import FastAPI

    app = FastAPI()
    app.include_router(
        create_annotation_router(tmp_path, annotators=["ana"], allow_any_annotator=True)
    )
    cliente = TestClient(app)

    for id_ruim in ("..", "%2e%2e", "../..", "a/b", ".oculto"):
        r = cliente.get(f"/api/annotate/{id_ruim}/progress")
        assert r.status_code in (400, 404), (
            f"id {id_ruim!r} devolveu {r.status_code}; travessia aceita"
        )


def test_inspecting_an_impossibly_long_path_is_not_a_500():
    """Caminho de 600 caracteres nao derruba o `inspect`.

    `Path.is_file()` LEVANTA `OSError: [Errno 63] File name too long` em vez de
    devolver `False`. `runs_api` ja tinha corrigido isso para `is_dir()`; o
    mesmo padrao seguiu vivo em `setup.inspect_gguf`, e a tela recebia 500 —
    que le como "o servidor quebrou" quando o que houve foi um caminho que nao
    existe.
    """
    from delphi_app.setup import inspect_gguf

    resultado = inspect_gguf("/tmp/" + "a" * 600 + ".gguf")
    assert resultado.exists is False
    assert resultado.error and "not found" in resultado.error.lower()


# ── contrato de metodo entre frontend e backend ────────────────────────────


ROOT = Path(__file__).resolve().parent.parent


def _rotas_do_backend() -> set[tuple[str, str]]:
    """`{(METODO, caminho)}` do FastAPI, resolvendo o prefixo dos routers."""
    import re

    app_dir = ROOT / "src" / "delphi_app"
    saida: set[tuple[str, str]] = set()
    # `rglob` e nao `glob`: routers em SUBPACOTE existem — `store/api.py`,
    # `store/conversations/api.py`, `store/assets/api.py` —, e com `glob` eles
    # eram invisiveis. O efeito nao era teste vermelho: era teste VERDE sem ter
    # olhado, e as rotas de armazenamento ficaram sem checagem de contrato desde
    # que entraram.
    for arquivo in app_dir.rglob("*.py"):
        texto = arquivo.read_text(encoding="utf-8")
        # UM arquivo pode declarar VARIOS routers — `setup_api` tem
        # `/api/profiles` e `/api/setup`. Por isso o prefixo e resolvido pelo
        # ultimo `APIRouter(prefix=...)` visto ANTES de cada decorador, e nao
        # por arquivo: um prefixo por arquivo casaria `/api/profiles/status`,
        # que nao existe, e deixaria `/api/setup/status` de fora.
        prefixo = ""
        # Sem o `\)` no fim dos dois padroes. Ele exigia que o parentese fechasse
        # logo depois da string, e por isso `APIRouter(prefix="/api/store",
        # tags=[...])` e `@router.post("", status_code=201)` nao casavam — duas
        # formas idiomaticas do FastAPI, e as duas saiam do teste em silencio.
        #
        # `patch` na alternancia porque `PATCH /api/conversations/{id}` existe.
        # Sem ele a chamada da tela nao achava rota nenhuma e o teste acusava a
        # TELA por um furo do extrator.
        for m in re.finditer(
            r'APIRouter\(prefix="([^"]+)"'
            r'|@(?:app|router)\.(get|post|put|patch|delete)\("([^"]*)"',
            texto,
        ):
            if m.group(1) is not None:
                prefixo = m.group(1)
                continue
            saida.add((m.group(2).upper(), (prefixo + m.group(3)) or "/"))
    return saida


def _chamadas_do_frontend() -> list[tuple[str, str, str]]:
    """`[(METODO, caminho, arquivo:linha)]` do que o frontend chama.

    A extracao le a chamada INTEIRA, com parenteses balanceados, e nao um
    padrao de "caminho seguido do helper". A primeira versao deste teste usava
    o padrao e era VAZIA: em `annotate/api.ts` ha um comentario de tres linhas
    entre o caminho e o `asPost`, o regex nao casava, e a chamada simplesmente
    nao era conferida. Descobri isso reintroduzindo o defeito de proposito — o
    teste continuou verde.
    """
    import re

    src = ROOT / "frontend" / "src"
    saida = []
    for arquivo in sorted(src.rglob("*.ts")):
        texto = arquivo.read_text(encoding="utf-8")
        for m in re.finditer(r"\bjson\s*(?:<[^>(]*>)?\s*\(", texto):
            # Anda do `(` de abertura ate o fechamento, contando profundidade.
            i, profundidade = m.end(), 1
            while i < len(texto) and profundidade:
                if texto[i] == "(":
                    profundidade += 1
                elif texto[i] == ")":
                    profundidade -= 1
                i += 1
            corpo = texto[m.end() : i - 1]

            alvo = re.search(r"[`\"]([^`\"]*\/api\/[^`\"]*)[`\"]", corpo)
            if not alvo:
                continue  # nao e chamada de API (helper interno, por exemplo)

            if "asPost(" in corpo:
                metodo = "POST"
            elif "asPut(" in corpo:
                metodo = "PUT"
            else:
                explicito = re.search(r'method:\s*"(\w+)"', corpo)
                metodo = explicito.group(1).upper() if explicito else "GET"

            # `${...}` -> `{p}`, para casar com o parametro da rota do FastAPI.
            caminho = re.sub(r"\$\{[^}]*\}", "{p}", alvo.group(1))
            # A query nao faz parte do caminho da rota.
            caminho = caminho.split("?")[0]
            linha = texto[: m.start()].count("\n") + 1
            saida.append((metodo, caminho, f"{arquivo.relative_to(src)}:{linha}"))
    return saida


def test_the_call_extractor_actually_sees_the_calls():
    """Meta-teste: o extrator tem de ENCONTRAR as chamadas.

    Um extrator que nao casa nada faz o teste de contrato passar sempre, e foi
    exatamente o que aconteceu na primeira versao. Estas asserções sao o piso:
    se o formato do codigo mudar de um jeito que o extrator deixe de ver, o
    teste falha aqui em vez de virar decoracao verde.
    """
    chamadas = _chamadas_do_frontend()
    assert len(chamadas) >= 15, f"o extrator viu so {len(chamadas)} chamadas"

    caminhos = {(m, c) for m, c, _ in chamadas}
    # O envio da anotacao e o caso que originou tudo: `POST`, com um comentario
    # de tres linhas entre o caminho e o helper.
    assert ("POST", "/api/annotate/{p}/submit") in caminhos, (
        "o extrator perdeu a chamada de envio da anotacao — e ela e o motivo "
        "de este teste existir"
    )
    assert ("PUT", "/api/config") in caminhos
    assert ("GET", "/api/runs") in caminhos


def test_o_extrator_do_BACKEND_tambem_ve_as_rotas():
    """O meta-teste que faltava, e a ausencia dele custou caro.

    O meta-teste acima guarda o extrator do FRONTEND contra "nao casar nada faz
    o teste passar sempre". O mesmo modo de falha estava aberto do lado do
    BACKEND, e passou: o `glob` nao era recursivo, os dois padroes exigiam `)`
    logo depois da string, e `patch` nao estava na alternancia. Resultado — as
    rotas de armazenamento entraram e ficaram sem checagem de contrato, com o
    teste verde.

    Defender um lado e nao o outro e pior que nao defender nenhum: o verde
    afirma cobertura que nao existe.

    As asserções abaixo sao o piso, e cada uma cobre uma das quatro cegueiras.
    """
    rotas = _rotas_do_backend()
    assert len(rotas) >= 30, f"o extrator viu so {len(rotas)} rotas"

    # Router em SUBPACOTE — o `glob` nao recursivo.
    assert ("GET", "/api/conversations") in rotas
    # `APIRouter(prefix=..., tags=[...])` — o `\)` no fim do padrao.
    assert ("GET", "/api/store") in rotas
    # `@router.post("", status_code=201)` — o mesmo `\)`, agora no decorador.
    assert ("POST", "/api/conversations") in rotas
    # `patch` na alternancia de verbos.
    assert ("PATCH", "/api/conversations/{conversa_id}") in rotas
    # Rota sem prefixo de router, declarada em `app` — nao pode ter regredido.
    assert ("GET", "/api/health") in rotas


def test_every_frontend_call_uses_a_method_the_backend_serves():
    """O metodo que a tela manda tem de ser o metodo que a rota aceita.

    Este teste existe por um defeito que quebrou o fluxo inteiro de rotulagem
    humana sem que nada explodisse: havia um helper `asJson(body)` que fixava
    `method: "PUT"`. Ele foi escrito para `PUT /api/config`, servia para
    `PUT /api/tools/{name}`, e a tela de anotacao o reusou para
    `POST /api/annotate/{id}/submit`.

    O envio saia como PUT, o FastAPI devolvia 405, e a tela mostrava "Method Not
    Allowed" — jargao de HTTP em vermelho embaixo de um par que a pessoa acabou
    de julgar. Nada era gravado. E nao havia como suspeitar do helper: o nome
    dele nao menciona metodo nenhum.

    A correcao foi por o metodo no nome (`asPost`/`asPut`). Este teste e o que
    impede o proximo helper silencioso.
    """
    backend = _rotas_do_backend()
    assert backend, "nao consegui extrair rota nenhuma do backend"

    def normaliza(caminho: str) -> str:
        import re

        return re.sub(r"\{[^}]*\}", "{p}", caminho)

    disponivel = {(m, normaliza(c)) for m, c in backend}

    erradas = [
        f"{onde}: {metodo} {caminho}"
        for metodo, caminho, onde in _chamadas_do_frontend()
        if (metodo, normaliza(caminho)) not in disponivel
    ]
    assert erradas == [], (
        "chamada com metodo que a rota nao aceita:\n  " + "\n  ".join(erradas)
    )


# ── credencial: entra pela API, e NUNCA volta ─────────────────────────────


@pytest.fixture
def credencial(tmp_path, monkeypatch):
    """Cliente + modulo, com o arquivo num temporario e o ambiente RESTAURADO.

    A restauracao e manual e explicita porque `monkeypatch` nao alcanca este
    caso: a rota escreve `os.environ` por dentro, em variavel que o teste nunca
    tocou, e `monkeypatch.delenv(..., raising=False)` de uma variavel ausente
    nao registra nada para desfazer.

    Sem isto, esta bateria vazou `ANTHROPIC_API_KEY` para `test_eval.py`, que
    passou a detectar o provedor errado — quatro testes vermelhos a dez arquivos
    de distancia, e nenhum deles sobre credencial.
    """
    import os

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from delphi.backends import PROVIDERS
    from delphi_app import credenciais
    from delphi_app.credenciais_api import create_credentials_router

    monkeypatch.setattr(credenciais, "ARQUIVO", tmp_path / "credentials.json")

    # As tres do backend compativel entram na limpeza junto: o slot `compat`
    # escreve nelas, e uma delas vazando faz `detect_backend` escolher o
    # provedor errado em qualquer teste que rode depois.
    variaveis = {nome for p in PROVIDERS for nome in p.key_envs} | {
        "JUDGE_BASE_URL",
        "JUDGE_API_KEY",
        "JUDGE_MODEL",
        "DELPHI_COMPAT_PROVIDER",
        "ANTHROPIC_FOUNDRY_API_KEY",
        "ANTHROPIC_FOUNDRY_RESOURCE",
        "ANTHROPIC_FOUNDRY_BASE_URL",
    }
    antes = {nome: os.environ.get(nome) for nome in variaveis}
    for nome in variaveis:
        os.environ.pop(nome, None)

    app = FastAPI()
    app.include_router(create_credentials_router())
    try:
        yield TestClient(app), credenciais
    finally:
        for nome, valor in antes.items():
            if valor is None:
                os.environ.pop(nome, None)
            else:
                os.environ[nome] = valor


SEGREDO = "sk-ESTA-CHAVE-NAO-PODE-VOLTAR-NUNCA"


def test_a_saved_key_never_comes_back_out_of_the_api(credencial):
    """A chave ENTRA pela API e nao SAI. E a metade da regra que ficou.

    A regra antiga era "credencial nunca atravessa a API", e ela tornava a
    plataforma inutilizavel para o caso principal: sem chave, `judge` e `remote`
    nao rodam e a curva de deferimento nao existe. A unica saida era `export`
    num shell e reiniciar o servidor — uma regra de seguranca que obriga a
    reiniciar o processo para usar a ferramenta e uma regra que vai ser
    contornada.

    O que sobreviveu, e e o que este teste guarda: nenhuma resposta contem o
    valor. Nem a que salva, nem a que lista, nem a que apaga.
    """
    cliente, _ = credencial

    salvar = cliente.post("/api/credentials/anthropic", json={"key": SEGREDO})
    assert salvar.status_code == 200
    assert SEGREDO not in salvar.text, "a chave voltou na resposta do POST"

    listar = cliente.get("/api/credentials")
    assert listar.status_code == 200
    assert SEGREDO not in listar.text, "a chave voltou na listagem"

    apagar = cliente.delete("/api/credentials/anthropic")
    assert apagar.status_code == 200
    assert SEGREDO not in apagar.text, "a chave voltou na resposta do DELETE"


def test_saving_a_key_makes_the_backend_see_it(credencial):
    """Salvar aplica AGORA, sem reiniciar.

    Todo o codigo de backend le `os.environ` — `detect_backend`,
    `build_backend`, o juri, o alvo remoto do roteamento. Escrever ali e o que
    faz o roteamento funcionar sem tocar em nenhum caminho existente, e e o
    ponto inteiro desta feature.
    """
    import os

    cliente, _ = credencial
    assert os.environ.get("ANTHROPIC_API_KEY") is None

    cliente.post("/api/credentials/anthropic", json={"key": SEGREDO})
    assert os.environ["ANTHROPIC_API_KEY"] == SEGREDO

    from delphi.backends import PROVIDERS

    claude = next(p for p in PROVIDERS if p.name == "anthropic")
    assert claude.key() == SEGREDO, "o provedor nao viu a chave recem-salva"


def test_the_credentials_file_is_not_readable_by_anyone_else(credencial):
    """0600, e criado JA com 0600.

    Criar com o padrao do sistema e ajustar depois deixa uma janela em que o
    arquivo com a chave e legivel por outro usuario da maquina. A janela e curta
    e existe.
    """
    import platform
    import stat

    cliente, credenciais = credencial
    cliente.post("/api/credentials/openai", json={"key": SEGREDO})

    if platform.system() == "Windows":
        # PULA, e o motivo e o proprio limite da plataforma.
        #
        # `chmod` no Windows so mexe no bit de somente-leitura: nao ha modo POSIX
        # para conferir, e o arquivo continua legivel por outros usuarios da
        # maquina. Falhar aqui daria a suite vermelha para todo contribuidor
        # Windows — e o processo deste repositorio exige `uv run pytest` verde
        # antes de commitar, entao o teste impediria a contribuicao em vez de
        # proteger a chave.
        #
        # A garantia que SOBREVIVE em toda plataforma e o arquivo estar FORA do
        # repositorio, e ela tem teste proprio. O limite do Windows esta dito na
        # tela e no README, e nao escondido num skip.
        import pytest

        pytest.skip(
            "chmod no Windows so mexe no bit de somente-leitura; o limite esta "
            "declarado na tela em vez de verificado aqui"
        )

    modo = stat.S_IMODE(credenciais.ARQUIVO.stat().st_mode)
    assert modo == 0o600, f"permissao {oct(modo)}, esperado 0o600"


def test_what_you_saved_in_the_UI_wins_over_a_shell_export(credencial):
    """A REGRA VIROU, e este teste guarda a inversao com o motivo.

    Ela dizia o contrario — "o shell ganha do arquivo" — com este argumento: quem
    exportou fez a escolha mais explicita das duas, e uma sessao de estudo que
    precisa de uma chave especifica nao pode ser trocada em silencio por algo
    salvo semanas atras.

    O argumento importava, e faltava nele o fato central desta plataforma: **ela
    e local e de um usuario so.** "O shell" e "a tela" sao a MESMA pessoa. A regra
    vinha de um mundo em que o ambiente pertence a quem opera o servidor e a
    interface a quem usa; aqui os dois sao a mesma pessoa, rodando os modelos
    dela.

    O efeito era o pior possivel: colar a chave na tela, ver funcionar, reiniciar,
    e a plataforma ignorar a escolha em favor de um `export` esquecido num
    `.zshrc` — sem dizer nada.

    O que a regra antiga protegia de verdade era contra TROCA SILENCIOSA, e isso
    continua: `shadowing` diz que ha um export ativo fora de uso.
    """
    import os

    cliente, credenciais = credencial
    cliente.post("/api/credentials/openai", json={"key": "da-tela"})

    # `os.environ` direto, e NAO `monkeypatch.setenv`.
    #
    # A ordem de teardown morde aqui: `monkeypatch` e montado antes da fixture
    # `credencial` (ela depende dele), entao e desmontado DEPOIS. Ele gravaria
    # como "valor original" o `da-tela` que a linha acima acabou de escrever, e no
    # teardown reporia esse valor por cima da restauracao da fixture — a chave
    # vazava para `test_eval.py` e quebrava quatro testes a dez arquivos de
    # distancia, nenhum deles sobre credencial.
    os.environ["OPENAI_API_KEY"] = "do-shell"
    credenciais.carregar_do_disco()
    assert os.environ["OPENAI_API_KEY"] == "da-tela"

    situacao = {s.provider: s for s in credenciais.situacao()}
    assert situacao["openai"].source == "file"
    assert situacao["openai"].shadowing is True, (
        "a inversao precisa ser visivel: quem exportou tem de ver que a variavel "
        "dele nao esta em uso"
    )


def test_the_shadowed_value_never_crosses_the_api(credencial):
    """O valor sombreado e uma credencial como qualquer outra."""
    import os

    cliente, credenciais = credencial
    cliente.post("/api/credentials/openai", json={"key": "da-tela"})
    os.environ["OPENAI_API_KEY"] = SEGREDO
    credenciais.carregar_do_disco()

    listagem = cliente.get("/api/credentials")
    assert SEGREDO not in listagem.text, "o valor sombreado vazou na listagem"


def test_an_unknown_provider_is_a_404_not_a_500(credencial):
    """Provedor inventado e 404, e a chave nao vaza na mensagem de erro."""
    cliente, _ = credencial
    resp = cliente.post("/api/credentials/inventado", json={"key": SEGREDO})
    assert resp.status_code == 404
    assert SEGREDO not in resp.text


def test_an_empty_key_is_refused(credencial):
    """Chave vazia deixaria a tela dizendo "configurado" para nada."""
    cliente, _ = credencial
    assert cliente.post("/api/credentials/openai", json={"key": ""}).status_code == 422
    assert cliente.post("/api/credentials/openai", json={"key": "   "}).status_code == 422


def test_o_foundry_se_liga_pela_API_com_chave_e_recurso(credencial):
    """Duas coisas num pedido, e nenhuma delas volta.

    O Foundry ja julgava quando a variavel estava exportada. O que faltava era
    ligar sem `export` + reiniciar — que e a regra que esta plataforma abandonou.
    """
    cliente, _ = credencial
    resp = cliente.put(
        "/api/credentials/foundry",
        json={"key": SEGREDO, "resource": "meu-recurso", "model": "sonnet-poc"},
    )
    assert resp.status_code == 200, resp.text
    assert SEGREDO not in resp.text, "a chave voltou na resposta"

    corpo = resp.json()
    assert corpo["configured"] is True
    assert corpo["resource"] == "meu-recurso"
    assert corpo["model"] == "sonnet-poc"

    lido = cliente.get("/api/credentials/foundry")
    assert lido.status_code == 200
    assert SEGREDO not in lido.text


def test_o_foundry_SEM_recurso_e_422_e_nao_grava_meia_configuracao(credencial):
    """So a chave e o pior dos dois estados.

    Com ela gravada e o recurso faltando, `detect_backend` passa a ESCOLHER o
    Foundry — e a falhar em toda chamada. Nao configurar nada e melhor.
    """
    import os

    cliente, _ = credencial
    resp = cliente.put(
        "/api/credentials/foundry", json={"key": SEGREDO, "resource": ""}
    )
    assert resp.status_code == 422
    assert "recurso" in resp.text.lower() or "resource" in resp.text.lower()
    assert os.environ.get("ANTHROPIC_FOUNDRY_API_KEY") != SEGREDO


def test_a_rota_do_foundry_nao_e_engolida_pelo_curinga(credencial):
    """`/foundry` e rota, nao nome de provedor. Mesma armadilha de `/compat`."""
    cliente, _ = credencial
    cliente.put(
        "/api/credentials/foundry",
        json={"key": SEGREDO, "resource": "meu-recurso"},
    )
    resp = cliente.delete("/api/credentials/foundry")
    assert resp.status_code == 200, resp.text
    assert resp.json()["configured"] is False


# ── o catalogo: onde a chave NASCE, e quem pode ser jurado ────────────────


def test_o_catalogo_diz_onde_a_chave_nasce(credencial):
    """Cada provedor vem com a URL do console.

    Sem isto, "configure sua chave" e uma instrucao que nao instrui: a pessoa
    tem de descobrir sozinha que a chave da Gemini nasce no AI Studio e nao no
    Google Cloud, e o caminho errado leva a uma tela de faturamento. O link e a
    diferenca entre uma tela que pede e uma tela que leva.

    O catalogo tambem NAO traz preco nem limite de taxa — eles envelhecem em
    semanas, e estar errado sobre dinheiro e o pior tipo de errado. Ha teste
    disso em `test_provedores.py`; aqui garante-se que a rota nao os inventou.
    """
    cliente, _ = credencial
    resp = cliente.get("/api/credentials/catalog")
    assert resp.status_code == 200

    corpo = resp.json()
    assert corpo["checked_at"], "sem data de conferencia nao se sabe se envelheceu"

    por_nome = {p["provider"]: p for p in corpo["providers"]}
    assert por_nome["gemini"]["console"] == "https://aistudio.google.com/apikey"
    assert por_nome["openrouter"]["base_url"] == "https://openrouter.ai/api/v1"

    bruto = resp.text.lower()
    for proibido in ("price", "preco", "rate_limit", "tokens_per"):
        assert proibido not in bruto, f"o catalogo passou a afirmar {proibido!r}"


def test_agregador_no_catalogo_NAO_pode_ser_jurado(credencial):
    """`can_be_juror: false` no agregador, e o motivo nao e desconfianca.

    A lei do juri exige familias diferentes entre si e diferentes dos
    candidatos: erro correlacionado entre jurados faz o painel de tres virar um
    jurado contado tres vezes, e a concordancia que o relatorio mede sai alta
    por construcao. Num agregador nao se sabe qual provedor atendeu — dois
    "jurados diferentes" podem ser o mesmo peso.

    A tela precisa deste campo para nao oferecer o assento. Deixar a checagem
    para o backend faria a pessoa montar o juri, rodar e receber a recusa
    depois de escolher tudo.
    """
    cliente, _ = credencial
    por_nome = {
        p["provider"]: p for p in cliente.get("/api/credentials/catalog").json()["providers"]
    }

    assert por_nome["openrouter"]["can_be_juror"] is False
    assert por_nome["openrouter"]["family"] is None
    assert por_nome["anthropic"]["can_be_juror"] is True
    # Local pode julgar — a lei e sobre FAMILIA — mas a familia sai do modelo, e
    # nao do nome do provedor. Ollama serve Llama, Qwen, Mistral e o que baixar.
    assert por_nome["ollama"]["can_be_juror"] is False


def test_conectar_pelo_compat_nao_pede_base_url_e_nao_devolve_a_chave(credencial):
    """A pessoa escolhe o provedor e cola a chave. A base URL vem da tabela.

    E o ponto inteiro do slot: hoje conectar o OpenRouter exige saber que a base
    e `https://openrouter.ai/api/v1`, dado que esta no console dele a tres
    cliques, num lugar que quem esta comecando nao sabe procurar.
    """
    import os

    cliente, _ = credencial
    resp = cliente.put(
        "/api/credentials/compat",
        json={"provider": "openrouter", "key": SEGREDO, "model": "llama-3.1-8b:free"},
    )
    assert resp.status_code == 200
    assert SEGREDO not in resp.text, "a chave voltou na resposta do slot compat"

    corpo = resp.json()
    assert corpo["configured"] is True
    assert corpo["base_url"] == "https://openrouter.ai/api/v1"
    assert corpo["label"] == "OpenRouter"
    assert os.environ["JUDGE_API_KEY"] == SEGREDO

    lido = cliente.get("/api/credentials/compat")
    assert lido.status_code == 200
    assert SEGREDO not in lido.text, "a chave voltou na leitura do slot compat"


def test_a_rota_compat_nao_e_engolida_pelo_curinga_de_provedor(credencial):
    """`/compat` e rota, nao nome de provedor.

    `DELETE /api/credentials/{provider}` casaria com `/compat` se fosse
    declarada antes, e o resultado seria um 404 dizendo "provedor desconhecido:
    'compat'" no botao de desconectar — um erro que acusa a pessoa de ter
    escolhido um provedor que ela nunca escolheu.
    """
    cliente, _ = credencial
    cliente.put(
        "/api/credentials/compat",
        json={"provider": "groq", "key": SEGREDO, "model": "llama-3.3-70b"},
    )

    resp = cliente.delete("/api/credentials/compat")
    assert resp.status_code == 200, resp.text
    assert resp.json()["configured"] is False


def test_o_compat_recusa_provedor_de_sdk_proprio_com_422(credencial):
    """A Anthropic nao tem `chat/completions`: nao ha base URL para preencher.

    422 e nao 500, e com o motivo legivel — aceitar gravaria `JUDGE_BASE_URL`
    vazio e o erro apareceria na primeira chamada do lote, falando de variavel
    de ambiente em vez de da escolha feita no formulario.
    """
    cliente, _ = credencial
    resp = cliente.put(
        "/api/credentials/compat",
        json={"provider": "anthropic", "key": SEGREDO, "model": "claude-sonnet-5"},
    )
    assert resp.status_code == 422
    assert "SDK" in resp.json()["detail"]
    assert SEGREDO not in resp.text
