"""Superficie de confirmacao para propostas opacas de escrita de lead."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, HTTPException

from delphi_app.tools.lead_update import LeadUpdateExecutor

__all__ = ["create_lead_router"]


def create_lead_router(
    executor: Callable[[], LeadUpdateExecutor],
) -> APIRouter:
    """Cria a rota sem capturar uma instancia que envelhece ao reconectar o DB."""
    router = APIRouter(prefix="/api/tools", tags=["tools"])

    @router.post("/lead-proposals/{proposal_id}/confirm")
    async def confirm(proposal_id: str) -> dict:
        if not proposal_id.startswith("leadprop_") or len(proposal_id) > 100:
            raise HTTPException(422, "Invalid lead proposal id.")
        try:
            return await executor().confirm(proposal_id)
        except KeyError as exc:
            raise HTTPException(404, "Lead proposal not found.") from exc

    return router
