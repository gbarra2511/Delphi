import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from fastapi.testclient import TestClient

import delphi_app.api as api
from delphi_app.api import create_app, event_to_sse
from delphi_app import setup_api
from delphi_app.config import AppConfig, GenerationParams, ModelSpec
from delphi_app.runtime.base import DoneEvent, Timings, TokenEvent, ToolCallEvent
from delphi_app.runtime.ollama import AccelerationReport
from delphi_app.tools.registry import ToolDefinition, ToolRegistry
from tests.fakes import FakeRuntime

MODEL_A = ModelSpec(key="a", label="Sem aug", ollama_name="m-a", gguf_path="/tmp/a.gguf")
MODEL_B = ModelSpec(key="b", label="Com aug", ollama_name="m-b", gguf_path="/tmp/b.gguf")


class ArenaRuntime(FakeRuntime):
    """FakeRuntime + detect_acceleration, exigido pela rota /api/health."""

    async def detect_acceleration(self):
        return AccelerationReport(using_gpu=True)


def _client(runtime=None, scenarios_path: Path | None = None, store_runtime=None):
    cfg = AppConfig(models=[MODEL_A, MODEL_B], params=GenerationParams())
    rt = runtime or ArenaRuntime(scripts={"a": ["Ola"], "b": ["Oi"]})
    app = create_app(
        cfg,
        rt,
        ToolRegistry(),
        scenarios_path or Path("/tmp/nao_existe_arena.json"),
        store_runtime=store_runtime,
    )
    return TestClient(app)


def _catalog_registry() -> ToolRegistry:
    return ToolRegistry(
        _tools={
            "catalog_search": ToolDefinition(
                name="catalog_search",
                description="Search the catalog.",
                parameters={"type": "object", "properties": {}},
                mock_result={},
                requires_catalog=True,
            )
        },
        _enabled={"catalog_search": True},
    )


def _payloads(body: str) -> list[dict]:
    return [json.loads(c[6:]) for c in body.strip().split("\n\n") if c.startswith("data: ")]


def _drain(client: TestClient, payload: dict) -> str:
    with client.stream("POST", "/api/chat", json=payload) as response:
        assert response.status_code == 200
        return "".join(response.iter_text())


def test_second_session_request_gets_catalog_reference_from_first_trace(tmp_path: Path):
    class SearchThenAnswer(ArenaRuntime):
        async def chat_stream(self, spec, messages, params, tools):
            self.calls.append(
                type("Call", (), {"model_key": spec.key, "messages": [dict(m) for m in messages]})()
            )
            if any(message["role"] == "tool" for message in messages):
                yield TokenEvent(model_key=spec.key, text="Encontrei dois.")
            else:
                yield ToolCallEvent(model_key=spec.key, tool_name="catalog_search", arguments={})
            yield DoneEvent(
                model_key=spec.key,
                timings=Timings(
                    ttft_ms=1,
                    prompt_tokens=1,
                    tokens_generated=1,
                    generation_ms=1,
                    total_ms=1,
                ),
            )

    registry = ToolRegistry(
        _tools={
            "catalog_search": ToolDefinition(
                name="catalog_search",
                description="Search.",
                parameters={},
                mock_result={
                    "results": [
                        {"id": "lugarcerto:353363177"},
                        {"id": "lugarcerto:353363179"},
                    ]
                },
                catalog_operation="search",
            )
        },
        _enabled={"catalog_search": True},
    )
    runtime = SearchThenAnswer()
    from delphi_app.store.runtime import StoreRuntime
    from delphi_app.store.settings import StoreSettings

    app = create_app(
        AppConfig(models=[MODEL_A], params=GenerationParams()),
        runtime,
        registry,
        Path("/tmp/nao_existe_arena.json"),
        store_runtime=StoreRuntime(
            StoreSettings(conversations_dir=tmp_path / "conversations")
        ),
    )
    client = TestClient(app)

    first = _payloads(
        _drain(client, {"message": "search", "targets": ["a"], "seed": 1})
    )
    conversation_id = next(p["id"] for p in first if p["type"] == "conversation")
    _drain(
        client,
        {
            "message": "detail the second property",
            "targets": ["a"],
            "conversation_id": conversation_id,
            "seed": 1,
        },
    )

    second_request = runtime.calls[2].messages
    assert "lugarcerto:353363179" in second_request[1]["content"]
    assert all(message["role"] != "tool" for message in second_request[:-1])


def test_event_to_sse_formats_token():
    line = event_to_sse(TokenEvent(model_key="a", text="oi"))
    assert line.startswith("data: ")
    assert line.endswith("\n\n")
    assert json.loads(line[6:].strip()) == {"type": "token", "model": "a", "text": "oi"}


