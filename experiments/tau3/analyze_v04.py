"""v0.4: DeepSeek V4.1 Flash agent on the tau3 held-out set (user sim stays Haiku 5.5).

  uv run python -m experiments.tau3.analyze_v04 > runs/v0.4/analysis.md
"""

import json
from pathlib import Path
from statistics import mean

from experiments.tau3.analyze import boot_ci
from experiments.tau3.analyze_v02 import paired

ROOT = Path(__file__).resolve().parents[2]
DS_IN, DS_OUT = 0.02, 0.20  # $/M, deepseek-v4.1-flash-1017 list price (before OpenRouter's cache discount)
ROWS = [("A", "A own domain (14–16 tools)"), ("B", "B all 43 tools"), ("GF", "GF graph top-8 + find_tools (43 pool)"),
        ("B_t277", "B all 277 tools"), ("GF_t277", "GF graph top-8 + find_tools (277 pool)")]


def main():
    rows = [json.loads(l) for l in open(ROOT / "runs/v0.4/traces.jsonl")]
    rows = [r for r in rows if r["termination_reason"] in ("user_stop", "agent_stop")]
    haiku = {}
    for v, c, k in [("v0.2", "A", "A"), ("v0.2", "B", "B"), ("v0.2", "GF", "GF"), ("v0.3", "Bc", "B_t277"),
                    ("v0.3", "GFc", "GF_t277")]:
        hs = [json.loads(l) for l in open(ROOT / f"runs/{v}/traces.jsonl")]
        hs = [r for r in hs if r["set"] == "heldout" and r["condition"] == c]
        haiku[k] = mean((r["reward"] or 0) >= 1 for r in hs)
    print(f"DeepSeek V4.1 Flash runs: {len(rows)} (1 infrastructure error excluded). Agent cost at list price "
          f"(no cache discount): ${sum(r['agent_input_tokens'] * DS_IN + r['agent_output_tokens'] * DS_OUT for r in rows) / 1e6:.2f}; "
          f"user sim (Haiku 5.5): ${sum(r['user_cost'] for r in rows):.2f}.\n")
    for dom in ("all", "airline", "retail"):
        sub = rows if dom == "all" else [r for r in rows if r["domain"] == dom]
        print(f"\n### {dom}\n")
        print("| Condition | Runs | DeepSeek success (95% CI) | Haiku 5.5 success (same tasks) | Agent input tokens / run | "
              "Agent model calls / run | Agent cost / run (list) | Wrong-domain / distractor calls | find_tools calls |")
        print("|---|---|---|---|---|---|---|---|---|")
        for c, label in ROWS:
            rs = [r for r in sub if r["condition"] == c]
            s = [1.0 if (r["reward"] or 0) >= 1 else 0.0 for r in rs]
            lo, hi = boot_ci(s)
            hk = "" if dom != "all" else f"{haiku[c]:.0%}"
            wd = sum(bool(x.get("wrong_domain") or x.get("distractor")) for r in rs for x in r["tool_calls"])
            print(f"| {label} | {len(rs)} | {mean(s):.0%} ({lo:.0%}–{hi:.0%}) | {hk} | {mean(r['agent_input_tokens'] for r in rs):,.0f} | "
                  f"{mean(r['agent_llm_calls'] for r in rs):.1f} | "
                  f"${mean(r['agent_input_tokens'] * DS_IN + r['agent_output_tokens'] * DS_OUT for r in rs) / 1e6:.4f} | "
                  f"{wd} | {sum(bool(x.get('meta_tool')) for r in rs for x in r['tool_calls'])} |")
    print("\n### Paired (bootstrap over tasks)\n")
    print("| Comparison | Success Δ (pts) | Agent input tokens Δ |")
    print("|---|---|---|")
    tok = lambda r: r["agent_input_tokens"]
    for a, b in [("A", "B"), ("A", "B_t277"), ("B", "B_t277"), ("B", "GF"), ("B_t277", "GF_t277")]:
        m, lo, hi, n = paired(rows, a, b, lambda r: 1.0 if (r["reward"] or 0) >= 1 else 0.0)
        base = mean(tok(r) for r in rows if r["condition"] == a)
        tm, tlo, thi, _ = paired(rows, a, b, tok)
        print(f"| {b} − {a} | {100*m:+.0f} ({100*lo:+.0f} to {100*hi:+.0f}) | {100*tm/base:+.0f}% ({100*tlo/base:+.0f} to {100*thi/base:+.0f}) |")


if __name__ == "__main__":
    main()
