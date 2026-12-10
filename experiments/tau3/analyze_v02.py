"""Markdown tables for runs/v0.2/REPORT.md from runs/v0.2/traces.jsonl (held-out set).

  uv run python -m experiments.tau3.analyze_v02 > runs/v0.2/analysis.md
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from experiments.tau3.analyze import boot_ci

ROOT = Path(__file__).resolve().parents[2]
RUN_DIR = ROOT / "runs" / "v0.2"
ORDER = ["A", "B", "Bc", "T", "G", "Gc", "G_k10", "GF"]
LABEL = {
    "A": "A own domain (14–16 tools)",
    "B": "B all 43 tools",
    "Bc": "B all 43 tools, prompt-cached",
    "T": "T text-similarity top-8",
    "G": "G graph top-8",
    "Gc": "G graph top-8, prompt-cached",
    "G_k10": "G graph top-10",
    "GF": "GF graph top-8 + find_tools",
}


def ok(r):
    return (r["reward"] or 0) >= 1


def tok(r):
    return r["agent_input_tokens"] + r["agent_output_tokens"]


def paired(rows, ca, cb, f):
    by = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by[(r["domain"], r["task_id"])][r["condition"]].append(f(r))
    keys = [k for k in by if by[k][ca] and by[k][cb]]
    d = [mean(by[k][cb]) - mean(by[k][ca]) for k in keys]
    lo, hi = boot_ci(d)
    return mean(d), lo, hi, len(keys)


def table(rows, title):
    print(f"\n### {title}\n")
    print("| Condition | Runs | Success | 95% CI | Agent tokens / run | Agent cost / run | "
          "Tools visible | Tool calls / run | Calls to hidden tools | find_tools calls | "
          "Wrong-domain calls |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for c in ORDER:
        rs = [r for r in rows if r["condition"] == c]
        if not rs:
            continue
        s = [1.0 if ok(r) else 0.0 for r in rs]
        lo, hi = boot_ci(s)
        vis = [len(r["final_visible_tools"]) for r in rs if r.get("final_visible_tools")]
        vis_s = (f"{mean(vis):.1f}" if vis else ("14–16" if c == "A" else "43"))
        print(f"| {LABEL[c]} | {len(rs)} | {mean(s):.0%} | {lo:.0%}–{hi:.0%} | "
              f"{mean(tok(r) for r in rs):,.0f} | ${mean(r['agent_cost'] for r in rs):.4f} | {vis_s} | "
              f"{mean(len([x for x in r['tool_calls'] if not x.get('meta_tool')]) for r in rs):.1f} | "
              f"{sum(x['unknown_tool'] for r in rs for x in r['tool_calls'])} | "
              f"{sum(bool(x.get('meta_tool')) for r in rs for x in r['tool_calls'])} | "
              f"{sum(x['wrong_domain'] for r in rs for x in r['tool_calls'])} |")


def main():
    all_rows = [json.loads(l) for l in open(RUN_DIR / "traces.jsonl")]
    rows = [r for r in all_rows if r["set"] == "heldout"]
    cost = sum(r["agent_cost"] + r["user_cost"] for r in all_rows)
    print(f"Held-out runs: {len(rows)}. All v0.2 runs (incl. train_extra): {len(all_rows)}, "
          f"model cost ${cost:.2f} (agent + user sim, cache-aware).")
    table(rows, "Held-out: all domains")
    for d in ["airline", "retail"]:
        table([r for r in rows if r["domain"] == d], f"Held-out: {d}")

    print("\n### Paired differences vs B (all 43 tools), bootstrap over tasks, 95% CI\n")
    print("| Condition | Success Δ (pts) | Agent tokens Δ | Agent cost Δ | Tasks |")
    print("|---|---|---|---|---|")
    base_t = mean(tok(r) for r in rows if r["condition"] == "B")
    base_c = mean(r["agent_cost"] for r in rows if r["condition"] == "B")
    for c in ORDER:
        if c == "B" or not any(r["condition"] == c for r in rows):
            continue
        m, lo, hi, n = paired(rows, "B", c, lambda r: 1.0 if ok(r) else 0.0)
        tm, tlo, thi, _ = paired(rows, "B", c, tok)
        cm, clo, chi, _ = paired(rows, "B", c, lambda r: r["agent_cost"])
        print(f"| {LABEL[c]} | {100*m:+.0f} ({100*lo:+.0f} to {100*hi:+.0f}) | "
              f"{100*tm/base_t:+.0f}% ({100*tlo/base_t:+.0f} to {100*thi/base_t:+.0f}) | "
              f"{100*cm/base_c:+.0f}% ({100*clo/base_c:+.0f} to {100*chi/base_c:+.0f}) | {n} |")

    print("\n### Paired differences vs A (own domain)\n")
    print("| Condition | Success Δ (pts) | Agent tokens Δ | Tasks |")
    print("|---|---|---|---|")
    base_t = mean(tok(r) for r in rows if r["condition"] == "A")
    for c in ORDER:
        if c == "A" or not any(r["condition"] == c for r in rows):
            continue
        m, lo, hi, n = paired(rows, "A", c, lambda r: 1.0 if ok(r) else 0.0)
        tm, tlo, thi, _ = paired(rows, "A", c, tok)
        print(f"| {LABEL[c]} | {100*m:+.0f} ({100*lo:+.0f} to {100*hi:+.0f}) | "
              f"{100*tm/base_t:+.0f}% ({100*tlo/base_t:+.0f} to {100*thi/base_t:+.0f}) | {n} |")

    print("\n### Shortlist misses in live runs\n")
    print("A *hidden-tool call* is the model calling a real tool that was not on its list "
          "(it gets 'not found'). Most-called hidden tools:\n")
    for c in ["T", "G", "G_k10", "GF"]:
        cnt = Counter(x["shown_as"] for r in rows if r["condition"] == c
                      for x in r["tool_calls"] if x["unknown_tool"])
        runs_with = sum(any(x["unknown_tool"] for x in r["tool_calls"])
                        for r in rows if r["condition"] == c)
        print(f"- **{c}** ({runs_with} runs with ≥1): " + ", ".join(f"`{n}` ×{k}" for n, k in cnt.most_common(6)))
    gf = [r for r in rows if r["condition"] == "GF"]
    if gf:
        used = [r for r in gf if any(x.get("meta_tool") for x in r["tool_calls"])]
        added = Counter()
        for r in used:
            base = set(r["shortlist"] or [])
            added.update(t for t in (r["final_visible_tools"] or []) if t not in base and t != "find_tools")
        print(f"\n**find_tools** was called in {len(used)}/{len(gf)} GF runs; success in those runs "
              f"{mean(ok(r) for r in used):.0%} vs {mean(ok(r) for r in gf if r not in used):.0%} in the rest. "
              f"Tools it added most: " + ", ".join(f"`{n}` ×{k}" for n, k in added.most_common(6)))


if __name__ == "__main__":
    main()
