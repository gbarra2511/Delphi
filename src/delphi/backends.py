"""Provedores do juiz.

Mesma ideia do `RuntimeAdapter` (spec §5): uma interface com implementacoes
intercambiaveis, para que trocar de provedor seja escolher outro backend — nao
reescrever o juiz.

Dois backends existem:

- `ClaudeBackend` — SDK da Anthropic, contra a Claude API de primeira mao ou
  contra um deployment Claude no Microsoft Foundry.
- `OpenAICompatBackend` — HTTP puro contra qualquer endpoint compativel com
  `chat/completions`. E por aqui que entram Mistral e os demais modelos do
  Foundry, e tambem qualquer modelo servido localmente.

A escolha sai do ambiente, nunca da interface: chave de API nao passa pela UI.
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
#: fornecedor nenhum — servem para Foundry/Mistral, OpenAI, Groq ou um vLLM
#: local.
_COMPAT_BASE_URL = "JUDGE_BASE_URL"
_COMPAT_KEY = "JUDGE_API_KEY"
_COMPAT_MODEL = "JUDGE_MODEL"


class JudgeError(RuntimeError):
    """Falha do juiz com mensagem acionavel, nunca stacktrace (spec §9)."""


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
            raise JudgeError("Pacote `anthropic` nao instalado. Rode `uv sync`.") from exc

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
            raise JudgeError(f"{self.label}: credencial invalida.") from exc
        except anthropic.RateLimitError as exc:
            raise JudgeError(f"{self.label}: limite atingido. Tente em instantes.") from exc
        except anthropic.APIConnectionError as exc:
            raise JudgeError(f"{self.label}: sem conexao.") from exc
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
            raise JudgeError("Pacote `anthropic` nao instalado. Rode `uv sync`.") from exc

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
            raise JudgeError(f"{self.label}: credencial invalida.") from exc
        except anthropic.RateLimitError as exc:
            raise JudgeError(f"{self.label}: limite atingido. Tente em instantes.") from exc
        except anthropic.APIConnectionError as exc:
            raise JudgeError(f"{self.label}: sem conexao.") from exc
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

    name: str = "openai-compat"

    @property
    def label(self) -> str:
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

        try:
            resp = httpx.post(url, json=corpo, headers=headers, timeout=self.timeout)
        except httpx.RequestError as exc:
            raise JudgeError(f"{self.label}: sem conexao ({exc.__class__.__name__}).") from exc

        if resp.status_code in (401, 403):
            raise JudgeError(f"{self.label}: credencial invalida ou sem permissao.")
        if resp.status_code == 429:
            raise JudgeError(f"{self.label}: limite atingido. Tente em instantes.")
        if resp.status_code >= 400:
            raise JudgeError(f"{self.label} devolveu erro {resp.status_code}: {resp.text[:200]}")

        try:
            return resp.json()
        except ValueError as exc:
            raise JudgeError(f"{self.label}: resposta nao e JSON.") from exc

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
                f"{self.label}: o veredito nao seguiu o schema. "
                "O provedor pode nao suportar `response_format: json_schema`."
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


# ── Deteccao ─────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class BackendInfo:
    """O que a UI precisa saber sem tocar em credencial."""

    backend: JudgeBackend | None
    label: str
    model: str | None = None
    reason: str | None = None


def detect_backend() -> BackendInfo:
    """
    Escolhe o backend pelo ambiente, em ordem de estabilidade.

    1. `JUDGE_BASE_URL` + `JUDGE_API_KEY` + `JUDGE_MODEL` — explicito, entao
       ganha de tudo: quem configurou isso quis exatamente isso.
    2. `ANTHROPIC_API_KEY` — Claude de primeira mao. Vem antes do Foundry
       porque as features que o juiz usa (structured outputs, effort, prompt
       caching) sao GA aqui e beta la.
    3. `ANTHROPIC_FOUNDRY_*` — Claude no Foundry.
    """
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
                reason=f"Faltam variaveis: {', '.join(faltando)}.",
            )
        b = OpenAICompatBackend(base_url=base_url, api_key=compat_key, model=compat_model)
        return BackendInfo(backend=b, label=b.label, model=b.model)

    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        b = ClaudeBackend()
        return BackendInfo(backend=b, label=b.label, model=b.model)

    if os.environ.get(_FOUNDRY_KEY):
        # `resource` e `base_url` sao mutuamente exclusivos no SDK e um dos dois
        # e obrigatorio. Chave sem nenhum deles so quebraria na chamada — dizer
        # agora poupa uma bateria inteira.
        if not (os.environ.get(_FOUNDRY_RESOURCE) or os.environ.get(_FOUNDRY_BASE_URL)):
            return BackendInfo(
                backend=None,
                label="Claude via Microsoft Foundry",
                reason=(
                    f"{_FOUNDRY_KEY} definida, mas falta {_FOUNDRY_RESOURCE} "
                    f"(ou {_FOUNDRY_BASE_URL})."
                ),
            )
        b = ClaudeBackend(via_foundry=True)
        return BackendInfo(backend=b, label=b.label, model=b.model)

    return BackendInfo(
        backend=None,
        label="—",
        reason=(
            "Sem credencial. Exporte ANTHROPIC_API_KEY, ou ANTHROPIC_FOUNDRY_API_KEY "
            f"+ {_FOUNDRY_RESOURCE}, ou {_COMPAT_BASE_URL} + {_COMPAT_KEY} + "
            f"{_COMPAT_MODEL} para qualquer endpoint compativel com chat/completions."
        ),
    )
