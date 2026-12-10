"""Real Claude Code runs (Haiku 5.5, all 294 Acme tools over MCP, Claude Code's own tool search),
with and without the toolgraph plugin.

`run()` runs one request in an isolated Claude Code: fresh CLAUDE_CONFIG_DIR (shared across one stream, like
a real install), no setting sources, only the Acme MCP server, a temp working dir, built-in tools limited to
ToolSearch, ANTHROPIC_API_KEY auth. Nothing from the machine owner's own setup is loaded. The demo uses it too.

Streams of recurring single jobs from pretend users (runs/live):
  uv run python -m experiments.sprawl.claude_code prompts          # pretend users write their requests
  uv run python -m experiments.sprawl.claude_code run --cond plain toolgraph
  uv run python -m experiments.sprawl.claude_code run --cond plain toolgraph --tag _broken \
      --broken-from 8 --broken-to 14 --broken gmail                # a Gmail outage mid-stream
  uv run python -m experiments.sprawl.claude_code report plain toolgraph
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
from typing import Callable

from experiments.sprawl.tasks import BENIGN, TEMPLATES_BY_NAME, Task, check, snapshot
from experiments.sprawl.tools import HANDBOOK
from experiments.sprawl.world import WORLD

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugin" / "toolgraph"
PY = ROOT / ".venv" / "bin" / "python"
OUT = ROOT / "runs" / "live"
MODEL = "claude-haiku-5-5"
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



# ------------------------------------------------------------ one request in Claude Code
def mcp_config(db: Path, broken: str = "") -> dict:
    args = ["-m", "experiments.sprawl.mcp_server", "--db", str(db)] + (["--broken", broken] if broken else [])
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


# ------------------------------------------------------------ pretend users and streams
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
    """One stream job in Claude Code, plus the pretend user's 👍/👎 (sent to the plugin as feedback)."""
    tpl = TEMPLATES_BY_NAME[job["template"]]
    task = Task(id=f"{job['template']}-{job['rep']}", template=job["template"], split="live",
                instruction=job["request"], inst=job["inst"], allowed=tpl.allowed | BENIGN)
    row = run(job["request"], lambda conn: tpl.setup(conn, job["inst"]), lambda before, conn: check(task, before, conn),
              cond, stream_dir, SYSTEM, model=MODEL, broken=broken)
    env = row.pop("env")
    fb = user_feedback(job, job["request"], row["final"])
    if cond == "toolgraph":
        subprocess.run([str(PY), "-m", "toolgraph.hooks", "feedback", row["session"], fb["verdict"]],
                       cwd=ROOT, env={**env, "PYTHONPATH": str(ROOT)}, check=False)
    return {"idx": job["idx"], "template": job["template"], "rep": job["rep"], "user_verdict": fb["verdict"],
            "user_reply": fb.get("reply"), **row}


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


# ------------------------------------------------------------ report
def _load(name):
    return sorted((json.loads(l) for l in open(OUT / name / "trace.jsonl")), key=lambda r: r["idx"])


def avg(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0.0


def summary(rows):
    return {"n": len(rows), "success": avg(r["success"] for r in rows), "user_up": avg(r["user_verdict"] == "up" for r in rows),
            "in_k": avg(r["input_tokens"] for r in rows) / 1000, "out": avg(r["output_tokens"] for r in rows),
            "cost": avg(r["cost"] or 0 for r in rows), "turns": avg(r["turns"] or 0 for r in rows),
            "searches": avg(r["searches"] for r in rows), "calls": avg(r["n_calls"] for r in rows),
            "errors": avg(r["n_errors"] for r in rows), "secs": avg(r["duration_s"] for r in rows)}


def fmt(s):
    return (f"{s['success']:.0%} | {s['user_up']:.0%} | {s['in_k']:.1f}k | {s['out']:.0f} | ${s['cost']:.4f} | "
            f"{s['turns']:.1f} | {s['searches']:.2f} | {s['calls']:.1f} | {s['errors']:.2f} | {s['secs']:.0f}s")


HDR = ("| Success | User 👍 | Input tokens | Output tokens | Cost | Turns | Tool searches | Tool calls | Errors | Time |\n"
       "|---|---|---|---|---|---|---|---|---|---|")


def report(names):
    data = {n: _load(n) for n in names}
    print("## Overall (per job)\n")
    print("| Stream " + HDR.replace("\n", "\n|---"))
    for n, rows in data.items():
        print(f"| {n} | {fmt(summary(rows))} |")
    print("\n## Jobs 1-2 of each kind vs the rest\n")
    print("| Stream | Repeats " + HDR.replace("\n", "\n|---|---"))
    for n, rows in data.items():
        for lab, sel in (("1st-2nd", lambda r: r["rep"] < 2), ("3rd-10th", lambda r: r["rep"] >= 2)):
            print(f"| {n} | {lab} | {fmt(summary([r for r in rows if sel(r)]))} |")
    print("\n## Per job (input tokens k / tool searches / success)\n")
    print("| # | Kind | Rep | " + " | ".join(names) + " | toolgraph suggested (match) |")
    print("|---|---|---|" + "---|" * len(names) + "---|")
    by = {n: {r["idx"]: r for r in rows} for n, rows in data.items()}
    for idx in sorted(by[names[0]]):
        r0 = by[names[0]][idx]
        cells = []
        for n in names:
            r = by[n].get(idx)
            cells.append(f"{r['input_tokens']/1000:.0f}k / {r['searches']} / {'✓' if r['success'] else '✗'}" if r else "-")
        tg = by.get("toolgraph", {}).get(idx) or next((by[n][idx] for n in names if by[n].get(idx, {}).get("suggested")), None)
        sug = f"{len(tg['suggested'])} tools ({tg['matches'][0]:.2f})" if tg and tg["suggested"] else "none"
        print(f"| {idx} | {r0['template'].split('_')[0]} | {r0['rep'] + 1} | " + " | ".join(cells) + f" | {sug} |")
    print("\n## Does the pretend user's 👍/👎 match the database checker?\n")
    for n, rows in data.items():
        agree = sum((r["user_verdict"] == "up") == r["success"] for r in rows)
        fp = sum(r["user_verdict"] == "up" and not r["success"] for r in rows)
        fn = sum(r["user_verdict"] != "up" and r["success"] for r in rows)
        print(f"- {n}: agrees on {agree}/{len(rows)}; 👍 on a failed job {fp}; 👎 on a successful job {fn}")
    for n, rows in data.items():
        bad = [r for r in rows if not r["success"]]
        if bad:
            print(f"\nFailures in {n}:")
            for r in bad:
                print(f"- job {r['idx']} ({r['template']}): {r['fails'][:2]}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("prompts")
    rp = sub.add_parser("report")
    rp.add_argument("names", nargs="*", default=["plain", "toolgraph"])
    r = sub.add_parser("run")
    r.add_argument("--cond", nargs="+", default=["plain", "toolgraph"])
    r.add_argument("--tag", default="")
    r.add_argument("--broken-from", type=int, default=None)
    r.add_argument("--broken", default="")
    r.add_argument("--broken-to", type=int, default=10**9, help="first job where it works again")
    args = ap.parse_args()
    if args.cmd == "prompts":
        cmd_prompts()
    elif args.cmd == "report":
        report(args.names)
    else:
        with ThreadPoolExecutor(len(args.cond)) as ex:
            futs = [ex.submit(run_stream, c, c + args.tag, args.broken_from, args.broken, args.broken_to) for c in args.cond]
            for f in futs:
                f.result()


if __name__ == "__main__":
    main()
