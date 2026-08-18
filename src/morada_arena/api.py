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

from morada_arena.config import AppConfig
from morada_arena.orchestrator import Orchestrator
from morada_arena.runtime.base import (
    DoneEvent,
    ErrorEvent,
    StreamEvent,
    TokenEvent,
    ToolCallEvent,
    ToolResultEvent,
)
from morada_arena.scenarios import load_scenarios
from morada_arena.sessions import SessionStore
from morada_arena.tools.registry import ToolDefinition, ToolRegistry

_ROOT = Path(__file__).resolve().parent.parent.parent

# Prefere o bundle React compilado; cai no frontend vanilla se ele nao existir.
_REACT_DIST = _ROOT / "frontend" / "dist"
WEB_DIR = _REACT_DIST if (_REACT_DIST / "index.html").exists() else _ROOT / "web"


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
) -> FastAPI:
    app = FastAPI(title="Morada Arena")
    state = {"config": config}
    store = SessionStore(sessions_dir)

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
        }

    @app.put("/api/config")
    def put_config(update: ConfigUpdate) -> dict:
        """Aplica aos DOIS modelos. Paridade e o padrao."""
        changes = {k: v for k, v in update.model_dump().items() if v is not None}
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

        seed = req.seed if req.seed is not None else random.randint(1, 2**31 - 1)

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

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    if WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

    return app
