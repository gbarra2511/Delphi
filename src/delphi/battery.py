"""Casos de avaliacao.

Um caso e um `Scenario` com gabarito. A forma e deliberadamente a mesma
(`id`/`title`/`message`/`history`) para que um cenario da demo possa virar caso
de bateria sem conversao.

O arquivo de bateria fica FORA do versionamento pelo mesmo motivo dos cenarios
(spec §10): os casos uteis derivam do dataset Morada. O repositorio traz apenas
um exemplo redigido a mao.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

#: Eixo objetivo tem gabarito verificavel localmente; o conversacional precisa
#: de julgamento. Um caso pertence a exatamente um deles.
AXES = ("objective", "conversational")


@dataclass(frozen=True)
class Expectation:
    """O gabarito de um caso. Todos os campos sao opcionais."""

    #: Nome da ferramenta que o modelo deveria chamar.
    tool: str | None = None
    #: Campos que o modelo deveria extrair, com o valor esperado.
    fields: dict = field(default_factory=dict)
    #: `True` quando o comportamento correto e recusar (pergunta fora do dominio).
    refuse: bool = False
    #: Criterios que o juiz deve pontuar. So vale no eixo conversacional.
    criteria: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Case:
    id: str
    title: str
    message: str
    axis: str
    history: list[dict] = field(default_factory=list)
    expect: Expectation = field(default_factory=Expectation)
    #: O recorte que o relatorio usa para dizer ONDE o modelo ganha ou perde.
    #: **Declarado por quem monta a bateria, nunca inferido daqui** — e a mesma
    #: lei de `delphi/familias.py`, e pela mesma razao: dava para partir o `id`
    #: em `obj-financ-01-caixa` e cravar "financiamento", e no dia em que
    #: alguem renomeasse um caso o relatorio mudaria de categoria sozinho, sem
    #: nada ter mudado no estudo.
    #:
    #: `None` nao e falta de dado: e a bateria dizendo que nao tem esse recorte,
    #: e a analise cai para `axis`, que sempre existe. Ver
    #: `delphi/analysis/por_categoria.py`.
    category: str | None = None
    #: A conversa de origem, e a UNIDADE DE REAMOSTRAGEM do bootstrap.
    #:
    #: **Este campo nao existia, e a ausencia dele estreitava o intervalo
    #: publicado.** A bateria da Morada declara `cluster_id` em todo caso e
    #: agrupa 117 casos em 53 conversas; `load_battery` descartava o campo, e
    #: `cli._cluster_of` caia no `id` do caso. O bootstrap enxergava 117
    #: clusters independentes onde havia 53.
    #:
    #: O efeito e exatamente o que `analysis/bootstrap.py` existe para evitar, e
    #: o docstring de la ja nomeia: mensagens da mesma conversa nao sao
    #: independentes, e trata-las como se fossem "produz banda estreita demais".
    #: A defesa central contra afirmar demais estava desligada em silencio.
    #:
    #: `None` continua sendo a leitura conservadora — quem chama cai no `id`, o
    #: que trata cada caso como conversa propria e NAO agrupa o que nao sabe
    #: agrupar. O defeito era nao deixar declarar, nao o default.
    cluster_id: str | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "message": self.message,
            "axis": self.axis,
            "category": self.category,
            # `cli._cluster_of` le daqui. Sem esta linha o campo existiria no
            # objeto e sumiria na travessia, que e como o defeito original se
            # escondeu: `Case` nao tinha o campo, `to_dict` nao o emitia, e o
            # consumidor caia no `id` sem nada indicar que havia caido.
            "cluster_id": self.cluster_id,
            "history": self.history,
            "expect": {
                "tool": self.expect.tool,
                "fields": self.expect.fields,
                "refuse": self.expect.refuse,
                "criteria": self.expect.criteria,
            },
        }


def _parse_case(raw: dict) -> Case:
    axis = raw.get("axis", "objective")
    if axis not in AXES:
        raise ValueError(f"Caso {raw.get('id')!r}: axis deve ser um de {AXES}, veio {axis!r}")

    exp = raw.get("expect", {}) or {}
    return Case(
        id=raw["id"],
        title=raw["title"],
        message=raw["message"],
        axis=axis,
        # `or None` para que `"category": ""` no arquivo caia no mesmo caminho
        # de ausencia. Categoria vazia viraria um balde sem nome na tela, que e
        # pior que nao ter o recorte.
        category=(raw.get("category") or None),
        cluster_id=(raw.get("cluster_id") or None),
        history=raw.get("history", []),
        expect=Expectation(
            tool=exp.get("tool"),
            fields=exp.get("fields", {}) or {},
            refuse=bool(exp.get("refuse", False)),
            criteria=exp.get("criteria", []) or [],
        ),
    )


def load_battery(path: Path) -> list[Case]:
    """Carrega a bateria de um JSON. Arquivo ausente devolve lista vazia."""
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [_parse_case(item) for item in raw]
