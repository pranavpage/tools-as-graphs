# Tools as Graphs

**Agents with hundreds of tools waste tokens hunting for the right ones every time. We give them a memory of
which tools each kind of job needed, kept as a small graph in [Relate](https://github.com/relatedb/relate) on your
own machine, so from the second time on they skip the search.**

📖 **New here?** Watch-along slides: [`docs/explainer-video.html`](docs/explainer-video.html). Full plain-language
explainer: [`docs/explainer.html`](docs/explainer.html) (download and open in a browser). Or the [submission summary](SUBMISSION.md).

## The problem

With 300+ tools, loading them all costs ~50–80k tokens per call. Hiding them behind a search tool is cheaper,
but the agent pays a search round for every need, and fails when the search misses.

## The idea

A small graph in Relate: `(Job)-[:USED]->(Tool)`, `(Tool)-[:FOLLOWED_BY]->(Tool)`, plus a vector index on job
text.
- **Before a job:** find similar past jobs and preload the tools they used, in order, with argument values
  that never changed (a Slack channel, a sort order).
- **After a job:** add it, weighted by how it went: errors, and the user's 👍/👎.
- **Tool health:** tools that keep failing (an expired login) are flagged and stop being suggested until
  they work again.
- **Anything new:** a `find_tools` fallback (or the client's own search) still covers it.

The same code runs three ways: as a router for our benchmarks, as a **Claude Code plugin** (hooks only:
[`plugin/toolgraph/`](plugin/toolgraph/)), and as **memory for an API agent** ([`experiments/realapis/`](experiments/realapis/)).

## Results

| Setting | Compared with | Result |
|---|---|---|
| Our 294-tool company benchmark, 59 checked tasks ([report](runs/sprawl/REPORT.md)) | Anthropic BM25 tool search | **+28 pts success** (97% vs 69%), **−59% tokens** |
| Agent with 363 tools, 69 of them real public APIs, recurring jobs ([report](runs/real/REPORT.md)) | same agent without memory | **−53% tokens, −35% cost, −97% tool searches** from the 2nd job of a kind |
| Real Claude Code with the plugin, 294 MCP tools ([report](runs/live/REPORT.md)) | Claude Code's own tool search | −28% searches, ~−10% tokens (noisy) |

**What we learned**
- **Retrieval misses break tasks; too many tools don't.** Haiku 5.5 handled all 294 tools at 100%. Search
  failed when it couldn't find a tool, such as Gmail's "send".
- **Memory pays off most when tool names are hidden.** Claude Code already lists every tool name, so the gain
  there is small.
- **One example is enough.** From the second job of a kind, the right tools are preloaded and the agent stops
  searching.
- **A 👎 is usually about the answer, not the tools.** Treat it as a weak signal. Our first version let it
  erase good tool memory.
- **Memory can't fix bad tools or API limits**: see the [trace deep dives](runs/real/REPORT.md#deep-dives-8-traces-first-run).

## Try it

```bash
uv sync
claude --plugin-dir plugin/toolgraph                 # the plugin in your own Claude Code (graph in ~/.toolgraph/)
demo/claude.sh 1                                     # demo: a daily 5-ticket queue on a fake company, day 1, 2, ...
uv run python -m experiments.realapis.bench run      # the real-API memory benchmark (ANTHROPIC_API_KEY)
```

The graph starts empty and stays on your machine. Every request and all feedback in our experiments come from
pretend users (Haiku); no real person's usage was used.

## Repo map

```
toolgraph/        the product: graph.py (suggest, record, feedback, tool health), hooks.py (Claude Code hooks + CLI)
plugin/toolgraph/ the Claude Code plugin (hooks only)
demo/             daily-queue demo: launcher, headless race, chart
experiments/      how we tested it
  realapis/       69 real public-API tools + the memory benchmark
  sprawl/         the 294-tool fake company (world, tools, tasks, MCP server) + Claude Code runs
  tau3/           first experiments on tau3 (v0.1–v0.4)
runs/             one REPORT.md per experiment, with data
docs/             REPRODUCE.md (every command), graph-vs-search-chat.html (one job as two chats)
```

Reports, in order:
- [v0.1](runs/v0.1/REPORT.md): is there a gap?
- [v0.2](runs/v0.2/REPORT.md), [v0.3](runs/v0.3/REPORT.md), [v0.4](runs/v0.4/REPORT.md): tau3 at 43 and 277 tools, and DeepSeek.
- [sprawl](runs/sprawl/REPORT.md): the company benchmark.
- [live](runs/live/REPORT.md): the Claude Code plugin.
- [real](runs/real/REPORT.md): real APIs.
