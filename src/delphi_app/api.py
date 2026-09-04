"""API HTTP + SSE. A UI nunca fala direto com o Ollama."""

from __future__ import annotations

import json
import logging
import random
import secrets
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from delphi_app.config import AppConfig, ModelSpec
from delphi_app.conversation_context import ConversationContextPolicy
from delphi_app.lead_api import create_lead_router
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
from delphi_app.aptidao_api import create_aptitude_router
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
from delphi_app.store.catalog.postgres import PgCatalogRepository
from delphi_app.store.leads.postgres import PgLeadRepository
from delphi_app.store.assets.api import create_assets_router
from delphi_app.store.conversations.api import create_conversations_router
from delphi_app.tools.midias import aplicar_catalogo, digests_mostrados
from delphi_app.conversation_intent import registrar_cidades
from delphi_app.tools.catalog import (
    AvailableCitiesExecutor,
    PropertyDetailsExecutor,
    PropertySearchExecutor,
)
from delphi_app.tools.execution import (
    ToolExecutionContext,
    ToolExecutionRouter,
    ToolPolicy,
)
from delphi_app.tools.lead_update import LeadUpdateExecutor
from delphi_app.tools.registry import ToolDefinition, ToolRegistry

logger = logging.getLogger(__name__)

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


class ToolPolicyRequest(BaseModel):
    write_mode: str = Field(default="dry_run", pattern="^(dry_run|confirm|automatic)$")
    writer: str | None = None


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    targets: list[str] = Field(min_length=1)
    history: list[MensagemDoHistorico] = Field(default_factory=list)
    seed: int | None = None
    #: A conversa a que este turno pertence. **Ausente no primeiro turno**, e o
    #: SERVIDOR devolve o id no evento `conversation` do stream — ver a nota de
    #: `gravar_conversa` sobre por que o id nasce no store e nao no cliente.
    #:
    #: Isto se chamava `session_id` e era inventado pelo cliente
    #: (`s${Date.now()}`), gravado em `sessions/<id>.json` por um store que
    #: nenhuma rota lia. Eram 41 arquivos que o produto nunca conseguiu mostrar.
    conversation_id: str | None = None
    #: Identidade opaca do lead. Nunca e email, telefone ou qualquer PII.
    lead_context_id: str | None = Field(default=None, max_length=100)
    #: Efeito persistente e uma escolha da interface, nao do modelo.
    tool_policy: ToolPolicyRequest = Field(default_factory=ToolPolicyRequest)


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
    #: Mesma regra da Arena: ausente no primeiro turno, e o servidor devolve o id
    #: no evento `conversation`. Ver `gravar_conversa`.
    conversation_id: str | None = None


class ToggleRequest(BaseModel):
    enabled: bool


class ToolUpsert(BaseModel):
    description: str
    parameters: dict = Field(default_factory=dict)
    mock_result: dict | str = Field(default_factory=dict)


