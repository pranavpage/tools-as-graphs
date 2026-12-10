# Reproducing every experiment

Commands for each checkpoint, oldest first. The newer experiments (Claude Code plugin, real-API memory, demo) are at the end.

## tau3 experiments (v0.1–v0.4)

### Setup

```bash
uv sync --extra tau3        # pulls tau2-bench at d9222900 from GitHub
```

`ANTHROPIC_API_KEY` and `OPENROUTER_API_KEY` must be set. Agent and user simulator are `anthropic/claude-haiku-5-5`; tau's NL-assertion judge (`gpt-5.4-mini`) is routed via OpenRouter.

### Run

```bash
# 3-task pilot
uv run --extra tau3 python -m experiments.tau3.run_v01 --pilot
# full v0.1 batch (one process per condition runs fine in parallel)
uv run --extra tau3 python -m experiments.tau3.run_v01 --conditions A B C
# traces.jsonl, results.csv, bigrams.json, oracle_tools.json (for condition D)
uv run --extra tau3 python -m experiments.tau3.extract
# condition D (trace-oracle shortlist) needs oracle_tools.json from A/B runs
uv run --extra tau3 python -m experiments.tau3.run_v01 --conditions D
uv run --extra tau3 python -m experiments.tau3.analyze > runs/v0.1/analysis.md
```

### v0.2

```bash
uv sync --extra tau3
uv run --extra tau3 python -m experiments.tau3.run_v02 --set train_extra --domains retail --conditions A
uv run --extra tau3 python -m experiments.tau3.run_v02 --set heldout --conditions A B
uv run --extra tau3 python -m experiments.tau3.extract_v02
uv run --extra tau3 python -m experiments.tau3.graph build --traces runs/v0.1/traces.jsonl <train_extra traces> --out runs/v0.2/graph.rl
uv run --extra tau3 python -m experiments.tau3.recall loo         # choose k, m, prior on train
uv run --extra tau3 python -m experiments.tau3.recall heldout 5   # offline check on held-out
uv run --extra tau3 python -m experiments.tau3.run_v02 --set heldout --conditions T G GF
uv run --extra tau3 python -m experiments.tau3.run_v02 --set heldout --conditions B G --cache
uv run --extra tau3 python -m experiments.tau3.extract_v02 && uv run --extra tau3 python -m experiments.tau3.analyze_v02 > runs/v0.2/analysis.md
uv run --extra tau3 python -m experiments.tau3.sanity runs/v0.2/graph.rl
```

`OPENROUTER_API_KEY` is needed for tau's judges (`gpt-5.4-mini`, `gpt-5.5`).

### v0.3 (277 tools)

```bash
uv run --extra tau3 python -m experiments.tau3.toolbox generate   # once; the result is committed as runs/v0.3/toolbox.json
uv run --extra tau3 python -m experiments.tau3.graph build --traces runs/v0.1/traces.jsonl <train_extra traces> --out runs/v0.3/graph.rl --toolbox runs/v0.3/toolbox.json
uv run --extra tau3 python -m experiments.tau3.run_v02 --run-dir runs/v0.3 --toolbox runs/v0.3/toolbox.json --set heldout --conditions B GF GFn --cache
uv run --extra tau3 python -m experiments.tau3.extract_v02 runs/v0.3 && uv run --extra tau3 python -m experiments.tau3.analyze_v03 > runs/v0.3/analysis.md
```

### Files (experiments/tau3)

- `experiments/tau3/agent.py`: tau2 agent that changes only which tools the model sees (A own / B merged+prefixed / C right tools only / D trace-oracle shortlist).
- `experiments/tau3/run_v01.py`: runs tau's own batch runner with that agent.
- `experiments/tau3/extract.py`: raw tau results -> traces, per-condition table, bigrams.
- `experiments/tau3/analyze.py`: markdown tables for the v0.1 report.
- `experiments/tau3/graph.py`: builds the Relate tool graph from traces; `Router` with text / graph shortlists and `find_tools`.
- `experiments/tau3/run_v02.py`, `experiments/tau3/extract_v02.py`, `experiments/tau3/analyze_v02.py`, `experiments/tau3/recall.py`, `experiments/tau3/sanity.py`: v0.2 runs, traces, tables, offline recall check, Cypher sanity queries.
- `experiments/tau3/toolbox.py`, `experiments/tau3/analyze_v03.py`: the 277-tool toolbox (aliases, decoys, unrelated systems) and v0.3 tables.
- `experiments/tau3/rescore.py`: re-grades saved v0.1 airline runs with tau's semantic communicate judge.
- `runs/v0.1/raw/`: tau `results.json` per domain x condition, untouched.

## MCP sprawl bench

See [`sprawl/README.md`](../experiments/sprawl/README.md).

## Live-updating graph in Claude Code

```bash
uv run python -m experiments.sprawl.claude_code prompts            # pretend users write the requests
uv run python -m experiments.sprawl.claude_code run --cond plain toolgraph
uv run python -m experiments.sprawl.claude_code run --cond plain toolgraph --tag _broken --broken-from 8 --broken-to 14 --broken gmail
uv run python -m experiments.sprawl.claude_code report plain toolgraph
uv run python -m demo.queue race --days 6 && uv run python -m demo.queue chart
```

## Tool-call memory on real public APIs

```bash
uv run python -m experiments.realapis.bench prompts
uv run python -m experiments.realapis.bench run --cond search search_mem --tag _v2
uv run python -m experiments.realapis.bench report _v2 _v2r2          # tables
uv run python -m experiments.realapis.bench trace search_mem_v2 4  # one job's timeline
```
