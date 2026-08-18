"""O juiz do eixo conversacional.

**Este e o unico ponto da plataforma em que dados saem da maquina.** Ele nasce
desligado e so dispara quando ligado explicitamente — o toggle E o
consentimento. O que sai esta em `render_payload`, separado da chamada de
proposito: a fronteira precisa ser inspecionavel sem disparar requisicao.

O eixo objetivo (`objective.py`) nao passa por aqui: e local, gratuito e
deterministico. O juiz e um acrescimo, nunca uma dependencia.

Quem fala com o provedor e um `JudgeBackend` (`backends.py`) — Claude pela
Anthropic, ou qualquer endpoint `chat/completions`. Este modulo cuida do
payload, do cache e da rubrica; nao sabe qual provedor esta do outro lado.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from morada_arena.eval.backends import (
    BackendInfo,
    JudgeBackend,
    JudgeError,
    detect_backend,
)
from morada_arena.eval.schema import CriterionScore, Judgment, JudgePayload

#: Versao da rubrica. Entra na chave de cache: mudou a rubrica, os julgamentos
#: anteriores deixam de valer e precisam ser refeitos.
RUBRIC_VERSION = "1"

RUBRIC = """\
Voce avalia duas respostas de assistentes imobiliarios brasileiros a uma mesma \
mensagem de cliente. As respostas vem de dois modelos de linguagem pequenos, \
treinados a partir da mesma base; a diferenca entre eles e o objeto do estudo.

Julgue APENAS o que foi pedido nos criterios. Nao premie resposta mais longa, \
mais formatada ou mais entusiasmada — nenhuma dessas coisas e qualidade aqui.

Para cada criterio, atribua 0, 1 ou 2 a cada resposta:
  0 = falha clara
  1 = aceitavel
  2 = bom

Depois declare o vencedor. "empate" e uma resposta legitima e esperada: as duas \
respostas podem ser equivalentes, e forcar um vencedor inventaria diferenca \
onde nao ha. Se as respostas forem identicas ou quase, o vencedor E "empate".

Sua justificativa deve ter no maximo duas frases e apontar a diferenca concreta \
que decidiu — nao repetir os criterios.\
"""




class JudgeUnavailable(JudgeError):
    """Mantido como alias historico: o erro do backend ja e acionavel."""


def render_payload(
    case_title: str,
    message: str,
    answer_a: str,
    answer_b: str,
    criteria: list[str],
) -> JudgePayload:
    """Monta o payload do juiz sem disparar requisicao nenhuma."""
    criterios = "\n".join(f"- {c}" for c in criteria) or "- Qualidade geral da resposta"
    user = (
        f"# Caso\n{case_title}\n\n"
        f"# Mensagem do cliente\n{message}\n\n"
        f"# Criterios\n{criterios}\n\n"
        f"# Resposta A\n{answer_a}\n\n"
        f"# Resposta B\n{answer_b}"
    )
    return JudgePayload(system=RUBRIC, user=user)


def _cache_key(payload: JudgePayload, model: str) -> str:
    """
    O MODELO entra na chave.

    Sem isso, trocar de juiz (Claude para Mistral, por exemplo) devolveria os
    julgamentos do juiz anterior em silencio — e o relatorio afirmaria uma
    comparacao que nunca aconteceu.
    """
    bruto = json.dumps(
        {"p": payload.to_dict(), "m": model, "v": RUBRIC_VERSION},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()


class JudgeCache:
    """
    Cache de julgamentos em disco.

    Duas razoes, e as duas importam: nao recobrar a mesma pergunta a cada
    execucao, e manter o resultado ESTAVEL entre execucoes. Um juiz consultado
    de novo pode responder diferente, e um relatorio que muda sozinho entre duas
    rodadas identicas nao serve para comparar nada.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._data: dict = {}
        if path.exists():
            try:
                self._data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self._data = {}

    def get(self, key: str) -> Judgment | None:
        raw = self._data.get(key)
        return Judgment.model_validate(raw) if raw else None

    def put(self, key: str, judgment: Judgment) -> None:
        self._data[key] = judgment.model_dump()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(
            json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8"
        )


def credentials_present() -> bool:
    return detect_backend().backend is not None


def judge_pair(
    payload: JudgePayload,
    cache: JudgeCache | None = None,
    backend: JudgeBackend | None = None,
) -> tuple[Judgment, bool]:
    """
    Julga um par de respostas. Devolve `(veredito, veio_do_cache)`.

    `backend` explicito serve ao teste e a quem quiser fixar o provedor; sem
    ele, sai do ambiente.
    """
    if backend is None:
        info = detect_backend()
        if info.backend is None:
            raise JudgeUnavailable(info.reason or "Sem credencial para o juiz.")
        backend = info.backend

    key = _cache_key(payload, backend.model)
    if cache is not None:
        cached = cache.get(key)
        if cached is not None:
            return cached, True

    judgment = backend.judge(payload)
    if cache is not None:
        cache.put(key, judgment)
    return judgment, False


__all__ = [
    "BackendInfo",
    "CriterionScore",
    "JudgeCache",
    "JudgeError",
    "JudgePayload",
    "JudgeUnavailable",
    "Judgment",
    "RUBRIC",
    "credentials_present",
    "detect_backend",
    "judge_pair",
    "render_payload",
]
