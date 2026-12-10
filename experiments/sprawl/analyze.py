"""Tables for runs/sprawl/REPORT.md.

  uv run python -m experiments.sprawl.analyze runs/sprawl [model-substring] > runs/sprawl/analysis.md
"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from experiments.tau3.analyze import boot_ci

ORDER = ["all", "search", "text", "text_find", "graph", "graph_find", "right"]
LABEL = {"all": "all 294 tools", "search": "Anthropic tool search (BM25, deferred)",
         "text": "text top-10", "text_find": "text top-10 + find_tools",
         "graph": "graph top-10", "graph_find": "graph top-10 + find_tools",
         "right": "right tools only (oracle)"}
UNSEEN = {"vip_upgrade", "share_policy_doc", "oncall_page"}
CORE = {"shop", "payments", "ledger", "crm", "helpdesk", "jira", "gmail", "outlook", "slack", "calendar",
        "drive", "hr", "inventory", "shipping", "marketing"}


def tok(r):
    return r["input_tokens"] + r["output_tokens"]


def paired(rows, a, b, f):
    by = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by[r["task_id"]][r["condition"]].append(f(r))
    keys = [k for k in by if by[k][a] and by[k][b]]
    d = [mean(by[k][b]) - mean(by[k][a]) for k in keys]
    lo, hi = boot_ci(d)
    return mean(d), lo, hi, len(keys)


def table(rows, title):
    print(f"\n### {title}\n")
    print("| Condition | Runs | Success (95% CI) | Input tokens / run | Prompt / call (max) | Cost / run cached | "
          "Cost / run uncached | Model calls | Tool calls | Search/find calls | Wrong-system write runs | "
          "Calls to non-core services |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for c in ORDER:
        rs = [r for r in rows if r["condition"] == c]
        if not rs:
            continue
        s = [1.0 if r["success"] else 0.0 for r in rs]
        lo, hi = boot_ci(s)
        meta = sum(1 for r in rs for x in r["tool_calls"] if x["tool"] in ("find_tools", "tool_search"))
        real = [x for r in rs for x in r["tool_calls"] if x["tool"] not in ("find_tools", "tool_search")]
        stray = sum(any("writes outside" in f for f in r["fails"]) for r in rs)
        noncore = sum(1 for x in real if x.get("service") and x["service"] not in CORE)
        print(f"| {LABEL[c]} | {len(rs)} | {mean(s):.0%} ({lo:.0%}–{hi:.0%}) | {mean(r['input_tokens'] for r in rs):,.0f} | "
              f"{mean(r['max_prompt'] for r in rs):,.0f} | ${mean(r['cost'] for r in rs):.4f} | "
              f"${mean(r['cost_uncached'] for r in rs):.4f} | {mean(r['steps'] for r in rs):.1f} | "
              f"{len(real) / len(rs):.1f} | {meta / len(rs):.1f} | {stray} | {noncore} |")


def main():
    out = Path(sys.argv[1])
    model = sys.argv[2] if len(sys.argv) > 2 else "haiku"
    rows = [json.loads(l) for l in open(out / "traces.jsonl")]
    rows = [r for r in rows if model in r["model"]]
    test = [r for r in rows if r["split"] == "test"]
    train = [r for r in rows if r["split"] == "train"]
    print(f"Model: {rows[0]['model']}. Train runs: {len(train)} ({sum(r['success'] for r in train)} successful), "
          f"test runs: {len(test)}. Model cost: ${sum(r['cost'] for r in rows):.2f} (cached).")
    table(test, "Test: all 29 tasks")
    table([r for r in test if r["template"] not in UNSEEN], "Test: seen workflows (20 tasks, templates with training runs)")
    table([r for r in test if r["template"] in UNSEEN], "Test: unseen workflows (9 tasks, no training runs)")

    for base in ("search", "all"):
        print(f"\n### Paired vs {LABEL[base]} (bootstrap over tasks, 95% CI)\n")
        print("| Condition | Subset | Success Δ (pts) | Input tokens Δ | Cost Δ (cached) |")
        print("|---|---|---|---|---|")
        for c in ORDER:
            if c == base:
                continue
            for name, sub in (("all", test), ("seen", [r for r in test if r["template"] not in UNSEEN]),
                              ("unseen", [r for r in test if r["template"] in UNSEEN])):
                if not any(r["condition"] == c for r in sub) or not any(r["condition"] == base for r in sub):
                    continue
                m, lo, hi, n = paired(sub, base, c, lambda r: 1.0 if r["success"] else 0.0)
                bt = mean(tok(r) for r in sub if r["condition"] == base)
                bc = mean(r["cost"] for r in sub if r["condition"] == base)
                tm, tlo, thi, _ = paired(sub, base, c, tok)
                cm, clo, chi, _ = paired(sub, base, c, lambda r: r["cost"])
                print(f"| {LABEL[c]} | {name} ({n}) | {100*m:+.0f} ({100*lo:+.0f} to {100*hi:+.0f}) | "
                      f"{100*tm/bt:+.0f}% ({100*tlo/bt:+.0f} to {100*thi/bt:+.0f}) | "
                      f"{100*cm/bc:+.0f}% ({100*clo/bc:+.0f} to {100*chi/bc:+.0f}) |")

    print("\n### Success by template\n")
    temps = sorted({r["template"] for r in test}, key=lambda t: (t in UNSEEN, t))
    print("| Template | " + " | ".join(c for c in ORDER if any(r["condition"] == c for r in test)) + " |")
    print("|---|" + "---|" * len([c for c in ORDER if any(r["condition"] == c for r in test)]))
    for t in temps:
        cells = []
        for c in ORDER:
            rs = [r for r in test if r["condition"] == c and r["template"] == t]
            if rs:
                cells.append(f"{sum(r['success'] for r in rs)}/{len(rs)}")
            elif any(r["condition"] == c for r in test):
                cells.append("–")
        print(f"| {t}{' (unseen)' if t in UNSEEN else ''} | " + " | ".join(cells) + " |")

    print("\n### Why runs failed (first failure reason, test)\n")
    for c in ORDER:
        fails = Counter(r["fails"][0].split(",")[0][:70] for r in test if r["condition"] == c and not r["success"])
        if fails:
            print(f"- **{c}**: " + "; ".join(f"{k} ×{v}" for k, v in fails.most_common(5)))
    print("\n### Calls to look-alike / unrelated services (test)\n")
    for c in ORDER:
        cnt = Counter(x["tool"] for r in test if r["condition"] == c for x in r["tool_calls"]
                      if x.get("service") and x["service"] not in CORE)
        ol = Counter(x["tool"] for r in test if r["condition"] == c for x in r["tool_calls"]
                     if x.get("service") in ("outlook", "ledger") and x["tool"].split("_", 1)[1].startswith(("send", "create")))
        if cnt or ol:
            print(f"- **{c}**: " + ", ".join(f"`{n}` ×{k}" for n, k in (cnt + ol).most_common(8)))


if __name__ == "__main__":
    main()
