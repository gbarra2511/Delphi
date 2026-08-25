"""API HTTP + SSE. A UI nunca fala direto com o Ollama."""

from __future__ import annotations

import json
import random
from dataclasses import replace
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from delphi_app.config import AppConfig
from delphi_app.orchestrator import Orchestrator
from delphi_app.runtime.base import (
    DoneEvent,
    ErrorEvent,
    StreamEvent,
    TokenEvent,
    ToolCallEvent,
    ToolResultEvent,
)
from delphi_app.scenarios import load_scenarios
from delphi.battery import load_battery
from delphi.backends import PROVIDERS, detect_backend
from delphi_app.eval.judge import JudgeCache, render_payload
from delphi_app.eval.runner import DEFAULT_SEED, run_battery
from delphi_app.sessions import SessionStore
from delphi_app.annotation_api import create_annotation_router
from delphi_app.runs_api import create_runs_router
from delphi_app.setup_api import create_profiles_router, create_setup_router
from delphi_app.tools.registry import ToolDefinition, ToolRegistry

_ROOT = Path(__file__).resolve().parent.parent.parent

#: O bundle compilado do frontend, e so ele.
#:
#: Havia um segundo frontend em `web/` — a versao vanilla da v1 — e este modulo
#: caia nele quando `frontend/dist/index.html` nao existia. O fallback era uma
#: armadilha: com o bundle desatualizado ou ausente, o servidor subia a
#: aplicacao ERRADA sem avisar, e o sintoma era "minha mudanca nao apareceu".
#: Falhar dizendo `rode npm run build` custa um minuto; depurar isso custa uma
#: tarde.
WEB_DIR = _ROOT / "frontend" / "dist"


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    targets: list[str] = Field(min_length=1)
    history: list[dict] = Field(default_factory=list)
    seed: int | None = None
    session_id: str | None = None


class ConfigUpdate(BaseModel):
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    top_p: float | None = Field(default=None, gt=0.0, le=1.0)
    top_k: int | None = Field(default=None, ge=0)
    num_ctx: int | None = Field(default=None, gt=0)
    system_prompt: str | None = None
    # `seed` e o unico campo que aceita `null` como VALOR (= aleatoria por
    # turno), entao ele nao pode ser filtrado junto com os ausentes. Ver
    # `put_config`.
    seed: int | None = Field(default=None, ge=0)


class EvalRunRequest(BaseModel):
    """`use_judge` desligado por padrao: e ele que autoriza a saida de dados."""

    use_judge: bool = False
    seed: int | None = None


class ToggleRequest(BaseModel):
    enabled: bool


class ToolUpsert(BaseModel):
    description: str
    parameters: dict = Field(default_factory=dict)
    mock_result: dict = Field(default_factory=dict)


