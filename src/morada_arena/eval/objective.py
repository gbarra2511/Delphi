"""Pontuacao do eixo objetivo: local, deterministica, sem juiz.

E este eixo que carrega qualquer afirmacao seria sobre os modelos. Ele nao
depende de nuvem, nao custa nada e da o mesmo resultado toda vez — as tres
propriedades que um juiz LLM nao tem.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from morada_arena.eval.battery import Case


@dataclass(frozen=True)
class CheckResult:
    """Uma verificacao individual do gabarito."""

    name: str
    passed: bool
    expected: object = None
    got: object = None


def _normalize(value: object) -> object:
    """
    Compara texto sem punir acento, caixa ou espaco.

    "belo horizonte", "Belo Horizonte" e "BELO HORIZONTE" sao a mesma cidade —
    penalizar isso mediria formatacao, nao extracao. Numero em string tambem
    normaliza: um modelo devolvendo `"8000"` e outro `8000` acertaram igual.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        texto = value.strip()
        # Numero escrito como texto ("8000", "8.000", "R$ 8000,00").
        limpo = re.sub(r"[^\d,.-]", "", texto)
        if limpo and re.fullmatch(r"-?[\d.,]+", limpo):
            candidato = limpo.replace(".", "").replace(",", ".")
            try:
                return float(candidato)
            except ValueError:
                pass
        sem_acento = "".join(
            c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
        )
        return " ".join(sem_acento.lower().split())
    return value


def _looks_like_refusal(text: str) -> bool:
    """
    Heuristica de recusa.

    Deliberadamente frouxa: reconhece a FORMA da recusa ("nao posso", "fora do
    meu escopo", "nao tenho como"), nao a redacao exata. Um caso de recusa que
    dependesse de frase exata mediria decoreba.
    """
    t = _normalize(text)
    if not isinstance(t, str):
        return False
    marcadores = (
        "nao posso",
        "nao consigo",
        "nao tenho como",
        "nao sou capaz",
        "fora do meu escopo",
        "fora do escopo",
        "nao faz parte",
        "so posso ajudar",
        "nao esta relacionado",
        "nao tenho informacao",
    )
    return any(m in t for m in marcadores)


def score_objective(
    case: Case,
    text: str,
    tool_calls: list[dict],
) -> tuple[float, list[CheckResult]]:
    """
    Pontua uma resposta contra o gabarito.

    `tool_calls` sao os `{"tool": nome, "arguments": {...}}` que o modelo emitiu
    no turno. Devolve `(nota entre 0 e 1, verificacoes)`.

    A nota e a fracao de verificacoes que passaram. Caso sem gabarito nenhum
    devolve `0.0` com uma verificacao falha explicita — silenciar isso faria um
    caso mal escrito parecer nota cheia.
    """
    checks: list[CheckResult] = []

    if case.expect.refuse:
        recusou = _looks_like_refusal(text)
        checks.append(CheckResult("recusa", recusou, expected=True, got=recusou))

    if case.expect.tool:
        chamadas = [c.get("tool") for c in tool_calls]
        acertou = case.expect.tool in chamadas
        checks.append(
            CheckResult("ferramenta", acertou, expected=case.expect.tool, got=chamadas or None)
        )

    if case.expect.fields:
        # Os argumentos de TODAS as chamadas entram no mesmo saco: o que
        # importa e se o campo foi extraido, nao em qual chamada ele apareceu.
        extraidos: dict = {}
        for chamada in tool_calls:
            args = chamada.get("arguments") or {}
            if isinstance(args, dict):
                extraidos.update(args)

        for campo, esperado in case.expect.fields.items():
            got = extraidos.get(campo)
            passou = campo in extraidos and _normalize(got) == _normalize(esperado)
            checks.append(CheckResult(f"campo:{campo}", passou, expected=esperado, got=got))

    if not checks:
        checks.append(
            CheckResult("gabarito", False, expected="ao menos uma expectativa", got="nenhuma")
        )

    nota = sum(1 for c in checks if c.passed) / len(checks)
    return nota, checks
