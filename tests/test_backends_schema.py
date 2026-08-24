"""O backend precisa aceitar mais de um formato de saida.

`Judgment` estava cravado em `backends.py`, entao nenhum protocolo alem do
pareado conseguia existir. Este arquivo protege a parametrizacao.
"""

import inspect

from delphi.backends import ClaudeBackend, OpenAICompatBackend, _hardened_schema
from delphi.judge_schema import (
    POINTWISE_LABELS,
    Judgment,
    PointwiseJudgment,
    PointwiseScore,
)


def test_pointwise_accepts_the_three_labels():
    for rotulo in POINTWISE_LABELS:
        j = PointwiseJudgment(
            scores=[PointwiseScore(criterion="clareza", score=1)],
            label=rotulo,
            rationale="x",
        )
        assert j.label == rotulo


def test_pointwise_has_no_a_or_b_fields():
    """Julgamento pontual olha UMA resposta.

    Herdar os campos a/b do pareado obrigaria a preencher um deles com valor
    inventado, e o valor inventado apareceria na analise como se fosse dado.
    """
    campos = set(PointwiseJudgment.model_fields)
    assert "a" not in campos and "b" not in campos
    assert campos == {"scores", "label", "rationale"}


def test_the_score_is_a_single_number_not_a_pair():
    assert set(PointwiseScore.model_fields) == {"criterion", "score"}


def test_the_score_range_matches_the_pairwise_scale():
    """Escala 0-2 nos dois, para as notas serem comparaveis entre protocolos."""
    import pytest
    from pydantic import ValidationError

    PointwiseScore(criterion="c", score=2)
    with pytest.raises(ValidationError):
        PointwiseScore(criterion="c", score=3)


def test_the_two_schemas_are_distinct():
    assert Judgment.model_json_schema() != PointwiseJudgment.model_json_schema()


# ── endurecimento parametrizado ──────────────────────────────────────────


def test_hardened_schema_works_for_both_models():
    """O endurecimento para modo strict nao pode ser especifico de Judgment."""
    for modelo in (Judgment, PointwiseJudgment):
        s = _hardened_schema(modelo)
        assert s["additionalProperties"] is False
        assert set(s["required"]) == set(s["properties"])


def test_hardened_schema_reaches_nested_definitions():
    """Provedores em modo strict exigem o endurecimento em TODA profundidade.

    `scores` e uma lista de objetos, e o objeto interno vive em `$defs` — se o
    endurecimento nao descer ali, o provedor recusa o schema.
    """
    s = _hardened_schema(PointwiseJudgment)
    for definicao in s.get("$defs", {}).values():
        assert definicao["additionalProperties"] is False


def test_both_backends_default_to_the_pairwise_schema():
    """Codigo existente nao muda de comportamento."""
    for backend in (ClaudeBackend, OpenAICompatBackend):
        assinatura = inspect.signature(backend.judge)
        assert assinatura.parameters["schema"].default is Judgment