def event_to_sse(event: StreamEvent) -> str:
    """Serializa um evento como frame SSE. JSON garante escape de quebras."""
    if isinstance(event, TokenEvent):
        payload = {"type": "token", "model": event.model_key, "text": event.text}
    elif isinstance(event, ToolCallEvent):
        payload = {
            "type": "tool_call",
            "model": event.model_key,
            "tool": event.tool_name,
            "arguments": event.arguments,
        }
    elif isinstance(event, ToolResultEvent):
        payload = {
            "type": "tool_result",
            "model": event.model_key,
            "tool": event.tool_name,
            "result": event.result,
        }
    elif isinstance(event, DoneEvent):
        payload = {"type": "done", "model": event.model_key, "timings": event.timings.to_dict()}
    elif isinstance(event, ErrorEvent):
        payload = {"type": "error", "model": event.model_key, "message": event.message}
    else:
        payload = {"type": "unknown"}

    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def create_app(
    config: AppConfig,
    runtime,
    registry: ToolRegistry,
    scenarios_path: Path,
    sessions_dir: Path = Path("sessions"),
    battery_path: Path = Path("battery/example.json"),
    judge_cache_path: Path = Path(".judge-cache.json"),
    runs_dir: Path = Path("runs"),
    models_yaml: Path = Path("models.yaml"),
    annotators: list[str] | None = None,
) -> FastAPI:
    app = FastAPI(title="Delphi")
    state = {"config": config}
    store = SessionStore(sessions_dir)

    # Rotas de anotacao em router proprio: a garantia que importa la e o que a
    # resposta NAO carrega, e concentrar isso num arquivo pequeno torna a
    # garantia auditavel de relance.
    #
    # `annotators` aberto por padrao: o nome digitado na tela define a fila, e
    # travar a lista aqui obrigaria a reiniciar o servidor para acrescentar
    # alguem. A protecao que importa e o cegamento, nao a autenticacao — isto
    # roda em localhost.
    app.include_router(
        create_annotation_router(
            runs_dir, annotators=annotators or ["*"], allow_any_annotator=annotators is None
        )
    )

    # Leitura do artefato de run. Router proprio pela mesma razao do anterior:
    # a propriedade a preservar e o que NAO sai (nada de `data/` alem de
    # contagem), e ela fica auditavel num arquivo pequeno.
    app.include_router(create_runs_router(runs_dir))

    # Configuracao. Unico router que escreve fora de `runs/` — grava
    # `models.yaml` —, e a excecao esta limitada a esse arquivo. Sobe SEMPRE,
    # inclusive quando nao ha modelo nenhum: e a tela que resolve exatamente
    # esse estado.
    app.include_router(create_setup_router(models_yaml, runtime))

    # Perfis de estudo, somente leitura. A tela de nova rodada precisa deles
    # para montar o comando; o CONTEUDO dos casos nunca sai.
    app.include_router(create_profiles_router(_ROOT / "profiles"))

    def orchestrator() -> Orchestrator:
        return Orchestrator(runtime, state["config"], registry)

    @app.get("/api/models")
    def get_models() -> list[dict]:
        return [
            {"key": m.key, "label": m.label, "ollama_name": m.ollama_name}
            for m in state["config"].models
        ]

    @app.get("/api/config")
    def get_config() -> dict:
        p = state["config"].params
        return {
            "temperature": p.temperature,
            "top_p": p.top_p,
            "top_k": p.top_k,
            "num_ctx": p.num_ctx,
            "system_prompt": p.system_prompt,
            "seed": p.seed,
        }

    @app.put("/api/config")
    def put_config(update: ConfigUpdate) -> dict:
        """Aplica aos DOIS modelos. Paridade e o padrao."""
        # `exclude_unset` distingue "nao mandou o campo" de "mandou null".
        # Sem isso nao ha como voltar a seed para aleatoria depois de fixa-la:
        # o `null` seria descartado junto com os campos ausentes.
        sent = update.model_dump(exclude_unset=True)
        changes = {k: v for k, v in sent.items() if v is not None or k == "seed"}
        try:
            new_params = replace(state["config"].params, **changes)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        state["config"] = AppConfig(models=state["config"].models, params=new_params)
        return get_config()

    @app.get("/api/health")
    async def health() -> dict:
        report = await runtime.detect_acceleration()
        return {"using_gpu": report.using_gpu, "warning": report.warning}

    @app.post("/api/chat")
    async def chat(req: ChatRequest) -> StreamingResponse:
        known = {m.key for m in state["config"].models}
        unknown = [t for t in req.targets if t not in known]
        if unknown:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Modelo(s) desconhecido(s): {', '.join(unknown)}. "
                    f"Disponiveis: {', '.join(sorted(known))}"
                ),
            )

        # Precedencia: seed do request > seed fixada na Orquestracao >
        # aleatoria por turno. A seed fixa e o que torna executavel o
        # procedimento do R8 (modo single, mesma seed, com repeticao).
        fixed = state["config"].params.seed
        if req.seed is not None:
            seed = req.seed
        elif fixed is not None:
            seed = fixed
        else:
            seed = random.randint(1, 2**31 - 1)

        async def stream() -> AsyncIterator[str]:
            texts: dict[str, str] = {}
            traces: dict[str, list] = {}
            timings: dict[str, dict] = {}
            pending_args: dict[tuple[str, str], dict] = {}

            async for event in orchestrator().run_turn(
                req.message, req.targets, req.history, seed
            ):
                if isinstance(event, TokenEvent):
                    texts[event.model_key] = texts.get(event.model_key, "") + event.text
                elif isinstance(event, ToolCallEvent):
                    pending_args[(event.model_key, event.tool_name)] = event.arguments
                elif isinstance(event, ToolResultEvent):
                    traces.setdefault(event.model_key, []).append(
                        {
                            "tool": event.tool_name,
                            "arguments": pending_args.get(
                                (event.model_key, event.tool_name), {}
                            ),
                            "result": event.result,
                        }
                    )
                elif isinstance(event, DoneEvent):
                    timings[event.model_key] = event.timings.to_dict()

                yield event_to_sse(event)

            if req.session_id:
                store.append_turn(
                    req.session_id,
                    {
                        "message": req.message,
                        "targets": req.targets,
                        "seed": seed,
                        "responses": {
                            key: {
                                "text": texts.get(key, ""),
                                "timings": timings.get(key, {}),
                                "tool_trace": traces.get(key, []),
                            }
                            for key in req.targets
                        },
                    },
                )

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/tools")
    def get_tools() -> list[dict]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "parameters": t.parameters,
                "mock_result": t.mock_result,
                "enabled": registry.is_enabled(t.name),
            }
            for t in registry.list()
        ]

    @app.put("/api/tools/{name}")
    def upsert_tool(name: str, body: ToolUpsert) -> dict:
        registry.upsert(
            ToolDefinition(
                name=name,
                description=body.description,
                parameters=body.parameters,
                mock_result=body.mock_result,
            )
        )
        return {"status": "ok", "name": name}

    @app.delete("/api/tools/{name}")
    def delete_tool(name: str) -> dict:
        registry.delete(name)
        return {"status": "ok"}

    @app.post("/api/tools/{name}/toggle")
    def toggle_tool(name: str, body: ToggleRequest) -> dict:
        try:
            registry.set_enabled(name, body.enabled)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"status": "ok", "enabled": body.enabled}

    @app.get("/api/scenarios")
    def get_scenarios() -> list[dict]:
        return [s.to_dict() for s in load_scenarios(scenarios_path)]

    @app.get("/api/eval/battery")
    def get_battery() -> dict:
        """
        A bateria e o estado do juiz.

        `judge_available` distingue as duas razoes de o juiz nao poder rodar —
        falta de credencial e falta de pacote — porque a acao do usuario e
        diferente em cada caso.
        """
        cases = load_battery(battery_path)
        info = detect_backend()
        return {
            "cases": [c.to_dict() for c in cases],
            "seed": DEFAULT_SEED,
            "judge": {
                "model": info.model,
                "available": info.backend is not None,
                "provider": info.provider,
                "provider_label": info.label,
                "reason": info.reason,
                # Quais provedores tem credencial, e o que cada um exigiria.
                #
                # NENHUMA credencial atravessa isto — so o nome da variavel e um
                # booleano. A tela precisa poder dizer "OpenAI tambem esta
                # configurado" e "para usar Gemini, exporte GEMINI_API_KEY" sem
                # que a chave passe pela interface, que e a regra do §5.
                "providers": [
                    {
                        "name": p.name,
                        "label": p.label,
                        "family": p.family,
                        "configured": p.key() is not None,
                        "key_env": p.key_envs[0],
                        "model_env": p.model_env,
                        "default_model": p.default_model,
                        "selected": p.name == info.provider,
                    }
                    for p in PROVIDERS
                ],
            },
        }

    @app.post("/api/eval/preview-judge")
    def preview_judge() -> dict:
        """
        O que sairia da maquina, sem enviar nada.

        A fronteira de saida de dados precisa ser inspecionavel antes de ser
        cruzada — com respostas de exemplo, para mostrar a FORMA do payload.
        """
        cases = [c for c in load_battery(battery_path) if c.axis == "conversational"]
        if not cases:
            return {"payload": None, "note": "Nenhum caso conversacional na bateria."}
        caso = cases[0]
        payload = render_payload(
            caso.title, caso.message,
            "<resposta do modelo A>", "<resposta do modelo B>",
            caso.expect.criteria,
        )
        info = detect_backend()
        return {
            "payload": payload.to_dict(),
            "case_id": caso.id,
            "model": info.model,
            "provider_label": info.label,
        }

    @app.post("/api/eval/run")
    async def run_eval(req: EvalRunRequest) -> StreamingResponse:
        cases = load_battery(battery_path)
        if not cases:
            raise HTTPException(status_code=400, detail="Bateria vazia.")

        cache = JudgeCache(judge_cache_path)

        async def stream() -> AsyncIterator[str]:
            async for event in run_battery(
                orchestrator(),
                state["config"],
                cases,
                use_judge=req.use_judge,
                judge_cache=cache,
                seed=req.seed if req.seed is not None else DEFAULT_SEED,
            ):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    if WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

    # Fallback de SPA. O frontend usa rotas de verdade (`/runs/<id>`), e sem
    # isto colar uma URL dessas na barra de endereco daria 404 do FastAPI: o
    # roteamento acontece no cliente, e o cliente so existe depois que o
    # `index.html` carrega.
    #
    # Registrado por ULTIMO de proposito. As rotas de `/api` ja estao no app
    # neste ponto, e o FastAPI resolve na ordem de registro — o curinga so
    # captura o que ninguem mais quis.
    @app.get("/{caminho:path}")
    def spa(caminho: str) -> FileResponse:
        # `/api` desconhecido continua 404. Sem esta guarda, um endpoint
        # digitado errado devolveria `index.html` com status 200, e o cliente
        # falharia ao parsear HTML como JSON — erro que aponta para o lugar
        # errado e custa meia hora.
        if caminho.startswith("api/"):
            raise HTTPException(404, f"Rota inexistente: /{caminho}")

        indice = WEB_DIR / "index.html"
        if not indice.exists():
            raise HTTPException(
                503,
                "O bundle do frontend nao esta compilado. "
                "Rode `npm --prefix frontend install && npm --prefix frontend run build`.",
            )
        return FileResponse(indice)

    return app
