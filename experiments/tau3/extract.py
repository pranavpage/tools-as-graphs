"""Turn tau raw results into traces.jsonl, results.csv and bigram tables.

  uv run --extra tau3 python -m experiments.tau3.extract [--prefix pilot_]
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
RUN_DIR = ROOT / "runs" / "v0.1"
MODEL = "anthropic/claude-haiku-5-5"
PRICE_IN, PRICE_OUT = 0.10 / 1e6, 0.50 / 1e6  # Haiku 5.5, prompts <= 100K tokens


def _usage(msgs, role):
    i = o = 0
    for m in msgs:
        if m["role"] == role and m.get("usage"):
            i += m["usage"].get("prompt_tokens", 0) or 0
            o += m["usage"].get("completion_tokens", 0) or 0
    return i, o


def _cost(msgs, role):
    """Haiku 5.5: $0.10/$0.50 per M up to 100K prompt tokens, $0.50/$2.50 above.
    Cache writes bill at 1.25x input, cache reads at 0.1x."""
    total = 0.0
    for m in msgs:
        u = m.get("usage") if m["role"] == role else None
        if not u:
            continue
        p, o = u.get("prompt_tokens", 0) or 0, u.get("completion_tokens", 0) or 0
        w = u.get("cache_creation_input_tokens", 0) or 0
        r = u.get("cache_read_input_tokens", 0) or 0
        pin, pout = (PRICE_IN, PRICE_OUT) if p <= 100_000 else (5 * PRICE_IN, 5 * PRICE_OUT)
        total += (p - w - r + 1.25 * w + 0.1 * r) * pin + o * pout
    return total


def _cost_uncached(msgs, role):
    total = 0.0
    for m in msgs:
        u = m.get("usage") if m["role"] == role else None
        if not u:
            continue
        p, o = u.get("prompt_tokens", 0) or 0, u.get("completion_tokens", 0) or 0
        pin, pout = (PRICE_IN, PRICE_OUT) if p <= 100_000 else (5 * PRICE_IN, 5 * PRICE_OUT)
        total += p * pin + o * pout
    return total


def _cache(msgs, role="assistant"):
    w = r = 0
    for m in msgs:
        if m["role"] == role and m.get("usage"):
            w += m["usage"].get("cache_creation_input_tokens", 0) or 0
            r += m["usage"].get("cache_read_input_tokens", 0) or 0
    return w, r


PREFIXED = {"B", "T", "G", "GF"}  # conditions whose model sees "<domain>_<tool>" names


def trace_rows(raw_dir: Path, domain: str = None, cond: str = None, run_dir: Path = RUN_DIR):
    if domain is None:
        domain, cond = raw_dir.name.removeprefix("pilot_").rsplit("_", 1)
    # Prefer re-graded results (tgraph.rescore) when they exist; raw stays untouched.
    rescored = run_dir / "rescored" / raw_dir.name / "results.json"
    src = rescored if rescored.exists() else raw_dir / "results.json"
    data = json.loads(src.read_text())
    for sim in data["simulations"]:
        msgs = sim["messages"]
        results = {m["id"]: m for m in msgs if m["role"] == "tool"}
        calls, llm_calls, assistant_turns, routing, visible = [], 0, 0, None, None
        for m in msgs:
            if m["role"] != "assistant":
                continue
            assistant_turns += 1
            sl = (m.get("raw_data") or {}).get("shortlist") or {}
            llm_calls += sl.get("llm_calls", 1)
            routing = routing or sl.get("routing")
            visible = sl.get("visible_tools", visible)
            hidden = sl.get("hidden_calls", [])
            for h in [h for h in hidden if h["hidden_round"] != "mixed"]:
                calls.append(_hidden_call(h, domain))
            call_names = sl.get("call_names", {})
            for tc in m.get("tool_calls") or []:
                r = results.get(tc["id"], {})
                calls.append({"tool": tc["name"], "tool_domain": domain,
                              "shown_as": call_names.get(tc["id"]) or (
                                  f"{domain}_{tc['name']}"
                                  if cond.split("_")[0].removesuffix("c") in PREFIXED
                                  else tc["name"]),
                              "args": tc["arguments"], "ok": not r.get("error", False),
                              "executed_by": "tau", "wrong_domain": False,
                              "unknown_tool": False})
            for h in [h for h in hidden if h["hidden_round"] == "mixed"]:
                calls.append(_hidden_call(h, domain))
        ai, ao = _usage(msgs, "assistant")
        cw, cr = _cache(msgs)
        ui, uo = _usage(msgs, "user")
        yield {
            "run_id": sim["id"],
            "model": MODEL,
            "user_model": MODEL,
            "condition": cond,
            "domain": domain,
            "task_id": sim["task_id"],
            "attempt": sim["trial"],
            "reward": (sim.get("reward_info") or {}).get("reward"),
            "termination_reason": sim.get("termination_reason"),
            "turns": assistant_turns,
            "agent_llm_calls": llm_calls,
            "agent_input_tokens": ai,
            "agent_output_tokens": ao,
            "user_input_tokens": ui,
            "user_output_tokens": uo,
            "agent_cache_write_tokens": cw,
            "agent_cache_read_tokens": cr,
            # cache writes bill at 1.25x input, cache reads at 0.1x
            "agent_cost": round(_cost(msgs, "assistant"), 6),
            "agent_cost_uncached": round(_cost_uncached(msgs, "assistant"), 6),
            "max_prompt_tokens": max([(m.get("usage") or {}).get("prompt_tokens", 0) or 0
                                      for m in msgs if m["role"] == "assistant"] or [0]),
            "user_cost": round(_cost(msgs, "user"), 6),
            "duration_s": sim.get("duration"),
            "tool_calls": calls,
            "shortlist": (routing or {}).get("shortlist"),
            "router_text": (routing or {}).get("router_text"),
            "final_visible_tools": visible,
            "raw_file": str((raw_dir / "results.json").relative_to(ROOT)),
            "scored_file": str(src.relative_to(ROOT)),
        }


def _hidden_call(h, own_domain):
    return {"tool": h["real_name"] or h["name"], "tool_domain": h["domain"],
            "shown_as": h["name"], "args": h["arguments"], "ok": not h["error"],
            "executed_by": "agent_sandbox",
            "wrong_domain": h["kind"] == "foreign",
            "unknown_tool": h["kind"] == "unknown",
            "meta_tool": h["kind"] == "meta",
            "distractor": h["kind"] == "synthetic"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", default="", help="'' for main runs, 'pilot_' for pilot")
    args = ap.parse_args()
    raw_dirs = sorted(p for p in (RUN_DIR / "raw").iterdir()
                      if (p / "results.json").exists()
                      and p.name.startswith(args.prefix)
                      and (args.prefix or not p.name.startswith("pilot_")))
    rows = [r for d in raw_dirs for r in trace_rows(d)]
    stem = "pilot_" if args.prefix else ""
    with open(RUN_DIR / f"{stem}traces.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")

    groups = defaultdict(list)
    for r in rows:
        groups[(r["condition"], r["domain"])].append(r)
    out = []
    for (c, d), rs in sorted(groups.items()):
        ok = [r for r in rs if r["reward"] is not None]
        out.append({
            "condition": c, "domain": d, "runs": len(rs),
            "tasks": len({r["task_id"] for r in rs}),
            "success_rate": round(mean(r["reward"] >= 1 for r in ok), 3) if ok else None,
            "mean_agent_input_tokens": round(mean(r["agent_input_tokens"] for r in rs)),
            "mean_agent_output_tokens": round(mean(r["agent_output_tokens"] for r in rs)),
            "mean_agent_tokens": round(mean(r["agent_input_tokens"] + r["agent_output_tokens"] for r in rs)),
            "mean_turns": round(mean(r["turns"] for r in rs), 2),
            "mean_tool_calls": round(mean(len(r["tool_calls"]) for r in rs), 2),
            "wrong_domain_calls": sum(c_["wrong_domain"] for r in rs for c_ in r["tool_calls"]),
            "runs_with_wrong_domain_call": sum(any(c_["wrong_domain"] for c_ in r["tool_calls"]) for r in rs),
            "unknown_tool_calls": sum(c_["unknown_tool"] for r in rs for c_ in r["tool_calls"]),
            "tool_errors": sum(not c_["ok"] for r in rs for c_ in r["tool_calls"]),
            "agent_cost_usd": round(sum(r["agent_cost"] for r in rs), 4),
            "user_cost_usd": round(sum(r["user_cost"] for r in rs), 4),
            "mean_duration_s": round(mean(r["duration_s"] or 0 for r in rs), 1),
        })
    with open(RUN_DIR / f"{stem}results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    for o in out:
        print(o)

    # Bigrams over successful runs, real tool names, own-domain + foreign kept
    big = {}
    for d in sorted({r["domain"] for r in rows}):
        for label, conds in [("A+B", {"A", "B"}), ("all", {"A", "B", "C"})]:
            cnt = Counter()
            for r in rows:
                if r["domain"] == d and r["condition"] in conds and (r["reward"] or 0) >= 1:
                    seq = [(c["tool"] if c["tool_domain"] == d else f'{c["tool_domain"]}:{c["tool"]}')
                           for c in r["tool_calls"]]
                    cnt.update(zip(seq, seq[1:]))
            big[f"{d}|{label}"] = [[a, b, n] for (a, b), n in cnt.most_common(10)]
    (RUN_DIR / f"{stem}bigrams.json").write_text(json.dumps(big, indent=1))
    # Right-tool set per selected task (what condition C shows)
    from tau2.registry import registry

    from experiments.tau3.agent import right_tool_names

    sel = json.loads((RUN_DIR / "task_selection.json").read_text())
    right = {}
    for d, ids in sel.items():
        tasks = {t.id: t for t in registry.get_tasks_loader(d)("base")}
        for i in ids:
            right[f"{d}/{i}"] = sorted(right_tool_names(tasks[i]))
    (RUN_DIR / "right_tools.json").write_text(json.dumps(right, indent=1))
    # Oracle shortlist for condition D: right tools + own-domain tools used by any
    # successful A or B run of the task.
    if not args.prefix:
        oracle = {k: set(v) for k, v in right.items()}
        for r in rows:
            if r["condition"] in ("A", "B") and (r["reward"] or 0) >= 1:
                oracle[f"{r['domain']}/{r['task_id']}"] |= {
                    c["tool"] for c in r["tool_calls"] if c["tool_domain"] == r["domain"]
                    and not c["unknown_tool"]}
        # oracle_tools.json is what condition D actually ran with: never overwrite it.
        oracle_path = RUN_DIR / "oracle_tools.json"
        if oracle_path.exists():
            oracle_path = RUN_DIR / "oracle_tools.recomputed.json"
        oracle_path.write_text(
            json.dumps({k: sorted(v) for k, v in oracle.items()}, indent=1))
    print("total cost $", round(sum(r["agent_cost"] + r["user_cost"] for r in rows), 4),
          "runs", len(rows))


if __name__ == "__main__":
    main()
