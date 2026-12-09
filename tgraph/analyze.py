"""Markdown tables for REPORT.md from runs/v0.1/traces.jsonl.

  uv run --project vendor/tau2-bench python -m tgraph.analyze > runs/v0.1/analysis.md
"""

from __future__ import annotations

import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
RUN_DIR = ROOT / "runs" / "v0.1"
COND = {"A": "A own domain", "B": "B merged (43 tools)", "C": "C right tools only", "D": "D trace-oracle shortlist"}


def load():
    return [json.loads(l) for l in open(RUN_DIR / "traces.jsonl")]


def ok(r):
    return (r["reward"] or 0) >= 1


def boot_ci(xs, n=4000, seed=0):
    rng = random.Random(seed)
    ms = sorted(mean(rng.choice(xs) for _ in xs) for _ in range(n))
    return ms[int(0.025 * n)], ms[int(0.975 * n)]


def paired_task_boot(rows, ca, cb, metric, n=4000, seed=0):
    """Bootstrap over tasks of mean(per-task metric[cb] - metric[ca])."""
    by = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by[(r["domain"], r["task_id"])][r["condition"]].append(metric(r))
    keys = [k for k in by if by[k][ca] and by[k][cb]]
    diffs = [mean(by[k][cb]) - mean(by[k][ca]) for k in keys]
    lo, hi = boot_ci(diffs, n, seed)
    return mean(diffs), lo, hi, len(keys)


