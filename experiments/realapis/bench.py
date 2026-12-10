"""Tool-call memory on real public APIs.

An assistant with 363 tools (69 real tools over 18 public, key-free APIs + Acme's 294 internal tools as
the rest of a large toolbox) handles recurring jobs from three pretend users. Tools are found with
Anthropic's BM25 tool search (every tool deferred, names hidden). With memory, the toolgraph graph
(the same `toolgraph.live.LiveGraph` the Claude Code plugin uses) preloads the tools that similar past
jobs used and passes on remembered values and failing tools; after each job it records what happened,
and the pretend user's 👍/👎 overrides the implicit signal.

  uv run python -m experiments.realapis.bench prompts
  uv run python -m experiments.realapis.bench run --cond search search_mem [--tag _v2]
  uv run python -m experiments.realapis.bench report _v2 _v2r2          # tables ("_r1" = the first, untagged run)
  uv run python -m experiments.realapis.bench trace search_mem_v2 4     # one job's timeline
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sqlite3
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from experiments.realapis import tools as real
from experiments.sprawl.engine import Engine, openai_schema
from experiments.sprawl.tools import all_tools as acme_tools
from experiments.sprawl.world import WORLD

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs" / "real"
MODEL = "claude-haiku-5-5"
MAX_STEPS = 30
N_REP = 6
SYSTEM = ("You are a personal assistant with a very large toolbox: public data services (encyclopedia, papers, "
          "news, code hosting, weather, currency, maps, holidays, package registries, vulnerability databases, ...) "
          "and the internal tools of the company you work for (Acme Outdoor). Most tools are not loaded yet: search "
          "for what you need. Nobody will answer questions mid-task, so act on your own judgement and finish every "
          "part. Today is 2026-12-10. When done, reply with a concise answer covering every part of the request.")

KINDS = {
    "research_brief": {
        "persona": ("Priya", "an ML researcher who wants a quick morning brief on one topic before her reading group. "
                    "Brisk, specific, writes in short sentences."),
        "params": [("retrieval-augmented generation", "Retrieval-augmented generation"),
                   ("graph neural networks", "Graph neural network"), ("vector databases", "Vector database"),
                   ("diffusion models", "Diffusion model"), ("quantum error correction", "Quantum error correction"),
                   ("mixture of experts models", "Mixture of experts")],
        "facts": lambda p: (f"Research brief on {p[0]}: the 5 newest arXiv papers on it, Hacker News stories about it from "
                            f"the past week, the most-starred GitHub repository for it, and a short Wikipedia summary of "
                            f"'{p[1]}'."),
        "needs": {"arxiv": {"arxiv_search", "arxiv_list_recent"}, "hn": {"hn_search"},
                  "github": {"gh_search_repos"}, "wikipedia": {"wikipedia_get_summary", "wikipedia_get_section_text"}},
    },
    "release_watch": {
        "persona": ("Marco", "a tech lead who checks dependencies before the weekly upgrade. Writes in a friendly, "
                    "slightly rambling way."),
        "params": [("httpx", "react"), ("fastapi", "express"), ("pydantic", "vite"), ("numpy", "next"),
                   ("requests", "lodash"), ("django", "axios")],
        "facts": lambda p: (f"Release check for {p[0]} (PyPI) and {p[1]} (npm): the latest version of each and the date it "
                            f"was published, last week's npm download count for {p[1]}, and any known vulnerabilities "
                            f"affecting those latest versions."),
        "needs": {"pypi": {"pypi_get_package", "pypi_get_release", "pypi_list_versions"},
                  "npm": {"npm_get_package", "npm_get_version"}, "downloads": {"npm_downloads"},
                  "vulns": {"osv_query_vulns", "depsdev_get_version"}},
    },
    "trip_check": {
        "persona": ("Sam", "a consultant who travels most weeks and wants a pre-trip check. Casual, types quickly."),
        "params": [("Lisbon", "Portugal", "EUR", 500), ("Tokyo", "Japan", "JPY", 300), ("Mexico City", "Mexico", "MXN", 400),
                   ("Cape Town", "South Africa", "ZAR", 600), ("Oslo", "Norway", "NOK", 450), ("Bangkok", "Thailand", "THB", 350)],
        "facts": lambda p: (f"Pre-trip check for {p[0]}, {p[1]}, from 2026-12-14 to 2026-12-18: the daily weather forecast "
                            f"for those dates, any public holidays in {p[1]} during the trip, {p[3]} USD converted to "
                            f"{p[2]} at today's rate, and the air quality forecast for {p[0]}."),
        "needs": {"forecast": {"weather_forecast"},
                  "holidays": {"holidays_public", "holidays_next", "holidays_long_weekends"},
                  "fx": {"fx_convert", "fx_latest"}, "air": {"weather_air_quality"}},
    },
}


def haiku(prompt, max_tokens=600):
    import anthropic

    c = anthropic.Anthropic()
    for tr in range(5):
        try:
            r = c.messages.create(model=MODEL, max_tokens=max_tokens, messages=[{"role": "user", "content": prompt}])
            return "".join(b.text for b in r.content if b.type == "text").strip()
        except Exception:  # noqa: BLE001
            if tr == 4:
                raise
            time.sleep(5 * (tr + 1))


# ------------------------------------------------------------------ pretend users
def jobs() -> list[dict]:
    out = []
    for rep in range(N_REP):
        for kind, k in KINDS.items():
            p = k["params"][rep]
            out.append({"idx": len(out), "kind": kind, "rep": rep, "params": list(p), "facts": k["facts"](p)})
    return out


def write_request(job) -> str:
    who, desc = KINDS[job["kind"]]["persona"]
    keys = [str(x) for x in job["params"]]
    for _ in range(6):
        text = haiku(f"You are {who}, {desc}\n\nYou need your AI assistant to do this:\n{job['facts']}\n\nWrite the chat "
                     "message you send, in your own voice. Keep every name, package, place, date and amount, and ask "
                     "for every part. Vary the wording; don't copy the text above. Output only the message.")
        ok = haiku(f"Task:\n{job['facts']}\n\nMessage:\n{text}\n\nIs the message a request, written by the person who "
                   "wants it done, that asks for every part of the task (nothing dropped, nothing changed)? Answer yes "
                   "or no.", 300).lower().startswith("yes")
        if ok and all(k.lower() in text.lower() for k in keys):
            return text
    return job["facts"]


def user_feedback(job, request, final) -> dict:
    who, desc = KINDS[job["kind"]]["persona"]
    out = haiku(f"You are {who}, {desc}\n\nYou asked your AI assistant:\n{request}\n\nIt replied:\n{final}\n\nReact like a "
                "real user. If the reply gives you everything you asked for, you're satisfied. If parts are missing, "
                "failed, or it asks you to do something, you're not. Answer with JSON only: "
                '{"verdict": "up" or "down", "reply": "<one line>"}', 500)
    try:
        return json.loads(out[out.index("{"): out.rindex("}") + 1])
    except ValueError:
        return {"verdict": "down", "reply": out[:200]}


def cmd_prompts():
    OUT.mkdir(parents=True, exist_ok=True)
    js = jobs()
    with ThreadPoolExecutor(8) as ex:
        reqs = list(ex.map(write_request, js))
    for j, r in zip(js, reqs):
        j["request"] = r
        print(f"[{j['idx']:2d}] {j['kind']}: {r[:130]!r}")
    (OUT / "stream.json").write_text(json.dumps(js, indent=1))


# ------------------------------------------------------------------ the agent
class Toolbox:
    """363 tools: real ones over HTTP, Acme's against a private world copy."""

    def __init__(self, broken: set[str] = frozenset()):
        self.td = tempfile.TemporaryDirectory(prefix="realjob.")
        db = Path(self.td.name) / "w.sqlite"
        shutil.copy(WORLD, db)
        self.acme = acme_tools()
        self.engine = Engine(sqlite3.connect(db, check_same_thread=False), self.acme)
        self.specs = [{k: v for k, v in t.items() if k != "fn"} for t in real.TOOLS] + self.acme
        self.service = {t["name"]: t["service"] for t in self.specs}
        self.broken = broken

    def call(self, name, args):
        if self.service.get(name) in self.broken:
            return json.dumps({"error": f"{self.service[name]} integration is not connected (auth expired)."}), True
        if name in real.BY_NAME:
            return real.call(name, args)
        return self.engine.call(name, args)

    def close(self):
        self.td.cleanup()