def contexto_do_turno_de_relay(turno) -> tuple[str, list[dict]]:
    """O texto ENTREGUE e o trace de ferramenta do turno, que nao sao do mesmo.

    No Routing um turno tem ate duas respostas — 'local' e 'remote' — e
    `delivered_by` diz qual o cliente leu. O texto tem de sair dessa, porque e
    dela que o proximo turno e continuacao.

    O TRACE nao. Hoje so o local tem ferramentas, entao um turno que escalou tem
    o texto no remoto e a busca no local. Tirar o trace da resposta entregue
    devolvia lista vazia, o workspace de catalogo nunca nascia, e o modelo
    inventava `property_id` no turno seguinte — exatamente o defeito que este
    caminho existe para corrigir. Foi encontrado rodando, nao lendo.

    Entao o trace e a uniao, com o da entregue por ULTIMO:
    `_latest_successful_search` varre de tras para frente, e assim a busca de
    quem respondeu ganha quando os dois tiverem feito uma — que e o que
    acontece quando o remoto tambem ganhar ferramentas.
    """
    respostas = list(getattr(turno, "answers", []) or [])
    entregue = None
    if getattr(turno, "delivered_by", None):
        entregue = next(
            (r for r in respostas if r.role == turno.delivered_by), None
        )
    if entregue is None:
        # Turno que morreu antes de entregar ainda traz a busca que chegou a
        # acontecer. Descartar perderia o workspace por causa de um erro de
        # geracao.
        entregue = respostas[0] if respostas else None

    trace: list[dict] = []
    for resposta in respostas:
        if resposta is entregue:
            continue
        trace.extend(resposta.tool_calls or [])
    if entregue is not None:
        trace.extend(entregue.tool_calls or [])

    return (entregue.text if entregue is not None else ""), trace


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
        if event.call_id is not None:
            payload["call_id"] = event.call_id
    elif isinstance(event, ToolResultEvent):
        payload = {
            "type": "tool_result",
            "model": event.model_key,
            "tool": event.tool_name,
            "result": event.result,
        }
        if event.call_id is not None:
            payload["call_id"] = event.call_id
        if isinstance(event.result, dict):
            for key in ("status", "proposal_id", "lead_context_id", "applied"):
                if key in event.result:
                    payload[key] = event.result[key]
            if "status" in event.result:
                payload["outcome"] = event.result["status"]
    elif isinstance(event, DoneEvent):
        payload = {"type": "done", "model": event.model_key, "timings": event.timings.to_dict()}
    elif isinstance(event, ErrorEvent):
        payload = {"type": "error", "model": event.model_key, "message": event.message}
    else:
        payload = {"type": "unknown"}

    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _frame(tipo: str, **campos) -> str:
    """Um frame SSE que nao vem de `StreamEvent`.

    `event_to_sse` traduz os eventos da GERACAO, e os frames de armazenamento
    (`conversation`, `storage`) nao sao geracao — nao tem `model_key`, nao vem do
    runtime e nao existiriam num `StreamEvent` sem inventar um caso que o
    orquestrador nunca emite. Ver a nota gemea de `relay._evento`.
    """
    return f"data: {json.dumps({'type': tipo, **campos}, ensure_ascii=False)}\n\n"


