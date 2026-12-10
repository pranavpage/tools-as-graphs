"""Tool memory in a Claude Agent SDK agent: add the toolgraph plugin to the options. That's the whole integration.

  uv run --extra sdk python examples/agent_sdk.py      # needs ANTHROPIC_API_KEY

The agent talks to the demo company's 294 MCP tools. It runs two similar requests: the first teaches the memory,
the second gets its tools preloaded ("🧠 matched 1 past job … preloading N tools") and skips the search.
"""

import asyncio
import json
import shutil
import sys
from pathlib import Path

from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultMessage, ToolUseBlock, query

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from experiments.sprawl.claude_code import mcp_config  # noqa: E402  (the demo company's MCP server)
from experiments.sprawl.world import WORLD, build  # noqa: E402

REQUESTS = [
    "Customer aisha.kim73@example.com: find their most recent order, list its items, and tell me how it was paid.",
    "For ava.novak63@example.com, look up their latest order, what was in it, and the card charge for it.",
]
MEMORY = ROOT / "examples" / "state" / "graph.rl"


async def run(request: str, servers: dict) -> None:
    options = ClaudeAgentOptions(
        plugins=[{"type": "local", "path": str(ROOT / "plugin" / "toolgraph")}],   # ← tool memory
        mcp_servers=servers,
        model="claude-haiku-5-5",
        allowed_tools=["mcp__acme"],
        setting_sources=[],                                    # keep the example self-contained
        env={"TOOLGRAPH_DB": str(MEMORY)},
    )
    calls = 0
    async for msg in query(prompt=request, options=options):
        if isinstance(msg, AssistantMessage):
            calls += sum(isinstance(b, ToolUseBlock) and b.name.startswith("mcp__") for b in msg.content)
        if isinstance(msg, ResultMessage):
            print(f"  done: {calls} tool calls · {' '.join((msg.result or '').split())[:90]}…")
    log = sorted((MEMORY.parent / "sessions").glob("*.jsonl"), key=lambda p: p.stat().st_mtime)[-1]
    hint = json.loads(log.read_text().splitlines()[0])
    print("  memory:", f"preloaded {len(hint['suggested'])} tools (match {hint['matches'][0]})" if hint["suggested"]
          else "nothing similar yet, learned from this one")


async def main():
    if not WORLD.exists():
        build()
    shutil.rmtree(MEMORY.parent, ignore_errors=True)
    MEMORY.parent.mkdir(parents=True)
    db = MEMORY.parent / "world.sqlite"
    shutil.copy(WORLD, db)
    servers = mcp_config(db)["mcpServers"]
    for i, r in enumerate(REQUESTS, 1):
        print(f"\nrequest {i}: {r}")
        await run(r, servers)


if __name__ == "__main__":
    asyncio.run(main())
