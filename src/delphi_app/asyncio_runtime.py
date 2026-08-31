"""Event-loop choices owned by Delphi process entrypoints."""

from __future__ import annotations

import asyncio
import selectors
import sys
from collections.abc import Callable, Coroutine
from typing import Any, TypeVar

__all__ = ["run", "uvicorn_loop"]

_Result = TypeVar("_Result")


def _windows_selector_loop() -> asyncio.AbstractEventLoop:
    """Create the loop required by Psycopg async on Windows."""
    return asyncio.SelectorEventLoop(selectors.SelectSelector())


def run(coroutine: Coroutine[Any, Any, _Result], /) -> _Result:
    """Run a database CLI coroutine with its platform-compatible event loop."""
    if sys.platform == "win32":
        return asyncio.run(coroutine, loop_factory=_windows_selector_loop)
    return asyncio.run(coroutine)


def uvicorn_loop() -> str | Callable[[], asyncio.AbstractEventLoop]:
    """Return Uvicorn's loop choice without changing the process-global policy."""
    if sys.platform == "win32":
        return _windows_selector_loop
    return "auto"