def run_job(job, cond: str, graph_path: Path | None, broken=frozenset(), on_event=None, feedback=True) -> dict:
    """One job. on_event(kind, data) is called as it runs (for live displays); feedback=False skips the pretend user."""
    import anthropic

    from toolgraph.graph import LiveGraph

    client = anthropic.Anthropic()
    tb = Toolbox(set(broken))
    g = LiveGraph(graph_path) if cond.endswith("_mem") else None
    sugg = {"tools": [], "facts": [], "broken": {}, "jobs": []}
    system = SYSTEM
    if g:
        sugg = g.suggest(job["request"])
        note = []
        if sugg["tools"]:
            note.append(f"Memory: {len(sugg['jobs'])} similar past request(s) were done with these tools, in this order "
                        f"(already loaded for you): " + " -> ".join(sugg["tools"]) + ". Search for anything else you need.")
        if sugg["facts"]:
            note.append("Memory: argument values that were the same in those jobs (reuse unless this request says "
                        "otherwise): " + "; ".join(f"{t}({a}={v!r})" for t, a, v in sugg["facts"]))
        if sugg["broken"]:
            note.append("Memory: these tools failed on their last calls: " + ", ".join(sugg["broken"]) + ". If you need "
                        "one, try it once; if it fails, don't retry or switch systems; say which integration needs fixing.")
        if note:
            system += "\n\n" + "\n".join(note)
    preload = set(sugg["tools"])
    emit = on_event or (lambda kind, data: None)
    emit("suggest", {"tools": sorted(preload), "match": max((j["score"] for j in sugg["jobs"]), default=None)})
    api_tools = [{"type": "tool_search_tool_bm25_20251119", "name": "tool_search_tool_bm25"}] + [
        {"name": t["name"], "description": t["description"], "input_schema": openai_schema(t)["function"]["parameters"],
         "defer_loading": t["name"] not in preload} for t in tb.specs]
    msgs = [{"role": "user", "content": job["request"]}]
    calls, usage, final, discovered, searches = [], [], None, set(preload), 0
    t0 = time.time()
    try:
        for step in range(MAX_STEPS):
            for tr in range(6):
                try:
                    r = client.messages.create(model=MODEL, max_tokens=4096, system=system, tools=api_tools, messages=msgs,
                                               cache_control={"type": "ephemeral"})
                    break
                except (anthropic.RateLimitError, anthropic.APIConnectionError, anthropic.InternalServerError):
                    if tr == 5:
                        raise
                    time.sleep(5 * (tr + 1))
            u = r.usage
            cr, cw = u.cache_read_input_tokens or 0, u.cache_creation_input_tokens or 0
            usage.append({"p": u.input_tokens + cr + cw, "o": u.output_tokens, "cr": cr, "cw": cw})
            msgs.append({"role": "assistant", "content": r.content})
            for b in r.content:
                if b.type == "server_tool_use":
                    searches += 1
                    emit("search", {"query": (b.input or {}).get("query", "")})
                elif b.type == "tool_search_tool_result":
                    refs = (b.model_dump().get("content") or {}).get("tool_references") or []
                    found = [x.get("tool_name") for x in refs if x.get("tool_name")]
                    discovered |= set(found)
                    emit("found", {"tools": found})
            emit("usage", {"tokens": sum(x["p"] for x in usage), "steps": len(usage), "searches": searches,
                           "loaded": len(discovered)})
            if r.stop_reason == "pause_turn":
                continue
            uses = [b for b in r.content if b.type == "tool_use"]
            if not uses:
                final = "".join(b.text for b in r.content if b.type == "text")
                break
            results = []
            with ThreadPoolExecutor(len(uses)) as ex:
                outs = list(ex.map(lambda b: tb.call(b.name, dict(b.input)), uses))
            for b, (out, err) in zip(uses, outs):
                calls.append({"step": step, "tool": b.name, "args": dict(b.input), "ok": not err,
                              "service": tb.service.get(b.name), "error": out[:200] if err else ""})
                if g:
                    g.observe_call(b.name, not err, out[:200] if err else "")
                emit("call", {"tool": b.name, "args": dict(b.input), "ok": not err})
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": out[:6000], "is_error": err})
            msgs.append({"role": "user", "content": results})
    finally:
        tb.close()
    need = KINDS[job["kind"]]["needs"]
    ok_tools = {c["tool"] for c in calls if c["ok"]}
    covered = {k: bool(v & ok_tools) for k, v in need.items()}
    success = final is not None and all(covered.values())
    fb = (user_feedback(job, job["request"], final or "(no reply)") if feedback
          else {"verdict": "up" if success else "down", "reply": None})
    emit("done", {"success": success, "final": final})
    if g:
        from toolgraph.hooks import implicit_signal

        jid = f"{cond}:{job['idx']}"
        g.record_job(jid, job["request"], calls, implicit_signal(calls))
        if feedback:
            g.feedback(jid, 1.0 if fb["verdict"] == "up" else LiveGraph.DOWN)
        g.close()
    p = sum(x["p"] for x in usage)
    cost = sum(((x["p"] - x["cr"] - x["cw"]) * 0.10 + x["cw"] * 0.125 + x["cr"] * 0.01 + x["o"] * 0.50) / 1e6 for x in usage)
    return {"cond": cond, "idx": job["idx"], "kind": job["kind"], "rep": job["rep"], "success": success, "covered": covered,
            "user_verdict": fb["verdict"], "user_reply": fb.get("reply"), "input_tokens": p,
            "output_tokens": sum(x["o"] for x in usage), "cost": round(cost, 6), "steps": len(usage), "searches": searches,
            "n_calls": len(calls), "n_errors": sum(not c["ok"] for c in calls), "calls": calls,
            "loaded": len(discovered), "preloaded": sorted(preload), "facts": [list(f) for f in sugg["facts"]],
            "broken_known": list(sugg["broken"]), "broken": sorted(broken), "matches": [round(j["score"], 3) for j in sugg["jobs"]],
            "final": final, "duration_s": round(time.time() - t0, 1), "system": system,
            "_msgs": [{"role": m["role"], "content": m["content"] if isinstance(m["content"], str) else
                       [b.model_dump() if hasattr(b, "model_dump") else b for b in m["content"]]} for m in msgs]}


