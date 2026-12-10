"""Claude Code hooks for the toolgraph plugin, plus a small CLI.

Hooks (event JSON on stdin):
  python -m toolgraph.hooks prompt   # UserPromptSubmit: suggest tools from similar past jobs
  python -m toolgraph.hooks call     # PostToolUse / PostToolUseFailure on MCP tools: log + tool health
  python -m toolgraph.hooks stop     # Stop: add the finished job to the graph (implicit signal)
CLI:
  python -m toolgraph.hooks feedback <session_id> up|down   # 👍/👎 on that session's last job
  python -m toolgraph.hooks stats
  python -m toolgraph.hooks suggest "refund the damaged item on TCK-1"

State per session lives next to the graph in sessions/<id>.jsonl.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from toolgraph.graph import LiveGraph, default_path

AUTH_WORDS = ("not connected", "auth", "unauthori", "forbidden", "expired", "credential", "reconnect")


def _log(sid: str) -> Path:
    p = default_path().parent / "sessions" / f"{sid}.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _append(sid, rec):
    with open(_log(sid), "a") as f:
        f.write(json.dumps(rec) + "\n")


def _read(sid) -> list[dict]:
    p = _log(sid)
    return [json.loads(l) for l in open(p)] if p.exists() else []


def _result_text(resp) -> str:
    if isinstance(resp, str):
        return resp
    if isinstance(resp, list):
        return " ".join(_result_text(x) for x in resp)
    if isinstance(resp, dict):
        if "text" in resp:
            return str(resp["text"])
        if "content" in resp:
            return _result_text(resp["content"])
    return json.dumps(resp)[:2000] if resp is not None else ""


def _is_error(ev: dict) -> tuple[bool, str]:
    if ev.get("hook_event_name") == "PostToolUseFailure":
        return True, str(ev.get("error") or "")[:300]
    resp = ev.get("tool_response")
    if isinstance(resp, dict) and resp.get("isError"):
        return True, _result_text(resp)[:300]
    text = _result_text(resp)
    if text.lstrip().startswith('{"error"'):
        return True, text[:300]
    return False, ""


def on_prompt(ev):
    sid, prompt = ev["session_id"], ev.get("prompt", "")
    g = LiveGraph()
    try:
        s = g.suggest(prompt)
    finally:
        g.close()
    _append(sid, {"type": "prompt", "prompt": prompt, "ts": time.time(), "suggested": s["tools"],
                  "facts": s.get("facts", []),
                  "matches": [round(j["score"], 3) for j in s["jobs"]], "broken": list(s["broken"])})
    lines = []
    if s["tools"]:
        lines.append(f"toolgraph: {len(s['jobs'])} similar past request(s) (best match {s['jobs'][0]['score']:.2f}) "
                     f"were done with these tools, in this order: " + " -> ".join(t.split('__')[-1] for t in s["tools"]))
        lines.append(f'Load them all at once with ToolSearch query "select:{",".join(s["tools"])}". '
                     "Search for anything else you need.")
    if s.get("facts"):
        by = {}
        for tool, arg, val in s["facts"]:
            by.setdefault(tool.split("__")[-1], []).append(f"{arg}={val!r}")
        lines.append("toolgraph: these argument values were the same in the similar past jobs; reuse them instead of "
                     "looking them up (unless this request says otherwise): "
                     + "; ".join(f"{t}({', '.join(a)})" for t, a in by.items()))
    if s["broken"]:
        lines.append("toolgraph: these tools failed on their last calls: "
                     + "; ".join(f"{t.split('__')[-1]} ({e[:80]})" for t, e in s["broken"].items())
                     + ". If you need one, try it once; if it fails again, don't retry and don't switch to a "
                       "different system. Finish what you can and tell the user which integration needs reconnecting.")
    if lines:
        shown = []  # one line the user sees in the Claude Code UI
        if s["tools"]:
            shown.append(f"🧠 toolgraph: matched {len(s['jobs'])} past job(s) (best {s['jobs'][0]['score']:.2f}), "
                         f"preloading {len(s['tools'])} tools" + (f", {len(s['facts'])} remembered values" if s.get("facts") else ""))
        if s["broken"]:
            shown.append(f"⚠️ toolgraph: {len(s['broken'])} tool(s) failing lately: "
                         + ", ".join(t.split('__')[-1] for t in s["broken"]))
        print(json.dumps({"systemMessage": " · ".join(shown),
                          "hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                 "additionalContext": "\n".join(lines)}}))
    else:
        print(json.dumps({"systemMessage": "🧠 toolgraph: no similar past job yet, learning from this one"}))


def on_call(ev):
    tool = ev.get("tool_name", "")
    if not tool.startswith("mcp__"):
        return
    err, msg = _is_error(ev)
    _append(ev["session_id"], {"type": "call", "tool": tool, "ok": not err, "error": msg, "ts": time.time(),
                               "args": ev.get("tool_input") or {}})
    g = LiveGraph()
    try:
        g.observe_call(tool, not err, msg)
    finally:
        g.close()


def implicit_signal(calls: list[dict]) -> float:
    """No errors: 1. Errors the agent recovered from: 0.7. A tool that never worked (e.g. auth): 0.3."""
    if not calls:
        return 0.0
    failed = {c["tool"] for c in calls if not c["ok"]}
    worked = {c["tool"] for c in calls if c["ok"]}
    if not failed:
        return 1.0
    if failed - worked:
        return 0.3
    return 0.7


def on_stop(ev):
    sid = ev["session_id"]
    recs = _read(sid)
    prompts = [r for r in recs if r["type"] == "prompt"]
    if not prompts:
        return
    # the job = everything since the last prompt (one job per user turn)
    last = max(i for i, r in enumerate(recs) if r["type"] == "prompt")
    calls = [r for r in recs[last:] if r["type"] == "call"]
    sig = implicit_signal(calls)
    job_id = f"{sid}:{len(prompts)}"
    g = LiveGraph()
    try:
        g.record_job(job_id, prompts[-1]["prompt"], calls, sig)
    finally:
        g.close()
    _append(sid, {"type": "stop", "job_id": job_id, "signal": sig, "ts": time.time()})


def cli(cmd, rest):
    g = LiveGraph()
    try:
        if cmd == "feedback":
            sid, verdict = rest
            stops = [r for r in _read(sid) if r["type"] == "stop"]
            if stops:
                g.feedback(stops[-1]["job_id"], 1.0 if verdict == "up" else LiveGraph.DOWN)
        elif cmd == "stats":
            print(json.dumps(g.stats()))
        elif cmd == "suggest":
            print(json.dumps(g.suggest(rest[0]), indent=1))
    finally:
        g.close()


def main():
    cmd = sys.argv[1]
    if cmd in ("prompt", "call", "stop"):
        {"prompt": on_prompt, "call": on_call, "stop": on_stop}[cmd](json.load(sys.stdin))
    else:
        cli(cmd, sys.argv[2:])


if __name__ == "__main__":
    main()
