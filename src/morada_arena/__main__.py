"""Ponto de entrada: `uv run morada-arena`."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import uvicorn

from morada_arena.api import create_app
from morada_arena.bootstrap import check_environment
from morada_arena.config import load_config
from morada_arena.runtime.ollama import OllamaRuntime
from morada_arena.tools.registry import ToolRegistry

ROOT = Path(__file__).resolve().parent.parent.parent


def main() -> int:
    config_path = ROOT / "models.yaml"
    try:
        config = load_config(config_path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"\n{exc}\n", file=sys.stderr)
        return 1

    runtime = OllamaRuntime()
    report = asyncio.run(check_environment(config, runtime))
    print(report.summary())
    if not report.ready:
        print("\nCorrija os itens acima e rode novamente.\n", file=sys.stderr)
        return 1

    registry = ToolRegistry.load(ROOT / "tools.json")
    app = create_app(
        config,
        runtime,
        registry,
        ROOT / "scenarios" / "example.json",
        ROOT / "sessions",
        ROOT / "battery" / "example.json",
        ROOT / ".judge-cache.json",
    )

    print("\nMorada Arena em http://localhost:8000\n")
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
