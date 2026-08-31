"""API HTTP + SSE. A UI nunca fala direto com o Ollama."""

from __future__ import annotations

import json
import logging
import random
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from delphi_app.config import AppConfig
from delphi_app.conversation_context import ConversationContextPolicy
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
from delphi_app import credenciais
from delphi_app.credenciais_api import create_credentials_router
from delphi.profile import RUBRIC_FILE
from delphi_app.hub_api import create_hub_router
from delphi_app.jury_api import create_jury_router
from delphi_app.study_api import create_study_router
from delphi_app.annotation_api import create_annotation_router
from delphi_app.runs_api import create_runs_router
from delphi_app.setup_api import create_profiles_router, create_setup_router
from delphi_app.store.api import create_store_router
from delphi_app.store.assets.api import create_assets_router
from delphi_app.store.conversations.api import create_conversations_router
from delphi_app.tools.execution import ToolExecutionRouter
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
LOGGER = logging.getLogger(__name__)


class MensagemDoHistorico(BaseModel):
    """Uma volta da conversa.

    Existe porque `build_messages` fazia `m["role"]` num dicionario cru, e um
    historico com a chave errada levantava `KeyError` DENTRO do gerador do
    stream: a resposta abria com 200, os tokens nunca vinham, e o cliente
    recebia um stream truncado sem evento de erro. Falhar na entrada com 422 e
    a mesma recusa, no lugar onde ela pode ser lida.
    """

    role: str = Field(min_length=1)
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    targets: list[str] = Field(min_length=1)
    history: list[MensagemDoHistorico] = Field(default_factory=list)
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


class RelayRequest(BaseModel):
    """Um turno do roteador.

    `history` traz o que foi ENTREGUE em cada turno anterior — local quando
    ficou, remoto quando escalou. Nao ha campo separado para "o que o local
    respondeu e nao foi usado": o historico e o real, e guardar o descartado
    junto convidaria a manda-lo por engano.
    """

    message: str
    history: list[MensagemDoHistorico] = Field(default_factory=list)
    threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    #: `depois` mede a resposta local; `antes` preve pela mensagem e gera UMA
    #: vez. Ver `delphi/routing/live.py:MOMENTOS`.
    moment: str = Field(default="depois", pattern="^(antes|depois)$")
    local: str | None = None
    seed: int | None = Field(default=None, ge=0)


class ToggleRequest(BaseModel):
    enabled: bool


class ToolUpsert(BaseModel):
    description: str
    parameters: dict = Field(default_factory=dict)
    mock_result: dict = Field(default_factory=dict)


