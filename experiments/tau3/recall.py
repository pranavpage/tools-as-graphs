"""Offline shortlist check (no model calls).

For each successful run, the "needed" set is the own-domain tools it called
(prefixed names). A shortlist method sees only that run's first user message and
must return k tools. Metrics per run:
  recall = |needed ∩ shortlist| / |needed|
  cover  = needed ⊆ shortlist        (the agent could have done what this run did)

Methods
  text      k tools whose descriptions are closest to the message
  popular   k most-used tools of the domain the graph's nearest runs point to
            (graph without per-task similarity)
  graph     nearest m past runs -> tools used (similarity-weighted) -> 1 FOLLOWED_BY hop

  uv run python -m experiments.tau3.recall loo       # leave-one-task-out on train: pick k, m
  uv run python -m experiments.tau3.recall heldout   # train graph vs held-out runs (A/B)
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from statistics import mean

from experiments.tau3.graph import ROOT, Router, embed, first_user_message

V01 = ROOT / "runs" / "v0.1" / "traces.jsonl"
V02 = ROOT / "runs" / "v0.2" / "traces.jsonl"
GRAPH = ROOT / "runs" / "v0.2" / "graph.rl"


def load_runs(rows: list[dict]) -> list[dict]:
    """Successful runs with their first user message and needed tools."""
    sims = {}
    for f in {r.get("scored_file") or r["raw_file"] for r in rows}:
        for s in json.loads((ROOT / f).read_text())["simulations"]:
            sims[s["id"]] = s
    out = []
    for r in rows:
        if (r["reward"] or 0) < 1:
            continue
        needed = {f"{c['tool_domain']}_{c['tool']}" for c in r["tool_calls"]
                  if c["tool_domain"] == r["domain"] and not c.get("unknown_tool")
                  and not c.get("meta_tool")}
        if not needed:
            continue
        out.append({"run_id": r["run_id"], "task": f"{r['domain']}/{r['task_id']}",
                    "domain": r["domain"], "needed": needed,
                    "text": first_user_message(sims[r["run_id"]])})
    embs = embed([o["text"] or "(empty)" for o in out])
    for o, e in zip(out, embs):
        o["emb"] = e
    return out


def popular_shortlist(router: Router, emb, k: int, exclude_task=None) -> list[str]:
    _, domain, _ = router.graph_scores("", emb=emb, exclude_task=exclude_task)
    rows = router.q("MATCH (:Run)-[u:USED]->(t:Tool {domain: $d}) "
                    "RETURN t.name AS name, sum(u.n) AS n ORDER BY n DESC", {"d": domain})
    return router._with_transfer([r["name"] for r in rows], k, domain)


def evaluate(router: Router, runs: list[dict], ks, ms, loo: bool, pws=(0.5, 1.0)) -> list[dict]:
    res = []
    for k in ks:
        configs = ([("text", None, None), ("popular", None, None)]
                   + [("graph", m, 0.0) for m in ms] + [("graph", m, pw) for m in ms for pw in pws])
        configs += [("hybrid", m, pw, j) for m in ms for pw in pws[:1] for j in (2, 3)]
        for cfg in configs:
            method, m, pw = cfg[:3]
            j = cfg[3] if len(cfg) > 3 else None
            rec, cov, dom = [], [], []
            per_domain = defaultdict(list)
            for run in runs:
                ex = run["task"] if loo else None
                if method == "text":
                    sl = router.shortlist_text(run["text"], k=k, emb=run["emb"])
                elif method == "popular":
                    sl = popular_shortlist(router, run["emb"], k, exclude_task=ex)
                elif method == "hybrid":
                    sl = router.shortlist_hybrid(run["text"], k=k, j=j, m=m, emb=run["emb"],
                                                 exclude_task=ex, prior_weight=pw)
                else:
                    sl = router.shortlist_graph(run["text"], k=k, m=m, emb=run["emb"],
                                                exclude_task=ex, prior_weight=pw)
                hit = len(run["needed"] & set(sl)) / len(run["needed"])
                rec.append(hit)
                cov.append(run["needed"] <= set(sl))
                dom.append(Counter(t.split("_")[0] for t in sl).most_common(1)[0][0] == run["domain"])
                per_domain[run["domain"]].append(run["needed"] <= set(sl))
            res.append({"k": k, "method": method + (f"(m={m}, prior={pw}" + (f", j={j}" if j else "") + ")" if m else ""),
                        "recall": round(float(mean(rec)), 3), "cover": round(float(mean(cov)), 3),
                        "domain_ok": round(float(mean(dom)), 3),
                        **{f"cover_{d}": round(float(mean(v)), 3) for d, v in sorted(per_domain.items())},
                        "n": len(runs)})
    return res


def print_table(res: list[dict], title: str) -> None:
    keys = [k for k in res[0] if k not in ("n",)]
    print(f"\n### {title} (n = {res[0]['n']} successful runs)\n")
    print("| " + " | ".join(keys) + " |")
    print("|" + "---|" * len(keys))
    for r in res:
        print("| " + " | ".join(f"{r[k]:.0%}" if isinstance(r[k], float) else str(r[k])
                                for k in keys) + " |")


def train_rows() -> list[dict]:
    v01 = [json.loads(l) for l in open(V01)]
    v02 = [json.loads(l) for l in open(V02)] if V02.exists() else []
    return ([r for r in v01 if r["condition"] in ("A", "B")]
            + [r for r in v02 if r["set"] == "train_extra" and r["condition"] in ("A", "B")])


def main() -> None:
    mode = sys.argv[1]
    router = Router(GRAPH)
    if mode == "loo":
        runs = load_runs(train_rows())
        print_table(evaluate(router, runs, ks=[5, 6, 8, 10], ms=[3, 5, 10], loo=True),
                    "Leave-one-task-out on train")
    elif mode == "heldout":
        v02 = [json.loads(l) for l in open(V02)]
        runs = load_runs([r for r in v02 if r["set"] == "heldout" and r["condition"] in ("A", "B")])
        print_table(evaluate(router, runs, ks=[5, 6, 8, 10],
                             ms=[int(a) for a in sys.argv[2:]] or [5], loo=False),
                    "Held-out (graph built from train only)")


if __name__ == "__main__":
    main()