def run_stream(cond, name, broken_from=None, broken_to=10**9, broken=""):
    js = json.loads((OUT / "stream.json").read_text())
    sdir = OUT / name
    sdir.mkdir(parents=True, exist_ok=True)
    trace = sdir / "trace.jsonl"
    done = {json.loads(l)["idx"] for l in open(trace)} if trace.exists() else set()
    for job in js:
        if job["idx"] in done:
            continue
        b = {s for s in broken.split(",") if s} if broken_from is not None and broken_from <= job["idx"] < broken_to else set()
        row = run_job(job, cond, sdir / "graph.rl", b)
        raw = sdir / "raw" / f"{job['idx']:02d}.json"
        raw.parent.mkdir(exist_ok=True)
        raw.write_text(json.dumps({"request": job["request"], "system": row.pop("system"), "messages": row.pop("_msgs")},
                                  default=str, indent=1))
        with open(trace, "a") as f:
            f.write(json.dumps(row, default=str) + "\n")
        print(f"[{name} {row['idx']:2d}] {row['kind'][:8]} ok={row['success']} user={row['user_verdict']} "
              f"in={row['input_tokens'] // 1000}k ${row['cost']:.4f} steps={row['steps']} search={row['searches']} "
              f"calls={row['n_calls']} err={row['n_errors']} pre={len(row['preloaded'])} "
              f"{'' if row['success'] else [k for k, v in row['covered'].items() if not v]}", flush=True)


