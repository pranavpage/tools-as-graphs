# Tools as Graphs: submission

## Name
Tools as Graphs (package: `toolgraph`)

## One-liner
Agents with hundreds of tools waste tokens hunting for the right ones every time. We give them a memory of which
tools each kind of job needed, kept as a small graph in Relate on your own machine, so from the second time on they
skip the search.

## Short description (≈60 words)
A tool memory for AI agents, built on Relate. After each job it records which tools were used, in what order, which
argument values repeat, and which tools are failing. On the next similar request, it preloads exactly those tools.
On real public APIs with 363 tools, repeat jobs used 53% fewer tokens and 97% fewer tool searches with the same
results. It works as a Claude Code plugin or as a few lines in any agent.

## The problem
- **Showing every tool is expensive.** An agent re-reads its whole tool menu on every step, which is ~54k tokens
  per step for 294 tools.
- **Search is cheaper but has costs.** Hiding tools behind search costs a step per need, and fails outright when
  the search misses. Anthropic's tool search finished 69% of our benchmark jobs, against 100% with every tool shown.
- **Most work repeats,** but agents rediscover the same tools every time.

## What we built
- **`toolgraph/`, the memory.** A live graph in Relate: `(Job)-[:USED {pos}]->(Tool)`,
  plus a vector index on the job text.
  - **suggest:** find similar past jobs and preload the tools they used, in order, along with values that never change.
  - **record:** add each finished job, weighted by errors and the user's 👍/👎.
  - **tool health:** flag tools that keep failing, and clear the flag when they work again.
- **`plugin/toolgraph/`, a Claude Code plugin.** Hooks only, so it adds no tools of its own. It shows
  "🧠 matched 2 past jobs, preloading 29 tools".
- **Benchmarks:**
  - a 294-tool fake company with 59 tasks, each checked against its database;
  - an agent with 69 real public-API tools (363 tools in total);
  - streams of recurring jobs from pretend users, in real Claude Code.

## How it uses Relate
- **Mode: single file.** Each user's memory is one embedded file: `~/.toolgraph/graph.rl`, or
  `store/toolgraph.rl` in the repo.
- **Why this mode:** the memory is personal and must persist. It's written from short-lived Claude Code hook
  processes, so an embedded file beats running a server. And one file is easy to inspect, commit or reset.
- **What it models:** `(:Job)-[:USED {pos}]->(:Tool)`, where `pos` is the step at which the job called the tool.
  - Each Job carries its text, a 384-d embedding (vector index `job_emb`), a weight from errors and 👍/👎, and the
    argument values it used.
  - Each Tool carries its health.
- **How it's queried:** a suggestion is two Cypher queries. Vector search finds similar past jobs, then a `USED`
  match votes for their tools and orders them. After each job, `MERGE` adds it to the graph.

## Results
| Setting | Compared with | Result |
|---|---|---|
| 69 real public APIs (363 tools), recurring jobs | same agent, no memory | **−53% tokens** (95% CI −61% to −43%), **−35% cost**, **−97% searches**, same success |
| Our 294-tool company benchmark | Anthropic BM25 tool search | **+28 pts success** (97% vs 69%), **−59% tokens** |
| Real Claude Code, 294 MCP tools | Claude Code's own tool search | −28% searches, ~−10% tokens (small: Claude Code already lists tool names) |

**Also found:**
- It learns a kind of job from one example.
- Too many tools didn't confuse Haiku 5.5, but missed retrievals broke tasks.
- A user's 👎 is usually about the answer, not the tools.
- During a simulated Gmail outage it stopped retrying, said which integration to reconnect, and recovered on its own.

## Try it
```bash
git clone https://github.com/pranavpage/tools-as-graphs && cd tools-as-graphs && uv sync
uv run python -m toolgraph.show                   # no API key: opens store/toolgraph.rl, shows the Cypher, makes a suggestion
uv run python -m demo.race                        # needs ANTHROPIC_API_KEY: two agents race the same task, with and without memory
claude --plugin-dir plugin/toolgraph              # the plugin in your own Claude Code
```

## Links
- Demo video (2 min): https://youtu.be/dgH-Chxru90 (also on Loom: https://www.loom.com/share/a195de0afd9f442080e56bfc44d87fc4)
- Persistent Relate store: [`store/toolgraph.rl`](store/toolgraph.rl), with its picture at [`store/toolgraph.html`](store/toolgraph.html)
- Slides (15): [`docs/explainer-video.html`](docs/explainer-video.html)
- Explainer, with five trace reviews: [`docs/explainer.html`](docs/explainer.html)
- Reports:
  - [real APIs](runs/real/REPORT.md)
  - [company benchmark](runs/sprawl/REPORT.md)
  - [Claude Code plugin](runs/live/REPORT.md)
  - earlier tau3 work: [v0.1](runs/v0.1/REPORT.md) to [v0.4](runs/v0.4/REPORT.md)
- Every command: [`docs/REPRODUCE.md`](docs/REPRODUCE.md)

## Honest limits
- **Pretend users.** All requests and feedback came from Haiku playing users; no real people's data was used.
- **Our own benchmark.** We built the company benchmark ourselves.
- **Small samples,** and mostly one model (Haiku 5.5).
- **Small gain in Claude Code.**
- **Can't fix bad tools.** Memory can't fix broken tools or API limits; the trace reviews show both.

## What's next
- Tool health that tells "unsupported input" apart from "tool is down".
- Learning tool limits (for example, a 5-day forecast horizon).
- A memory-as-a-tool MCP server.
- A pilot with real users.
