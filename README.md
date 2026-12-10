# Tools as Graphs (Relate hackathon)

Show an agent only the few tools it is likely to need, picked from a graph of past runs.
Checkpoints: [`runs/v0.1/REPORT.md`](runs/v0.1/REPORT.md) (is there a gap?), [`runs/v0.2/REPORT.md`](runs/v0.2/REPORT.md) (graph vs text shortlists on held-out tasks), [`runs/v0.3/REPORT.md`](runs/v0.3/REPORT.md) (277 tools), [`runs/v0.4/REPORT.md`](runs/v0.4/REPORT.md) (DeepSeek V4.1 Flash) [`runs/sprawl/REPORT.md`](runs/sprawl/REPORT.md) (our 294-tool MCP sprawl bench vs Anthropic tool search) and [`runs/live/REPORT.md`](runs/live/REPORT.md) (live-updating graph as a Claude Code plugin).

**Where it stands (MCP sprawl bench, our own 294-tool benchmark):** graph shortlist + `find_tools` beats Anthropic's built-in BM25 tool search by +28 pts success (97% vs 69%) with 59% fewer input tokens. It matches all tools (−3 pts, not significant) with 92% fewer tokens. On repeated workflows it needs no search at all; on unseen workflows it's roughly level with search. See [`runs/sprawl/REPORT.md`](runs/sprawl/REPORT.md) and [`sprawl/`](sprawl/).

**v0.3 (tau3, 277 tools):** with 277 tools (aliases, decoys, 14 unrelated systems), Haiku 5.5 still isn't confused: all tools gives 82% success. The graph shortlist + `find_tools` keeps 76% (−6 pts, within noise) with 89% fewer tokens and 14k-token prompts instead of 81k. With prompt caching on both, it costs $0.0065 per run against $0.0156. It's a context and cost win at scale, not an accuracy win.

**v0.2:** on tau3 (airline + retail, 43 merged tools, Haiku 5.5), a fixed per-task shortlist from the Relate graph loses ~36 pts of success vs showing all tools. It still beats a text-similarity shortlist by ~24 pts. With a graph-backed `find_tools` fallback it comes within ~9 pts at about half the tokens, but prompt caching the full tool list saves more (−63% cost, no measurable success loss).

## Demo

[`docs/graph-vs-search-chat.html`](docs/graph-vs-search-chat.html) replays one real job from the sprawl bench as two phone chats: the graph shortlist finishes it with 10 tools, while Anthropic's built-in tool search never finds the Gmail "send" tool. Open the file in a browser. (It's built for Conductor's artifact viewer; it also works standalone, just without the theme colors.)

## Live-updating graph in Claude Code (PoC)

[`runs/live/REPORT.md`](runs/live/REPORT.md). A Claude Code plugin ([`plugin/toolgraph/`](plugin/toolgraph/)), made only of hooks, keeps a local Relate graph that starts empty. After every job it adds the job and the tools it used. On the next similar request it preloads those tools in one `ToolSearch select:`, passes on argument values that never change, and warns about tools that keep failing. In real Claude Code with Haiku 5.5 and 294 MCP tools, it learns each recurring job from the second time it sees it, and cuts tool searches by ~28%. Token savings are small (−15% tokens and −5% cost on a 5-ticket daily queue, noisy), because Claude Code's own tool search already shows every tool name. During a simulated Gmail outage it stopped retrying, told the agent which integration to reconnect, and recovered by itself afterwards. All requests and feedback come from pretend users (Haiku).

Demo for a video: [`demo/README.md`](demo/README.md) (`demo/claude.sh 1`, `2`, … in your own Claude Code).

## Tool-call memory on real public APIs

[`runs/real/REPORT.md`](runs/real/REPORT.md). An agent with 363 tools (69 real tools over 18 public APIs, plus Acme's 294) uses Anthropic's BM25 tool search, with the same graph as memory. Three pretend users send recurring jobs: a research brief, a release check and a pre-trip check. From the second job of each kind, memory preloads the right tools: **−44% input tokens, −28% cost, −98% tool searches**, with 72 jobs and paired confidence intervals. The report includes 8 trace deep dives. They show where it helps (retrieval overhead), what it can't fix (bad tools, API limits) and what it gets wrong (remembering retry values; 👎 about missing data erasing tool memory, now fixed).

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

## v0.3 (277 tools)

```bash
uv run python -m tgraph.toolbox generate   # once; the result is committed as runs/v0.3/toolbox.json
uv run python -m tgraph.graph build --traces runs/v0.1/traces.jsonl <train_extra traces> --out runs/v0.3/graph.rl --toolbox runs/v0.3/toolbox.json
uv run python -m tgraph.run_v02 --run-dir runs/v0.3 --toolbox runs/v0.3/toolbox.json --set heldout --conditions B GF GFn --cache
uv run python -m tgraph.extract_v02 runs/v0.3 && uv run python -m tgraph.analyze_v03 > runs/v0.3/analysis.md
```

## Layout

- `tgraph/agent.py`: tau2 agent that changes only which tools the model sees (A own / B merged+prefixed / C right tools only / D trace-oracle shortlist).
- `tgraph/run_v01.py`: runs tau's own batch runner with that agent.
- `tgraph/extract.py`: raw tau results -> traces, per-condition table, bigrams.
- `tgraph/analyze.py`: markdown tables for the v0.1 report.
- `tgraph/graph.py`: builds the Relate tool graph from traces; `Router` with text / graph shortlists and `find_tools`.
- `tgraph/run_v02.py`, `tgraph/extract_v02.py`, `tgraph/analyze_v02.py`, `tgraph/recall.py`, `tgraph/sanity.py`: v0.2 runs, traces, tables, offline recall check, Cypher sanity queries.
- `tgraph/toolbox.py`, `tgraph/analyze_v03.py`: the 277-tool toolbox (aliases, decoys, unrelated systems) and v0.3 tables.
- `tgraph/rescore.py`: re-grades saved v0.1 airline runs with tau's semantic communicate judge.
- `runs/v0.1/raw/`: tau `results.json` per domain x condition, untouched.
