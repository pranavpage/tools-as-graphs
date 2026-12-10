"""Tables for the real-API memory bench, and a readable timeline of one trace.

  uv run python -m realtools.report                       # tables -> stdout
  uv run python -m realtools.report trace search_mem 7    # one job's timeline
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "runs" / "real"


def load(name):
    """Rows, with success recomputed from the calls against the current needs (so checker fixes apply to old runs)."""
    from realtools.bench import KINDS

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


def tables():
    tags = sorted({d.name[len("search"):] for d in OUT.glob("search*") if not d.name.startswith("search_mem")
                   and (d / "trace.jsonl").exists()})
    pairs = []
    for t in tags:
        a, b = load("search" + t), load("search_mem" + t)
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
    rows = load(name)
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


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "trace":
        trace(sys.argv[2], sys.argv[3])
    else:
        tables()
