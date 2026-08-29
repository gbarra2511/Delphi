"""Tipos de dominio do ativo. Sem Psycopg, sem FastAPI.

`Ativo` e metadado. Os bytes nunca entram aqui: uma listagem de catalogo com
cem fotos carregaria centenas de megabytes na memoria para desenhar uma grade de
miniaturas. Quem quer os bytes pede por digest.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["Ativo", "AtivoRejeitado"]


class AtivoRejeitado(ValueError):
    """O upload nao entra, e a mensagem diz por que.

    Recusa na ENTRADA e deliberada: um ativo cuja dimensao nao sabemos ler
    produziria linha com `width` nulo, e a tela desenharia buraco onde deveria
    haver dado — problema que apareceria depois do upload, longe da causa.
    """


@dataclass(frozen=True)
class Ativo:
    #: A identidade. O mesmo arquivo tem o mesmo nome, sempre, em qualquer
    #: maquina — e e isso que permite a uma rodada afirmar que mostrou a mesma
    #: imagem que outra.
    sha256: str
    media_type: str
    #: Tamanho em bytes. Nome que sombreia o builtin, e mantido porque e o nome
    #: da coluna e o do JSON que a tela consome.
    bytes: int
    width: int
    height: int
    created_at: str
    #: De onde veio, quando se sabe: nome do arquivo enviado, ou o identificador
    #: da importacao. Livre de proposito — e rastro, nao chave.
    source: str | None = None