# ------------------------------------------------------------------ report
def load_trace(name):
    """Rows, with success recomputed from the calls against the current needs (so checker fixes apply to old runs)."""
    p = OUT / name / "trace.jsonl"
    rows = {}
    for l in open(p) if p.exists() else []:
        r = json.loads(l)
        ok = {c["tool"] for c in r["calls"] if c["ok"]}
        r["covered"] = {k: bool(v & ok) for k, v in KINDS[r["kind"]]["needs"].items()}
        r["success"] = r["final"] is not None and all(r["covered"].values())
        rows[r["idx"]] = r
    return rows


def avg(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0


def boot(p, t, n=4000):
    rng = random.Random(0)
    out = []
    for _ in range(n):
        idx = [rng.randrange(len(p)) for _ in p]
        sp = sum(p[i] for i in idx)
        out.append((sum(t[i] for i in idx) - sp) / sp * 100 if sp else 0)
    out.sort()
    return out[int(0.025 * n)], out[int(0.975 * n)]


def tables(tags=None):
    tags = tags or sorted({d.name[len("search"):] for d in OUT.glob("search*") if not d.name.startswith("search_mem")
                           and (d / "trace.jsonl").exists()})
    pairs = []
    for t in tags:
        a, b = load_trace("search" + t), load_trace("search_mem" + t)
        pairs += [(a[i], b[i]) for i in a if i in b]
    print(f"Repeats: {len(tags)} ({', '.join(t or '_r1' for t in tags)}); paired jobs: {len(pairs)}\n")
    print("| Jobs | Condition | Success | User 👍 | Input tokens | Cost | Model calls | Tool searches | Tool calls | Errors |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for lab, sel in (("all", lambda r: True), ("1st of each kind", lambda r: r["rep"] == 0),
                     ("2nd–6th of each kind", lambda r: r["rep"] > 0)):
        for ci, cname in ((0, "BM25 search"), (1, "search + memory")):
            rs = [p[ci] for p in pairs if sel(p[ci])]
            print(f"| {lab} | {cname} | {avg(r['success'] for r in rs):.0%} | {avg(r['user_verdict'] == 'up' for r in rs):.0%} | "
                  f"{avg(r['input_tokens'] for r in rs) / 1000:.1f}k | ${avg(r['cost'] for r in rs):.4f} | "
                  f"{avg(r['steps'] for r in rs):.1f} | {avg(r['searches'] for r in rs):.1f} | {avg(r['n_calls'] for r in rs):.1f} | "
                  f"{avg(r['n_errors'] for r in rs):.2f} |")
    later = [p for p in pairs if p[0]["rep"] > 0]
    print("\nMemory vs no memory on repeat jobs (2nd–6th of each kind), paired, 95% bootstrap CI:\n")
    for k, f in (("input tokens", lambda r: r["input_tokens"]), ("cost", lambda r: r["cost"]),
                 ("model calls", lambda r: r["steps"]), ("tool searches", lambda r: r["searches"]),
                 ("tool calls", lambda r: r["n_calls"])):
        p, t = [f(a) for a, _ in later], [f(b) for _, b in later]
        lo, hi = boot(p, t)
        print(f"- {k}: {(sum(t) - sum(p)) / sum(p) * 100:+.0f}% ({lo:+.0f}% to {hi:+.0f}%)")
    print("\nBy job kind (repeat jobs):\n")
    print("| Kind | Success no mem / mem | Input tokens no mem → mem | Searches | Model calls |")
    print("|---|---|---|---|---|")
    for kind in ("research_brief", "release_watch", "trip_check"):
        ps = [p for p in later if p[0]["kind"] == kind]
        a, b = [p[0] for p in ps], [p[1] for p in ps]
        print(f"| {kind} | {avg(r['success'] for r in a):.0%} / {avg(r['success'] for r in b):.0%} | "
              f"{avg(r['input_tokens'] for r in a) / 1000:.0f}k → {avg(r['input_tokens'] for r in b) / 1000:.0f}k | "
              f"{avg(r['searches'] for r in a):.1f} → {avg(r['searches'] for r in b):.1f} | "
              f"{avg(r['steps'] for r in a):.1f} → {avg(r['steps'] for r in b):.1f} |")
    print("\nLearning curve (mean input tokens by repeat number, both kinds pooled):\n")
    print("| Repeat | " + " | ".join(str(i + 1) for i in range(6)) + " |\n|---|" + "---|" * 6)
    for ci, cname in ((0, "BM25 search"), (1, "search + memory")):
        print(f"| {cname} | " + " | ".join(f"{avg(p[ci]['input_tokens'] for p in pairs if p[ci]['rep'] == i) / 1000:.0f}k"
                                          for i in range(6)) + " |")
    agree = [(r["user_verdict"] == "up") == r["success"] for p in pairs for r in p]
    print(f"\nPretend user's 👍/👎 agrees with the coverage check on {sum(agree)}/{len(agree)} jobs.")
    wrong = [(r["tool"], r["service"]) for p in pairs for x in p for r in x["calls"]
             if r["service"] and r["service"] in {"github", "wiki", "calendar", "slack", "gmail"} and r["tool"] not in ()]
    print(f"Calls to Acme internal look-alikes (internal github/wiki/...): {len(wrong)}")


def trace(name, idx):
    rows = load_trace(name)
    r = rows[int(idx)]
    raw = json.loads((OUT / name / "raw" / f"{int(idx):02d}.json").read_text())
    print(f"# {name} job {idx} ({r['kind']}, repeat {r['rep'] + 1}) success={r['success']} user={r['user_verdict']}")
    print(f"input {r['input_tokens']} tokens, {r['steps']} model calls, {r['searches']} searches, {r['n_calls']} tool calls, "
          f"preloaded {len(r['preloaded'])}, matches {r['matches']}\n")
    print("REQUEST:", raw["request"][:600], "\n")
    if "Memory:" in raw["system"]:
        print("MEMORY NOTE:", raw["system"].split("\n\n")[-1][:1500], "\n")
    for i, m in enumerate(raw["messages"][1:], 1):
        if isinstance(m["content"], str):
            continue
        for b in m["content"]:
            t = b.get("type")
            if t == "text" and b.get("text", "").strip():
                print(f"[{i}] {m['role']} text: {b['text'][:300]!r}")
            elif t == "server_tool_use":
                print(f"[{i}] SEARCH {json.dumps(b.get('input'))[:200]}")
            elif t == "tool_search_tool_result":
                refs = (b.get("content") or {}).get("tool_references") or []
                print(f"[{i}]   -> found {[x.get('tool_name') for x in refs]}")
            elif t == "tool_use":
                print(f"[{i}] CALL {b['name']}({json.dumps(b['input'])[:180]})")
            elif t == "tool_result":
                c = b.get("content")
                s = c if isinstance(c, str) else json.dumps(c)
                print(f"[{i}]   -> {'ERROR ' if b.get('is_error') else ''}{s[:160]}")
    print("\nFINAL:", (r["final"] or "")[:1200])
    print("\nUSER:", r["user_verdict"], r["user_reply"])


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("prompts")
    r = sub.add_parser("run")
    r.add_argument("--cond", nargs="+", default=["search", "search_mem"])
    r.add_argument("--tag", default="")
    r.add_argument("--broken", default="")
    r.add_argument("--broken-from", type=int, default=None)
    r.add_argument("--broken-to", type=int, default=10**9)
    rp = sub.add_parser("report")
    rp.add_argument("tags", nargs="*")
    tr = sub.add_parser("trace")
    tr.add_argument("name")
    tr.add_argument("idx", type=int)
    a = ap.parse_args()
    if a.cmd == "prompts":
        cmd_prompts()
    elif a.cmd == "report":
        tables([t if t != "_r1" else "" for t in a.tags] or None)
    elif a.cmd == "trace":
        trace(a.name, a.idx)
    else:
        with ThreadPoolExecutor(len(a.cond)) as ex:
            for f in [ex.submit(run_stream, c, c + a.tag, a.broken_from, a.broken_to, a.broken) for c in a.cond]:
                f.result()


if __name__ == "__main__":
    main()