def table(rows, title):
    print(f"\n### {title}\n")
    print("| Condition | Runs | Success | 95% CI | Agent tokens / run (in + out) | Agent input tokens / run | Tool calls / run | Turns / run | Wrong-domain calls | Unknown-tool calls | Tool errors | Cost |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for c in "ABCD":
        rs = [r for r in rows if r["condition"] == c]
        if not rs:
            continue
        s = [1.0 if ok(r) else 0.0 for r in rs]
        lo, hi = boot_ci(s)
        wd = sum(x["wrong_domain"] for r in rs for x in r["tool_calls"])
        wdr = sum(any(x["wrong_domain"] for x in r["tool_calls"]) for r in rs)
        print(f"| {COND[c]} | {len(rs)} | {mean(s):.0%} | {lo:.0%}–{hi:.0%} | "
              f"{mean(r['agent_input_tokens'] + r['agent_output_tokens'] for r in rs):,.0f} | "
              f"{mean(r['agent_input_tokens'] for r in rs):,.0f} | "
              f"{mean(len(r['tool_calls']) for r in rs):.1f} | {mean(r['turns'] for r in rs):.1f} | "
              f"{wd} (in {wdr} runs) | {sum(x['unknown_tool'] for r in rs for x in r['tool_calls'])} | "
              f"{sum(not x['ok'] for r in rs for x in r['tool_calls'])} | "
              f"${sum(r['agent_cost'] + r['user_cost'] for r in rs):.2f} |")


def main():
    rows = load()
    print(f"Runs: {len(rows)}. Total cost (agent + user sim): "
          f"${sum(r['agent_cost'] + r['user_cost'] for r in rows):.2f}. "
          f"Sum of sim durations: {sum(r['duration_s'] or 0 for r in rows) / 60:.0f} min.")
    table(rows, "All domains")
    for d in ["airline", "retail"]:
        table([r for r in rows if r["domain"] == d], d)

    print("\n### Paired differences (bootstrap over tasks, 95% CI)\n")
    print("| Comparison | Domain | Success Δ (pts) | Agent tokens Δ (%) | Tasks |")
    print("|---|---|---|---|---|")
    for ca, cb in [("A", "B"), ("C", "A"), ("D", "A"), ("D", "B")]:
        for d in ["all", "airline", "retail"]:
            rs = rows if d == "all" else [r for r in rows if r["domain"] == d]
            m, lo, hi, n = paired_task_boot(rs, ca, cb, lambda r: 1.0 if ok(r) else 0.0)
            base = mean(r["agent_input_tokens"] + r["agent_output_tokens"] for r in rs if r["condition"] == ca)
            tm, tlo, thi, _ = paired_task_boot(rs, ca, cb, lambda r: r["agent_input_tokens"] + r["agent_output_tokens"])
            print(f"| {cb} − {ca} | {d} | {100*m:+.0f} ({100*lo:+.0f} to {100*hi:+.0f}) | "
                  f"{100*tm/base:+.0f}% ({100*tlo/base:+.0f}% to {100*thi/base:+.0f}%) | {n} |")

    print("\n### Per-task success (passes / attempts)\n")
    print("| Domain | Task | Right tools (C) | A | B | C | D |")
    print("|---|---|---|---|---|---|---|")
    by = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by[(r["domain"], r["task_id"])][r["condition"]].append(ok(r))
    right = json.loads((RUN_DIR / "right_tools.json").read_text()) if (RUN_DIR / "right_tools.json").exists() else {}
    for (d, t) in sorted(by, key=lambda k: (k[0], int(k[1]) if k[1].isdigit() else k[1])):
        cells = [f"{sum(by[(d, t)][c])}/{len(by[(d, t)][c])}" for c in "ABCD"]
        rt = ", ".join(right.get(f"{d}/{t}", []))
        print(f"| {d} | {t} | {rt} | " + " | ".join(cells) + " |")

    print("\n### Wrong-domain calls in B\n")
    wrong = Counter((r["domain"], x["shown_as"]) for r in rows for x in r["tool_calls"] if x["wrong_domain"])
    if not wrong:
        print("None.")
    for (d, n), k in wrong.most_common(20):
        print(f"- {d} task called `{n}` ×{k}")
    unk = Counter((r["condition"], r["domain"], x["shown_as"]) for r in rows for x in r["tool_calls"] if x["unknown_tool"])
    if unk:
        print("\nUnknown (not shown) tools called:")
        for (c, d, n), k in unk.most_common(20):
            print(f"- {c}/{d}: `{n}` ×{k}")

    # Sequence structure in successful runs (A + B: the model picked from >= own tools)
    print("\n### Tool-sequence structure in successful runs (conditions A + B)\n")
    for d in ["airline", "retail"]:
        seqs = [[x["tool"] for x in r["tool_calls"] if x["tool_domain"] == d]
                for r in rows if r["domain"] == d and r["condition"] in "AB" and ok(r)]
        seqs = [s for s in seqs if s]
        big = Counter(p for s in seqs for p in zip(["<start>"] + s, s + ["<end>"]))
        succ = defaultdict(Counter)
        for (a, b), k in big.items():
            succ[a][b] += k
        total = sum(sum(v.values()) for v in succ.values())
        top1 = sum(v.most_common(1)[0][1] for v in succ.values())
        top3 = sum(sum(k for _, k in v.most_common(3)) for v in succ.values())
        ent = 0.0
        for v in succ.values():
            n = sum(v.values())
            ent += sum(-(k / n) * math.log2(k / n) * n for k in v.values())
        tools_used = len({t for s in seqs for t in s})
        print(f"**{d}**: {len(seqs)} successful runs, {sum(map(len, seqs))} calls, "
              f"{tools_used} distinct tools used. Next-tool predictability from the "
              f"previous tool alone: top-1 {top1/total:.0%}, top-3 {top3/total:.0%} "
              f"(mean conditional entropy {ent/total:.2f} bits vs log2({tools_used + 1}) = "
              f"{math.log2(tools_used + 1):.2f} bits uniform).\n")
        print("| # | Tool X | → Tool Y | Count |")
        print("|---|---|---|---|")
        for i, ((a, b), k) in enumerate(Counter({p: k for p, k in big.items()
                                                   if p[0] != "<start>" and p[1] != "<end>"}).most_common(10), 1):
            print(f"| {i} | `{a}` | `{b}` | {k} |")
        starts = Counter(s[0] for s in seqs).most_common(3)
        print(f"\nFirst call: " + ", ".join(f"`{t}` ({k})" for t, k in starts) + "\n")

        # Coverage: do tools used in successful runs of a task match its right tools?
    print("\n### Shortlist-size check (successful A runs)\n")
    print("How many distinct tools does a successful run actually use, and are they inside the task's right-tool set?\n")
    for d in ["airline", "retail"]:
        rs = [r for r in rows if r["domain"] == d and r["condition"] == "A" and ok(r)]
        if not rs:
            continue
        sizes = [len({x["tool"] for x in r["tool_calls"]}) for r in rs]
        outside = [len({x["tool"] for x in r["tool_calls"]} - set(right.get(f"{d}/{r['task_id']}", []))) for r in rs]
        rsz = [len(right.get(f"{d}/{r['task_id']}", [])) for r in rs]
        print(f"- {d}: distinct tools per successful run mean {mean(sizes):.1f} (max {max(sizes)}); "
              f"right-tool set size mean {mean(rsz):.1f}; tools used outside the right set: mean {mean(outside):.1f} per run.")


if __name__ == "__main__":
    main()
