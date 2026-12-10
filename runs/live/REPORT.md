# Live-updating tool graph in Claude Code (proof of concept)

Dec 10, 2026. Agent: Claude Haiku 5.5 inside real Claude Code (`claude -p`, v2.1.328), all 294 Acme tools
on one MCP server, Claude Code's own tool search on (tools deferred, loaded with `ToolSearch`). Claude Code runs
isolated: fresh config dir, no setting sources, only the Acme MCP server, API-key auth. All requests and
feedback come from pretend users (Haiku); nothing from a real person's usage is used.

**Short answer.** The plugin works end to end in Claude Code and learns as it goes. From the second job of a
kind it recognises the request (match 0.92–1.00), preloads that job's tools in one `select:` and, once it has
seen two, passes on argument values that never change. It cuts tool searches by about a quarter. Token savings
are small and noisy, because Claude Code's built-in search is already strong: it lists every deferred tool name,
so Haiku loads ~35 tools in its first search even without help. With 294 tools, the big wins measured on our
own benchmark against BM25 search (−59% tokens) don't carry over to Claude Code's search.

## What was built

- `experiments/sprawl/mcp_server.py`: the 294 Acme tools as a stdio MCP server over a world copy; `--broken gmail` makes a
  service fail with "auth expired".
- `plugin/toolgraph/`: a Claude Code plugin made only of hooks (no extra tools in the prompt), backed by
  `toolgraph/graph.py`, a Relate graph that starts empty:
  - `UserPromptSubmit`: find similar past jobs (vector index; Relate score ≥ 0.88, i.e. cosine ≥ 0.76). Inject
    the tools they used, in order, a `ToolSearch select:` line that loads them all, argument values that were the
    same across those jobs, and tools that keep failing. The user sees one line ("🧠 toolgraph: matched 2 past
    jobs, preloading 29 tools, 4 remembered values").
  - `PostToolUse`/`PostToolUseFailure`: log each MCP call and update that tool's health.
  - `Stop`: add the job to the graph with an implicit signal (1 if no errors, 0.7 if it recovered, 0.3 if a tool
    never worked). `python -m toolgraph.hooks feedback <session> up|down` overrides it with user feedback.
- `experiments/sprawl/claude_code.py`: pretend users (Haiku personas) write each request in their own words. A Haiku check
  makes sure no step was dropped, and after the job the pretend user reacts 👍/👎 to the agent's reply.
- `demo/`: a heavier daily "morning queue" (5 tickets, 12 services, 35–45 tool calls) and scripts to run it
  headless or in your own Claude Code.

## 1. Recurring single jobs (2 kinds × 10, ~10 calls each)

| | Success | Input tokens | Cost | Tool searches |
|---|---|---|---|---|
| without plugin | 100% | 109.6k | $0.0039 | 1.45 |
| with plugin | 100% | 105.2k | $0.0038 | 1.60 |

From job 2 of each kind onwards the plugin suggested exactly that kind's tools every time (the damaged-item
refund 10 tools, the missing-item reship 8–9). Damaged-item jobs after learning used ~11% fewer tokens;
missing-item jobs used slightly more. Overall −4% tokens, within noise. These jobs are too short for preloading
to matter: Claude Code already loads them in one search.

**The pretend user's 👍/👎 matched the database checker in 17 of 20 jobs per stream.** All 3 misses were 👎 on a
job that had in fact succeeded (it disliked the summary). So user feedback is a usable but noisy signal: in
this setup it never approved a failure, but it did reject some successes.

## 2. A connector breaks (Gmail "auth expired" for jobs 8–13, then reconnected)

- Neither condition wrote to a look-alike system (Outlook, SMS) during the outage. Haiku is disciplined here.
- Without the plugin, every affected job tried Gmail again (1–2 failing calls each, including drafts).
- With the plugin, after two failed jobs Gmail was flagged. It was left out of the preload, and the agent was
  told to try once and then report which integration needs reconnecting. That job made 1 failing call and
  reported cleanly. After the reconnect the next job tried Gmail, it worked, its failure streak reset, and by
  the job after that it was back in the preload.

## 3. Morning queue demo (5 tickets, 12 services, 6 days × 4 independent repeats)

Both conditions finished 5/5 items on every day except one day-1 run (4/5). Days 2–6, paired by day and repeat:

| Setting | Input tokens | Cost (cached) | Tool searches | Tool calls |
|---|---|---|---|---|
| shipped (`MIN_SHARE` 0.34), repeats 1–2 | **−15%** (95% CI −33% to +6%) | **−5%** (−9% to −1%) | −24% | +1% |
| wider preload (0.15), repeats 3–4 | −4% (−23% to +16%) | +2% (−3% to +6%) | −32% | +9% |
| all 4 repeats | −10% (−23% to +5%) | −2% (−5% to +2%) | **−28%** (−43% to −6%) | +5% |

- Learning is visible: day 1 has no suggestion, and from day 2 the queue matches (0.95–0.97) and ~28 tools
  load in one call. From day 3, recurring values are reused (the `eng-escalations` channel, carrier `UPS`,
  `public=True`).
- Preloading more tools (the wider setting) removed more searches but made the agent call more tools, which
  cost more than it saved. The shipped setting keeps tools used in at least a third of the similar jobs.
- Token counts swing ±50% between identical runs (one run without the plugin used 463k tokens with a single
  search), so single days in a video can mislead in either direction. Cost is steadier, because most input is
  cached.

Chart: [`demo/out/chart.html`](../../demo/out/chart.html) (repeats 1–2, the shipped setting).
Tables: [`analysis.md`](analysis.md).

## Caveats

- A learned value can be a coincidence: `warehouse=WH-EAST` was the same in two jobs only because both
  had stock there. The hint says "unless this request says otherwise", but a value that depends on state
  should not be reused. It needs a check for whether the value came from an earlier lookup.
- The bench, tools, tasks and pretend users are all ours, and the samples are small (20 single jobs; 4 × 6 queue days).
- Claude Code's tool search lists every deferred tool name. A client that hides names (pure BM25 search, as in
  [`runs/sprawl`](../sprawl/REPORT.md)) or loads all tools up front would gain much more from the preload.
- Cost: about $0.82 for all Claude Code runs here (120 single jobs incl. the outage stream, 48 queue days), plus a few cents of Haiku for pretend users.
