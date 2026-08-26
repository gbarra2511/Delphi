"""Resolver um `run_id` que veio da URL num `RunStore`.

Modulo proprio para UMA razao: esta funcao tem duas guardas, e as duas nasceram
de defeitos reais.

A primeira e travessia de caminho. `run_id` chega da URL e vira componente de
`Path`; sem checagem, `GET /api/annotate/../progress` leria — e `POST .../submit`
ESCREVERIA — fora do diretorio de runs, num servidor que tambem serve arquivo
estatico.

A segunda e o nome longo demais. `Path.is_dir()` LEVANTA em vez de devolver
`False` quando o nome nao cabe no sistema de arquivos: um id de 600 caracteres
dava `OSError: [Errno 63] File name too long` e o cliente recebia 500, que le
como "o servidor quebrou" quando o que houve foi um id que nao existe. Um nome
que o disco nao consegue nomear e um run ausente.

## Por que nao ficou duplicado

Ficou. `runs_api._store` tinha as duas guardas; `annotation_api._store` copiou
so a segunda, com um comentario dizendo "ver a nota em `runs_api._store`" — a
metade que ele nao copiou era exatamente a que importava. O resultado ficou no
ar: `/api/annotate/%2e%2e/progress` devolvia 200 enquanto `/api/runs/%2e%2e`
devolvia 400, para o mesmo id.

Duas copias de uma guarda divergem em silencio, e a que divergiu foi a da rota
que ESCREVE no disco. Uma copia, um lugar.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import HTTPException

from delphi.run.store import RunStore

__all__ = ["validar_run_id", "abrir_run"]


def validar_run_id(run_id: str) -> None:
    """Levanta 400 se o `run_id` puder sair do diretorio de runs."""
    if "/" in run_id or "\\" in run_id or run_id.startswith("."):
        raise HTTPException(400, f"Identificador de run invalido: {run_id!r}")


def abrir_run(runs_dir: Path, run_id: str) -> RunStore:
    """O `RunStore` de `run_id`, com as duas guardas aplicadas.

    404 quando o run nao existe — inclusive quando o nome e longo demais para o
    disco nomear.
    """
    validar_run_id(run_id)
    caminho = Path(runs_dir) / run_id
    try:
        existe = caminho.is_dir()
    except OSError:
        existe = False
    if not existe:
        raise HTTPException(404, f"Run '{run_id}' nao encontrado.")
    return RunStore.open(caminho)
