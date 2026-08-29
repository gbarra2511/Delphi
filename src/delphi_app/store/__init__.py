"""Armazenamento do Delphi: conversas e ativos, em Postgres ou em disco.

O pacote se chama `store` e nao `database` porque ha dois backends por tras do
mesmo `Protocol`, e o de disco nao e banco nenhum. Qual atende e decidido pela
CONFIGURACAO — presenca de `DELPHI_DATABASE_URL` —, nunca pela saude do
servidor.

`pool`, `migrations` e `runtime` importam `psycopg`, entao so sao carregados
quando ha URL. Manter esses imports fora do topo e o que permite ao Delphi subir
sem o pacote instalado.
"""

from __future__ import annotations

from delphi_app.store.settings import ConfiguracaoInvalida, StoreSettings
from delphi_app.store.status import StoreState, StoreStatus

__all__ = [
    "ConfiguracaoInvalida",
    "StoreSettings",
    "StoreState",
    "StoreStatus",
]