def test_event_to_sse_formats_done_with_timings():
    ev = DoneEvent(
        model_key="b",
        timings=Timings(
            ttft_ms=12.3, prompt_tokens=5, tokens_generated=10, generation_ms=200.0, total_ms=250.0
        ),
    )
    payload = json.loads(event_to_sse(ev)[6:].strip())
    assert payload["type"] == "done"
    assert payload["model"] == "b"
    assert payload["timings"]["tokens_per_second"] == 50.0


def test_event_to_sse_formats_tool_call():
    ev = ToolCallEvent(model_key="a", tool_name="buscar", arguments={"q": "x"})
    payload = json.loads(event_to_sse(ev)[6:].strip())
    assert payload == {
        "type": "tool_call",
        "model": "a",
        "tool": "buscar",
        "arguments": {"q": "x"},
    }


def test_event_to_sse_preserves_tool_call_id_when_present():
    ev = ToolCallEvent(
        model_key="a", tool_name="buscar", arguments={"q": "x"}, call_id="call-1"
    )

    payload = json.loads(event_to_sse(ev)[6:].strip())

    assert payload["call_id"] == "call-1"


def test_event_to_sse_escapes_newlines_safely():
    """Quebra de linha no token nao pode quebrar o frame SSE."""
    line = event_to_sse(TokenEvent(model_key="a", text="linha1\nlinha2"))
    assert line.count("\n\n") == 1
    assert json.loads(line[6:].strip())["text"] == "linha1\nlinha2"


def test_get_models_lists_configured_models():
    resp = _client().get("/api/models")
    assert resp.status_code == 200
    assert [m["key"] for m in resp.json()] == ["a", "b"]
    assert resp.json()[0]["label"] == "Sem aug"


def test_saving_model_seats_applies_them_to_arena_immediately(monkeypatch, tmp_path):
    """O seletor nao pode salvar Phi e deixar a Arena no modelo anterior."""
    monkeypatch.setattr(
        setup_api,
        "inspect_gguf",
        lambda _path: SimpleNamespace(
            error=None, architecture="phi3", quantization="Q4_K_M"
        ),
    )
    models_yaml = tmp_path / "models.yaml"
    app = create_app(
        AppConfig(models=[MODEL_A, MODEL_B], params=GenerationParams()),
        ArenaRuntime(scripts={"a": ["Ola"], "b": ["Oi"]}),
        ToolRegistry(),
        Path("/tmp/nao_existe_arena.json"),
        models_yaml=models_yaml,
    )
    client = TestClient(app)

    resposta = client.put(
        "/api/setup/models",
        json={
            "slots": [
                {
                    "key": "a",
                    "label": "Morada",
                    "ollama_name": "morada-base:latest",
                    "gguf_path": "/tmp/morada.gguf",
                },
                {
                    "key": "b",
                    "label": "Phi",
                    "ollama_name": "phi4-mini:latest",
                    "gguf_path": "/tmp/phi.gguf",
                },
            ]
        },
    )

    assert resposta.status_code == 200
    assert resposta.json()["restart_required"] is False
    assert client.get("/api/models").json() == [
        {"key": "a", "label": "Morada", "ollama_name": "morada-base:latest"},
        {"key": "b", "label": "Phi", "ollama_name": "phi4-mini:latest"},
    ]


def test_get_config_exposes_active_params():
    body = _client().get("/api/config").json()
    assert body["temperature"] == 0.7
    assert body["top_p"] == 0.8
    assert body["top_k"] == 20
    assert body["num_ctx"] == 8192
    assert "system_prompt" in body


def test_put_config_updates_params_for_all_models():
    client = _client()
    assert client.put("/api/config", json={"temperature": 0.2, "system_prompt": "novo"}).status_code == 200
    body = client.get("/api/config").json()
    assert body["temperature"] == 0.2
    assert body["system_prompt"] == "novo"
    assert body["top_p"] == 0.8


def test_put_config_rejects_invalid_values():
    assert _client().put("/api/config", json={"num_ctx": 0}).status_code == 422


def test_chat_streams_sse_for_single_target():
    client = _client()
    with client.stream("POST", "/api/chat", json={"message": "oi", "targets": ["a"]}) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        payloads = _payloads("".join(resp.iter_text()))

    assert {p["model"] for p in payloads} == {"a"}
    assert any(p["type"] == "token" for p in payloads)
    assert payloads[-1]["type"] == "done"


