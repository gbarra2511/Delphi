"""Normalizacao de tempo na fronteira do store.

Todo campo de tempo que SAI de um store e string ISO-8601 UTC com `Z`, nos dois
backends. Isso e decisao, nao conserto de estilo.

O Postgres devolve `datetime` com `dict_row`; o backend em disco devolve o que
gravou em JSON, que e string. Passar os dois adiante como vieram faria a suite de
contrato quebrar so no `pg`, e o consumidor teria de saber qual backend o
atende — que e exatamente o que o `Protocol` existe para esconder.

**Granularidade de um segundo**, de proposito. O plano original comparava
`updated_at` com `"2026-08-26T10:05:00Z"` em teste, e microssegundo faria isso
nunca casar. O empate que a granularidade grossa produz e resolvido pelo
desempate por `id` na ordenacao, nao por precisao — e assim a ordem e
deterministica em vez de depender do relogio.
"""

from __future__ import annotations

from datetime import datetime, timezone

__all__ = ["agora_utc", "para_iso"]


def para_iso(valor) -> str:
    """`datetime` ou string vira ISO-8601 UTC com `Z`.

    String entra e sai normalizada, e nao intacta: uma URL de teste com
    `+00:00` e a mesma instancia que o Postgres devolveria com `Z`, e as duas
    tem de produzir a mesma saida ou a suite de contrato acusa divergencia que
    nao existe.
    """
    if isinstance(valor, str):
        texto = valor.strip()
        # `fromisoformat` do 3.11+ aceita `Z`, mas ser explicito aqui deixa o
        # modulo legivel para quem vier depois.
        momento = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    elif isinstance(valor, datetime):
        momento = valor
    else:
        raise TypeError(f"nao sei transformar {type(valor).__name__} em instante")

    if momento.tzinfo is None:
        # Ingenuo significa "o chamador nao disse", e adivinhar fuso local faria
        # o mesmo dado virar instantes diferentes em maquinas diferentes.
        momento = momento.replace(tzinfo=timezone.utc)

    return (
        momento.astimezone(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def agora_utc() -> str:
    """O relogio real, so para o backend em disco.

    O Postgres carimba com `now()`; disco nao tem `now()`, entao o
    `FsConversationStore` recebe isto por construtor — e o teste injeta outro.
    Nenhum store chama esta funcao diretamente.
    """
    return para_iso(datetime.now(timezone.utc))
