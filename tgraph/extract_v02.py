"""runs/v0.2/raw/<set>_<domain>_<cond>/results.json -> runs/v0.2/traces.jsonl

  uv run python -m tgraph.extract_v02
"""

from __future__ import annotations

import json
from pathlib import Path

from tgraph.extract import trace_rows

ROOT = Path(__file__).resolve().parent.parent
RUN_DIR = ROOT / "runs" / "v0.2"


def main() -> None:
    rows = []
    for p in sorted((RUN_DIR / "raw").iterdir()):
        if not (p / "results.json").exists():
            continue
        set_, rest = ("train_extra", p.name[len("train_extra_"):]) if p.name.startswith(
            "train_extra_") else p.name.split("_", 1)
        domain, cond = rest.split("_", 1)
        for r in trace_rows(p, domain, cond, RUN_DIR):
            rows.append({"set": set_, **r})
    with open(RUN_DIR / "traces.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print(len(rows), "runs ->", RUN_DIR / "traces.jsonl")


if __name__ == "__main__":
    main()
