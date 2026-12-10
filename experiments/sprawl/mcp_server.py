"""Acme Outdoor's 294 tools as one stdio MCP server, over a given SQLite world copy.

  python -m experiments.sprawl.mcp_server --db /tmp/w.sqlite [--broken gmail,slack]

--broken makes every tool of those services fail with an auth error, to fake a
connector whose integration has lapsed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sqlite3

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from experiments.sprawl.engine import Engine, openai_schema
from experiments.sprawl.tools import all_tools


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--broken", default="")
    args = ap.parse_args()
    broken = {s for s in args.broken.split(",") if s}
    specs = all_tools()
    by_name = {t["name"]: t for t in specs}
    conn = sqlite3.connect(args.db, check_same_thread=False, isolation_level=None)
    eng = Engine(conn, specs)
    tool_list = [types.Tool(name=t["name"], description=t["description"],
                            inputSchema=openai_schema(t)["function"]["parameters"]) for t in specs]

    async def list_tools(ctx, params):
        return types.ListToolsResult(tools=tool_list)

    async def call_tool(ctx, params):
        name, arguments = params.name, params.arguments
        spec = by_name.get(name)
        if spec and spec["service"] in broken:
            return types.CallToolResult(isError=True, content=[types.TextContent(type="text", text=json.dumps(
                {"error": f"{spec['service']} integration is not connected (auth expired). Ask an admin to reconnect it."}))])
        out, err = eng.call(name, dict(arguments or {}))
        return types.CallToolResult(isError=err, content=[types.TextContent(type="text", text=out[:4000])])

    server = Server("acme", on_list_tools=list_tools, on_call_tool=call_tool)

    async def run():
        async with stdio_server() as (r, w):
            await server.run(r, w, server.create_initialization_options())

    asyncio.run(run())


if __name__ == "__main__":
    main()
