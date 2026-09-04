"""Provedores do juiz.

Mesma ideia do `RuntimeAdapter` (spec §5): uma interface com implementacoes
intercambiaveis, para que trocar de provedor seja escolher outro backend — nao
reescrever o juiz.

Dois backends existem, e sao SO dois de proposito:

- `ClaudeBackend` — SDK da Anthropic, contra a Claude API de primeira mao ou
  contra um deployment Claude no Microsoft Foundry.
- `OpenAICompatBackend` — HTTP puro contra qualquer endpoint que fale
  `chat/completions`. **OpenAI e Gemini entram por aqui**, e nao como classes
  proprias: a OpenAI e o dialeto nativo, e o Gemini publica um endpoint
  compativel. Uma terceira e uma quarta classe seriam tres caminhos de erro
  para manter em sincronia em troca de zero capacidade.

O que distingue um provedor do outro nao e codigo, e configuracao — `base_url`,
variavel de credencial e modelo padrao. Isso vive em `PROVIDERS`, um registro
de dados, e e o que faz acrescentar provedor ser acrescentar uma entrada.

**A escolha sai do ambiente ou do perfil; a credencial sai SO do ambiente** e
nunca da interface nem do arquivo versionado.

Tres familias configuradas ao mesmo tempo nao e luxo: e o que torna o juri da
§6.2 construivel. A regra de composicao exige jurados de familias diferentes
entre si, e com um provedor so o "juri" e o mesmo modelo respondendo N vezes —
erros perfeitamente correlacionados, painel de fachada.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Protocol

import httpx

from pydantic import BaseModel

from delphi.judge_schema import Judgment, JudgePayload

#: Modelo padrao do backend Claude. Sobrescrevivel por `JUDGE_CLAUDE_MODEL`
#: para trocar de juiz sem editar codigo — trocar o modelo invalida o cache por
#: construcao (o modelo entra na chave), entao a troca nunca e silenciosa.
CLAUDE_MODEL = "claude-sonnet-5"

#: Override do modelo Claude do juiz. Nao confundir com `JUDGE_MODEL`, que
#: pertence ao backend generico e exige base_url + key junto.
_CLAUDE_MODEL_ENV = "JUDGE_CLAUDE_MODEL"


def claude_model() -> str:
    return os.environ.get(_CLAUDE_MODEL_ENV) or CLAUDE_MODEL


#: Variaveis lidas pelo proprio SDK da Anthropic (`AnthropicFoundry.__init__`).
_FOUNDRY_KEY = "ANTHROPIC_FOUNDRY_API_KEY"
_FOUNDRY_RESOURCE = "ANTHROPIC_FOUNDRY_RESOURCE"
_FOUNDRY_BASE_URL = "ANTHROPIC_FOUNDRY_BASE_URL"

#: Variaveis do backend generico. Prefixo proprio porque nao pertencem a
#: fornecedor nenhum — servem para Foundry/Mistral, Groq ou um vLLM local.
_COMPAT_BASE_URL = "JUDGE_BASE_URL"
_COMPAT_KEY = "JUDGE_API_KEY"
_COMPAT_MODEL = "JUDGE_MODEL"

#: Forca um provedor por nome, ignorando a precedencia. Existe porque ter
#: `ANTHROPIC_API_KEY` e `OPENAI_API_KEY` no mesmo shell e o caso comum, e
#: nesse caso "qual juiz rodou" nao pode depender da ordem de um `if`.
_PROVIDER_ENV = "JUDGE_PROVIDER"


@dataclass(frozen=True)
class Provider:
    """Um provedor de juiz: o que muda entre eles e dado, nao codigo.

    `family` e o campo que existe para a regra §6.2 — dois jurados da mesma
    familia tem erro correlacionado e nao formam painel. E declarado aqui, e
    nao inferido do nome do modelo, porque um mapa de modelo para familia
    envelhece em semanas; o provedor, nao.
    """

    name: str
    label: str
    family: str
    #: Variaveis aceitas como credencial, em ordem de preferencia.
    key_envs: tuple[str, ...]
    #: Override do modelo padrao.
    model_env: str
    default_model: str
    #: `None` = usa o SDK da Anthropic em vez de `chat/completions`.
    base_url: str | None = None

    def key(self) -> str | None:
        for nome in self.key_envs:
            valor = os.environ.get(nome)
            if valor:
                return valor
        return None

    def model(self, override: str | None = None) -> str:
        return override or os.environ.get(self.model_env) or self.default_model


#: Onde o Ollama atende. UM dono, e a variavel de ambiente lida aqui.
#:
#: O endereco estava cravado em tres lugares — a listagem de modelos, o adaptador
#: de runtime e a tabela de provedores —, e nenhum lia `OLLAMA_HOST`. Quem roda o
#: Ollama noutra porta ou noutra maquina da rede nao conseguia usar a plataforma,
#: e a incoerencia era visivel de perto: `OLLAMA_MODELS` era honrado e o host nao.
#:
#: Tres copias de um endereco divergem em silencio, e o sintoma e o pior tipo:
#: metade da tela acha o Ollama e a outra metade nao.
_OLLAMA_HOST_ENV = "OLLAMA_HOST"
_OLLAMA_PADRAO = "http://localhost:11434"


def ollama_host() -> str:
    """A raiz do Ollama, com esquema garantido.

    `OLLAMA_HOST=127.0.0.1:11435` sem esquema e a forma que o proprio Ollama
    documenta, entao aceita-la nao e conveniencia: e ler a variavel como ela e
    escrita na pratica. Sem isto, `httpx` levantaria "Request URL is missing an
    'http://'", que nao aponta para a variavel de ambiente.
    """
    bruto = (os.environ.get(_OLLAMA_HOST_ENV) or "").strip()
    if not bruto:
        return _OLLAMA_PADRAO
    if "://" not in bruto:
        bruto = f"http://{bruto}"
    return bruto.rstrip("/")


def ollama_base_url() -> str:
    """A base do endpoint compativel com OpenAI: `{host}/v1`.

    A barra sobrando no fim do host daria `//v1`, e o 404 resultante sairia do
    provedor — erro de configuracao aparecendo como falha do juiz tres telas
    adiante de onde daria para entender.
    """
    return f"{ollama_host()}/v1"


#: Os provedores conhecidos, em ORDEM DE PRECEDENCIA para a deteccao
#: automatica.
#:
#: Nome de modelo envelhece mais rapido que codigo, e estes defaults vao
#: envelhecer. Envelhecer alto: se o provedor recusar o modelo, o erro traz o
#: nome recusado e a variavel de override — `OpenAICompatBackend._post` repassa
#: o corpo da resposta, e `ClaudeBackend` repassa o status.
PROVIDERS: tuple[Provider, ...] = (
    Provider(
        name="anthropic",
        label="Claude API",
        family="anthropic",
        key_envs=("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"),
        model_env=_CLAUDE_MODEL_ENV,
        default_model=CLAUDE_MODEL,
        base_url=None,  # SDK proprio: structured outputs e cache sao GA aqui
    ),
    Provider(
        name="openai",
        label="OpenAI",
        family="openai",
        key_envs=("OPENAI_API_KEY",),
        model_env="JUDGE_OPENAI_MODEL",
        default_model="gpt-5",
        base_url="https://api.openai.com/v1",
    ),
    Provider(
        name="gemini",
        label="Gemini",
        family="google",
        key_envs=("GEMINI_API_KEY", "GOOGLE_API_KEY"),
        model_env="JUDGE_GEMINI_MODEL",
        default_model="gemini-2.5-pro",
        # O Google publica uma camada compativel com OpenAI. Usar `chat/
        # completions` aqui em vez do SDK nativo do Gemini evita uma dependencia
        # e um terceiro caminho de erro; a validacao do veredito e feita com
        # Pydantic do lado do cliente de qualquer forma, entao um provedor que
        # ignore `response_format` falha alto em vez de passar texto livre.
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
    ),
)

PROVIDERS_BY_NAME: dict[str, Provider] = {p.name: p for p in PROVIDERS}

#: Familia por nome de provedor, para a checagem de composicao do juri.
FAMILY_OF: dict[str, str] = {
    **{p.name: p.family for p in PROVIDERS},
    # Aliases de transporte usados em perfis versionados. O Foundry e o local
    # de deployment; a familia continua sendo a do modelo que esta por tras.
    "foundry-openai": "openai",
    "foundry-claude": "anthropic",
}


class JudgeError(RuntimeError):
    """Falha do juiz com mensagem acionavel, nunca stacktrace (spec §9)."""


# ── O destino remoto chamando ferramenta ─────────────────────────────────
#
# O remoto fazia UMA chamada de texto sem `tools`, e respondia "no momento nao
# consigo consultar o catalogo" — medido contra o endpoint de verdade. Todo turno
# que escalava por pergunta de catalogo entregava resposta PIOR que a local, que
# e justamente o tipo de pergunta que escala.
#
# O laco agentico nao e reescrito aqui: `Orchestrator._run_one` ja fecha o ciclo
# pedido -> executa -> devolve -> repete, com teto de iteracoes e emissao de
# eventos. O que falta e o transporte falar `tools` — e duas traducoes de
# dialeto, porque o formato do laco e o do Ollama e o do endpoint e o da OpenAI.


@dataclass(frozen=True)
class RemoteToolCall:
    """Uma ferramenta que o destino remoto pediu, com argumentos JA em objeto."""

    name: str
    arguments: dict
    id: str | None = None


@dataclass(frozen=True)
class RemoteTurn:
    """Uma volta do laco no destino remoto: o que ele disse e o que ele pediu."""

    text: str
    tool_calls: tuple[RemoteToolCall, ...] = ()
    finish_reason: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0


def _argumentos_como_texto(valor) -> str:
    """`arguments` no fio da OpenAI e STRING JSON, nunca objeto.

    `_run_one` monta a chamada com dicionario, que e o dialeto do Ollama. Mandar
    dicionario para a OpenAI devolve 400; reserializar uma string que ja e JSON
    transformaria `{"a":1}` em `"{\\"a\\":1}"`. Por isso o tipo decide.
    """
    if isinstance(valor, str):
        return valor
    return json.dumps(valor or {}, ensure_ascii=False)


def _mensagens_para_openai(mensagens: list[dict]) -> list[dict]:
    """O historico do laco traduzido para o fio da OpenAI. NAO muta a entrada.

    Nao mutar e requisito: `_run_one` reusa a mesma lista `working` entre
    rodadas, e reescrever no lugar corromperia o laco a partir da segunda volta.

    Chamada sem `id` recebe um: `tool_call_id` e obrigatorio na resposta da
    ferramenta, e sem ele o par nao fecha e o provedor recusa a mensagem
    seguinte — erro que apareceria uma volta depois da causa.
    """
    saida: list[dict] = []
    for indice, mensagem in enumerate(mensagens):
        chamadas = mensagem.get("tool_calls")
        if not chamadas:
            saida.append(mensagem)
            continue
        traduzidas = []
        for posicao, chamada in enumerate(chamadas):
            funcao = chamada.get("function") or {}
            traduzidas.append(
                {
                    "id": chamada.get("id") or f"call_{indice}_{posicao}",
                    "type": "function",
                    "function": {
                        "name": funcao.get("name", ""),
                        "arguments": _argumentos_como_texto(funcao.get("arguments")),
                    },
                }
            )
        saida.append({**mensagem, "tool_calls": traduzidas})
    return saida


def _ferramentas_chamadas(mensagem: dict) -> tuple[RemoteToolCall, ...]:
    """As chamadas da resposta, com `arguments` convertido de string para objeto.

    Sempre `json.loads`, nunca casamento de string: o mesmo modelo escapa unicode
    e barra de formas diferentes entre chamadas, e comparar texto serializado
    falha de um jeito que nao aparece em teste.

    Argumento malformado vira `{}` em vez de excecao: a ferramenta recusa, o
    modelo tenta de novo, e isso e o laco funcionando. Derrubar o turno por causa
    de uma virgula seria pior.
    """
    chamadas: list[RemoteToolCall] = []
    for chamada in mensagem.get("tool_calls") or []:
        funcao = (chamada or {}).get("function") or {}
        nome = funcao.get("name")
        if not nome:
            # Chamada sem nome nao e executavel; guardar produziria
            # `unknown_tool` numa volta seguinte, longe da causa.
            continue
        bruto = funcao.get("arguments")
        if isinstance(bruto, dict):
            argumentos = bruto
        else:
            try:
                argumentos = json.loads(bruto) if bruto else {}
            except (TypeError, ValueError):
                argumentos = {}
        if not isinstance(argumentos, dict):
            argumentos = {}
        chamadas.append(
            RemoteToolCall(name=nome, arguments=argumentos, id=chamada.get("id"))
        )
    return tuple(chamadas)


class JudgeBackend(Protocol):
    """O contrato. Uma funcao: julgar um payload."""

    name: str
    label: str
    model: str

    def judge(
        self, payload: JudgePayload, schema: type[BaseModel] = Judgment
    ) -> BaseModel: ...

    def generate(self, payload: JudgePayload, *, max_tokens: int = 1024) -> str: ...


# ── Claude (Anthropic SDK) ───────────────────────────────────────────────


@dataclass
class ClaudeBackend:
    """Anthropic SDK. `via_foundry` troca so a construcao do client."""

    via_foundry: bool = False
    model: str = field(default_factory=claude_model)

    @property
    def name(self) -> str:
        return "foundry-claude" if self.via_foundry else "anthropic"

    @property
    def label(self) -> str:
        return "Claude via Microsoft Foundry" if self.via_foundry else "Claude API"

    def judge(
        self, payload: JudgePayload, schema: type[BaseModel] = Judgment
    ) -> BaseModel:
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover - depende do ambiente
            raise JudgeError("The `anthropic` package is not installed. Run `uv sync`.") from exc

        try:
            client = anthropic.AnthropicFoundry() if self.via_foundry else anthropic.Anthropic()
        except anthropic.AnthropicError as exc:
            raise JudgeError(f"{self.label}: {exc}") from exc

        try:
            response = client.messages.parse(
                model=self.model,
                max_tokens=2000,
                # A rubrica e identica em todos os casos: cacheada, deixa de ser
                # cobrada como entrada nova a cada caso da bateria.
                system=[
                    {
                        "type": "text",
                        "text": payload.system,
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
                messages=[{"role": "user", "content": payload.user}],
                output_format=schema,
                output_config={"effort": "medium"},
            )
        except anthropic.AuthenticationError as exc:
            raise JudgeError(f"{self.label}: invalid credential.") from exc
        except anthropic.RateLimitError as exc:
            raise JudgeError(f"{self.label}: limite atingido. Tente em instantes.") from exc
        except anthropic.APIConnectionError as exc:
            raise JudgeError(f"{self.label}: no connection.") from exc
        except anthropic.APIStatusError as exc:
            raise JudgeError(f"{self.label} devolveu erro {exc.status_code}.") from exc

        return response.parsed_output

    def generate(self, payload: JudgePayload, *, max_tokens: int = 1024) -> str:
        """Texto livre, sem schema.

        Separado de `judge` porque as formas divergem: julgar devolve estrutura
        validada, gerar devolve resposta. Forcar `output_format` aqui truncaria
        a resposta na forma do veredito — que e o motivo de o gerador nao poder
        simplesmente reusar `judge`.
        """
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover - depende do ambiente
            raise JudgeError("The `anthropic` package is not installed. Run `uv sync`.") from exc

        try:
            client = anthropic.AnthropicFoundry() if self.via_foundry else anthropic.Anthropic()
        except anthropic.AnthropicError as exc:
            raise JudgeError(f"{self.label}: {exc}") from exc

        try:
            resposta = client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=payload.system,
                messages=[{"role": "user", "content": payload.user}],
            )
        except anthropic.AuthenticationError as exc:
            raise JudgeError(f"{self.label}: invalid credential.") from exc
        except anthropic.RateLimitError as exc:
            raise JudgeError(f"{self.label}: limite atingido. Tente em instantes.") from exc
        except anthropic.APIConnectionError as exc:
            raise JudgeError(f"{self.label}: no connection.") from exc
        except anthropic.APIStatusError as exc:
            raise JudgeError(f"{self.label} devolveu erro {exc.status_code}.") from exc

        return "".join(b.text for b in resposta.content if getattr(b, "type", "") == "text")


# ── Generico: qualquer `chat/completions` ────────────────────────────────


def _hardened_schema(modelo: type[BaseModel] = Judgment) -> dict:
    """
    JSON Schema do veredito, endurecido para o modo `strict`.

    Provedores que suportam `strict` exigem `additionalProperties: false` e
    todos os campos em `required` — o Pydantic nao emite assim por padrao.

    Recebe o MODELO por parametro porque `Judgment` nao e o unico formato de
    saida: o protocolo pontual devolve `PointwiseJudgment`, e com o schema
    cravado aqui nenhum protocolo alem do pareado conseguiria existir.
    """
    schema = modelo.model_json_schema()

    def endurece(node: dict) -> None:
        if node.get("type") == "object" or "properties" in node:
            node["additionalProperties"] = False
            node["required"] = list(node.get("properties", {}))
        for filho in node.get("properties", {}).values():
            endurece(filho)
        for chave in ("items", "$defs"):
            alvo = node.get(chave)
            if isinstance(alvo, dict):
                if chave == "$defs":
                    for definicao in alvo.values():
                        endurece(definicao)
                else:
                    endurece(alvo)

    endurece(schema)
    return schema


# ── O dialeto do endpoint, descoberto e nao tabelado ─────────────────────
#
# `chat/completions` nao e um protocolo, e uma familia de dialetos. Os modelos
# de raciocinio da OpenAI — e os deployments deles no Foundry — recusam dois
# parametros que todo o resto aceita:
#
#   400 unsupported_parameter  'max_tokens' ... Use 'max_completion_tokens'
#   400 unsupported_value      'temperature' does not support 0
#
# A saida obvia seria uma tabela de nome de modelo para dialeto. Ela envelhece:
# nome de modelo muda toda semana, e a tabela erra em silencio — manda o corpo
# errado e o juiz "nao responde", tres telas adiante de onde daria para
# entender. Foi exatamente o que aconteceu: 100% dos turnos escalaram por
# abstencao do juiz durante uma demonstracao.
#
# Entao o dialeto e NEGOCIADO. Manda-se o corpo canonico, le-se a recusa, e ela
# diz qual e o ajuste — o proprio provedor e a tabela, e ela nunca fica velha.
# O custo e um 400 na primeira chamada de cada instancia; depois disso o ajuste
# fica guardado e as seguintes ja saem certas.


def _ajuste_para(erro: str) -> str | None:
    """Qual ajuste este 400 esta pedindo, ou `None` se nao for um que sabemos.

    Devolver `None` para o desconhecido e o que impede laco: um 400 de modelo
    inexistente seria reescrito para sempre se qualquer recusa virasse ajuste.
    """
    baixo = (erro or "").casefold()
    if "max_tokens" in baixo and "max_completion_tokens" in baixo:
        return "max_completion_tokens"
    if "temperature" in baixo and "does not support" in baixo:
        return "sem_temperature"
    return None


def _com_ajustes(corpo: dict, ajustes: set[str]) -> dict:
    """O corpo reescrito no dialeto ja descoberto. NAO muta o original.

    Nao mutar importa: `judge` e `generate` montam o corpo uma vez e o passam
    adiante; reescrever no lugar faria a segunda tentativa sair diferente da
    primeira sem ninguem ter pedido.
    """
    saida = dict(corpo)
    if "max_completion_tokens" in ajustes and "max_tokens" in saida:
        saida["max_completion_tokens"] = saida.pop("max_tokens")
    if "sem_temperature" in ajustes:
        # Removida, e nao fixada em 1: o valor padrao do provedor e o unico que
        # ele aceita, e escreve-lo seria afirmar uma escolha que nao e nossa.
        saida.pop("temperature", None)
    return saida


@dataclass
class OpenAICompatBackend:
    """
    Qualquer endpoint que fale `POST {base_url}/chat/completions`.

    Cobre os modelos nao-Claude do Foundry (Mistral, Llama, Phi…), os
    provedores compativeis com OpenAI, e modelos locais.

    **A validacao do veredito e feita aqui com Pydantic, nao delegada ao
    provedor.** `response_format` e pedido como dica, mas o suporte a
    `json_schema` varia — e um provedor que ignore o parametro devolveria texto
    livre que passaria despercebido. Validar do lado do cliente e o que garante
    que um `Judgment` valido significa a mesma coisa em todos os backends.
    """

    base_url: str
    api_key: str
    model: str
    timeout: float = 120.0
    #: Nome amigavel do provedor, quando ele e conhecido. Sem isto, "OpenAI"
    #: apareceria na interface como `gpt-5 (api.openai.com)` — correto e
    #: desnecessariamente cru para um provedor que tem nome.
    label_override: str | None = None

    name: str = "openai-compat"

    #: Ajustes de dialeto ja descobertos NESTA instancia. Ver `_ajuste_para`.
    #:
    #: Fora do `repr` e da comparacao de proposito: e estado aprendido, nao
    #: identidade do backend. Dois backends do mesmo endpoint continuam iguais
    #: tendo um deles ja pago o 400 de descoberta e o outro nao.
    _ajustes: set[str] = field(default_factory=set, repr=False, compare=False)

    @property
    def label(self) -> str:
        if self.label_override:
            return f"{self.label_override} · {self.model}"
        return f"{self.model} ({httpx.URL(self.base_url).host})"

    def _post(self, corpo: dict) -> dict:
        """O transporte, compartilhado por `judge` e `generate`.

        Extraido porque os dois falam com o mesmo endpoint e precisam do mesmo
        tratamento de erro; duplicar isso significaria duas listas de codigo
        HTTP para manter em sincronia.
        """
        url = f"{self.base_url.rstrip('/')}/chat/completions"
        # Dois headers de propósito: `Authorization` e o padrao da OpenAI;
        # `api-key` e o que o Azure/Foundry espera. Mandar os dois evita uma
        # variavel de configuracao a mais so para dizer qual dialeto usar.
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "api-key": self.api_key,
            "Content-Type": "application/json",
        }

        # Ate tres tentativas porque o 400 reporta UM parametro por vez, e o
        # corpo do juiz manda dois que podem ser recusados. Corrigir so o
        # primeiro deixaria a chamada morrendo no segundo — que foi o sintoma.
        for _ in range(3):
            try:
                resp = httpx.post(
                    url,
                    json=_com_ajustes(corpo, self._ajustes),
                    headers=headers,
                    timeout=self.timeout,
                )
            except httpx.RequestError as exc:
                raise JudgeError(
                    f"{self.label}: no connection ({exc.__class__.__name__})."
                ) from exc

            if resp.status_code != 400:
                break
            ajuste = _ajuste_para(resp.text)
            if ajuste is None:
                # Nao sabemos ajustar este 400: ele e um erro real e sobe.
                break
            # `add` e idempotente de proposito. No juri com swap, duas threads
            # podem receber a mesma recusa antes de uma delas registrar o
            # ajuste. A segunda precisa repetir com o estado compartilhado, e
            # nao transformar a corrida numa abstencao. O limite do `for`
            # continua impedindo laco caso o provedor repita a recusa.
            self._ajustes.add(ajuste)

        if resp.status_code in (401, 403):
            raise JudgeError(f"{self.label}: invalid credential, or no permission.")
        if resp.status_code == 429:
            raise JudgeError(f"{self.label}: limite atingido. Tente em instantes.")
        if resp.status_code >= 400:
            raise JudgeError(f"{self.label} devolveu erro {resp.status_code}: {resp.text[:200]}")

        try:
            return resp.json()
        except ValueError as exc:
            raise JudgeError(f"{self.label}: response is not JSON.") from exc

    def judge(
        self, payload: JudgePayload, schema: type[BaseModel] = Judgment
    ) -> BaseModel:
        corpo = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": payload.system},
                {"role": "user", "content": payload.user},
            ],
            "max_tokens": 2000,
            "temperature": 0,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    # O nome vai para o provedor e aparece em log de erro dele.
                    "name": schema.__name__.lower(),
                    "schema": _hardened_schema(schema),
                    "strict": True,
                },
            },
        }

        dados = self._post(corpo)
        try:
            conteudo = dados["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise JudgeError(
                f"{self.label}: resposta fora do formato chat/completions."
            ) from exc

        try:
            return schema.model_validate_json(conteudo)
        except ValueError as exc:
            raise JudgeError(
                f"{self.label}: the verdict did not follow the schema. "
                "The provider may not support `response_format: json_schema`."
            ) from exc

    def generate(self, payload: JudgePayload, *, max_tokens: int = 1024) -> str:
        """Texto livre. Mesmo transporte de `judge`, sem `response_format`.

        Pedir schema numa tarefa de geracao truncaria a resposta na forma do
        veredito, e e por isso que gerar nao pode ser `judge` com outro modelo.
        """
        corpo = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": payload.system},
                {"role": "user", "content": payload.user},
            ],
            "max_tokens": max_tokens,
        }
        dados = self._post(corpo)
        try:
            return dados["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise JudgeError(
                f"{self.label}: resposta fora do formato chat/completions."
            ) from exc

    def chat(
        self,
        mensagens: list[dict],
        *,
        tools: list[dict] | None = None,
        max_tokens: int = 1024,
    ) -> RemoteTurn:
        """UMA volta de conversa, com ferramentas. Nao fecha o laco.

        Separado de `generate` porque `generate` devolve texto e nao tem como
        expressar "o modelo pediu uma ferramenta". Quem fecha o laco e
        `Orchestrator._run_one`, que ja existe — esta funcao e so o transporte
        que ele estava faltando.

        `tools` ausente NAO manda a chave: `tools: []` e diferente de ausente, e
        alguns provedores recusam a lista vazia.
        """
        corpo: dict = {
            "model": self.model,
            "messages": _mensagens_para_openai(mensagens),
            "max_tokens": max_tokens,
        }
        if tools:
            corpo["tools"] = tools

        dados = self._post(corpo)
        try:
            escolha = dados["choices"][0]
            mensagem = escolha["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise JudgeError(
                f"{self.label}: resposta fora do formato chat/completions."
            ) from exc

        uso = dados.get("usage") or {}
        return RemoteTurn(
            text=mensagem.get("content") or "",
            tool_calls=_ferramentas_chamadas(mensagem),
            finish_reason=escolha.get("finish_reason") or "",
            prompt_tokens=int(uso.get("prompt_tokens") or 0),
            completion_tokens=int(uso.get("completion_tokens") or 0),
        )


# ── Deteccao ─────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class BackendInfo:
    """O que a UI precisa saber sem tocar em credencial."""

    backend: JudgeBackend | None
    label: str
    model: str | None = None
    reason: str | None = None
    #: Nome do provedor escolhido — entra no manifesto do run.
    provider: str | None = None
    #: Outros provedores com credencial presente. Existe para a interface poder
    #: dizer "escolhi anthropic; openai tambem estava disponivel": com duas
    #: chaves no shell, silenciar a alternativa esconde por que o juiz do run
    #: de hoje nao e o de ontem.
    also_available: tuple[str, ...] = ()
    #: Preferencia do perfil que NAO pudemos atender, quando houve substituicao.
    #:
    #: `None` quando a preferencia foi atendida ou nao havia nenhuma. Existe
    #: porque escolher em silencio esconderia um fato da medicao: a identidade do
    #: destino remoto e parte do que o run afirma, e "pedi X, respondeu Y" nao e
    #: a mesma coisa que "pedi X, respondeu X".
    substituiu: str | None = None


def available_providers() -> tuple[str, ...]:
    """Provedores com credencial no ambiente. Nao devolve a credencial."""
    return tuple(p.name for p in PROVIDERS if p.key())


def build_backend(provider: str, model: str | None = None) -> JudgeBackend:
    """Constroi o backend de um provedor DECLARADO, pelo nome.

    Separado de `detect_backend` porque as duas perguntas sao diferentes:
    detectar responde "o que da para usar aqui?", construir responde "monte
    exatamente este". O juri precisa da segunda — um assento que pediu Gemini
    e recebeu Claude porque era o que estava configurado destruiria a
    independencia que e a razao de o painel existir, e faria isso em silencio.

    Levanta `JudgeError` com o nome da variavel que falta.
    """
    if provider in ("compat", "openai-compat", "foundry-openai"):
        base_url = os.environ.get(_COMPAT_BASE_URL)
        chave = os.environ.get(_COMPAT_KEY)
        alvo = model or os.environ.get(_COMPAT_MODEL)
        faltando = [
            nome
            for nome, valor in (
                (_COMPAT_BASE_URL, base_url),
                (_COMPAT_KEY, chave),
                (_COMPAT_MODEL, alvo),
            )
            if not valor
        ]
        if faltando:
            raise JudgeError(
                f"Backend '{provider}' requested, but these variables are missing: {', '.join(faltando)}."
            )
        return OpenAICompatBackend(base_url=base_url, api_key=chave, model=alvo)

    if provider == "ollama":
        # O ASSENTO LOCAL DO JURI.
        #
        # Nao ha backend novo: o Ollama fala `chat/completions` em `/v1`, e a
        # validacao do veredito e feita com Pydantic do lado do cliente de
        # qualquer forma. E o que torna um juri numa maquina so barato — dois
        # modelos de familias diferentes no disco, sem chave nenhuma.
        #
        # `model` e OBRIGATORIO, e nao ha padrao. E a mesma regra que o resto
        # desta funcao carrega: um assento que pediu Gemini e recebeu Claude
        # porque era o que estava configurado destroi a independencia que e a
        # razao de o painel existir. Localmente o risco e igual — cair num
        # modelo qualquer do disco poria no painel um jurado que ninguem
        # escolheu, e possivelmente da familia do candidato.
        if not model:
            raise JudgeError(
                "Backend 'ollama' requested with no model. A jury seat has no "
                "default: name the model, as in `gemma3:4b`."
            )
        return OpenAICompatBackend(
            base_url=ollama_base_url(),
            # O Ollama ignora a credencial, mas o cabecalho e obrigatorio no
            # protocolo. String fixa em vez de vazia: vazia viraria
            # `Authorization: Bearer `, que alguns proxies recusam.
            api_key="ollama",
            model=model,
            label_override="Ollama",
        )

    if provider == "foundry-claude":
        if not os.environ.get(_FOUNDRY_KEY):
            raise JudgeError(f"Backend 'foundry-claude' requested, but {_FOUNDRY_KEY} is not set.")
        if not (os.environ.get(_FOUNDRY_RESOURCE) or os.environ.get(_FOUNDRY_BASE_URL)):
            raise JudgeError(
                f"Backend 'foundry-claude': {_FOUNDRY_RESOURCE} (or {_FOUNDRY_BASE_URL}) is missing."
            )
        return ClaudeBackend(via_foundry=True, model=model or claude_model())

    conhecido = PROVIDERS_BY_NAME.get(provider)
    if conhecido is None:
        raise JudgeError(
            f"Provedor desconhecido: '{provider}'. "
            f"Conhecidos: {', '.join(sorted(PROVIDERS_BY_NAME))}, compat, "
            "foundry-openai, foundry-claude."
        )

    chave = conhecido.key()
    if not chave:
        raise JudgeError(
            f"Backend '{provider}' requested, but no credential was found. "
            f"Export {' or '.join(conhecido.key_envs)}."
        )

    if conhecido.base_url is None:
        return ClaudeBackend(model=conhecido.model(model))

    # A chave nao vem do `Provider` por argumento: ela e lida do ambiente aqui,
    # no ultimo momento, para nao ficar guardada num objeto que alguem possa
    # serializar por acidente — o manifesto do run e escrito a partir de
    # objetos como este.
    return OpenAICompatBackend(
        base_url=conhecido.base_url,
        api_key=chave,
        model=conhecido.model(model),
        label_override=conhecido.label,
    )


def detect_backend() -> BackendInfo:
    """
    Escolhe o backend pelo ambiente.

    0. `JUDGE_PROVIDER` — nome explicito, ganha de tudo.
    1. `JUDGE_BASE_URL` + `JUDGE_API_KEY` + `JUDGE_MODEL` — endpoint arbitrario;
       quem configurou os tres quis exatamente isso.
    2. Os provedores de `PROVIDERS`, na ordem em que aparecem la: `anthropic`,
       `openai`, `gemini`. Claude primeiro porque as features que o juiz usa
       (structured outputs, effort, prompt caching) sao GA no SDK proprio.
    3. `ANTHROPIC_FOUNDRY_*` — Claude no Foundry.

    Precedencia resolve o empate, mas nao o esconde: `also_available` diz quais
    outros provedores tinham credencial. Ter `ANTHROPIC_API_KEY` e
    `OPENAI_API_KEY` no mesmo shell e o caso comum, e "qual juiz rodou" e um
    dado do experimento — nao pode depender da ordem de um `if` sem que ninguem
    veja.
    """
    disponiveis = available_providers()

    escolhido = os.environ.get(_PROVIDER_ENV)
    if escolhido:
        try:
            b = build_backend(escolhido)
        except JudgeError as exc:
            return BackendInfo(
                backend=None,
                label=f"Provedor '{escolhido}'",
                reason=str(exc),
                provider=escolhido,
                also_available=disponiveis,
            )
        return BackendInfo(
            backend=b,
            label=b.label,
            model=b.model,
            provider=escolhido,
            also_available=tuple(p for p in disponiveis if p != escolhido),
        )

    base_url = os.environ.get(_COMPAT_BASE_URL)
    compat_key = os.environ.get(_COMPAT_KEY)
    compat_model = os.environ.get(_COMPAT_MODEL)
    if base_url or compat_key or compat_model:
        faltando = [
            nome
            for nome, valor in (
                (_COMPAT_BASE_URL, base_url),
                (_COMPAT_KEY, compat_key),
                (_COMPAT_MODEL, compat_model),
            )
            if not valor
        ]
        if faltando:
            return BackendInfo(
                backend=None,
                label="Endpoint compativel",
                reason=f"Missing variables: {', '.join(faltando)}.",
                also_available=disponiveis,
            )
        b = OpenAICompatBackend(base_url=base_url, api_key=compat_key, model=compat_model)
        return BackendInfo(
            backend=b, label=b.label, model=b.model,
            provider="compat", also_available=disponiveis,
        )

    for provedor in PROVIDERS:
        if not provedor.key():
            continue
        b = build_backend(provedor.name)
        return BackendInfo(
            backend=b,
            label=b.label,
            model=b.model,
            provider=provedor.name,
            also_available=tuple(p for p in disponiveis if p != provedor.name),
        )

    if os.environ.get(_FOUNDRY_KEY):
        # `resource` e `base_url` sao mutuamente exclusivos no SDK e um dos dois
        # e obrigatorio. Chave sem nenhum deles so quebraria na chamada — dizer
        # agora poupa uma bateria inteira.
        if not (os.environ.get(_FOUNDRY_RESOURCE) or os.environ.get(_FOUNDRY_BASE_URL)):
            return BackendInfo(
                backend=None,
                label="Claude via Microsoft Foundry",
                reason=(
                    f"{_FOUNDRY_KEY} is set, but {_FOUNDRY_RESOURCE} "
                    f"(or {_FOUNDRY_BASE_URL}) is missing."
                ),
            )
        b = ClaudeBackend(via_foundry=True)
        return BackendInfo(
            backend=b, label=b.label, model=b.model, provider="foundry-claude"
        )

    return BackendInfo(
        backend=None,
        label="—",
        reason=(
            "No credential for the judge. Export one of these:\n"
            + "\n".join(
                f"  {p.key_envs[0]:<24} {p.label}" for p in PROVIDERS
            )
            + f"\n\nOr, for any chat/completions-compatible endpoint:\n"
            f"  {_COMPAT_BASE_URL} + {_COMPAT_KEY} + {_COMPAT_MODEL}\n"
            f"Or, for Claude on Microsoft Foundry:\n"
            f"  {_FOUNDRY_KEY} + {_FOUNDRY_RESOURCE}\n\n"
            f"With more than one configured, {_PROVIDER_ENV} picks which."
        ),
    )


def resolver_remoto(preferencia: str | None, modelo: str | None) -> BackendInfo:
    """O destino remoto: o perfil declara PREFERENCIA, a maquina resolve.

    ## Por que preferencia e nao exigencia

    `profile.yaml` cravava `remote.backend: anthropic`. Num projeto local e open
    source isso e defeito de fabrica: quem escreveu o perfil tinha uma credencial,
    e quem baixa tem outra. Uma pessoa tem Foundry, a maioria tem a API da
    Anthropic, outra tem OpenAI — e o MESMO perfil precisa servir aos tres, senao
    a primeira coisa que a plataforma faz e recusar de trabalhar.

    ## E as duas metades discordavam

    `delphi remote` chamava `detect_backend()` — ja rodava com qualquer credencial,
    ignorando o `backend` declarado. O Relay chamava
    `build_backend(perfil.remote.backend)` — exigia o backend exato. Na maquina em
    que so existe a credencial do Foundry, o lote geraria e a tela diria "sem
    destino remoto": duas respostas para a mesma pergunta, e a divergencia so
    aparece para quem usa as duas.

    Agora ha UMA resolucao, e as duas a chamam.

    ## O que ela NAO faz: escolher em silencio

    `substituiu` carrega a preferencia que nao pudemos atender. A identidade do
    destino remoto e parte da medicao — o run registra quem RESPONDEU, nao quem
    foi pedido —, e substituir sem dizer transformaria isso em ficcao.

    E o MODELO nao viaja com a substituicao: `claude-sonnet-5` num backend da
    OpenAI seria um 404 do provedor, tres passos depois de a troca ter acontecido
    calada. Modelo pertence a provedor.
    """
    if preferencia:
        try:
            b = build_backend(preferencia, modelo)
        except JudgeError:
            pass
        else:
            return BackendInfo(
                backend=b,
                label=b.label,
                model=b.model,
                provider=preferencia,
                also_available=tuple(
                    p for p in available_providers() if p != preferencia
                ),
            )

    # A preferencia nao deu, ou nao havia. Cai na deteccao — e o modelo declarado
    # fica de fora dela, por pertencer ao provedor que nao respondeu.
    info = detect_backend()
    if info.backend is None:
        return BackendInfo(
            backend=None,
            label=info.label,
            reason=(
                (f"O perfil pede o destino remoto '{preferencia}' e "
                 if preferencia
                 else "")
                + "nao ha credencial de nenhum provedor no ambiente. Qualquer uma "
                "destas serve:\n"
                + "\n".join(f"  {p.key_envs[0]:<28} {p.label}" for p in PROVIDERS)
                + f"\n  {_FOUNDRY_KEY:<28} Claude via Microsoft Foundry"
                + f" (+ {_FOUNDRY_RESOURCE})"
            ),
            provider=None,
        )

    return BackendInfo(
        backend=info.backend,
        label=info.label,
        model=info.model,
        provider=info.provider,
        also_available=info.also_available,
        substituiu=preferencia if preferencia != info.provider else None,
    )
