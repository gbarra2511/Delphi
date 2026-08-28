"""O cursor de paginacao. Regressao de um defeito que a suite pegou.

A primeira versao paginava so pelo instante. A ordenacao ja desempatava por
`id`, entao a ORDEM estava certa — mas o cursor nao carregava o desempate. Com
granularidade de um segundo, tres conversas criadas no mesmo segundo
compartilham o `updated_at`, e pedir a proxima pagina com esse instante e filtro
"estritamente menor" **descarta as tres**.

Perder item em silencio e o pior modo de falha de uma listagem: ninguem percebe
que faltou. Este arquivo existe para que ele nao volte.
"""

from __future__ import annotations

import pytest

from delphi_app.store.cursor import montar, partir


def test_ida_e_volta():
    assert partir(montar("2026-08-26T10:00:00Z", "conv_abc")) == (
        "2026-08-26T10:00:00Z",
        "conv_abc",
    )


def test_o_instante_e_normalizado_na_volta():
    """`+00:00` e `Z` sao a mesma instancia.

    Sem normalizar, um cursor escrito a mao com `+00:00` compararia como string
    contra um `Z` gravado e a paginacao pularia ou repetiria.
    """
    instante, _ = partir(montar("2026-08-26T10:00:00+00:00", "x"))
    assert instante == "2026-08-26T10:00:00Z"


def test_a_comparacao_por_tupla_nao_perde_o_que_compartilha_o_segundo():
    """A propriedade que o defeito violava.

    Tres itens no mesmo segundo, ordenados por `(instante, chave)` DESC. Pedir a
    partir do segundo item tem de devolver exatamente o terceiro — nem os dois
    primeiros de novo, nem lista vazia.
    """
    itens = [
        ("2026-08-26T10:00:00Z", "c"),
        ("2026-08-26T10:00:00Z", "b"),
        ("2026-08-26T10:00:00Z", "a"),
    ]
    corte = partir(montar(*itens[1]))
    assert [i for i in itens if i < corte] == [itens[2]]


def test_um_cursor_so_com_instante_ainda_funciona():
    """URL escrita a mao, e cursor gravado por versao anterior.

    Chave vazia ordena antes de qualquer id real, entao o resultado e "tudo
    estritamente antes deste instante" — a semantica antiga, preservada.
    """
    instante, chave = partir("2026-08-26T10:00:00Z")
    assert (instante, chave) == ("2026-08-26T10:00:00Z", "")


@pytest.mark.parametrize("ruim", ["", "   ", "ontem-de-tarde", "|conv_abc", "12345"])
def test_um_cursor_malformado_levanta(ruim):
    """E o que a rota traduz para 422.

    Antes, um `?since=ontem-de-tarde` num acervo vazio devolvia 200 com lista
    vazia — porque a validacao vinha depois do atalho de diretorio ausente. A
    recusa nao pode depender de haver dado.
    """
    with pytest.raises(ValueError):
        partir(ruim)


def test_a_chave_pode_conter_hifen_e_sublinhado():
    """`conv_` + hex, e digest de 64 hex. O separador `|` nao aparece em nenhum
    dos dois, e e por isso que ele foi escolhido."""
    _, chave = partir(montar("2026-08-26T10:00:00Z", "conv_a-b_c"))
    assert chave == "conv_a-b_c"
