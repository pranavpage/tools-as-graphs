"""Live-graph PoC: a stream of recurring jobs from pretend users, run in real Claude Code
(Haiku 5.5, all 294 Acme tools over MCP, Claude Code's own tool search) with and without the
toolgraph plugin.

  uv run python -m sprawl.stream prompts                   # pretend users write their requests (cached)
  uv run python -m sprawl.stream run --cond plain toolgraph
  uv run python -m sprawl.stream report

Claude Code runs isolated: a fresh CLAUDE_CONFIG_DIR, no setting sources, only the Acme MCP server,
a temp working dir, ANTHROPIC_API_KEY auth. Nothing from the machine owner's own setup is loaded.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import sqlite3
import subprocess
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sprawl.tasks import BENIGN, TEMPLATES_BY_NAME, Task, check, snapshot
from sprawl.tools import HANDBOOK
from sprawl.world import WORLD

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "runs" / "live"
MODEL = "claude-haiku-5-5"
PLUGIN = ROOT / "plugin" / "toolgraph"
N_PER = 10

PERSONAS = {
    "damaged_item_refund": ("Dana", "a support lead at Acme Outdoor who clears damaged-item tickets every morning. "
                            "Terse, types in lowercase, no greetings."),
    "missing_item_reship": ("Sam", "a fulfillment coordinator at Acme Outdoor who handles 'item missing from the box' "
                            "complaints. Friendly and a bit chatty, writes full sentences."),
}
SYSTEM = ("You are helping Acme Outdoor's staff with day-to-day operations using the company's tools. "
          "Nobody will answer questions mid-task, so act on your own judgement and finish the job. "
          "When you are done, reply with a short summary.\n\n" + HANDBOOK)


def haiku(prompt: str, max_tokens=400) -> str:
    import anthropic

    c = anthropic.Anthropic()
    for tr in range(4):
        try:
            r = c.messages.create(model=MODEL, max_tokens=max_tokens, messages=[{"role": "user", "content": prompt}])
            return "".join(b.text for b in r.content if b.type == "text").strip()
        except Exception:  # noqa: BLE001
            if tr == 3:
                raise
            time.sleep(5 * (tr + 1))


# ------------------------------------------------------------ pretend users
def build_jobs(seed=7) -> list[dict]:
    world = sqlite3.connect(WORLD)
    per = {}
    for k, name in enumerate(PERSONAS):
        tpl = TEMPLATES_BY_NAME[name]
        insts = tpl.pick(world, random.Random(seed * 100 + k), N_PER)
        assert len(insts) == N_PER
        per[name] = insts
    jobs = []
    for i in range(N_PER):
        for name in PERSONAS:
            jobs.append({"idx": len(jobs), "template": name, "rep": i, "inst": per[name][i],
                         "facts": TEMPLATES_BY_NAME[name].instruction(per[name][i], 0)})
    return jobs


def key_facts(job) -> list[str]:
    i = job["inst"]
    return [str(i[k]) for k in ("ticket_id", "order_id", "email") if k in i and str(i[k]) in job["facts"]]


def same_task(facts: str, text: str) -> bool:
    out = haiku(f"Task:\n{facts}\n\nMessage:\n{text}\n\nIs the message a request, written by the person who "
                "wants it done, that asks for every step of the task (nothing dropped, nothing added that changes it)? "
                "Answer yes or no.", 300)
    return out.lower().startswith("yes")


def write_request(job) -> str:
    who, desc = PERSONAS[job["template"]]
    for _ in range(6):
        text = haiku(
            f"You are {who}, {desc}\n\nYou need the company's AI assistant to do this task:\n{job['facts']}\n\n"
            "Write the chat message you send to the assistant, in your own voice. Keep every ID, email address, name "
            "and product exactly as given, and ask for every step of the task. Vary the wording; don't copy the task "
            "text. Output only the message itself, nothing else.")
        if all(f.lower() in text.lower() for f in key_facts(job)) and same_task(job["facts"], text):
            return text
    print("fallback to template text:", job["idx"])
    return job["facts"]


def user_feedback(job, request, final) -> dict:
    who, desc = PERSONAS[job["template"]]
    out = haiku(
        f"You are {who}, {desc}\n\nYou asked the AI assistant:\n{request}\n\nIt replied:\n{final}\n\n"
        "React like a real user would. If the reply shows everything you asked for got done, you're satisfied. If "
        "it says something failed, was skipped, or it asks you to do something, you're not. Answer with JSON only: "
        '{"verdict": "up" or "down", "reply": "<your one-line response>"}', 500)
    try:
        return json.loads(out[out.index("{"): out.rindex("}") + 1])
    except ValueError:
        return {"verdict": "down", "reply": out[:200]}


def cmd_prompts():
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = build_jobs()
    with ThreadPoolExecutor(8) as ex:
        reqs = list(ex.map(write_request, jobs))
    for j, r in zip(jobs, reqs):
        j["request"] = r
    (OUT / "stream.json").write_text(json.dumps(jobs, indent=1))
    for j in jobs:
        print(f"[{j['idx']:2d}] {j['template']}: {j['request'][:140]!r}")


# ------------------------------------------------------------ one job in Claude Code
def run_job(job, cond: str, stream_dir: Path, broken: str = "") -> dict:
    tpl = TEMPLATES_BY_NAME[job["template"]]
    task = Task(id=f"{job['template']}-{job['rep']}", template=job["template"], split="live",
                instruction=job["request"], inst=job["inst"], allowed=tpl.allowed | BENIGN)
    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="tgjob.") as td:
        td = Path(td)
        db = td / "w.sqlite"
        shutil.copy(WORLD, db)
        conn = sqlite3.connect(db)
        tpl.setup(conn, job["inst"])
        conn.commit()
        before = snapshot(conn)
        conn.close()
        args = ["-m", "sprawl.mcp_server", "--db", str(db)] + (["--broken", broken] if broken else [])
        (td / "mcp.json").write_text(json.dumps({"mcpServers": {"acme": {
            "command": str(ROOT / ".venv" / "bin" / "python"), "args": args, "cwd": str(ROOT),
            "env": {"PYTHONPATH": str(ROOT)}}}}))
        work = td / "work"
        work.mkdir()
        cfg = stream_dir / "claude_config"  # isolated, shared across the stream like a real install
        cfg.mkdir(parents=True, exist_ok=True)
        sid = str(uuid.uuid4())
        cmd = ["claude", "-p", "--model", MODEL, "--setting-sources", "", "--strict-mcp-config",
               "--mcp-config", str(td / "mcp.json"), "--tools", "ToolSearch", "--allowedTools", "mcp__acme",
               "--permission-mode", "dontAsk", "--no-session-persistence", "--session-id", sid,
               "--append-system-prompt", SYSTEM, "--output-format", "stream-json", "--verbose"]
        if cond == "toolgraph":
            cmd += ["--plugin-dir", str(PLUGIN)]
        env = {**os.environ, "CLAUDE_CONFIG_DIR": str(cfg), "TOOLGRAPH_DB": str(stream_dir / "graph" / "graph.rl")}
        env.pop("CLAUDECODE", None)
        p = subprocess.run(cmd + [job["request"]], cwd=work, env=env, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=600)
        msgs = [json.loads(l) for l in p.stdout.splitlines() if l.startswith("{")]
        conn = sqlite3.connect(db)
        ok, fails, d = check(task, before, conn)
        conn.close()
    res = next((m for m in msgs if m["type"] == "result"), {})
    u = res.get("usage", {})
    calls, searches, loaded = [], 0, []
    results = {}
    for m in msgs:
        if m["type"] == "user" and isinstance(m["message"]["content"], list):
            for b in m["message"]["content"]:
                if b.get("type") == "tool_result":
                    results[b["tool_use_id"]] = b
    for m in msgs:
        if m["type"] != "assistant":
            continue
        for b in m["message"]["content"]:
            if b.get("type") != "tool_use":
                continue
            r = results.get(b["id"], {})
            if b["name"] == "ToolSearch":
                searches += 1
                c = r.get("content")
                if isinstance(c, list):
                    loaded += [x.get("tool_name") for x in c if x.get("type") == "tool_reference"]
            else:
                calls.append({"tool": b["name"].split("__")[-1], "ok": not r.get("is_error"), "args": b["input"]})
    final = res.get("result") or ""
    fb = user_feedback(job, job["request"], final)
    if cond == "toolgraph":
        subprocess.run([str(ROOT / ".venv" / "bin" / "python"), "-m", "toolgraph.cli", "feedback", sid, fb["verdict"]],
                       cwd=ROOT, env={**env, "PYTHONPATH": str(ROOT)}, check=False)
    hook = {}
    sess = stream_dir / "graph" / "sessions" / f"{sid}.jsonl"
    if sess.exists():
        hook = next((json.loads(l) for l in open(sess) if '"prompt"' in l), {})
    in_tok = (u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0))
    return {"cond": cond, "idx": job["idx"], "template": job["template"], "rep": job["rep"], "session": sid,
            "success": ok, "fails": fails, "writes": d, "user_verdict": fb["verdict"], "user_reply": fb.get("reply"),
            "input_tokens": in_tok, "uncached_input": u.get("input_tokens", 0),
            "cache_read": u.get("cache_read_input_tokens", 0), "cache_write": u.get("cache_creation_input_tokens", 0),
            "output_tokens": u.get("output_tokens", 0), "cost": res.get("total_cost_usd"),
            "turns": res.get("num_turns"), "searches": searches, "loaded": len(set(loaded)),
            "calls": calls, "n_calls": len(calls), "n_errors": sum(not c["ok"] for c in calls),
            "suggested": [t.split("__")[-1] for t in hook.get("suggested", [])], "matches": hook.get("matches", []),
            "broken_known": hook.get("broken", []), "broken": broken,
            "final": final, "duration_s": round(time.time() - t0, 1), "exit": p.returncode,
            "stderr": p.stderr[-500:] if p.returncode else ""}


def run_stream(cond: str, name: str, broken_from: int | None = None, broken: str = "", broken_to: int = 10**9):
    jobs = json.loads((OUT / "stream.json").read_text())
    sdir = OUT / name
    sdir.mkdir(parents=True, exist_ok=True)
    trace = sdir / "trace.jsonl"
    done = {json.loads(l)["idx"] for l in open(trace)} if trace.exists() else set()
    for job in jobs:
        if job["idx"] in done:
            continue
        b = broken if broken_from is not None and broken_from <= job["idx"] < broken_to else ""
        row = run_job(job, cond, sdir, b)
        with open(trace, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(f"[{name} {row['idx']:2d}] {row['template'][:14]} ok={row['success']} user={row['user_verdict']} "
              f"in={row['input_tokens']} ${row['cost']:.4f} search={row['searches']} calls={row['n_calls']} "
              f"err={row['n_errors']} sugg={len(row['suggested'])} {'' if row['success'] else row['fails'][:1]}",
              flush=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("prompts")
    r = sub.add_parser("run")
    r.add_argument("--cond", nargs="+", default=["plain", "toolgraph"])
    r.add_argument("--tag", default="")
    r.add_argument("--broken-from", type=int, default=None)
    r.add_argument("--broken", default="")
    r.add_argument("--broken-to", type=int, default=10**9, help="first job where it works again")
    args = ap.parse_args()
    if args.cmd == "prompts":
        cmd_prompts()
    else:
        with ThreadPoolExecutor(len(args.cond)) as ex:
            futs = [ex.submit(run_stream, c, c + args.tag, args.broken_from, args.broken, args.broken_to) for c in args.cond]
            for f in futs:
                f.result()


if __name__ == "__main__":
    main()
