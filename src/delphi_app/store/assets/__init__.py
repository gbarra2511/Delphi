"""Ativos endereçados por conteudo, e o catalogo de midias.

`postgres` e `filesystem` ficam fora deste `__init__` pela mesma razao de
`conversations`: reexporta-los faria o modo disco carregar o driver.

`imagem` e `conteudo` sao puros — sem backend e sem dependencia — e por isso
entram aqui: quem quer so ler a dimensao de um JPEG nao deveria atravessar o
pacote de armazenamento inteiro.
"""

from __future__ import annotations

from delphi_app.store.assets.catalogo import CatalogoEmMemoria
from delphi_app.store.assets.conteudo import ArmazemDeBytes
from delphi_app.store.assets.imagem import TIPOS_ACEITOS, dimensoes, tipo_de_midia
from delphi_app.store.assets.models import Ativo, AtivoRejeitado
from delphi_app.store.assets.protocol import AssetStore, Catalogo

__all__ = [
    "ArmazemDeBytes",
    "AssetStore",
    "Ativo",
    "AtivoRejeitado",
    "Catalogo",
    "CatalogoEmMemoria",
    "TIPOS_ACEITOS",
    "dimensoes",
    "tipo_de_midia",
]
