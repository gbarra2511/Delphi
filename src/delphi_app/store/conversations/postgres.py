"""Conversas em Postgres. A unica unidade do dominio que conhece SQL.

Serviços e rotas recebem o `Protocol`, nunca isto — e e o que mantem o call site
sem saber qual backend o atende.

## Os tres defeitos do plano de 26/08, corrigidos aqui

1. O `INSERT` de `criar()` tinha cinco colunas e quatro placeholders.
2. `obter()` e `listar()` chamavam `self._db.conn.execute`, e `Database` nao
   expoe `.conn` — expoe `connection()` e `transaction()`.
3. `created_at` era declarado `str` e o Postgres devolve `datetime`. A correcao
   e normalizar na fronteira (`store.tempo`), nos dois backends, porque deixar
   passar faria a suite de contrato quebrar so no `pg`.

## `agora` por parametro, e `COALESCE(%s, now())`

`None` deixa o BANCO carimbar, valor explicito manda. Nao e conveniencia de
teste: `now()` do Postgres e o instante de inicio da transacao, entao duas
conversas criadas na mesma transacao recebem o MESMO carimbo — e o teste de
"mais recente primeiro" ficaria nao deterministico sem poder ditar o valor.
Em producao, deixar o banco carimbar elimina desvio de relogio entre processos.

## Valores sao sempre parametros

`DB-MOD-003`. Nome de coluna, tabela e fragmento de SQL nunca vem do usuario nem
do SLM. As clausulas montadas em `listar()` sao construidas de constantes deste
arquivo; so os VALORES entram por `%s`.
"""

from __future__ import annotations

import secrets

from delphi_app.store.conversations.models import (
    Conversa,
    RespostaGravada,
    TurnoGravado,
)
from delphi_app.store.cursor import partir as partir_cursor
from delphi_app.store.tempo import para_iso

__all__ = ["PgConversationStore"]

#: `turns` vem da consulta e nao de contador guardado: contador desincroniza, e a
#: lista mostraria "3 turnos" numa conversa de 4.
_COLUNAS = """
  c.id, c.kind, c.created_at, c.updated_at, c.title, c.profile, c.archived_at,
  (SELECT count(*) FROM turn t WHERE t.conversation_id = c.id) AS turns
"""


def _novo_id() -> str:
    return "conv_" + secrets.token_hex(8)


def _para_conversa(linha) -> Conversa:
    return Conversa(
        id=linha["id"],
        kind=linha["kind"],
        created_at=para_iso(linha["created_at"]),
        updated_at=para_iso(linha["updated_at"]),
        title=linha["title"],
        profile=linha["profile"],
        archived_at=(
            para_iso(linha["archived_at"]) if linha["archived_at"] else None
        ),
        turns=linha["turns"],
    )


