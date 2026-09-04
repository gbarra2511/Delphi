from dataclasses import dataclass

from delphi_app.tools.execution import (
    ToolExecutionContext,
    ToolExecutionRouter,
    ToolPolicy,
)
from delphi_app.tools.lead_update import LeadUpdateExecutor
from delphi_app.tools.registry import ToolDefinition, ToolRegistry

UPDATE_LEAD = "update" + "_lead_data"


def _registry() -> ToolRegistry:
    tool = ToolDefinition(
        name=UPDATE_LEAD,
        description="Update a lead.",
        parameters={"type": "object"},
        mock_result={},
        operation="lead_update",
        requires_database=True,
        side_effect="write",
    )
    return ToolRegistry(_tools={tool.name: tool}, _enabled={tool.name: True})


@dataclass
class FakeLeads:
    writes: list
    proposals: list

    async def apply(self, lead_context_id, turn_id, operation, patch):
        self.writes.append((lead_context_id, turn_id, operation, patch))
        return {"version": 1, "replayed": False}

    async def propose(self, lead_context_id, turn_id, operation, patch):
        self.proposals.append((lead_context_id, turn_id, operation, patch))
        return {"proposal_id": "proposal-1", "replayed": False}

    async def confirm(self, proposal_id):
        return {
            "proposal_id": proposal_id,
            "lead_context_id": "lead-1",
            "version": 1,
            "replayed": False,
        }


def _context(mode="dry_run", model="a", writer="a"):
    return ToolExecutionContext(
        model_key=model,
        turn_id="turn-1",
        policy=ToolPolicy(write_mode=mode, writer=writer),
        lead_context_id="lead-1",
    )


async def test_dry_run_validates_and_never_writes():
    leads = FakeLeads([], [])
    router = ToolExecutionRouter(
        _registry(), side_effect_executors={"lead_update": LeadUpdateExecutor(leads)}
    )

    result = await router.execute(
        UPDATE_LEAD, {"email": "USER@example.com"}, context=_context()
    )

    assert result == {
        "status": "dry_run",
        "applied": False,
        "fields": ["email"],
        "reason": "simulation",
    }
    assert leads.writes == []
    assert leads.proposals == []


async def test_non_writer_call_remains_visible_but_cannot_write():
    leads = FakeLeads([], [])
    router = ToolExecutionRouter(
        _registry(), side_effect_executors={"lead_update": LeadUpdateExecutor(leads)}
    )

    result = await router.execute(
        UPDATE_LEAD,
        {"name": "Ana"},
        context=_context(mode="automatic", model="b", writer="a"),
    )

    assert result["status"] == "dry_run"
    assert result["reason"] == "not_writer"
    assert leads.writes == []


async def test_selected_writer_commits_only_first_valid_call():
    leads = FakeLeads([], [])
    router = ToolExecutionRouter(
        _registry(), side_effect_executors={"lead_update": LeadUpdateExecutor(leads)}
    )
    context = _context(mode="automatic")

    first = await router.execute(
        UPDATE_LEAD, {"name": "Ana"}, context=context
    )
    second = await router.execute(
        UPDATE_LEAD, {"email": "ana@example.com"}, context=context
    )

    assert first["status"] == "written"
    assert first["lead_context_id"] == "lead-1"
    assert second["status"] == "already_committed"
    assert len(leads.writes) == 1


async def test_confirmation_creates_one_pending_proposal_without_writing():
    leads = FakeLeads([], [])
    executor = LeadUpdateExecutor(leads)
    router = ToolExecutionRouter(
        _registry(), side_effect_executors={"lead_update": executor}
    )
    context = _context(mode="confirm")

    first = await router.execute(
        UPDATE_LEAD, {"productId": "apt-104"}, context=context
    )
    second = await router.execute(
        UPDATE_LEAD, {"name": "Later"}, context=context
    )

    assert first["status"] == "pending_confirmation"
    assert first["proposal_id"] == "proposal-1"
    assert second["status"] == "already_pending"
    assert leads.writes == []
    assert len(leads.proposals) == 1


async def test_dry_run_works_without_database_but_commit_does_not():
    router = ToolExecutionRouter(
        _registry(), side_effect_executors={"lead_update": LeadUpdateExecutor(None)}
    )

    dry = await router.execute(
        UPDATE_LEAD, {"phoneNumber": "+553199999999"}, context=_context()
    )
    commit = await router.execute(
        UPDATE_LEAD,
        {"phoneNumber": "+553199999999"},
        context=_context(mode="automatic"),
    )

    assert dry["status"] == "dry_run"
    assert commit == {
        "error": "database_unavailable",
        "message": "Lead persistence is unavailable; use dry-run mode or connect PostgreSQL.",
    }


async def test_invalid_lead_arguments_are_rejected_before_policy_or_database():
    router = ToolExecutionRouter(
        _registry(), side_effect_executors={"lead_update": LeadUpdateExecutor(None)}
    )

    result = await router.execute(
        UPDATE_LEAD, {"email": "not-an-email", "unknown": "x"}, context=_context()
    )

    assert result["error"] == "invalid_arguments"
    assert "email" in result["fields"]
    assert "unknown" in result["fields"]
