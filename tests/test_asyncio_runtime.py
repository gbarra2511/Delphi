"""Platform event-loop selection at process entrypoints."""

from __future__ import annotations

import asyncio
import selectors
import sys


def test_run_uses_select_selector_for_windows(monkeypatch):
    """Psycopg async needs a selector-backed loop on Windows."""
    from delphi_app.asyncio_runtime import run

    monkeypatch.setattr(sys, "platform", "win32")

    async def selector_type():
        return type(asyncio.get_running_loop()._selector)

    assert run(selector_type()) is selectors.SelectSelector


def test_uvicorn_loop_uses_same_factory_on_windows(monkeypatch):
    """The API lifespan must not recreate the incompatible default loop."""
    from delphi_app.asyncio_runtime import uvicorn_loop

    monkeypatch.setattr(sys, "platform", "win32")

    loop = uvicorn_loop()()
    try:
        assert type(loop._selector) is selectors.SelectSelector
    finally:
        loop.close()
