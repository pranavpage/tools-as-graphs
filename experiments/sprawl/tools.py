"""All MCP sprawl bench tools: 99 core (sprawl/tools_core.py) + generated extra services."""

from __future__ import annotations

import json
from pathlib import Path

from experiments.sprawl.tools_core import HANDBOOK, TOOLS as CORE

HERE = Path(__file__).resolve().parent


def all_tools() -> list[dict]:
    extra = json.loads((HERE / "extra_services.json").read_text())["services"]
    return list(CORE) + [t for s in extra for t in s["tools"]]


__all__ = ["all_tools", "HANDBOOK", "CORE"]
