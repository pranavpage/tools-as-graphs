"""Build the sprawl graph from train runs and check shortlist recall offline (no model calls).

needed = tools the task's reference solution calls. cover = all needed tools in the shortlist.

  uv run python -m experiments.sprawl.recall runs/sprawl
"""

import json
import sqlite3
import sys
from pathlib import Path
from statistics import mean

from experiments.sprawl.graph import Router, build
from experiments.sprawl.tasks import build_tasks, reference_tools
from experiments.sprawl.tools import all_tools
from experiments.sprawl.world import WORLD


def main():
    out = Path(sys.argv[1]).resolve()
    rows = [json.loads(l) for l in open(out / "traces.jsonl")]
    train = [r for r in rows if r["split"] == "train" and r["condition"] == "all"]
    print("graph:", build(train, all_tools(), out / "graph.rl"))
    router = Router(out / "graph.rl")
    tasks = build_tasks(sqlite3.connect(WORLD))
    print("\n| split | seen? | k | text recall / cover | graph recall / cover | n |")
    print("|---|---|---|---|---|---|")
    for split in ("train", "test"):
        ts = [t for t in tasks if t.split == split]
        need = {t.id: set(reference_tools(t, WORLD)) for t in ts}
        for seen in (True, False):
            sub = [t for t in ts if (t.template not in ("vip_upgrade", "share_policy_doc", "oncall_page")) == seen]
            if not sub:
                continue
            for k in (5, 8, 10, 15):
                res = {}
                for name, fn in (("text", lambda t: router.shortlist_text(t.instruction, k)),
                                 ("graph", lambda t: router.shortlist_graph(
                                     t.instruction, k, exclude_task=t.id if split == "train" else None))):
                    rec, cov = [], []
                    for t in sub:
                        sl = set(fn(t))
                        rec.append(len(need[t.id] & sl) / len(need[t.id]))
                        cov.append(need[t.id] <= sl)
                    res[name] = f"{mean(rec):.0%} / {mean(cov):.0%}"
                print(f"| {split} | {'seen' if seen else 'unseen'} | {k} | {res['text']} | {res['graph']} | {len(sub)} |")


if __name__ == "__main__":
    main()
