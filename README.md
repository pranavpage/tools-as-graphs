# Tools as Graphs (Relate hackathon)

Show an agent only the few tools it is likely to need, picked from a graph of past runs.
See `runs/v0.1/REPORT.md` for the current checkpoint.

## Setup (v0.1)

```bash
mkdir -p vendor && cd vendor
git clone https://github.com/sierra-research/tau2-bench.git
cd tau2-bench && git checkout d9222900 && uv sync && cd ../..
```

`ANTHROPIC_API_KEY` and `OPENROUTER_API_KEY` must be set. Agent and user simulator are `anthropic/claude-haiku-5-5`; tau's NL-assertion judge (`gpt-5.4-mini`) is routed via OpenRouter.

## Run

```bash
# 3-task pilot
uv run --project vendor/tau2-bench python -m tgraph.run_v01 --pilot
# full v0.1 batch (one process per condition runs fine in parallel)
uv run --project vendor/tau2-bench python -m tgraph.run_v01 --conditions A B C
# traces.jsonl, results.csv, bigrams.json, oracle_tools.json (for condition D)
uv run --project vendor/tau2-bench python -m tgraph.extract
# condition D (trace-oracle shortlist) needs oracle_tools.json from A/B runs
uv run --project vendor/tau2-bench python -m tgraph.run_v01 --conditions D
uv run --project vendor/tau2-bench python -m tgraph.analyze > runs/v0.1/analysis.md
```

## Layout

- `tgraph/agent.py`: tau2 agent that changes only which tools the model sees (A own / B merged+prefixed / C right tools only / D trace-oracle shortlist).
- `tgraph/run_v01.py`: runs tau's own batch runner with that agent.
- `tgraph/extract.py`: raw tau results -> traces, per-condition table, bigrams.
- `tgraph/analyze.py`: markdown tables for the report.
- `runs/v0.1/raw/`: tau `results.json` per domain x condition, untouched.