def test_chat_streams_both_targets():
    client = _client()
    with client.stream("POST", "/api/chat", json={"message": "oi", "targets": ["a", "b"]}) as resp:
        payloads = _payloads("".join(resp.iter_text()))

    assert {p["model"] for p in payloads} == {"a", "b"}
    assert len([p for p in payloads if p["type"] == "done"]) == 2


def test_chat_rejects_unknown_target():
    resp = _client().post("/api/chat", json={"message": "oi", "targets": ["z"]})
    assert resp.status_code == 400
    assert "z" in resp.json()["detail"]


def test_chat_rejects_empty_targets():
    assert _client().post("/api/chat", json={"message": "oi", "targets": []}).status_code == 422


def test_chat_uses_provided_seed_for_both():
    rt = ArenaRuntime(scripts={"a": ["x"], "b": ["y"]})
    client = _client(runtime=rt)
    with client.stream(
        "POST", "/api/chat", json={"message": "oi", "targets": ["a", "b"], "seed": 555}
    ) as resp:
        "".join(resp.iter_text())
    assert all(c.params.seed == 555 for c in rt.calls)


def test_health_reports_acceleration():
    body = _client().get("/api/health").json()
    assert body["using_gpu"] is True
    assert body["warning"] is None


def test_health_reports_the_store_and_defaults_to_disk():
    """`store_runtime=None` significa runtime desabilitado, nao "descubra".

    Os testes existentes constroem o app sem armazenamento, e continuam
    valendo — sem isto, cada um deles passaria a precisar de um Postgres.
    """
    bloco = _client().get("/api/health").json()["store"]
    assert bloco["state"] == "filesystem"
    assert bloco["current_version"] is None


def test_health_never_leaks_the_database_address():
    """`SUP-001`. `/api/health` e diagnostico de leitura ampla.

    Estado e versoes, e nada de endereco — nem mascarado. Quem precisa saber
    QUAL banco esta ligado e o operador, e ele le `/api/store`.
    """
    from delphi_app.store.runtime import StoreRuntime
    from delphi_app.store.settings import StoreSettings

    settings = StoreSettings.from_env(
        {"DELPHI_DATABASE_URL": "postgresql://gustavo:s3cr3t@umhost:5432/umbanco"}
    )
    app = create_app(
        AppConfig(models=[MODEL_A], params=GenerationParams()),
        ArenaRuntime(scripts={"a": ["Ola"]}),
        ToolRegistry(),
        Path("/tmp/nao_existe_arena.json"),
        store_runtime=StoreRuntime(settings),
    )
    # Sem `with`: o `lifespan` tentaria conectar. Aqui interessa o SHAPE da
    # resposta, e o estado inicial ja serve para provar o que ela nao carrega.
    bruto = TestClient(app).get("/api/health").text
    for segredo in ("s3cr3t", "gustavo", "umhost", "umbanco"):
        assert segredo not in bruto, f"{segredo} vazou em /api/health"


def test_get_tools_lists_registry():
    body = _client().get("/api/tools").json()
    assert "searchPlans" in {t["name"] for t in body}
    assert all("enabled" in t for t in body)


def test_toggle_tool():
    client = _client()
    assert client.post("/api/tools/searchPlans/toggle", json={"enabled": False}).status_code == 200
    assert "searchPlans" not in {t["name"] for t in client.get("/api/tools").json()}


def test_tools_omit_catalog_definitions_without_a_ready_store(tmp_path: Path):
    app = create_app(
        AppConfig(models=[MODEL_A], params=GenerationParams()),
        ArenaRuntime(scripts={"a": ["Ola"]}),
        _catalog_registry(),
        tmp_path / "scenarios.json",
    )

    assert TestClient(app).get("/api/tools").json() == []


def test_tools_include_catalog_definitions_after_store_lifespan_starts(tmp_path: Path):
    class ReadyStore:
        def __init__(self):
            self.started = False
            self.stopped = False
            self._database = object()

        async def start(self):
            self.started = True

        def database(self):
            assert self.started, "The catalog must only be composed after start()."
            return self._database

        async def stop(self):
            self.stopped = True

    store_runtime = ReadyStore()
    app = create_app(
        AppConfig(models=[MODEL_A], params=GenerationParams()),
        ArenaRuntime(scripts={"a": ["Ola"]}),
        _catalog_registry(),
        tmp_path / "scenarios.json",
        store_runtime=store_runtime,
    )

    with TestClient(app) as client:
        body = client.get("/api/tools").json()
        assert [tool["name"] for tool in body] == ["catalog_search"]

    assert store_runtime.stopped is True


