"""O cursor de paginacao, e por que ele carrega DUAS coisas.

## O defeito que isto conserta

A primeira versao paginava so pelo instante: `WHERE updated_at < :cursor`. A
ordenacao ja desempatava por `id`, entao a ORDEM estava certa — mas o cursor nao
carregava o desempate.

O tempo tem granularidade de um segundo (ver `store.tempo`). Tres conversas
criadas no mesmo segundo compartilham o `updated_at`. Pedir a proxima pagina com
esse instante e filtro "estritamente menor" **descarta as tres** — e a paginacao
perde itens em silencio, que e o pior modo de falha possivel numa listagem:
ninguem percebe que faltou.

Aumentar a precisao do relogio nao resolve, so torna o encontro mais raro — e um
bug que acontece raramente e mais caro que um que acontece sempre.

## A forma correta

Keyset pagination sobre a TUPLA `(instante, chave)`, comparada
lexicograficamente. E exatamente o que a ordenacao ja usa, entao cursor e ordem
passam a ser a mesma coisa por construcao. No Postgres, `(a, b) < (%s, %s)` e
comparacao de linha nativa, e ela usa o indice composto.

O separador e `|`, que nao aparece em nenhuma das duas metades: instante e
ISO-8601 e chave e `conv_` + hex ou 64 hex.
"""

from __future__ import annotations

from delphi_app.store.tempo import para_iso

__all__ = ["montar", "partir"]

SEPARADOR = "|"


def montar(instante: str, chave: str) -> str:
    return f"{instante}{SEPARADOR}{chave}"


def partir(bruto: str) -> tuple[str, str]:
    """`(instante, chave)`, ou levanta `ValueError`.

    Aceita cursor SEM a chave — `"2026-08-26T10:00:00Z"` — tratando-a como vazia.
    Nao e leniencia gratuita: e o que mantem uma URL escrita a mao funcionando, e
    o que faz cursores gravados pela versao anterior nao virarem erro. Chave vazia
    ordena antes de qualquer id real, entao o resultado e "tudo estritamente
    antes deste instante", que era a semantica antiga.
    """
    if bruto is None or not str(bruto).strip():
        raise ValueError("Empty pagination cursor.")

    texto = str(bruto)
    instante, _, chave = texto.partition(SEPARADOR)

    # `para_iso` levanta se o instante nao for uma data — e e aqui que um
    # `?since=ontem-de-tarde` vira 422 em vez de resposta silenciosamente vazia.
    return para_iso(instante), chave
