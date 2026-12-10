"""Run one request in real Claude Code against a fresh Acme world, isolated from the machine owner's setup.

Isolation: fresh CLAUDE_CONFIG_DIR (shared across one stream, like a real install), no setting
sources, only the Acme MCP server, a temp working dir, built-in tools limited to ToolSearch,
ANTHROPIC_API_KEY auth.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Callable

from sprawl.tasks import snapshot
from sprawl.world import WORLD

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugin" / "toolgraph"
PY = ROOT / ".venv" / "bin" / "python"


def mcp_config(db: Path, broken: str = "") -> dict:
    args = ["-m", "sprawl.mcp_server", "--db", str(db)] + (["--broken", broken] if broken else [])
    return {"mcpServers": {"acme": {"command": str(PY), "args": args, "cwd": str(ROOT),
                                    "env": {"PYTHONPATH": str(ROOT)}}}}


def parse(msgs: list[dict]) -> dict:
    res = next((m for m in msgs if m["type"] == "result"), {})
    u = res.get("usage", {})
    results = {}
    for m in msgs:
        if m["type"] == "user" and isinstance(m["message"]["content"], list):
            for b in m["message"]["content"]:
                if b.get("type") == "tool_result":
                    results[b["tool_use_id"]] = b
    calls, searches, loaded = [], [], []
    for m in msgs:
        if m["type"] != "assistant":
            continue
        for b in m["message"]["content"]:
            if b.get("type") != "tool_use":
                continue
            r = results.get(b["id"], {})
            if b["name"] == "ToolSearch":
                c = r.get("content")
                got = [x.get("tool_name") for x in c if x.get("type") == "tool_reference"] if isinstance(c, list) else []
                searches.append({"query": b["input"].get("query"), "loaded": len(got)})
                loaded += got
            else:
                calls.append({"tool": b["name"].split("__")[-1], "ok": not r.get("is_error"), "args": b["input"]})
    return {"input_tokens": u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0)
            + u.get("cache_creation_input_tokens", 0),
            "uncached_input": u.get("input_tokens", 0), "cache_read": u.get("cache_read_input_tokens", 0),
            "cache_write": u.get("cache_creation_input_tokens", 0), "output_tokens": u.get("output_tokens", 0),
            "cost": res.get("total_cost_usd"), "turns": res.get("num_turns"), "searches": len(searches),
            "search_queries": searches, "loaded": len(set(loaded)), "calls": calls, "n_calls": len(calls),
            "n_errors": sum(not c["ok"] for c in calls), "final": res.get("result") or ""}


def run(prompt: str, setup: Callable, check: Callable, cond: str, state_dir: Path, system: str,
        model: str = "claude-haiku-5-5", broken: str = "", save_raw: Path | None = None) -> dict:
    """setup(conn) prepares the world; check(before_snapshot, conn) -> (ok, fails, diff)."""
    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="tgjob.") as td:
        td = Path(td)
        db = td / "w.sqlite"
        shutil.copy(WORLD, db)
        conn = sqlite3.connect(db)
        setup(conn)
        conn.commit()
        before = snapshot(conn)
        conn.close()
        (td / "mcp.json").write_text(json.dumps(mcp_config(db, broken)))
        work = td / "work"
        work.mkdir()
        cfg = state_dir / "claude_config"
        cfg.mkdir(parents=True, exist_ok=True)
        sid = str(uuid.uuid4())
        cmd = ["claude", "-p", "--model", model, "--setting-sources", "", "--strict-mcp-config",
               "--mcp-config", str(td / "mcp.json"), "--tools", "ToolSearch", "--allowedTools", "mcp__acme",
               "--permission-mode", "dontAsk", "--no-session-persistence", "--session-id", sid,
               "--append-system-prompt", system, "--output-format", "stream-json", "--verbose"]
        if cond == "toolgraph":
            cmd += ["--plugin-dir", str(PLUGIN)]
        env = {**os.environ, "CLAUDE_CONFIG_DIR": str(cfg), "TOOLGRAPH_DB": str(state_dir / "graph" / "graph.rl")}
        env.pop("CLAUDECODE", None)
        p = subprocess.run(cmd + [prompt], cwd=work, env=env, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=1200)
        msgs = [json.loads(l) for l in p.stdout.splitlines() if l.startswith("{")]
        conn = sqlite3.connect(db)
        ok, fails, d = check(before, conn)
        conn.close()
    if save_raw:
        save_raw.parent.mkdir(parents=True, exist_ok=True)
        save_raw.write_text("\n".join(json.dumps(m) for m in msgs).replace(str(ROOT), "<repo>"))
    hook = {}
    sess = state_dir / "graph" / "sessions" / f"{sid}.jsonl"
    if sess.exists():
        hook = next((json.loads(l) for l in open(sess) if '"prompt"' in l), {})
    return {"cond": cond, "session": sid, "success": ok, "fails": fails, "writes": d, **parse(msgs),
            "suggested": [t.split("__")[-1] for t in hook.get("suggested", [])], "matches": hook.get("matches", []),
            "broken_known": hook.get("broken", []), "broken": broken,
            "duration_s": round(time.time() - t0, 1), "exit": p.returncode,
            "stderr": p.stderr[-500:] if p.returncode else "", "env": env}