def test_lifespan_composes_search_and_detail_catalog_operations(tmp_path: Path, monkeypatch):
    """A ready database must compose both operations without making either a startup dependency."""
    class ReadyStore:
        async def start(self):
            return None

        def database(self):
            return object()

        async def stop(self):
            return None

    constructed: list[dict] = []

    class RecordingRouter:
        def __init__(self, _registry, **kwargs):
            constructed.append(kwargs)

    monkeypatch.setattr(api, "ToolExecutionRouter", RecordingRouter)
    app = create_app(
        AppConfig(models=[MODEL_A], params=GenerationParams()),
        ArenaRuntime(scripts={"a": ["Ola"]}),
        _catalog_registry(),
        tmp_path / "scenarios.json",
        store_runtime=ReadyStore(),
    )

    with TestClient(app):
        pass

    assert set(constructed[-1]["catalog_executors"]) == {"search", "details"}


def test_tool_changes_from_the_ui_are_persisted(tmp_path):
    tools_path = tmp_path / "tools.json"
    app = create_app(
        AppConfig(models=[MODEL_A], params=GenerationParams()),
        ArenaRuntime(scripts={"a": ["Ola"]}),
        ToolRegistry(),
        Path("/tmp/nao_existe_arena.json"),
        tools_path=tools_path,
    )
    client = TestClient(app)

    assert client.post(
        "/api/tools/searchPlans/toggle", json={"enabled": False}
    ).status_code == 200
    assert tools_path.is_file()

    recarregado = ToolRegistry.load(tools_path)
    assert recarregado.is_enabled("searchPlans") is False


def test_toggle_unknown_tool_returns_404():
    assert _client().post("/api/tools/fantasma/toggle", json={"enabled": True}).status_code == 404


def test_upsert_tool():
    client = _client()
    resp = client.put(
        "/api/tools/minha_tool",
        json={
            "description": "faz algo",
            "parameters": {"type": "object", "properties": {}},
            "mock_result": {"ok": True},
        },
    )
    assert resp.status_code == 200
    assert "minha_tool" in {t["name"] for t in client.get("/api/tools").json()}


def test_delete_tool():
    client = _client()
    client.delete("/api/tools/searchPlans")
    assert "searchPlans" not in {t["name"] for t in client.get("/api/tools").json()}


def test_get_scenarios_returns_examples(tmp_path: Path):
    path = tmp_path / "s.json"
    path.write_text(
        json.dumps([{"id": "x", "title": "Titulo", "message": "msg", "history": []}]),
        encoding="utf-8",
    )
    assert _client(scenarios_path=path).get("/api/scenarios").json()[0]["title"] == "Titulo"


def test_index_page_is_served():
    resp = _client().get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert '<div id="root"></div>' in resp.text
    assert "swagger-ui" not in resp.text


def test_product_docs_are_not_hijacked_by_swagger():
    """`/docs` e uma tela React; a documentacao da API mora em `/api/docs`."""
    client = _client()

    produto = client.get("/docs")
    assert produto.status_code == 200
    assert '<div id="root"></div>' in produto.text
    assert "swagger-ui" not in produto.text

    api = client.get("/api/docs")
    assert api.status_code == 200
    assert "swagger-ui" in api.text


def test_get_config_exposes_seed():
    """A seed e parametro de configuracao, nao so do request (spec §7)."""
    body = _client().get("/api/config").json()
    assert "seed" in body
    assert body["seed"] is None  # ausente = aleatoria por turno


def test_put_config_fixes_seed():
    client = _client()
    body = client.put("/api/config", json={"seed": 1234}).json()
    assert body["seed"] == 1234
    assert client.get("/api/config").json()["seed"] == 1234


def test_put_config_seed_null_restores_random():
    """
    O caso que o filtro ingenuo de `None` quebrava.

    `{"seed": null}` significa "volte a sortear a cada turno" — e nao "campo
    ausente". Sem `exclude_unset` no `put_config`, o null era descartado junto
    com os campos que o cliente nao mandou, e nao havia como desfixar a seed
    pela interface depois de fixa-la.
    """
    client = _client()
    client.put("/api/config", json={"seed": 99})
    assert client.get("/api/config").json()["seed"] == 99

    client.put("/api/config", json={"seed": None})
    assert client.get("/api/config").json()["seed"] is None


def test_put_config_omitting_seed_keeps_it():
    """Patch parcial nao pode zerar a seed sem querer."""
    client = _client()
    client.put("/api/config", json={"seed": 7})
    client.put("/api/config", json={"temperature": 0.3})
    body = client.get("/api/config").json()
    assert body["seed"] == 7
    assert body["temperature"] == 0.3


