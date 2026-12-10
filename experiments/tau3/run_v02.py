"""v0.2 runner: held-out test of graph vs text shortlists on tau3 airline + retail.

Split (runs/v0.2/split.json, made once):
  train   = v0.1's 40 tasks (traces already exist) + 20 extra retail tasks
  heldout = 20 airline + 20 retail tasks not used in v0.1
            (airline has only 23 unused tasks with an expected assistant action)

Conditions (all but A see the merged, prefixed airline+retail+telecom pool):
  A own domain | B all 43 tools | T text-similarity top-k | G graph top-k
  GF graph top-k + find_tools(need) fallback

  uv run python -m experiments.tau3.run_v02 --set train_extra --conditions A
  uv run python -m experiments.tau3.run_v02 --set heldout --conditions A B
  uv run python -m experiments.tau3.run_v02 --set heldout --conditions G --graph runs/v0.2/graph.rl
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN_DIR = ROOT / "runs" / "v0.2"
MODEL = "anthropic/claude-haiku-5-5"
NL_JUDGE = "openrouter/openai/gpt-5.4-mini"        # tau's pinned NL-assertion judge
COMMUNICATE_JUDGE = "openrouter/openai/gpt-5.5"    # tau's pinned communicate judge
SPLIT_SEED = 1


def _tasks_with_actions(domain: str) -> list[str]:
    from tau2.registry import registry

    tasks = registry.get_tasks_loader(domain)("base")
    return [t.id for t in tasks
            if any(a.requestor == "assistant"
                   for a in ((t.evaluation_criteria.actions or [])
                             if t.evaluation_criteria else []))]


def make_split() -> dict:
    path = ROOT / "runs" / "v0.2" / "split.json"  # shared by v0.2 and v0.3
    if path.exists():
        return json.loads(path.read_text())
    v01 = json.loads((ROOT / "runs" / "v0.1" / "task_selection.json").read_text())
    rng = random.Random(SPLIT_SEED)
    key = lambda x: (len(x), x)
    split = {"train_v01": v01, "train_extra": {}, "heldout": {}}
    for d in ["airline", "retail"]:
        rest = [t for t in _tasks_with_actions(d) if t not in set(v01[d])]
        rng.shuffle(rest)
        split["heldout"][d] = sorted(rest[:20], key=key)
        split["train_extra"][d] = sorted(rest[20:40], key=key) if d == "retail" else []
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(split, indent=2))
    return split


def setup_judges() -> dict:
    import tau2.evaluator.evaluator_nl_assertions as nl

    nl.DEFAULT_LLM_NL_ASSERTIONS = NL_JUDGE
    return {"scorer": "semantic", "judge": {"model": COMMUNICATE_JUDGE}}


def judge_smoke_test() -> None:
    """One call per judge, so a dead key fails fast instead of re-running sims."""
    import litellm

    for m, args in [(NL_JUDGE, {"reasoning_effort": "low"}),
                    (COMMUNICATE_JUDGE, {"reasoning_effort": "low"})]:
        r = litellm.completion(model=m, messages=[{"role": "user", "content": "Reply OK"}],
                               max_tokens=20, **args)
        assert r.choices[0].message.content, m
    print("judges ok", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True, choices=["train_extra", "heldout"])
    ap.add_argument("--domains", nargs="+", default=["airline", "retail"])
    ap.add_argument("--conditions", nargs="+", required=True)
    ap.add_argument("--trials", type=int, default=2)
    ap.add_argument("--concurrency", type=int, default=5)
    ap.add_argument("--run-dir", default=str(RUN_DIR))
    ap.add_argument("--agent-model", default=MODEL, help="litellm model id for the agent "
                    "(the user simulator stays Haiku 5.5)")
    ap.add_argument("--toolbox", help="runs/v0.3/toolbox.json: add synthetic distractor tools")
    ap.add_argument("--graph", default=None, help="default: <run-dir>/graph.rl")
    ap.add_argument("--k", type=int, default=8)
    ap.add_argument("--m", type=int, default=5)
    ap.add_argument("--prior", type=float, default=0.5)
    ap.add_argument("--limit", type=int, default=0, help="first N tasks per domain (smoke)")
    ap.add_argument("--tag", default="")
    ap.add_argument("--cache", action="store_true",
                    help="Anthropic prompt caching on the agent's tools + system prompt")
    args = ap.parse_args()

    from tau2.data_model.simulation import TextRunConfig
    from tau2.runner.batch import run_domain

    from experiments.tau3.agent import ROUTED, register, set_router, set_toolbox

    register()
    run_dir = Path(args.run_dir).resolve()
    graph = Path(args.graph) if args.graph else run_dir / "graph.rl"
    if args.toolbox:
        set_toolbox(json.loads(Path(args.toolbox).read_text())["tools"])
    split = make_split()
    scoring = setup_judges()
    judge_smoke_test()
    if any(c in ROUTED for c in args.conditions):
        from experiments.tau3.graph import Router
        set_router(Router(graph, k=args.k, m=args.m, prior_weight=args.prior))

    for d in args.domains:
        ids = split[args.set][d]
        if args.limit:
            ids = ids[: args.limit]
        if not ids:
            continue
        for c in args.conditions:
            name = f"{args.set}_{d}_{c}{'c' if args.cache else ''}{args.tag}"
            save_to = str(run_dir / "raw" / name)
            print(f"=== {name}: {len(ids)} tasks x {args.trials} trials", flush=True)
            run_domain(TextRunConfig(
                domain=d, agent=f"shortlist_{c}",
                llm_agent=args.agent_model,
                llm_args_agent=({"cache_control_injection_points":
                                 [{"location": "message", "role": "system"}]}
                                if args.cache else {}),
                user="user_simulator", llm_user=MODEL, llm_args_user={},
                task_ids=ids, num_trials=args.trials, max_concurrency=args.concurrency,
                save_to=save_to, seed=300, auto_resume=True, max_retries=1,
                communicate_scoring=scoring,
            ))


if __name__ == "__main__":
    main()