class PgConversationStore:
    def __init__(self, database) -> None:
        self._db = database

    # ── leitura ─────────────────────────────────────────────────────────────

    async def obter(self, conversa_id: str) -> Conversa | None:
        async with self._db.connection() as conn:
            cur = await conn.execute(
                f"SELECT {_COLUNAS} FROM conversation c WHERE c.id = %s",
                (conversa_id,),
            )
            linha = await cur.fetchone()
        return _para_conversa(linha) if linha else None

    async def listar(
        self,
        *,
        kind: str | None = None,
        incluir_arquivadas: bool = False,
        limite: int = 50,
        desde: str | None = None,
    ) -> list[Conversa]:
        onde: list[str] = []
        params: list = []
        if kind is not None:
            onde.append("c.kind = %s")
            params.append(kind)
        if not incluir_arquivadas:
            # Casa com `idx_conversation_ativas`, que e parcial justamente
            # porque a tela nunca pede as arquivadas.
            onde.append("c.archived_at IS NULL")
        if desde is not None:
            # Comparacao de LINHA, nativa do Postgres e capaz de usar o indice
            # composto. Filtrar so pelo instante descartaria as conversas que
            # compartilham o segundo do cursor — ver `store.cursor`.
            instante, chave = partir_cursor(desde)
            onde.append("(c.updated_at, c.id) < (%s, %s)")
            params.extend([instante, chave])
        clausula = f"WHERE {' AND '.join(onde)}" if onde else ""
        params.append(limite)

        async with self._db.connection() as conn:
            cur = await conn.execute(
                f"SELECT {_COLUNAS} FROM conversation c {clausula} "
                "ORDER BY c.updated_at DESC, c.id DESC LIMIT %s",
                params,
            )
            linhas = await cur.fetchall()
        return [_para_conversa(l) for l in linhas]

    async def turnos(self, conversa_id: str) -> list[TurnoGravado]:
        async with self._db.connection() as conn:
            cur = await conn.execute(
                "SELECT 1 FROM conversation WHERE id = %s", (conversa_id,)
            )
            if await cur.fetchone() is None:
                raise KeyError(conversa_id)

            cur = await conn.execute(
                "SELECT id, ordinal, created_at, question, route, delivered_by, seed "
                "FROM turn WHERE conversation_id = %s ORDER BY ordinal",
                (conversa_id,),
            )
            turnos = await cur.fetchall()
            if not turnos:
                return []

            # Uma consulta para todas as respostas, e nao uma por turno: N+1
                # numa conversa de cinquenta turnos e cinquenta idas ao banco
            # para desenhar uma tela.
            ids = [t["id"] for t in turnos]
            cur = await conn.execute(
                "SELECT id, turn_id, role, model, text, timings, error "
                "FROM answer WHERE turn_id = ANY(%s) ORDER BY turn_id, role",
                (ids,),
            )
            respostas = await cur.fetchall()

            cur = await conn.execute(
                "SELECT tc.answer_id, tc.ordinal, tc.tool, tc.arguments, tc.result, "
                "tc.call_id "
                "FROM tool_call tc JOIN answer a ON a.id = tc.answer_id "
                "WHERE a.turn_id = ANY(%s) ORDER BY tc.answer_id, tc.ordinal",
                (ids,),
            )
            chamadas = await cur.fetchall()

            cur = await conn.execute(
                "SELECT aa.answer_id, aa.asset_sha "
                "FROM answer_asset aa JOIN answer a ON a.id = aa.answer_id "
                "WHERE a.turn_id = ANY(%s) ORDER BY aa.answer_id, aa.asset_sha",
                (ids,),
            )
            vistos = await cur.fetchall()

        por_resposta: dict[int, list[dict]] = {}
        for chamada in chamadas:
            por_resposta.setdefault(chamada["answer_id"], []).append(
                {
                    "ordinal": chamada["ordinal"],
                    "tool": chamada["tool"],
                    "arguments": chamada["arguments"],
                    "result": chamada["result"],
                    "call_id": chamada["call_id"],
                }
            )

        ativos_por_resposta: dict[int, list[str]] = {}
        for visto in vistos:
            ativos_por_resposta.setdefault(visto["answer_id"], []).append(
                visto["asset_sha"]
            )

        por_turno: dict[int, list[RespostaGravada]] = {}
        for resposta in respostas:
            por_turno.setdefault(resposta["turn_id"], []).append(
                RespostaGravada(
                    role=resposta["role"],
                    text=resposta["text"],
                    model=resposta["model"],
                    timings=resposta["timings"],
                    error=resposta["error"],
                    tool_calls=por_resposta.get(resposta["id"], []),
                    assets=ativos_por_resposta.get(resposta["id"], []),
                )
            )

        return [
            TurnoGravado(
                ordinal=t["ordinal"],
                created_at=para_iso(t["created_at"]),
                question=t["question"],
                route=t["route"],
                delivered_by=t["delivered_by"],
                seed=t["seed"],
                answers=por_turno.get(t["id"], []),
            )
            for t in turnos
        ]

    async def historico_entregue(self, conversa_id: str) -> list[dict]:
        from delphi_app.store.conversations.filesystem import _resposta_entregue

        historico: list[dict] = []
        for turno in await self.turnos(conversa_id):
            historico.append({"role": "user", "content": turno.question})
            entregue = _resposta_entregue(turno)
            if entregue is not None:
                historico.append({"role": "assistant", "content": entregue.text})
        return historico

    # ── escrita ─────────────────────────────────────────────────────────────

    async def criar(
        self, kind: str, *, profile: str | None = None, agora: str | None = None
    ) -> Conversa:
        conversa_id = _novo_id()
        quando = para_iso(agora) if agora is not None else None
        async with self._db.transaction() as conn:
            # Cinco colunas, CINCO placeholders. O plano de 26/08 tinha quatro.
            await conn.execute(
                "INSERT INTO conversation (id, kind, created_at, updated_at, profile) "
                "VALUES (%s, %s, COALESCE(%s, now()), COALESCE(%s, now()), %s)",
                (conversa_id, kind, quando, quando, profile),
            )
        obtida = await self.obter(conversa_id)
        assert obtida is not None  # acabou de ser inserida
        return obtida

    async def _atualizar(
        self, conversa_id: str, atribuicao: str, valores: tuple, agora: str | None
    ) -> None:
        quando = para_iso(agora) if agora is not None else None
        async with self._db.transaction() as conn:
            cur = await conn.execute(
                f"UPDATE conversation SET {atribuicao}, "
                "updated_at = COALESCE(%s, now()) WHERE id = %s",
                (*valores, quando, conversa_id),
            )
            if cur.rowcount == 0:
                # `rowcount == 0` e a unica forma de saber que o id nao existe
                # sem uma consulta extra. `KeyError` porque o endpoint traduz
                # para 404 — e um UPDATE que nao acha nada em silencio deixaria
                # a tela achar que renomeou.
                raise KeyError(conversa_id)

    async def renomear(
        self, conversa_id: str, titulo: str | None, *, agora: str | None = None
    ) -> None:
        await self._atualizar(
            conversa_id, "title = %s", ((titulo or "").strip() or None,), agora
        )

    async def arquivar(self, conversa_id: str, *, agora: str | None = None) -> None:
        quando = para_iso(agora) if agora is not None else None
        await self._atualizar(
            conversa_id, "archived_at = COALESCE(%s, now())", (quando,), agora
        )

    async def desarquivar(self, conversa_id: str, *, agora: str | None = None) -> None:
        await self._atualizar(conversa_id, "archived_at = NULL", (), agora)

    async def apagar(self, conversa_id: str) -> None:
        async with self._db.transaction() as conn:
            cur = await conn.execute(
                "DELETE FROM conversation WHERE id = %s", (conversa_id,)
            )
            if cur.rowcount == 0:
                raise KeyError(conversa_id)

    async def gravar_turno(
        self,
        conversa_id: str,
        *,
        question: str,
        answers: list[dict],
        route: dict | None = None,
        delivered_by: str | None = None,
        seed: int | None = None,
        agora: str | None = None,
    ) -> int:
        from psycopg.types.json import Jsonb

        quando = para_iso(agora) if agora is not None else None

        # UMA transacao para o turno inteiro. Tres tabelas, e uma falha no meio
        # deixaria a conversa com pergunta e sem resposta — que a tela desenha
        # como um modelo que ignorou a mensagem.
        async with self._db.transaction() as conn:
            cur = await conn.execute(
                "SELECT 1 FROM conversation WHERE id = %s FOR UPDATE",
                (conversa_id,),
            )
            if await cur.fetchone() is None:
                raise KeyError(conversa_id)

            # `FOR UPDATE` acima e o que torna este `MAX(ordinal) + 1` seguro:
            # sem ele, dois turnos gravados ao mesmo tempo na mesma conversa
            # calculariam o mesmo ordinal e um estouraria na restricao UNIQUE.
            cur = await conn.execute(
                "SELECT COALESCE(MAX(ordinal), 0) + 1 AS proximo FROM turn "
                "WHERE conversation_id = %s",
                (conversa_id,),
            )
            ordinal = (await cur.fetchone())["proximo"]

            cur = await conn.execute(
                "INSERT INTO turn (conversation_id, ordinal, created_at, question, "
                "route, delivered_by, seed) "
                "VALUES (%s, %s, COALESCE(%s, now()), %s, %s, %s, %s) RETURNING id",
                (
                    conversa_id,
                    ordinal,
                    quando,
                    question,
                    Jsonb(route) if route is not None else None,
                    delivered_by,
                    seed,
                ),
            )
            turno_id = (await cur.fetchone())["id"]

            for bruta in answers:
                cur = await conn.execute(
                    "INSERT INTO answer (turn_id, role, model, text, timings, error) "
                    "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                    (
                        turno_id,
                        bruta["role"],
                        bruta.get("model"),
                        bruta.get("text") or "",
                        Jsonb(bruta["timings"]) if bruta.get("timings") else None,
                        bruta.get("error"),
                    ),
                )
                resposta_id = (await cur.fetchone())["id"]

                # A trilha de auditoria. `asset_sha` e DIGEST e nao foreign key:
                # ele identifica os bytes para sempre, onde eles estiverem, e uma
                # trilha que quebrasse quando alguem poda a tabela `asset` nao
                # seria trilha de auditoria.
                for digest in sorted(set(bruta.get("assets") or [])):
                    await conn.execute(
                        "INSERT INTO answer_asset (answer_id, asset_sha) "
                        "VALUES (%s, %s) ON CONFLICT DO NOTHING",
                        (resposta_id, digest),
                    )

                for indice, chamada in enumerate(bruta.get("tool_calls") or [], 1):
                    await conn.execute(
                        "INSERT INTO tool_call (answer_id, ordinal, tool, arguments, "
                        "result, call_id) VALUES (%s, %s, %s, %s, %s, %s)",
                        (
                            resposta_id,
                            chamada.get("ordinal", indice),
                            chamada["tool"],
                            Jsonb(chamada.get("arguments") or {}),
                            (
                                Jsonb(chamada["result"])
                                if chamada.get("result") is not None
                                else None
                            ),
                            chamada.get("call_id"),
                        ),
                    )

            await conn.execute(
                "UPDATE conversation SET updated_at = COALESCE(%s, now()) WHERE id = %s",
                (quando, conversa_id),
            )

        return ordinal