# ── fallback de SPA ──────────────────────────────────────────────────────
#
# O frontend usa rotas de verdade (`/runs/<id>`), e quem resolve rota e o
# cliente — que so existe depois que o `index.html` carrega. Sem o curinga,
# colar uma URL dessas na barra de endereco daria 404 do FastAPI.


def test_an_unknown_api_route_is_still_a_404():
    """O curinga nao pode engolir `/api`.

    Devolver `index.html` com status 200 faria o cliente tentar parsear HTML
    como JSON, e o erro apontaria para o lugar errado.
    """
    resposta = _client().get("/api/rota-que-nao-existe")
    assert resposta.status_code == 404
    assert "text/html" not in resposta.headers.get("content-type", "")


def test_a_client_route_falls_back_to_the_bundle_or_says_how_to_build_it():
    """Sem `dist/`, a resposta ENSINA a compilar em vez de dar 404 mudo.

    O modo de falha que isto substitui era pior que um erro: com o bundle
    ausente o servidor caia num frontend antigo em `web/` e subia a aplicacao
    errada sem avisar.
    """
    resposta = _client().get("/runs/2026-08-24T14-03-11--exemplo")
    assert resposta.status_code in (200, 503)
    if resposta.status_code == 503:
        assert "npm" in resposta.json()["detail"]


# ── provedores do juiz ───────────────────────────────────────────────────


def test_the_judge_route_lists_every_provider():
    """A tela precisa poder dizer o que falta exportar para usar cada um.

    O endereco era `/api/eval/battery`, que devolvia isto num campo `judge` ao
    lado da lista de casos do Bench. As duas coisas nunca tiveram relacao: o
    Bench saiu, e a metade do juiz virou `/api/aptitude/judge` — mesmo contrato,
    endereco novo, e um consumidor a menos carregando a bateria inteira para ler
    seis campos dela.
    """
    corpo = _client().get("/api/aptitude/judge").json()
    nomes = [p["name"] for p in corpo["providers"]]
    assert nomes == ["anthropic", "openai", "gemini"]
    for p in corpo["providers"]:
        assert set(p) == {
            "name", "label", "family", "configured",
            "key_env", "model_env", "default_model", "selected",
        }


#: Toda rota que consulta provedor remoto. A lista existe porque o teste abaixo
#: cobria UMA delas enquanto o nome prometia "a API" inteira — e as tres chamam
#: `detect_backend`/`build_backend`, entao qualquer uma pode crescer um campo de
#: diagnostico com a chave dentro.
ROTAS_QUE_VEEM_CREDENCIAL = [
    "/api/aptitude/judge",
    "/api/relay/status",
    "/api/setup/status",
]


@pytest.mark.parametrize("rota", ROTAS_QUE_VEEM_CREDENCIAL)
def test_no_credential_ever_crosses_the_api(monkeypatch, rota):
    """Chave de API nao passa pela interface (spec §5).

    O que a rota devolve e o NOME da variavel e um booleano — nunca o valor.
    Sem este teste, acrescentar um campo de diagnostico com a chave dentro
    passaria numa revisao distraida.

    Parametrizado em tres rotas depois de uma auditoria notar que ele varria uma
    so: o nome afirmava uma propriedade da API e verificava um endpoint. Nao
    havia vazamento nas outras duas — mas a garantia era menor do que o nome
    dizia, e e o nome que faz alguem confiar.
    """
    segredo = "sk-NUNCA-DEVE-APARECER-NA-RESPOSTA"
    monkeypatch.setenv("OPENAI_API_KEY", segredo)
    monkeypatch.setenv("GEMINI_API_KEY", segredo + "-2")
    monkeypatch.setenv("ANTHROPIC_API_KEY", segredo + "-3")
    bruto = _client().get(rota).text
    assert segredo not in bruto


def test_a_configured_provider_is_reported_as_configured(monkeypatch):
    for nome in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "JUDGE_PROVIDER",
                 "JUDGE_BASE_URL", "JUDGE_API_KEY", "JUDGE_MODEL", "GEMINI_API_KEY",
                 "GOOGLE_API_KEY"):
        monkeypatch.delenv(nome, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-teste")

    juiz = _client().get("/api/aptitude/judge").json()
    por_nome = {p["name"]: p for p in juiz["providers"]}
    assert por_nome["openai"]["configured"] is True
    assert por_nome["openai"]["selected"] is True
    assert por_nome["gemini"]["configured"] is False
    assert juiz["available"] is True
