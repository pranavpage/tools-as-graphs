"""v0.1 runner: tau3 airline + retail under conditions A (own), B (merged), C (right).

Usage (from repo root):
  uv run --project vendor/tau2-bench python -m tgraph.run_v01 --pilot
  uv run --project vendor/tau2-bench python -m tgraph.run_v01 --domains retail --conditions A B C

Raw tau output goes to runs/v0.1/raw/<domain>_<cond>/results.json (tau's own
format, untouched; tau resumes from it if it already exists).
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUN_DIR = ROOT / "runs" / "v0.1"
MODEL = "anthropic/claude-haiku-5-5"
NL_JUDGE = "openrouter/openai/gpt-5.4-mini"  # tau's pinned judge model, via OpenRouter
TASKS_PER_DOMAIN = 20
SELECT_SEED = 0


def select_tasks(domain: str, n: int) -> list[str]:
    """Deterministic sample of tasks that have at least one assistant action."""
    from tau2.registry import registry

    tasks = registry.get_tasks_loader(domain)("base")
    ok = [t.id for t in tasks
          if any(a.requestor == "assistant"
                 for a in ((t.evaluation_criteria.actions or [])
                           if t.evaluation_criteria else []))]
    rng = random.Random(SELECT_SEED)
    return sorted(rng.sample(ok, n), key=lambda x: (len(x), x))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--domains", nargs="+", default=["airline", "retail"])
    ap.add_argument("--conditions", nargs="+", default=["A", "B", "C"])
    ap.add_argument("--trials", type=int, default=2)
    ap.add_argument("--concurrency", type=int, default=5)
    ap.add_argument("--pilot", action="store_true",
                    help="3 tasks total (2 retail + 1 airline), 1 trial, all conditions")
    ap.add_argument("--tag", default="")
    args = ap.parse_args()

    from tau2.data_model.simulation import TextRunConfig
    from tau2.runner.batch import run_domain

    from tgraph.agent import register

    register()
    # tau's NL-assertion judge (part of retail reward) is OpenAI gpt-5.4-mini; the
    # local OpenAI key is expired, so route the same model through OpenRouter.
    # Judge prompt, args and scoring stay tau's.
    import tau2.evaluator.evaluator_nl_assertions as nl
    nl.DEFAULT_LLM_NL_ASSERTIONS = NL_JUDGE
    sel_path = RUN_DIR / "task_selection.json"
    if sel_path.exists():
        selection = json.loads(sel_path.read_text())
    else:
        selection = {d: select_tasks(d, TASKS_PER_DOMAIN) for d in ["airline", "retail"]}
        sel_path.parent.mkdir(parents=True, exist_ok=True)
        sel_path.write_text(json.dumps(selection, indent=2))

    plan = []
    for d in args.domains:
        ids = selection[d]
        trials = args.trials
        if args.pilot:
            ids = ids[: (2 if d == "retail" else 1)]
            trials = 1
        for c in args.conditions:
            plan.append((d, c, ids, trials))

    for d, c, ids, trials in plan:
        name = f"{'pilot_' if args.pilot else ''}{d}_{c}{args.tag}"
        save_to = str(RUN_DIR / "raw" / name)
        print(f"=== {name}: {len(ids)} tasks x {trials} trials -> {save_to}", flush=True)
        cfg = TextRunConfig(
            domain=d,
            agent=f"shortlist_{c}",
            llm_agent=MODEL,
            llm_args_agent={},
            user="user_simulator",
            llm_user=MODEL,
            llm_args_user={},
            task_ids=ids,
            num_trials=trials,
            max_concurrency=args.concurrency,
            save_to=save_to,
            seed=300,
            auto_resume=True,
            # tau's default semantic communicate judge is an OpenAI model and the
            # local OpenAI key is expired; use tau's own original substring scorer.
            communicate_scoring={"scorer": "substring"},
        )
        run_domain(cfg)


if __name__ == "__main__":
    sys.exit(main())
