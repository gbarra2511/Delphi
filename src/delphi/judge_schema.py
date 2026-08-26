"""Formas compartilhadas entre o juiz e seus backends.

Modulo proprio para quebrar o ciclo: `judge` importa `backends`, e `backends`
precisa do `Judgment` — se ele morasse em `judge`, os dois se importariam.
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, Field


class CriterionScore(BaseModel):
    criterion: str = Field(description="O criterio avaliado, copiado do enunciado")
    a: int = Field(ge=0, le=2, description="Nota da resposta A")
    b: int = Field(ge=0, le=2, description="Nota da resposta B")


class Judgment(BaseModel):
    """O veredito estruturado — o mesmo em todos os backends."""

    scores: list[CriterionScore]
    winner: str = Field(description='"a", "b" ou "empate"')
    rationale: str = Field(description="No maximo duas frases")

    def total(self, key: str) -> int:
        return sum(getattr(s, key) for s in self.scores)


#: Vocabulario do rotulo pontual. Ternario de proposito: forcar binario em
#: mensagem genuinamente indecidivel injeta ruido de rotulo, que e o pior insumo
#: possivel para um classificador pequeno (spec de roteamento §6.1).
POINTWISE_LABELS = ("suficiente", "insuficiente", "ambiguo")


class PointwiseScore(BaseModel):
    """Nota de um criterio para UMA resposta.

    Sem os campos `a`/`b` do pareado: julgamento pontual olha uma resposta so, e
    preencher o outro lado com valor inventado faria o inventado aparecer na
    analise como se fosse dado.
    """

    criterion: str = Field(description="O criterio avaliado, copiado do enunciado")
    score: int = Field(ge=0, le=2, description="Nota da resposta")


class PointwiseJudgment(BaseModel):
    """O veredito de suficiencia: esta resposta resolve esta mensagem?"""

    scores: list[PointwiseScore]
    label: str = Field(
        description='"suficiente", "insuficiente" ou "ambiguo"'
    )
    rationale: str = Field(description="No maximo duas frases")

    def total(self) -> int:
        return sum(s.score for s in self.scores)


class RoutePrediction(BaseModel):
    """A PREVISAO de suficiencia: o modelo local vai dar conta desta mensagem?

    Mesma forma de `PointwiseJudgment` de proposito — as mesmas notas, sobre os
    mesmos criterios, na mesma escala. E o que permite as duas decisoes cairem
    no mesmo eixo de confianca e serem comparaveis.

    O que muda e o TEMPO do verbo, e ele muda tudo: aqui o juiz nao viu resposta
    nenhuma, ele esta apostando. Por isso o tipo e separado em vez de um campo
    `previsto: bool` — uma predicao guardada no tipo de uma medicao vira medicao
    na primeira vez que alguem agregar os dois.
    """

    scores: list[PointwiseScore] = Field(
        description="Nota PREVISTA por criterio, para a resposta que o modelo local daria"
    )
    label: str = Field(
        description='"suficiente", "insuficiente" ou "ambiguo" — a previsao'
    )
    rationale: str = Field(description="Por que, em no maximo duas frases")


@dataclass(frozen=True)
class JudgePayload:
    """Exatamente o que sai da maquina. Existe para ser mostrado antes."""

    system: str
    user: str

    def to_dict(self) -> dict:
        return {"system": self.system, "user": self.user}
