"""v0.3 tables: 277-tool toolbox vs v0.2's 43 tools, same 40 held-out tasks.

  uv run python -m experiments.tau3.analyze_v03 > runs/v0.3/analysis.md
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from statistics import mean

from experiments.tau3.analyze import boot_ci
from experiments.tau3.analyze_v02 import paired

ROOT = Path(__file__).resolve().parents[2]
ROWS = [  # (version, condition, label)
    ("v0.2", "A", "A own domain (14–16 tools)"),
    ("v0.2", "B", "B all 43 tools"),
    ("v0.2", "Bc", "B all 43 tools, cached"),
    ("v0.2", "G", "G graph top-8 (43-tool pool)"),
    ("v0.2", "GF", "GF graph top-8 + find_tools (43-tool pool)"),
    ("v0.3", "Bc", "B all 277 tools, cached"),
    ("v0.3", "GFc", "GF graph top-8 + find_tools (277-tool pool), cached"),
    ("v0.3", "GFnc", "GFn same + 'use find_tools before giving up' (277), cached"),
]


def ok(r):
    return (r["reward"] or 0) >= 1


def tok(r):
    return r["agent_input_tokens"] + r["agent_output_tokens"]


def load():
    out = []
    for v in ("v0.2", "v0.3"):
        for l in open(ROOT / "runs" / v / "traces.jsonl"):
            r = json.loads(l)
            if r["set"] == "heldout":
                r["key"] = f"{v}:{r['condition']}"
                out.append(r)
    return out


def table(rows, title):
    print(f"\n### {title}\n")
    print("| Condition | Runs | Success (95% CI) | Agent tokens / run | Max prompt / call | "
          "Agent cost / run, cached | Agent cost / run, uncached | Tool calls / run | "
          "Distractor calls (runs) | Alias calls | find_tools calls | Calls to hidden tools |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for v, c, label in ROWS:
        rs = [r for r in rows if r["key"] == f"{v}:{c}"]
        if not rs:
            continue
        s = [1.0 if ok(r) else 0.0 for r in rs]
        lo, hi = boot_ci(s)
        cached = c.endswith("c")
        dist = sum(bool(x.get("distractor")) for r in rs for x in r["tool_calls"])
        dist_runs = sum(any(x.get("distractor") for x in r["tool_calls"]) for r in rs)
        alias = sum(1 for r in rs for x in r["tool_calls"]
                    if x["executed_by"] == "tau" and x["shown_as"] not in (
                        x["tool"], f"{x['tool_domain']}_{x['tool']}"))
        unc = [r.get("agent_cost_uncached", r["agent_cost"]) for r in rs]
        print(f"| {label} | {len(rs)} | {mean(s):.0%} ({lo:.0%}–{hi:.0%}) | {mean(tok(r) for r in rs):,.0f} | "
              f"{mean(r.get('max_prompt_tokens', 0) for r in rs):,.0f} | "
              f"{'$%.4f' % mean(r['agent_cost'] for r in rs) if cached else '–'} | ${mean(unc):.4f} | "
              f"{mean(len([x for x in r['tool_calls'] if not x.get('meta_tool')]) for r in rs):.1f} | "
              f"{dist} ({dist_runs}) | {alias} | "
              f"{sum(bool(x.get('meta_tool')) for r in rs for x in r['tool_calls'])} | "
              f"{sum(x['unknown_tool'] for r in rs for x in r['tool_calls'])} |")


def main():
    rows = load()
    v3 = [r for r in rows if r["key"].startswith("v0.3")]
    print(f"v0.3 held-out runs: {len(v3)}; model cost ${sum(r['agent_cost'] + r['user_cost'] for r in v3):.2f} "
          f"(agent + user sim, cache-aware, Haiku 5.5 long-context rate above 100K prompt tokens).")
    table(rows, "Held-out: all domains")
    for d in ("airline", "retail"):
        table([r for r in rows if r["domain"] == d], f"Held-out: {d}")

    print("\n### Paired differences (bootstrap over 40 tasks, 95% CI)\n")
    print("| Comparison | Success Δ (pts) | Agent tokens Δ | Tasks |")
    print("|---|---|---|---|")
    for a, b in [("v0.2:B", "v0.3:Bc"), ("v0.2:A", "v0.3:Bc"), ("v0.3:Bc", "v0.3:GFc"),
                 ("v0.3:Bc", "v0.3:GFnc"), ("v0.3:GFc", "v0.3:GFnc"), ("v0.2:GF", "v0.3:GFc")]:
        sub = [dict(r, condition=r["key"]) for r in rows if r["key"] in (a, b)]
        m, lo, hi, n = paired(sub, a, b, lambda r: 1.0 if ok(r) else 0.0)
        base = mean(tok(r) for r in sub if r["condition"] == a)
        tm, tlo, thi, _ = paired(sub, a, b, tok)
        print(f"| {b} − {a} | {100*m:+.0f} ({100*lo:+.0f} to {100*hi:+.0f}) | "
              f"{100*tm/base:+.0f}% ({100*tlo/base:+.0f} to {100*thi/base:+.0f}) | {n} |")

    print("\n### Which distractors got called (v0.3)\n")
    for key in ("v0.3:Bc", "v0.3:GFc", "v0.3:GFnc"):
        cnt = Counter(x["shown_as"] for r in rows if r["key"] == key
                      for x in r["tool_calls"] if x.get("distractor"))
        al = Counter(x["shown_as"] for r in rows if r["key"] == key for x in r["tool_calls"]
                     if x["executed_by"] == "tau" and x["shown_as"] not in (
                         x["tool"], f"{x['tool_domain']}_{x['tool']}"))
        print(f"- **{key}** decoy/unrelated: " + (", ".join(f"`{n}` ×{k}" for n, k in cnt.most_common(8)) or "none")
              + "; aliases: " + (", ".join(f"`{n}` ×{k}" for n, k in al.most_common(6)) or "none"))
    for key in ("v0.3:GFc", "v0.3:GFnc", "v0.2:GF"):
        rs = [r for r in rows if r["key"] == key]
        used = [r for r in rs if any(x.get("meta_tool") for x in r["tool_calls"])]
        fails = [r for r in rs if not ok(r)]
        nofind = [r for r in fails if not any(x.get("meta_tool") for x in r["tool_calls"])]
        print(f"- **{key}**: find_tools used in {len(used)}/{len(rs)} runs; "
              f"{len(nofind)}/{len(fails)} failures never called it")


if __name__ == "__main__":
    main()
