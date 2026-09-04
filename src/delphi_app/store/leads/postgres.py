"""Implementacao PostgreSQL de propostas e escritas idempotentes de leads."""

from __future__ import annotations

import secrets

from delphi_app.tools.lead_update import LeadPatch

__all__ = ["PgLeadRepository"]


def _proposal_id() -> str:
    return "leadprop_" + secrets.token_urlsafe(18)


class PgLeadRepository:
    def __init__(self, database) -> None:
        self._db = database

    async def _apply(
        self,
        conn,
        lead_context_id: str,
        turn_id: str,
        operation: str,
        patch: LeadPatch,
    ) -> dict:
        from psycopg.types.json import Jsonb

        await conn.execute(
            "INSERT INTO lead (id) VALUES (%s) ON CONFLICT (id) DO NOTHING",
            (lead_context_id,),
        )
        cur = await conn.execute(
            "INSERT INTO lead_update (lead_id, turn_id, operation, patch) "
            "VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (turn_id, operation) DO NOTHING RETURNING id",
            (lead_context_id, turn_id, operation, Jsonb(patch.values)),
        )
        inserted = await cur.fetchone()
        if inserted is None:
            cur = await conn.execute(
                "SELECT lead_id FROM lead_update WHERE turn_id = %s AND operation = %s",
                (turn_id, operation),
            )
            existing = await cur.fetchone()
            if existing is None:
                raise RuntimeError("Idempotent lead update disappeared.")
            cur = await conn.execute(
                "SELECT version FROM lead WHERE id = %s",
                (existing["lead_id"],),
            )
            row = await cur.fetchone()
            return {
                "lead_context_id": existing["lead_id"],
                "version": row["version"],
                "replayed": True,
            }

        values = patch.values
        cur = await conn.execute(
            "UPDATE lead SET "
            "name = CASE WHEN %s THEN %s ELSE name END, "
            "email = CASE WHEN %s THEN %s ELSE email END, "
            "phone_number = CASE WHEN %s THEN %s ELSE phone_number END, "
            "product_id = CASE WHEN %s THEN %s ELSE product_id END, "
            "version = version + 1, updated_at = now() "
            "WHERE id = %s RETURNING version",
            (
                "name" in values,
                values.get("name"),
                "email" in values,
                values.get("email"),
                "phoneNumber" in values,
                values.get("phoneNumber"),
                "productId" in values,
                values.get("productId"),
                lead_context_id,
            ),
        )
        row = await cur.fetchone()
        return {
            "lead_context_id": lead_context_id,
            "version": row["version"],
            "replayed": False,
        }

    async def apply(
        self,
        lead_context_id: str,
        turn_id: str,
        operation: str,
        patch: LeadPatch,
    ) -> dict:
        async with self._db.transaction() as conn:
            return await self._apply(
                conn, lead_context_id, turn_id, operation, patch
            )

    async def propose(
        self,
        lead_context_id: str,
        turn_id: str,
        operation: str,
        patch: LeadPatch,
    ) -> dict:
        from psycopg.types.json import Jsonb

        proposal_id = _proposal_id()
        async with self._db.transaction() as conn:
            cur = await conn.execute(
                "INSERT INTO lead_write_proposal "
                "(id, lead_context_id, turn_id, operation, patch) "
                "VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (turn_id, operation) DO NOTHING RETURNING id",
                (
                    proposal_id,
                    lead_context_id,
                    turn_id,
                    operation,
                    Jsonb(patch.values),
                ),
            )
            inserted = await cur.fetchone()
            if inserted is not None:
                return {"proposal_id": inserted["id"], "replayed": False}
            cur = await conn.execute(
                "SELECT id FROM lead_write_proposal "
                "WHERE turn_id = %s AND operation = %s",
                (turn_id, operation),
            )
            existing = await cur.fetchone()
            return {"proposal_id": existing["id"], "replayed": True}

    async def confirm(self, proposal_id: str) -> dict:
        async with self._db.transaction() as conn:
            cur = await conn.execute(
                "SELECT id, lead_context_id, turn_id, operation, patch, status "
                "FROM lead_write_proposal WHERE id = %s FOR UPDATE",
                (proposal_id,),
            )
            proposal = await cur.fetchone()
            if proposal is None:
                raise KeyError(proposal_id)

            result = await self._apply(
                conn,
                proposal["lead_context_id"],
                proposal["turn_id"],
                proposal["operation"],
                LeadPatch(dict(proposal["patch"])),
            )
            if proposal["status"] == "pending":
                await conn.execute(
                    "UPDATE lead_write_proposal SET status = 'confirmed', "
                    "confirmed_at = now() WHERE id = %s",
                    (proposal_id,),
                )
            return {
                "proposal_id": proposal_id,
                "lead_context_id": result["lead_context_id"],
                "version": result["version"],
                "replayed": proposal["status"] == "confirmed"
                or result["replayed"],
            }
