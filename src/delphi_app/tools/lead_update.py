"""Validacao e execucao controlada da atualizacao de um lead."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from delphi_app.tools.execution import ToolExecutionContext

__all__ = ["LeadPatch", "LeadRepository", "LeadUpdateExecutor"]

_ORDER = ("name", "email", "phoneNumber", "productId")
_LIMITS = {"name": 200, "email": 320, "phoneNumber": 64, "productId": 200}
_EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


@dataclass(frozen=True)
class LeadPatch:
    values: dict[str, str]


class LeadRepository(Protocol):
    async def apply(
        self,
        lead_context_id: str,
        turn_id: str,
        operation: str,
        patch: LeadPatch,
    ) -> dict: ...

    async def propose(
        self,
        lead_context_id: str,
        turn_id: str,
        operation: str,
        patch: LeadPatch,
    ) -> dict: ...

    async def confirm(self, proposal_id: str) -> dict: ...


def _validate(arguments: dict) -> LeadPatch | dict:
    if not isinstance(arguments, dict):
        return {
            "error": "invalid_arguments",
            "message": "Tool arguments must be an object.",
            "fields": [],
        }

    invalid = [key for key in arguments if key not in _LIMITS]
    values: dict[str, str] = {}
    for key in _ORDER:
        if key not in arguments:
            continue
        value = arguments[key]
        if (
            not isinstance(value, str)
            or not value.strip()
            or len(value.strip()) > _LIMITS[key]
        ):
            invalid.append(key)
            continue
        clean = value.strip()
        if key == "email":
            clean = clean.lower()
            if not _EMAIL.fullmatch(clean):
                invalid.append(key)
                continue
        values[key] = clean

    if not values and not invalid:
        return {
            "error": "invalid_arguments",
            "message": "At least one lead field is required.",
            "fields": [],
        }
    if invalid:
        return {
            "error": "invalid_arguments",
            "message": "One or more lead fields are invalid.",
            "fields": sorted(set(invalid)),
        }
    return LeadPatch(values)


class LeadUpdateExecutor:
    """Aplica a politica antes de cruzar a fronteira do PostgreSQL."""

    def __init__(self, repository: LeadRepository | None) -> None:
        self._repository = repository

    async def run(self, arguments: dict, context: ToolExecutionContext) -> dict:
        patch = _validate(arguments)
        if isinstance(patch, dict):
            return patch

        # O schema e o prompt orientam; esta verificacao garante. Nome, email e
        # telefone so atravessam a fronteira se aparecerem literalmente numa
        # mensagem do usuario. O modelo nao pode inventar nem completar PII.
        user_text = "\n".join(context.user_messages).casefold()
        unsupported = [
            field
            for field, value in patch.values.items()
            if (
                field != "productId"
                and value.casefold() not in user_text
            )
            or (
                field == "productId"
                and value not in context.allowed_property_ids
                and value.casefold() not in user_text
            )
        ]
        if unsupported:
            return {
                "error": "unverified_user_data",
                "message": "Lead data must be explicitly provided by the user.",
                "fields": sorted(unsupported),
            }

        fields = [field for field in _ORDER if field in patch.values]
        policy = context.policy
        if policy.write_mode == "dry_run":
            return {
                "status": "dry_run",
                "applied": False,
                "fields": fields,
                "reason": "simulation",
            }
        if context.model_key != policy.writer:
            return {
                "status": "dry_run",
                "applied": False,
                "fields": fields,
                "reason": "not_writer",
            }
        if context.write_claimed:
            return {
                "status": (
                    "already_pending"
                    if context.claimed_status == "pending_confirmation"
                    else "already_committed"
                ),
                "applied": False,
                "fields": fields,
            }
        if self._repository is None:
            return {
                "error": "database_unavailable",
                "message": (
                    "Lead persistence is unavailable; use dry-run mode or connect "
                    "PostgreSQL."
                ),
            }

        if policy.write_mode == "confirm":
            stored = await self._repository.propose(
                context.lead_context_id,
                context.turn_id,
                "lead_update",
                patch,
            )
            context.write_claimed = True
            context.claimed_status = "pending_confirmation"
            return {
                "status": "pending_confirmation",
                "applied": False,
                "fields": fields,
                "proposal_id": stored["proposal_id"],
                "lead_context_id": context.lead_context_id,
                "replayed": bool(stored.get("replayed", False)),
            }

        stored = await self._repository.apply(
            context.lead_context_id,
            context.turn_id,
            "lead_update",
            patch,
        )
        context.write_claimed = True
        context.claimed_status = "written"
        return {
            "status": "written",
            "applied": True,
            "fields": fields,
            "lead_context_id": context.lead_context_id,
            "version": stored.get("version"),
            "replayed": bool(stored.get("replayed", False)),
        }

    async def confirm(self, proposal_id: str) -> dict:
        if self._repository is None:
            return {
                "error": "database_unavailable",
                "message": "Lead persistence is unavailable.",
            }
        stored = await self._repository.confirm(proposal_id)
        return {"status": "written", "applied": True, **stored}