def create_app(
    config: AppConfig,
    runtime,
    registry: ToolRegistry,
    scenarios_path: Path,
    runs_dir: Path = Path("runs"),
    models_yaml: Path = Path("models.yaml"),
    profile_path: Path = Path("profiles/delphi"),
    annotators: list[str] | None = None,
    store_runtime=None,
    tools_path: Path | None = None,
) -> FastAPI:
    # `store_runtime=None` significa runtime explicitamente desabilitado, e nao
    # "leia o ambiente e descubra". `create_app` e sincrona e nao le ambiente
    # nem abre conexao: quem injeta e `serve()`, e e o `lifespan` que abre o
    # pool. Sem isso, os testes que constroem o app teriam de ter um Postgres.
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if store_runtime is not None:
            await store_runtime.start()
        try:
            yield
        finally:
            if store_runtime is not None:
                await store_runtime.stop()

    # `/docs` pertence ao PRODUTO: e o passo a passo que a pessoa abre pela
    # entrada e pela barra lateral. Deixar o Swagger no default do FastAPI
    # sequestra essa rota antes de o fallback da SPA ter a chance de servi-la.
    # A documentacao da API continua acessivel, mas sob o mesmo namespace das
    # rotas que ela descreve.
    app = FastAPI(
        title="Delphi",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
    )
    app.state.store_runtime = store_runtime
    state = {"config": config}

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
    def aplicar_modelos(slots) -> None:
        """Troca os assentos da Arena sem perder os parametros em vigor."""
        state["config"] = AppConfig(
            models=[
                ModelSpec(
                    key=s.key,
                    label=s.label,
                    ollama_name=s.ollama_name,
                    gguf_path=s.gguf_path,
                )
                for s in slots
            ],
            params=state["config"].params,
        )

    app.include_router(
        create_setup_router(models_yaml, runtime, on_models_saved=aplicar_modelos)
    )

    # Perfis de estudo, somente leitura. A tela de nova rodada precisa deles
    # para montar o comando; o CONTEUDO dos casos nunca sai.
    app.include_router(create_profiles_router(_ROOT / "profiles"))

    # APTIDAO: "este modelo serve para que?".
    #
    # Substitui o Bench, que era uma SEGUNDA implementacao de "rodar a bateria"
    # — sem swap, sem juri, sem bootstrap e sem gravar artefato. Duas
    # implementacoes da mesma coisa divergem em silencio: quando a bateria ou a
    # rubrica mudam, a que ninguem roda quebra sem que nenhum teste reclame.
    #
    # A pergunta que sobrou e a que faltava. "Instalado" nao diz nada sobre
    # produzir o schema de veredito, e descobrir isso na chamada 200 de 240
    # custa a bateria inteira.
    app.include_router(create_aptitude_router())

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

    context_policy = ConversationContextPolicy()

    def _database():
        getter = getattr(store_runtime, "database", None) if store_runtime is not None else None
        return getter() if callable(getter) else None

    def _lead_executor() -> LeadUpdateExecutor:
        database = _database()
        return LeadUpdateExecutor(PgLeadRepository(database) if database is not None else None)

    app.include_router(create_lead_router(_lead_executor))

    def _tool_router() -> tuple[ToolExecutionRouter, bool]:
        """Compoe capabilities a partir do estado atual, inclusive apos reconnect."""
        database = _database()
        catalog_executors = {}
        if database is not None:
            catalog = PgCatalogRepository(database)
            catalog_executors = {
                "search": PropertySearchExecutor(catalog),
                "details": PropertyDetailsExecutor(catalog),
                # "quais cidades voces tem?" e a pergunta que abre a conversa, e
                # `search_properties` exige cidade e finalidade — sem esta
                # ferramenta a pergunta nao tem resposta possivel e o modelo
                # inventa uma lista de capitais. Aconteceu numa demonstracao.
                "cities": AvailableCitiesExecutor(catalog),
            }
        return (
            ToolExecutionRouter(
                registry,
                catalog_executors=catalog_executors,
                side_effect_executors={"lead_update": _lead_executor()},
            ),
            database is not None,
        )

    def orchestrator() -> Orchestrator:
        router, _ = _tool_router()
        return Orchestrator(runtime, state["config"], registry, router)

    async def _context_snapshot(conversa_id: str | None) -> dict | None:
        """Reconstrói contexto por modelo do log imutavel, sem segunda verdade."""
        if not conversa_id:
            return None
        store = store_runtime.conversations() if store_runtime is not None else None
        if store is None:
            return None
        try:
            turns = await store.turnos(conversa_id)
        except Exception as exc:  # noqa: BLE001 - contexto nao derruba o chat
            logger.warning("Contexto da conversa %s indisponivel: %s", conversa_id, exc)
            return None
        snapshot = None
        for turn in turns:
            for answer in turn.answers:
                if answer.role not in {model.key for model in state["config"].models}:
                    continue
                snapshot = context_policy.advance(
                    snapshot,
                    answer.role,
                    turn.question,
                    answer.text,
                    answer.tool_calls,
                )
        return snapshot

    #: A chave sob a qual o Routing guarda o contexto.
    #:
    #: A Arena tem uma por modelo — 'a' e 'b' respondem a mesma mensagem em
    #: paralelo e nao podem ler um ao outro. O Routing tem UMA conversa: local e
    #: remoto se revezam, e o que entra no historico e o que foi ENTREGUE. Uma
    #: chave so e o que descreve isso.
    #:
    #: Fixa, e nao a chave do modelo local: trocar o assento local de 'a' para
    #: 'b' na tela de Modelos nao pode apagar o workspace de uma conversa em
    #: andamento.
    _CHAVE_DO_RELAY = "relay"

    async def _context_snapshot_do_relay(conversa_id: str | None) -> dict | None:
        """O contexto do Routing, reconstruido do log imutavel.

        Nao da para reusar `_context_snapshot`: ele so considera respostas cujo
        `role` e chave de modelo ('a', 'b'), e o Routing grava 'local' e
        'remote' (ver `RespostaGravada.role`). O snapshot voltava sempre VAZIO,
        o workspace de catalogo nunca existia, e o modelo inventava
        `property_id` — medido: `get_property_details("1")` e
        `get_property_details("apartment_1")` na mesma mensagem em que a Arena
        acertou `lugarcerto:353363177`.

        Avanca com a resposta ENTREGUE, e nao com a primeira do turno: se o
        turno escalou, quem o cliente leu foi o remoto, e e desse texto que o
        proximo turno e continuacao.
        """
        if not conversa_id:
            return None
        store = store_runtime.conversations() if store_runtime is not None else None
        if store is None:
            return None
        try:
            turns = await store.turnos(conversa_id)
        except Exception as exc:  # noqa: BLE001 - contexto nao derruba o turno
            logger.warning("Contexto da conversa %s indisponivel: %s", conversa_id, exc)
            return None

        snapshot = None
        for turn in turns:
            texto, trace = contexto_do_turno_de_relay(turn)
            if not texto and not trace:
                continue
            snapshot = context_policy.advance(
                snapshot, _CHAVE_DO_RELAY, turn.question, texto, trace
            )
        return snapshot

    def _nome_resolvido(chave: str) -> str | None:
        """A chave do `models.yaml` vira o nome que o Ollama de fato carregou.

        `RespostaGravada.model` pede o modelo RESOLVIDO e nao o declarado: gravar
        'a' deixaria a conversa dizendo "nao sei quem respondeu" seis meses
        depois, quando 'a' ja apontar para outro peso.
        """
        return next(
            (m.ollama_name for m in state["config"].models if m.key == chave), None
        )

    async def catalogar_no_registro() -> None:
        """Leva os digests do store para dentro das ferramentas, UMA vez por turno.

        ## Por que aqui e nao no boot

        No boot, catalogar um ativo so faria efeito depois de reiniciar o
        servidor — e a pessoa que acabou de subir a foto veria a ferramenta
        responder sem digest, sem nada dizendo por que. Uma leitura indexada no
        inicio do turno resolve, e ela nao cai no caminho quente: as ferramentas
        sao chamadas dentro do laco da geracao, e consultar la seria uma ida ao
        banco por chamada, no meio do streaming.

        ## Continua sendo SNAPSHOT

        `CatalogoEmMemoria` e resolvido antes do primeiro token e nao muda ate o
        turno fechar. Subir uma foto no meio de uma geracao nao troca o catalogo
        debaixo dela — que e a propriedade inteira do docstring de
        `store/assets/catalogo.py`, preservada com a janela reduzida a um turno.

        ## Falhar aqui NAO derruba o turno

        Mesma fronteira de `gravar_conversa`: sem armazenamento, ou com o banco
        fora do ar, as ferramentas respondem sem digest — que e o comportamento
        de sempre, e e melhor que uma conversa que nao acontece.
        """
        # As cidades que o extrator de estado reconhece saem do catalogo ATIVO,
        # e nao de uma lista fixa. Pela mesma razao de a midia ser lida aqui: o
        # catalogo pode ser reimportado com o servidor de pe, e uma lista
        # resolvida no boot deixaria "quero em Manaus" sem cidade ate reiniciar.
        database = _database()
        if database is not None:
            try:
                linhas = await PgCatalogRepository(database).cities()
                registrar_cidades(
                    {str(l.get("city") or "") for l in linhas if isinstance(l, dict)}
                )
            except Exception as exc:  # noqa: BLE001 — a fronteira da persistencia
                logger.warning("Cidades do catalogo nao registradas: %s", exc)

        alvo = store_runtime.assets() if store_runtime is not None else None
        if alvo is None:
            return
        try:
            aplicar_catalogo(registry, await alvo.catalogo())
        except Exception as exc:  # noqa: BLE001 — a fronteira da persistencia
            logger.warning("Catalogo de midias nao aplicado as ferramentas: %s", exc)

    async def gravar_conversa(
        conversa_id: str | None,
        kind: str,
        *,
        question: str,
        answers: list[dict],
        route: dict | None = None,
        delivered_by: str | None = None,
        seed: int | None = None,
    ) -> tuple[str | None, str | None]:
        """Grava um turno e devolve `(id_da_conversa, aviso)`. NUNCA levanta.

        ## O id nasce aqui, e o cliente ADOTA o que o servidor devolve

        `criar()` gera o proprio id, e o cliente inventava o dele
        (`s${Date.now()}`). Duas identidades para a mesma conversa exigiriam uma
        terceira coisa — uma tabela de correspondencia — e a tela de Conversas
        continuaria endereçando pela do store: `/api/conversations/<id>`,
        renomear, arquivar, promover a caso de bateria. A do cliente nao
        enderecaria nada.

        Aceitar o id do cliente como PRIMARIO seria pior: o mesmo
        `s${Date.now()}` sai igual em duas abas abertas no mesmo milissegundo, e
        os dois turnos cairiam na mesma conversa. O store recusaria `../` mas nao
        recusaria colisao, porque colisao e indistinguivel de "segundo turno".

        Entao: o servidor cria, emite `{"type": "conversation", "id": ...}` no
        stream, o cliente guarda e manda de volta no turno seguinte.

        ## Cria e grava JUNTO, no fim do stream

        Criar no inicio do turno daria o id mais cedo, e deixaria uma conversa
        VAZIA na lista sempre que a gravacao do turno falhasse depois. O cliente
        nao precisa do id enquanto os tokens chegam — ele precisa antes do
        turno 2 —, entao as duas escritas acontecem juntas e a conversa so
        aparece na lista tendo pelo menos um turno.

        ## Falhar aqui NAO derruba a conversa

        A pessoa esta conversando e a resposta ja esta na tela. Deixar uma
        `OperationalError` do Postgres subir pelo gerador do SSE cortaria o
        stream no meio: o cliente perderia a resposta que ja leu, e trocaria um
        problema pequeno (um turno nao gravado) por um grande (o turno inteiro
        perdido). Por isso `except Exception`, e por isso ele mora aqui e nao em
        cada chamador.

        Silenciar tambem nao serve. A falha vira DUAS coisas: log com o motivo,
        para quem administra, e um frame `storage` no stream, para quem esta na
        tela — sem ele o unico sintoma seria a conversa nao existir depois do F5,
        que e o momento em que ja nao ha o que fazer.

        `(None, None)` quando nao ha armazenamento: `conversations()` devolvendo
        `None` e capability desligada, nao erro. A conversa funciona, so nao
        sobrevive ao F5 — e avisar "falha ao gravar" sobre uma decisao de
        configuracao mandaria a pessoa procurar defeito onde nao ha.
        """
        store = store_runtime.conversations() if store_runtime is not None else None
        if store is None:
            return None, None

        try:
            if conversa_id is None:
                # `profile` pelo NOME e nao pelo caminho: e por nome que
                # `study_api` e `create_profiles_router` resolvem um perfil, e um
                # caminho absoluto gravado hoje nao resolveria nada na maquina de
                # quem abrir o export amanha.
                conversa_id = (
                    await store.criar(kind, profile=profile_path.name)
                ).id
            await store.gravar_turno(
                conversa_id,
                question=question,
                answers=answers,
                route=route,
                delivered_by=delivered_by,
                seed=seed,
            )
            return conversa_id, None
        except Exception as exc:  # noqa: BLE001 — a fronteira da persistencia
            # O log leva o motivo CRU, e a tela leva a frase montada aqui — uma
            # so, para os dois chamadores. Deixar cada rota escrever a sua daria
            # duas mensagens diferentes para a mesma falha.
            logger.warning(
                "Turno de %s nao gravado (conversa %s): %s", kind, conversa_id, exc
            )
            # `None` mesmo quando `criar` passou e `gravar_turno` falhou. O id que
            # o cliente guarda tem de nomear uma conversa que contem aquele turno;
            # devolve-lo aqui faria o turno 2 aterrissar numa conversa cujo
            # turno 1 nunca existiu, e a tela mostraria a conversa comecando no
            # meio sem nada dizer que faltou pedaco. O custo e uma conversa vazia
            # eventualmente na lista — visivel, com `turns: 0`, e apaga-la agora
            # seria uma segunda escrita num store que acabou de provar que nao
            # escreve.
            return None, (
                "This turn was not saved, and the conversation will not survive "
                f"a reload: {exc}"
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

        try:
            policy = ToolPolicy(
                write_mode=req.tool_policy.write_mode,
                writer=req.tool_policy.writer,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if policy.writer is not None and policy.writer not in req.targets:
            raise HTTPException(
                status_code=422,
                detail="The selected writer must be one of this turn's targets.",
            )
        if req.lead_context_id is not None and not req.lead_context_id.startswith("leadctx_"):
            raise HTTPException(status_code=422, detail="Invalid lead_context_id.")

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
            # ANTES do primeiro token: fixa o catalogo do turno. Ver a nota de
            # `catalogar_no_registro`.
            await catalogar_no_registro()

            snapshot = await _context_snapshot(req.conversation_id)
            bootstrap = _historico(req.history)
            compiled = {
                key: context_policy.compile(snapshot, key, bootstrap)
                for key in req.targets
            }
            router, catalog_ready = _tool_router()
            turn_id = "turn_" + secrets.token_hex(12)
            lead_context_id = req.lead_context_id or ("leadctx_" + secrets.token_hex(12))
            execution_contexts = {
                key: ToolExecutionContext(
                    model_key=key,
                    turn_id=turn_id,
                    policy=policy,
                    lead_context_id=lead_context_id,
                    user_messages=tuple(
                        str(item.get("content") or "")
                        for item in [*compiled[key].history, {"role": "user", "content": req.message}]
                        if item.get("role") == "user"
                    ),
                    allowed_property_ids=frozenset(
                        compiled[key].property_ids_by_position.values()
                    ),
                )
                for key in req.targets
            }
            # Clientes atuais enviam a politica explicitamente. Clientes
            # antigos continuam recebendo apenas eventos de modelo, preservando
            # o contrato SSE anterior.
            if "tool_policy" in req.model_fields_set or req.lead_context_id is not None:
                yield _frame("lead_context", id=lead_context_id)
                yield _frame(
                    "tool_policy",
                    model=policy.writer or req.targets[0],
                    write_mode=policy.write_mode,
                    writer=policy.writer,
                    database_available=catalog_ready,
                )

            texts: dict[str, str] = {}
            traces: dict[str, list] = {}
            timings: dict[str, dict] = {}
            errors: dict[str, str] = {}
            pending_by_id: dict[tuple[str, str], dict] = {}
            pending_fifo: dict[tuple[str, str], deque[dict]] = defaultdict(deque)

            async for event in Orchestrator(
                runtime, state["config"], registry, router
            ).run_turn(
                req.message,
                req.targets,
                bootstrap,
                seed,
                history_by_model={key: value.history for key, value in compiled.items()},
                catalog_context_by_model={
                    key: value.catalog_context for key, value in compiled.items()
                },
                execution_contexts=execution_contexts,
                catalog_ready=catalog_ready,
            ):
                if isinstance(event, TokenEvent):
                    texts[event.model_key] = texts.get(event.model_key, "") + event.text
                elif isinstance(event, ToolCallEvent):
                    if event.call_id:
                        pending_by_id[(event.model_key, event.call_id)] = event.arguments
                    pending_fifo[(event.model_key, event.tool_name)].append(event.arguments)
                elif isinstance(event, ToolResultEvent):
                    arguments = None
                    if event.call_id:
                        arguments = pending_by_id.pop((event.model_key, event.call_id), None)
                    queue = pending_fifo[(event.model_key, event.tool_name)]
                    if arguments is None and queue:
                        arguments = queue.popleft()
                    elif arguments is not None and queue:
                        # A chamada resolvida por id tambem ocupa a primeira
                        # entrada equivalente da fila de compatibilidade.
                        try:
                            queue.remove(arguments)
                        except ValueError:
                            pass
                    persisted_arguments = arguments or {}
                    try:
                        definition = registry.get(event.tool_name)
                    except KeyError:
                        definition = None
                    if definition is not None and definition.side_effect == "write":
                        persisted_arguments = {
                            "provided_fields": sorted((arguments or {}).keys())
                        }
                    traces.setdefault(event.model_key, []).append(
                        {
                            "tool": event.tool_name,
                            "call_id": event.call_id,
                            "arguments": persisted_arguments,
                            "result": event.result,
                        }
                    )
                elif isinstance(event, DoneEvent):
                    timings[event.model_key] = event.timings.to_dict()
                elif isinstance(event, ErrorEvent):
                    # O erro era so retransmitido. Agora ele tambem e GRAVADO:
                    # `RespostaGravada.error` existe porque geracao interrompida
                    # no meio e dado, e o turno grava com `error` preenchido em
                    # vez de nao gravar — um turno ausente some, um turno com
                    # erro conta o que aconteceu.
                    errors[event.model_key] = event.message

                yield event_to_sse(event)

            # A Arena manda para DOIS modelos, e `answers` e a lista dos dois no
            # mesmo turno — nao dois turnos. E o que mantem a pergunta unica e as
            # respostas comparaveis, que e a tela inteira.
            #
            # `role` e a chave do modelo ('a', 'b'), como manda `RespostaGravada`;
            # na Relay ela vale 'local'|'remote'. Sem `route` nem `delivered_by`:
            # aqui nao ha decisao nem entrega — as duas respostas valem igual, e
            # e por isso que `_resposta_entregue` cai na primeira valida.
            #
            # `assets` sai do RESULTADO das ferramentas desta resposta, e nao de
            # um evento proprio: quem mostrou a imagem foi a ferramenta, e o
            # digest ja veio no retorno dela. Derivar aqui e o que garante que a
            # trilha nunca afirme uma imagem que o modelo nao recebeu.
            answers = [
                {
                    "role": chave,
                    "text": texts.get(chave, ""),
                    "model": _nome_resolvido(chave),
                    "timings": timings.get(chave) or None,
                    "error": errors.get(chave),
                    "tool_calls": traces.get(chave, []),
                    "assets": digests_mostrados(traces.get(chave, [])),
                }
                for chave in req.targets
            ]

            conversa_id, falha = await gravar_conversa(
                req.conversation_id,
                "arena",
                question=req.message,
                answers=answers,
                seed=seed,
            )
            if conversa_id is not None:
                yield _frame("conversation", id=conversa_id)
            elif falha is not None:
                yield _frame("storage", message=falha)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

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
            #: `True` quando o preco descreve quem respondeu, `False` quando
            #: descreve outro fornecedor, `None` quando o perfil nao afirma
            #: preco nenhum.
            #:
            #: Os tres sao diferentes: `False` e um aviso ("nao vou tratar isso
            #: como custo desta resposta"), `None` e silencio. Colapsar os dois
            #: faria a tela avisar sobre um preco que ninguem declarou.
            "price_matches_answerer": (
                None if perfil.remote.price is None else mesma_familia
            ),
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

        # Quem VAI responder, para ir no `model` da resposta gravada. O `label`
        # do estagio continua sendo o DECLARADO pelo perfil — trocar o que a tela
        # mostra e outra decisao, e nao esta nesta tarefa —, mas o que se GRAVA e
        # o resolvido, porque e ele que a conversa vai precisar afirmar depois.
        na_tela = _remoto_para_tela(perfil)

        # `kind="relay"`. E o valor do `CHECK` do schema e o filtro de
        # `/api/conversations?kind=`; a tela passou a se chamar Routing, o dado
        # nao. Mudar o valor gravado invalidaria o historico ja existente e
        # exigiria migration para renomear um rotulo.
        # O mesmo catalogo do turno da Arena, pela mesma razao. Aqui ele roda
        # ANTES de `rodar_turno` — e o ultimo ponto sincrono antes do gerador.
        await catalogar_no_registro()

        # O MESMO workspace de catalogo que a Arena monta. Ver
        # `_context_snapshot_do_relay`: sem isto o modelo nao tem `property_id`
        # nenhum a que se referir e inventa um.
        compilado = context_policy.compile(
            await _context_snapshot_do_relay(req.conversation_id),
            _CHAVE_DO_RELAY,
            _historico(req.history),
        )
        contexto_de_execucao = ToolExecutionContext(
            model_key=local,
            turn_id="turn_" + secrets.token_hex(12),
            # `dry_run`: o Routing nao tem a tela de confirmacao de escrita que a
            # Arena tem, e escrever de verdade sem ela seria efeito colateral sem
            # dono.
            policy=ToolPolicy(),
            lead_context_id=req.conversation_id or ("leadctx_" + secrets.token_hex(12)),
            user_messages=tuple(
                str(item.get("content") or "")
                for item in [*compilado.history, {"role": "user", "content": req.message}]
                if item.get("role") == "user"
            ),
            allowed_property_ids=frozenset(
                compilado.property_ids_by_position.values()
            ),
        )

        # O REMOTO COM FERRAMENTAS.
        #
        # Ele fazia uma chamada de texto sem `tools` e respondia "no momento nao
        # consigo consultar o catalogo" — pior que o local exatamente nas
        # perguntas de catalogo, que sao as que escalam.
        #
        # Nao ha laco novo: `RemoteRuntime` implementa `RuntimeAdapter`, entao um
        # `Orchestrator` com esse runtime herda o mesmo ciclo do local. O que
        # muda e o transporte, e a decisao de qual usar mora aqui porque e aqui
        # que se sabe se o backend fala `chat` — `ClaudeBackend` ainda nao fala,
        # e para ele sobra o caminho de texto puro.
        orquestrador_remoto = None
        remoto_key = (perfil.remote.key if perfil.remote else "") or "remoto"
        if remoto is not None and hasattr(remoto, "chat"):
            from delphi_app.runtime.remoto import RemoteRuntime

            router_remoto, _ = _tool_router()
            orquestrador_remoto = Orchestrator(
                RemoteRuntime(remoto),
                AppConfig(
                    models=[
                        ModelSpec(
                            key=remoto_key,
                            label=(na_tela or {}).get("label") or remoto_key,
                            # O modelo remoto nao mora nesta maquina: nao ha nome
                            # no Ollama nem arquivo no disco para apontar.
                            ollama_name="",
                            gguf_path="",
                        )
                    ],
                    params=state["config"].params,
                ),
                registry,
                router_remoto,
            )

        async def gravar(registro) -> tuple[str | None, str | None]:
            return await gravar_conversa(
                req.conversation_id,
                "relay",
                question=registro.question,
                answers=registro.answers,
                route=registro.route,
                delivered_by=registro.delivered_by,
                seed=registro.seed,
            )

        return StreamingResponse(
            rodar_turno(
                turno,
                orquestrador=orchestrator(),
                local_key=local,
                local_descricao=local_descricao,
                local_modelo=_nome_resolvido(local),
                juiz=info.backend,
                rubric=perfil.sufficiency_rubric,
                remoto=remoto,
                # QUEM RESPONDE, e nao o que o perfil declarou.
                #
                # Isto era `perfil.remote.model`, e a tela mostrava "REMOTE
                # claude-sonnet-5" acima de um erro vindo do gpt-5.6-sol. O
                # comentario antigo dizia que trocar era "outra decisao"; ela e
                # esta, e o motivo e o mesmo do resto: a identidade do destino
                # remoto e parte do que o run afirma.
                remoto_label=(na_tela or {}).get("model")
                or (perfil.remote.model if perfil.remote else ""),
                remoto_modelo=(na_tela or {}).get("model"),
                # O motivo era calculado e descartado aqui. Ver a nota do
                # parametro em `rodar_turno`.
                motivo_do_remoto=motivo_do_remoto,
                system_prompt=state["config"].params.system_prompt,
                seed=seed,
                catalog_context=compilado.catalog_context,
                execution_context=contexto_de_execucao,
                orquestrador_remoto=orquestrador_remoto,
                remoto_key=remoto_key,
                gravar=gravar,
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
            for t in registry.list()
        ]

    @app.put("/api/tools/{name}")
    def upsert_tool(name: str, body: ToolUpsert) -> dict:
        # A tela edita a parte publica da ferramenta. `mock_handler` e
        # `mock_data` sao a conexao local com o catalogo e nao atravessam a API;
        # portanto uma edicao nao pode apaga-los silenciosamente. Isso acontecia
        # com qualquer ferramenta dinamica: trocar a descricao convertia a
        # busca real num `mock_result` constante.
        try:
            anterior = registry.get(name)
        except KeyError:
            anterior = None
        registry.upsert(
            ToolDefinition(
                name=name,
                description=body.description,
                parameters=body.parameters,
                mock_result=body.mock_result,
                mock_handler=anterior.mock_handler if anterior else None,
                mock_data=anterior.mock_data if anterior else {},
            )
        )
        if tools_path is not None:
            registry.save(tools_path)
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
        if tools_path is not None:
            registry.save(tools_path)
        return {"status": "ok"}

    @app.post("/api/tools/{name}/toggle")
    def toggle_tool(name: str, body: ToggleRequest) -> dict:
        try:
            registry.set_enabled(name, body.enabled)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if tools_path is not None:
            registry.save(tools_path)
        return {"status": "ok", "enabled": body.enabled}

    @app.get("/api/scenarios")
    def get_scenarios() -> list[dict]:
        return [s.to_dict() for s in load_scenarios(scenarios_path)]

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
