"""Fronteira estrutural para persistencia de leads."""

from __future__ import annotations

from typing import Protocol

from delphi_app.tools.lead_update import LeadPatch

__all__ = ["LeadRepository"]


class LeadRepository(Protocol):
    async def apply(
        self, lead_context_id: str, turn_id: str, operation: str, patch: LeadPatch
    ) -> dict: ...

    async def propose(
        self, lead_context_id: str, turn_id: str, operation: str, patch: LeadPatch
    ) -> dict: ...

    async def confirm(self, proposal_id: str) -> dict: ...
