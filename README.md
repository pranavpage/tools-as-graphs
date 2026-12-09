# Tools as Graphs (Relate hackathon)

Show an agent only the few tools it is likely to need, picked from a graph of past runs.
Checkpoints: [`runs/v0.1/REPORT.md`](runs/v0.1/REPORT.md) (is there a gap?) and [`runs/v0.2/REPORT.md`](runs/v0.2/REPORT.md) (graph vs text shortlists on held-out tasks).

**Where it stands (v0.2):** on tau3 (airline + retail, 43 merged tools, Haiku 5.5), a fixed per-task shortlist from the Relate graph loses ~36 pts of success vs showing all tools. It still beats a text-similarity shortlist by ~24 pts. With a graph-backed `find_tools` fallback it comes within ~9 pts at about half the tokens, but prompt caching the full tool list saves more (−63% cost, no measurable success loss).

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

## v0.2

```bash
uv sync                                    # root project: tau2 (editable, vendor/), relate-db, fastembed
uv run python -m tgraph.run_v02 --set train_extra --domains retail --conditions A
uv run python -m tgraph.run_v02 --set heldout --conditions A B
uv run python -m tgraph.extract_v02
uv run python -m tgraph.graph build --traces runs/v0.1/traces.jsonl <train_extra traces> --out runs/v0.2/graph.rl
uv run python -m tgraph.recall loo         # choose k, m, prior on train
uv run python -m tgraph.recall heldout 5   # offline check on held-out
uv run python -m tgraph.run_v02 --set heldout --conditions T G GF
uv run python -m tgraph.run_v02 --set heldout --conditions B G --cache
uv run python -m tgraph.extract_v02 && uv run python -m tgraph.analyze_v02 > runs/v0.2/analysis.md
uv run python -m tgraph.sanity runs/v0.2/graph.rl
```

`OPENROUTER_API_KEY` is needed for tau's judges (`gpt-5.4-mini`, `gpt-5.5`).

## Layout

- `tgraph/agent.py`: tau2 agent that changes only which tools the model sees (A own / B merged+prefixed / C right tools only / D trace-oracle shortlist).
- `tgraph/run_v01.py`: runs tau's own batch runner with that agent.
- `tgraph/extract.py`: raw tau results -> traces, per-condition table, bigrams.
- `tgraph/analyze.py`: markdown tables for the v0.1 report.
- `tgraph/graph.py`: builds the Relate tool graph from traces; `Router` with text / graph shortlists and `find_tools`.
- `tgraph/run_v02.py`, `tgraph/extract_v02.py`, `tgraph/analyze_v02.py`, `tgraph/recall.py`, `tgraph/sanity.py`: v0.2 runs, traces, tables, offline recall check, Cypher sanity queries.
- `tgraph/rescore.py`: re-grades saved v0.1 airline runs with tau's semantic communicate judge.
- `runs/v0.1/raw/`: tau `results.json` per domain x condition, untouched.
