from fastapi import FastAPI
from fastapi.testclient import TestClient

from delphi_app.lead_api import create_lead_router


class FakeExecutor:
    async def confirm(self, proposal_id: str) -> dict:
        if proposal_id.endswith("missing"):
            raise KeyError(proposal_id)
        return {
            "status": "written",
            "applied": True,
            "proposal_id": proposal_id,
        }


def _client() -> TestClient:
    app = FastAPI()
    executor = FakeExecutor()
    app.include_router(create_lead_router(lambda: executor))
    return TestClient(app)


def test_confirm_accepts_only_opaque_server_ids():
    response = _client().post("/api/tools/lead-proposals/not-an-id/confirm")
    assert response.status_code == 422


def test_confirm_is_forwarded_to_the_current_executor():
    response = _client().post("/api/tools/lead-proposals/leadprop_valid/confirm")
    assert response.status_code == 200
    assert response.json()["status"] == "written"


def test_unknown_proposal_is_404():
    response = _client().post("/api/tools/lead-proposals/leadprop_missing/confirm")
    assert response.status_code == 404
