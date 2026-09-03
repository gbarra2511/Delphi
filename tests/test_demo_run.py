"""Garantias dos artefatos sintéticos usados para demonstrar a interface."""

import random

from scripts.demo_run import _resposta


def test_resposta_sintetica_nao_revela_o_modelo_na_anotacao_cega():
    """O conteúdo também precisa respeitar o cegamento, não só o contrato HTTP."""
    for modelo in ("a", "b"):
        texto = _resposta(random.Random(1), modelo, "pergunta")
        assert "modelo A" not in texto
        assert "modelo B" not in texto
        assert "[demo" not in texto
