"""Re-grade saved v0.1 airline runs with tau's semantic communicate-info judge.

v0.1 scored communicate-info with tau's substring scorer because the local OpenAI
key was expired. This re-grades the saved conversations (no re-running) with tau's
default semantic judge, gpt-5.5, routed through OpenRouter. Only airline needs it:
retail's reward basis has no COMMUNICATE component.

Writes runs/v0.1/rescored/<name>/results.json; runs/v0.1/raw/ stays untouched.

  uv run --project vendor/tau2-bench python -m tgraph.rescore
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUN_DIR = ROOT / "runs" / "v0.1"
COMMUNICATE_JUDGE = "openrouter/openai/gpt-5.5"
NL_JUDGE = "openrouter/openai/gpt-5.4-mini"


def main() -> None:
    import tau2.evaluator.evaluator_nl_assertions as nl
    from tau2.data_model.semantic_communication import (
        CommunicateScoring,
        SemanticCommunicateSettings,
    )
    from tau2.data_model.simulation import Results
    from tau2.scripts.evaluate_trajectories import compute_simulation_rewards

    nl.DEFAULT_LLM_NL_ASSERTIONS = NL_JUDGE  # not in airline's reward, kept consistent
    scoring = CommunicateScoring(
        scorer="semantic", judge=SemanticCommunicateSettings(model=COMMUNICATE_JUDGE))

    for raw in sorted((RUN_DIR / "raw").glob("airline_*/results.json")):
        name = raw.parent.name
        results = Results.load(raw)
        before = {(s.task_id, s.trial): s.reward_info.reward for s in results.simulations}
        results.info.communicate_scoring = scoring
        updated = compute_simulation_rewards(results=results)
        after = {(s.task_id, s.trial): s.reward_info.reward for s in updated.simulations}
        out = RUN_DIR / "rescored" / name / "results.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        updated.save(out)
        changed = {k: (before[k], after[k]) for k in before if before[k] != after[k]}
        print(f"{name}: {sum(v >= 1 for v in before.values())} -> "
              f"{sum(v >= 1 for v in after.values())} passes / {len(after)}; "
              f"changed: {changed}", flush=True)


if __name__ == "__main__":
    main()
