"""Pool assincrono de conexoes, e as duas formas de tomar uma.

## Por que assincrono

`/api/chat`, `/api/relay` e `/api/eval/run` sao `async def` devolvendo
`StreamingResponse` com `yield`. Psycopg sincrono dentro desses geradores
bloquearia o event loop DURANTE o streaming — o servidor pararia de responder a
todo mundo enquanto grava um turno.

## Por que `open=False`

Abrir pool assincrono no construtor esta deprecado no `psycopg_pool`: emite
`RuntimeWarning` e o default do parametro vai virar `False`. O padrao
documentado para ASGI e construir fechado e abrir no `lifespan`, que tambem e o
que queremos — a falha de conexao acontece no boot, com estado publicado, e nao
na primeira requisicao como um 500 sem contexto.

## Por que pool

Conexao por requisicao esgota `max_connections` (100 por padrao) com algumas
dezenas de requisicoes simultaneas, e o erro aparece no SERVIDOR — longe da
causa.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, AsyncIterator

if TYPE_CHECKING:  # pragma: no cover - so para tipagem
    from psycopg import AsyncConnection

__all__ = ["Database", "construir_pool"]


def construir_pool(settings, /):
    """Cria o pool FECHADO. Quem abre e o `StoreRuntime`, no `lifespan`.

    O import de `psycopg` mora aqui dentro e nao no topo do modulo: sem
    `DELPHI_DATABASE_URL` o Delphi nunca chega nesta funcao, e o servidor precisa
    subir mesmo que o pacote nao esteja instalado.
    """
    from psycopg.rows import dict_row
    from psycopg_pool import AsyncConnectionPool

    timeout_ms = settings.statement_timeout_ms

    async def configurar(conn: AsyncConnection) -> None:
        # `set_config` em vez de `SET`: o protocolo estendido nao aceita
        # parametro em `SET`, e interpolar valor em SQL e o que o `DB-MOD-003`
        # proibe. O valor e um inteiro ja validado, mas a regra vale sempre —
        # excecao aberta hoje vira interpolacao de string amanha.
        await conn.execute(
            "SELECT set_config('statement_timeout', %s, false)", (str(timeout_ms),)
        )

    return AsyncConnectionPool(
        conninfo=settings.url,
        min_size=settings.pool_min,
        max_size=settings.pool_max,
        open=False,
        timeout=settings.connect_timeout_seconds,
        kwargs={
            "row_factory": dict_row,
            # `autocommit=True` no pool, e transacao EXPLICITA quando se quer
            # uma. Sem isso toda conexao devolvida ao pool carregaria uma
            # transacao implicita aberta, segurando snapshot e locks.
            "autocommit": True,
            "connect_timeout": int(settings.connect_timeout_seconds),
        },
        configure=configurar,
    )


class Database:
    """O pool, com as duas formas de tomar conexao.

    Ninguem fora de `store/` recebe isto. Os stores de dominio recebem o
    `Protocol`, e e o que mantem o call site sem saber qual backend o atende.
    """

    def __init__(self, pool) -> None:
        self._pool = pool

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[AsyncConnection]:
        """Uma conexao para operacao isolada. Sem transacao implicita aberta."""
        async with self._pool.connection() as conn:
            yield conn

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncConnection]:
        """Tudo ou nada.

        Um turno grava em tres tabelas. Sem transacao, uma falha no meio deixa a
        conversa com pergunta e sem resposta — e a tela desenha isso como um
        modelo que ignorou a mensagem.
        """
        async with self._pool.connection() as conn:
            async with conn.transaction():
                yield conn

    async def ping(self) -> None:
        async with self.connection() as conn:
            await conn.execute("SELECT 1")

    async def server_version(self) -> int:
        """Versao major do servidor.

        Verificada na conexao para que um Postgres velho falhe dizendo a versao
        encontrada e a exigida — e nao com erro de sintaxe SQL na primeira
        consulta, que nao aponta para a causa (`SUP-009`).
        """
        async with self.connection() as conn:
            return conn.info.server_version // 10000

    async def close(self) -> None:
        await self._pool.close()
