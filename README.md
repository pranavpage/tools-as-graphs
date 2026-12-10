# Tools as Graphs

Agents with hundreds of tools waste tokens hunting for the right ones every time. We give them a memory of which
tools each kind of job needed, kept as a small graph in [Relate](https://github.com/relatedb/relate) on your own
machine, so from the second time on they skip the search.

🎥 **Demo video (2 min):** [YouTube](https://youtu.be/dgH-Chxru90) · [Loom](https://www.loom.com/share/a195de0afd9f442080e56bfc44d87fc4)

## Use case

Coding and ops agents now connect to dozens of MCP servers and hundreds of tools. An agent either reads every tool
description on every step (~54k tokens for 294 tools) or hides the tools behind a search, which costs a search per
need and fails when it misses: Anthropic's tool search finished 69% of our benchmark jobs. But most work repeats: the
same refund, the same weekly release check, the same pre-trip check.

The relationships that matter:
- **which tools a kind of job uses:** (Job)-[:USED]->(Tool);
- **in what order:** each tool's step in the job, `pos` on the USED edge;
- **how well it went:** the job's weight, from tool errors and the user's 👍/👎;
- **which tools are failing right now:** each tool's health.

When a new request comes in, toolgraph finds past jobs that mean the same thing and hands the agent their tools up
front, along with argument values that never change (a Slack channel, `sort=stars`). It flags tools that keep
failing, like an expired login.

## How it uses Relate

- **Mode: single file.** Each user's memory is one file, `~/.toolgraph/graph.rl` (or `$TOOLGRAPH_DB`). The store in
  this repo is [`store/toolgraph.rl`](store/toolgraph.rl).
- **Why this mode:**
  - The memory is personal and has to survive between sessions, so in-memory won't do.
  - It's written from short-lived hook processes, one per Claude Code event, so a single embedded file that any
    process can open beats running a server.
  - One file is easy to inspect, copy, commit, or delete to start over.
- **What the graph models:**
  - `(:Job {text, emb, signal, facts})`: one node per finished request. Each has a 384-d embedding of the request,
    with a vector index `job_emb` on it, plus a weight and the argument values it used.
  - `(:Tool {ok_n, err_n, fail_streak, last_error})`: one node per tool, carrying its health.
  - `(:Job)-[:USED {n, pos}]->(:Tool)`: how many times, and at which step, the job called the tool.
- **The two Cypher queries behind a suggestion** ([`toolgraph/graph.py`](toolgraph/graph.py)):
  ```cypher
  CALL db.index.vector.queryNodes('job_emb', $n, $v) YIELD node, score
  WHERE node.signal > 0 RETURN node.id AS id, node.signal AS signal, score      // similar past jobs

  UNWIND $js AS j MATCH (:Job {id: j.id})-[u:USED]->(t:Tool)
  RETURN t.name AS tool, sum(j.w) AS s, avg(u.pos) AS pos                       // their tools, voted and ordered
  ```
  After every job, `MERGE` adds the job and its `USED` edges, and updates each tool's health.

## Setup and run

**Prerequisites:** Python 3.12+ and [uv](https://docs.astral.sh/uv/). No API key is needed for the first result.

```bash
git clone https://github.com/pranavpage/tools-as-graphs && cd tools-as-graphs
uv sync
uv run python -m toolgraph.show          # opens store/toolgraph.rl: what it learned, the Cypher, a live suggestion,
                                         # and a picture of the graph in store/toolgraph.html
```

The first run downloads a small embedding model (~70 MB). Expected output:
`18 Job nodes · 13 Tool nodes · 72 USED …`, then for a new release-check request,
`→ preload: pypi_get_package → npm_get_package → npm_downloads → osv_query_vulns`.

**With an API key** (`export ANTHROPIC_API_KEY=…`):

```bash
uv run python -m demo.race                       # two agents race the same task live, with and without memory
claude --plugin-dir plugin/toolgraph             # the plugin in your own Claude Code (learns into ~/.toolgraph/)
uv run --extra sdk python examples/agent_sdk.py  # a Claude Agent SDK agent with the plugin
uv run python -m experiments.realapis.bench run  # the real-API benchmark (writes runs/real/)
```

**In your own Claude Agent SDK agent**, the integration is one line in the options
([full example](examples/agent_sdk.py)):

```python
options = ClaudeAgentOptions(
    plugins=[{"type": "local", "path": "plugin/toolgraph"}],   # tool memory
    mcp_servers=my_servers,
)
async for msg in query(prompt=request, options=options): ...
```

**In any other agent loop**, call the graph directly: `g = LiveGraph(path)`, then `s = g.suggest(request)` before
the job (preload `s["tools"]`), and `g.record_job(...)` after it. See
[`experiments/realapis/bench.py`](experiments/realapis/bench.py).

Every other experiment is in [`docs/REPRODUCE.md`](docs/REPRODUCE.md).

## Where the data lives

- **[`store/toolgraph.rl`](store/toolgraph.rl): the persistent Relate store,** a single file. It's the memory learned
  from 18 real-API jobs (research briefs, release checks, trip checks). `toolgraph.show` draws it as
  `store/toolgraph.html`.
- **`runs/*/graph.rl`:** the store each experiment produced. `runs/real/` and `runs/live/` hold traces and reports.

## Results

| Setting | Compared with | Result |
|---|---|---|
| 69 real public APIs (363 tools), recurring jobs ([report](runs/real/REPORT.md)) | same agent, no memory | **−53% tokens** (95% CI −61% to −43%), **−35% cost**, **−97% searches**, same success |
| Our 294-tool company benchmark ([report](runs/sprawl/REPORT.md)) | Anthropic BM25 tool search | **+28 pts success** (97% vs 69%), **−59% tokens** |
| Real Claude Code, 294 MCP tools ([report](runs/live/REPORT.md)) | Claude Code's own tool search | −28% searches, ~−10% tokens (Claude Code already lists every tool name) |

It learns a kind of job from one example.

**Limits:**
- All users were pretend users (Haiku agents); no real person's data was used.
- The company benchmark is our own.
- The samples are small.
- Memory can't fix a broken tool or an API that lacks the data.

## More

- **Slides:** [`docs/explainer-video.html`](docs/explainer-video.html), 7 slides, 2 minutes. Press N for the script.
- **Full explainer:** [`docs/explainer.html`](docs/explainer.html).
- **Submission text:** [`SUBMISSION.md`](SUBMISSION.md).
- **Code:**
  - `toolgraph/`: the memory (`graph.py`), Claude Code hooks and CLI (`hooks.py`), and the viewer (`show.py`).
  - `plugin/toolgraph/`: the Claude Code plugin.
  - `demo/`: the race and the daily-queue demo.
  - `experiments/`: the benchmarks.
  - `runs/`: reports and data.