def _historico(mensagens: list["MensagemDoHistorico"]) -> list[dict]:
    """De modelo validado para o dicionario que o orquestrador espera.

    A validacao acontece na borda; o interior continua falando dicionario, que e
    o que `build_messages` e os payloads do relay consomem. Trocar isso por
    modelo la dentro espalharia pydantic por codigo que nao precisa dele.
    """
    return [{"role": m.role, "content": m.content} for m in mensagens]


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
    profile_path: Path = Path("profiles/delphi"),
    annotators: list[str] | None = None,
    store_runtime=None,
) -> FastAPI:
    # `store_runtime=None` significa runtime explicitamente desabilitado, e nao
    # "leia o ambiente e descubra". `create_app` e sincrona e nao le ambiente
    # nem abre conexao: quem injeta e `serve()`, e e o `lifespan` que abre o
    # pool. Sem isso, os testes que constroem o app teriam de ter um Postgres.
    tool_state = {"router": ToolExecutionRouter(registry)}

    def catalog_ready() -> bool:
        """Whether the optional PostgreSQL catalog is ready for this request."""
        return store_runtime is not None and store_runtime.database() is not None

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        # Recria sem executor a cada ciclo: se uma inicializacao posterior do
        # banco falhar, nao pode restar um repositorio ligado ao pool anterior.
        tool_state["router"] = ToolExecutionRouter(registry)
        if store_runtime is not None:
            await store_runtime.start()
            database = store_runtime.database()
            if database is not None:
                from delphi_app.store.catalog.postgres import PgCatalogRepository
                from delphi_app.tools.get_property_details import GetPropertyDetailsExecutor
                from delphi_app.tools.search_properties import SearchPropertiesExecutor

                repository = PgCatalogRepository(database)
                tool_state["router"] = ToolExecutionRouter(
                    registry,
                    catalog_executors={
                        "search": SearchPropertiesExecutor(repository),
                        "details": GetPropertyDetailsExecutor(repository),
                    },
                )
        try:
            yield
        finally:
            if store_runtime is not None:
                await store_runtime.stop()

    app = FastAPI(title="Delphi", lifespan=lifespan)
    app.state.store_runtime = store_runtime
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

    # Credencial de provedor. A chave ENTRA por aqui e nunca sai — ver a nota do
    # modulo `credenciais`. O que estava salvo em `~/.delphi/credentials.json` e
    # aplicado agora, no boot, e variavel que ja existe no ambiente nao e
    # sobrescrita: quem exportou no shell fez a escolha mais explicita das duas.
    credenciais.carregar_do_disco()
    app.include_router(create_credentials_router())

    # Busca no Hugging Face. SOMENTE LEITURA: quem baixa e
    # `POST /api/setup/pull`, que ja existia e ja transmite progresso — o hub
    # so descobre o nome que aquela rota vai receber. Uma rota que fizesse os
    # dois duplicaria o streaming, a retomada e o tratamento de erro do Ollama.
    app.include_router(create_hub_router())

    # O JURI AO VIVO. Um par, N jurados, os vereditos chegando um a um.
    #
    # Nao e um segundo juiz: a rota delega prompt, swap e agregacao para
    # `delphi.protocols` — o MESMO codigo do lote. Um prompt proprio ali mediria
    # outra coisa, e o numero da sala deixaria de ter relacao com o do relatorio.
    app.include_router(create_jury_router(profile_path / RUBRIC_FILE))

    # O LANCADOR do estudo. Nao e um segundo pipeline: ele monta o comando a
    # partir do perfil REAL e repassa a saida do CLI, que continua sendo a unica
    # implementacao. O perfil vem por NOME e e resolvido contra o disco — ver a
    # nota de `study_api`, porque esta e a rota que dispara processo.
    app.include_router(create_study_router(_ROOT / "profiles"))

    # Armazenamento: conversas, ativos e a superficie do operador. Os tres
    # recebem o `StoreRuntime` e nunca o pool — e o que faz cada rota nao saber
    # qual backend a atende (`DB-BACK-003`).
    #
    # Montados mesmo com `store_runtime=None`: nesse caso eles respondem o estado
    # `disabled` de forma explicita. Nao montar deixaria a tela levando 404, que
    # e indistinguivel de "esta versao nao tem essa tela".
    app.include_router(create_conversations_router(store_runtime))
    app.include_router(create_assets_router(store_runtime))
    app.include_router(create_store_router(store_runtime))

    def orchestrator() -> Orchestrator:
        return Orchestrator(
            runtime,
            state["config"],
            registry,
            router=tool_state["router"],
            catalog_ready=catalog_ready,
        )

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
        # O bloco `store` traz estado e versoes, e NUNCA host, usuario, senha ou
        # nome do banco — nem a URL mascarada. `/api/health` e diagnostico de
        # leitura ampla; quem precisa saber QUAL banco esta ligado e o operador,
        # e a superficie dele e a tela de Armazenamento.
        if store_runtime is not None:
            store_bloco = store_runtime.status.para_health()
        else:
            store_bloco = {
                "state": "filesystem",
                "reason": None,
                "current_version": None,
                "latest_version": None,
            }
        return {
            "using_gpu": report.using_gpu,
            "warning": report.warning,
            "store": store_bloco,
        }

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

        policy = ConversationContextPolicy()
        previous_snapshot = store.load_context(req.session_id) if req.session_id else None
        compiled_context = policy.compile(previous_snapshot, _historico(req.history))
        canonical_target = req.targets[0]

        async def stream() -> AsyncIterator[str]:
            texts: dict[str, str] = {}
            traces: dict[str, list] = {}
            timings: dict[str, dict] = {}
            pending_args: dict[tuple[str, str], dict] = {}

            async for event in orchestrator().run_turn(
                req.message,
                req.targets,
                compiled_context.history,
                seed,
                catalog_context=compiled_context.catalog_context,
            ):
                if isinstance(event, TokenEvent):
                    texts[event.model_key] = texts.get(event.model_key, "") + event.text
                elif isinstance(event, ToolCallEvent):
                    pending_args[(event.model_key, event.tool_name)] = event.arguments
                elif isinstance(event, ToolResultEvent):
                    try:
                        catalog_operation = registry.get(event.tool_name).catalog_operation
                    except KeyError:
                        catalog_operation = None
                    traces.setdefault(event.model_key, []).append(
                        {
                            "tool": event.tool_name,
                            "arguments": pending_args.get(
                                (event.model_key, event.tool_name), {}
                            ),
                            "result": event.result,
                            "catalog_operation": catalog_operation,
                        }
                    )
                elif isinstance(event, DoneEvent):
                    timings[event.model_key] = event.timings.to_dict()

                yield event_to_sse(event)

            if req.session_id:
                record = {
                    "message": req.message,
                    "targets": req.targets,
                    "canonical_target": canonical_target,
                    "seed": seed,
                    "responses": {
                        key: {
                            "text": texts.get(key, ""),
                            "timings": timings.get(key, {}),
                            "tool_trace": traces.get(key, []),
                        }
                        for key in req.targets
                    },
                }
                try:
                    store.append_turn(req.session_id, record)
                except OSError:
                    LOGGER.exception("Could not append Arena session audit record")
                next_snapshot = policy.advance(
                    previous_snapshot,
                    message=req.message,
                    answer=texts.get(canonical_target, ""),
                    trace=traces.get(canonical_target, []),
                )
                try:
                    store.save_context(req.session_id, next_snapshot)
                except OSError:
                    LOGGER.exception("Could not save Arena session context snapshot")

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/sessions/{session_id}")
    async def get_session(session_id: str) -> dict:
        """Recupera a transcricao local sem executar modelos ou ferramentas."""
        try:
            turns = store.load(session_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Invalid session identifier.") from exc
        if not turns:
            raise HTTPException(status_code=404, detail="Session not found.")
        return {"turns": turns}

    # ── roteamento ao vivo ───────────────────────────────────────────────
    #
    # O perfil e lido A CADA turno, nao no boot. Ele carrega a rubrica de
    # suficiencia e o destino remoto, e as duas coisas sao o que a pessoa mexe
    # enquanto explora o roteamento — reler custa a leitura de dois YAML e
    # evita "editei a rubrica e nada mudou".

    def _perfil():
        from delphi.profile import ProfileError, load_profile

        try:
            return load_profile(profile_path)
        except ProfileError as exc:
            raise HTTPException(503, str(exc)) from exc

    def _remoto(perfil):
        """O destino remoto: PREFERENCIA do perfil, resolvida pela maquina.

        Isto exigia o backend exato — `build_backend(perfil.remote.backend)` — e o
        lote (`delphi remote`) chamava `detect_backend()`, que roda com qualquer
        credencial. Duas respostas para a mesma pergunta: na maquina onde so
        existe a credencial do Foundry, o lote geraria e a tela diria "sem destino
        remoto". Agora as duas chamam `resolver_remoto`.

        A mudanca e de produto, e nao de conveniencia: um perfil que crava
        `backend: anthropic` so funciona na maquina de quem o escreveu. Numa
        ferramenta local e open source, quem baixa tem outra credencial — uma
        pessoa tem Foundry, a maioria tem a API da Anthropic, outra tem OpenAI — e
        o mesmo perfil precisa servir aos tres.

        Substituicao nao e silenciosa: `info.substituiu` diz qual preferencia nao
        foi atendida, e a tela mostra. A identidade do destino remoto e parte da
        medicao.
        """
        from delphi.backends import resolver_remoto

        if perfil.remote is None:
            return None, "the profile declares no `remote` target"

        info = resolver_remoto(perfil.remote.backend, perfil.remote.model)
        if info.backend is None:
            return None, info.reason
        if info.substituiu:
            # Nao e erro, e e fato: o turno segue e a tela conta a troca.
            return info.backend, (
                f"The profile asks for '{info.substituiu}' and this machine has "
                f"{info.label} — that is what answered."
            )
        return info.backend, None

    def _remoto_para_tela(perfil) -> dict | None:
        """O destino remoto como ele E, e nao como o perfil o pediu.

        Inclui `price_matches_answerer`: a tabela de preco vem do perfil e
        descreve o modelo DECLARADO. Quando a maquina resolve para outra FAMILIA,
        ela deixa de descrever quem respondeu — e `deferral.py` calcularia a
        economia com numeros de um provedor que nao atendeu. Entre deployments do
        mesmo modelo (Claude API e Foundry) o modelo e o mesmo e a tabela ainda
        significa algo; entre fornecedores, nao ha relacao.
        """
        from delphi.backends import FAMILY_OF, resolver_remoto
        from delphi.provedores import PROVEDORES

        if perfil.remote is None:
            return None

        info = resolver_remoto(perfil.remote.backend, perfil.remote.model)
        declarado = perfil.remote.to_dict()

        familias = {p.nome: p.familia for p in PROVEDORES} | FAMILY_OF
        familia_de = lambda nome: familias.get(  # noqa: E731
            (nome or "").removesuffix("-claude"), familias.get(nome)
        )

        mesma_familia = (
            info.substituiu is None
            or familia_de(info.provider) == familia_de(info.substituiu)
        )

        return {
            **declarado,
            #: O que o perfil PEDIU. `None` quando ele nao opinou.
            "requested_backend": perfil.remote.backend,
            #: Quem VAI responder.
            "backend": info.provider,
            "label": info.label,
            "model": info.model,
            "substituted": info.substituiu,
            "available": info.backend is not None,
            "price_matches_answerer": mesma_familia,
        }

    @app.get("/api/relay/status")
    def relay_status() -> dict:
        """O que o roteador precisa, e o que falta. Antes de custar dinheiro.

        Existe porque as tres dependencias falham de formas diferentes — sem
        rubrica de suficiencia, sem credencial de juiz, sem destino remoto — e
        descobrir isso no meio do turno gasta a chamada local para nada.
        """
        from delphi.backends import detect_backend
        from delphi.routing.live import LIMIAR_PADRAO, MOMENTOS

        try:
            perfil = _perfil()
        except HTTPException as exc:
            return {
                "ready": False,
                "reason": str(exc.detail),
                "default_threshold": LIMIAR_PADRAO,
            }

        info = detect_backend()
        local = next((m.key for m in state["config"].models), None)
        faltando: list[str] = []
        if perfil.sufficiency_rubric is None:
            faltando.append(
                "the profile has no rubrica-suficiencia.yaml — it is what the "
                "router reads to decide whether an answer is enough"
            )
        if info.backend is None:
            faltando.append(info.reason or "no credential for the judge")
        if local is None:
            faltando.append("no local model configured")

        return {
            "ready": not faltando,
            "reason": None if not faltando else " · ".join(faltando),
            "default_threshold": LIMIAR_PADRAO,
            "local": local,
            "local_label": next(
                (m.label for m in state["config"].models if m.key == local), None
            ),
            "judge": {"available": info.backend is not None, "label": info.label,
                      "model": info.model},
            # O remoto e opcional: sem ele o roteador ainda MEDE a suficiencia,
            # e a tela mostra o turno que teria escalado sem ter para onde.
            #
            # E ele reporta QUEM VAI RESPONDER, nao quem o perfil pediu. Isto
            # devolvia `perfil.remote.to_dict()` cru: com a preferencia
            # substituida, a tela afirmava `backend: anthropic` enquanto o Foundry
            # e que atendia. A identidade do destino remoto e parte da medicao.
            "remote": _remoto_para_tela(perfil),
            "remote_reason": _remoto(perfil)[1],
            "moments": list(MOMENTOS),
            "profile": str(profile_path),
        }

    @app.post("/api/relay")
    async def relay(req: RelayRequest) -> StreamingResponse:
        from delphi.backends import detect_backend
        from delphi_app.relay import Turno, rodar_turno

        perfil = _perfil()
        if perfil.sufficiency_rubric is None:
            raise HTTPException(
                422,
                "The profile has no `rubrica-suficiencia.yaml`. The router asks "
                "'is this answer enough?', which is a different question from the "
                "pairwise rubric — reusing that one would judge something else.",
            )

        info = detect_backend()
        if info.backend is None:
            raise HTTPException(503, info.reason or "No credential for the judge.")

        local = req.local or next((m.key for m in state["config"].models), None)
        if local is None:
            raise HTTPException(503, "No local model configured.")

        remoto, motivo_do_remoto = _remoto(perfil)

        seed = (
            req.seed
            if req.seed is not None
            else state["config"].params.seed
            if state["config"].params.seed is not None
            else random.randint(1, 2**31 - 1)
        )

        turno = Turno(
            message=req.message,
            historico=_historico(req.history),
            limiar=req.threshold,
            momento=req.moment,
        )

        # O modo `antes` preve sobre um modelo que o juiz nao conhece, e
        # "morada-base" nao diz nada a ele. O `system_prompt` do estudo E a
        # descricao mais fiel que existe do que este modelo deveria saber
        # fazer — usa-lo aqui evita inventar uma segunda descricao que
        # divergiria da primeira no dia em que uma das duas mudasse.
        local_descricao = (
            f"{next((m.label for m in state['config'].models if m.key == local), local)}"
            f" — um modelo pequeno rodando localmente. Escopo declarado a ele:\n"
            f"{state['config'].params.system_prompt}"
        )

        return StreamingResponse(
            rodar_turno(
                turno,
                orquestrador=orchestrator(),
                local_key=local,
                local_descricao=local_descricao,
                juiz=info.backend,
                rubric=perfil.sufficiency_rubric,
                remoto=remoto,
                remoto_label=perfil.remote.model if perfil.remote else "",
                # O motivo era calculado e descartado aqui. Ver a nota do
                # parametro em `rodar_turno`.
                motivo_do_remoto=motivo_do_remoto,
                system_prompt=state["config"].params.system_prompt,
                seed=seed,
            ),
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
            for t in registry.active_definitions(catalog_ready=catalog_ready())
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
        """Apagar o que nao existe NAO e sucesso.

        Devolvia `{"status": "ok"}` para qualquer nome, e a tela mostrava
        "removida" para uma ferramenta que nunca existiu — o mesmo desenho que
        esconde um erro de digitacao no nome. `toggle` ja recusava; a diferenca
        entre os dois era acidente, nao decisao.
        """
        if not any(t.name == name for t in registry.list()):
            raise HTTPException(404, f"Ferramenta '{name}' nao registrada.")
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
            return {"payload": None, "note": "No conversational case in the battery."}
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
                "The frontend bundle is not built. "
                "Run `npm --prefix frontend install && npm --prefix frontend run build`.",
            )
        return FileResponse(indice)

    return app
