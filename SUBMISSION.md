# Tools as Graphs (toolgraph)

**Tagline:** A Relate graph that remembers which tools each kind of job needed, so AI agents skip tool search the second time.

**Links:**
- Repo: https://github.com/pranavpage/tools-as-graphs
- Demo video (2 min): https://youtu.be/dgH-Chxru90

## Inspiration

Agents now connect to dozens of MCP servers and hundreds of tools. To pick one, an agent either re-reads every tool
description on every step (~54k tokens for 294 tools) or hides the tools behind a search. Search costs a round trip
per need, and fails when it misses. Anthropic's tool search finished 69% of our benchmark jobs; once, it found
Gmail's "create draft" but not "send".

Yet tool use is mostly linked. The same kind of job calls the same tools in the same order, whether it's a refund, a
weekly release check or a pre-trip check. That's a graph, so we asked: what if the agent remembered it?

## What it does

toolgraph is a tool memory for AI agents, stored in Relate.
- **After each job** it records which tools the job used and at which step, how well it went (tool errors and the
  user's 👍/👎), and short argument values that recur, like a Slack channel or `sort=stars`.
- **When a new request comes in,** it finds past jobs that mean the same thing and preloads their tools in working
  order, so the agent doesn't search.
- **It tracks tool health:** a tool that keeps failing, like an expired login, is flagged until it works again.
- **One example is enough** to learn a kind of job, and anything new still falls back to normal search.

Ways to use it:
- **Claude Code:** one flag, `claude --plugin-dir plugin/toolgraph`.
- **Claude Agent SDK:** one line in `ClaudeAgentOptions`.
- **Any other agent loop:** two calls, `suggest` and `record_job`.

## How we built it

- **Relate in single-file mode.** Each user's memory is one embedded file: `~/.toolgraph/graph.rl`, or
  `store/toolgraph.rl` in the repo. It's personal and has to persist, and it's written from short-lived Claude Code hook
  processes, so an embedded file beats running a server. One file is also easy to inspect, commit or reset.
- **The graph:**
  - `(:Job)-[:USED {n, pos}]->(:Tool)`.
  - Each Job carries a 384-d embedding of its request, with a vector index `job_emb`, plus a weight and its
    argument values.
  - Each Tool carries its health.
- **A suggestion is two Cypher queries.** `db.index.vector.queryNodes` finds similar past jobs, then a `USED` match
  votes for their tools, weighted by similarity × outcome and ordered by position. `MERGE` writes each finished job.
- **The plugin is hooks only:** prompt, tool-call and stop hooks, so it adds no tools to the agent's menu.
- **We tested it at four levels:**
  - tau3, the airline and retail benchmark;
  - our own 294-tool fake company, with 59 tasks checked against its database;
  - real Claude Code, with streams of recurring jobs from pretend users;
  - an agent with 69 real public-API tools (arXiv, Hacker News, GitHub, weather, PyPI, npm, OSV…) behind Anthropic's
    tool search.
- **Try it with no API key:** `uv run python -m toolgraph.show` opens the committed store, prints the Cypher, makes a
  suggestion, and draws the graph.

## Challenges we ran into

- **A similarity cut-off that looked right but wasn't.** Relate's vector score is (1 + cosine) / 2, so our first
  cut-off of 0.8 matched a refund job to a reship job. Measuring same-kind against different-kind requests gave 0.88.
- **A 👎 is usually about the answer, not the tools.** Pretend users disliked answers because an air-quality forecast
  only reaches 5 days, or a holidays API doesn't cover Thailand. Our first version let each 👎 erase that job from
  memory. Now a 👎 weakens a job instead.
- **Memory can't fix a bad tool.** Our arXiv wrapper matched *any* of the words, and memory just sped up the wrong
  results until we fixed the tool.
- **Not everything that repeats is intended.** Values from retries got remembered as if they were deliberate.
- **Noise.** Token counts swung ±50% between identical Claude Code runs, so we needed repeats and paired confidence
  intervals before claiming anything.

## Accomplishments that we're proud of

- **Real public APIs (363 tools):** on repeat jobs, memory cut input tokens by **53%** (95% CI −61% to −43%), cost by
  **35%**, and tool searches by **97%**, with the same success.
- **Our 294-tool benchmark:** it finished **97%** of jobs, against **69%** for Anthropic's tool search, with
  **59%** fewer tokens.
- **Live race:** two agents ran the same release check at once. Without memory: 4 searches and 13,592 tokens. With
  memory: 0 searches and 5,771 tokens, with the same answer.
- **One line to adopt** in the Claude Agent SDK, tested end to end, and it works from a fresh clone with no API key.
- **Honest reporting:** every result is paired with its limits, and we read the traces job by job.
- **Privacy:** no real person's data. Every request and all feedback came from pretend users.

## What we learned

- **Missed retrievals break tasks; too many tools don't.** Haiku 5.5 handled all 294 tools at 100%.
- **Memory pays off most when tool names are hidden.** In Claude Code, which already lists every tool name, the gain
  is small (~10% tokens). Behind a search, memory halves the tokens.
- **Tool memory should learn mostly from tool-level signals,** like errors and repeat searches. A 👍/👎 is a weak
  signal about tools.
- **The quality of the tools caps the quality of the memory.**

## What's next for toolgraph

- **Smarter tool health:** tell "this input isn't supported" apart from "this tool is down".
- **Learning tool limits,** like "this forecast stops at 5 days, so don't retry".
- **Remembering only first-try argument values.**
- **Memory as an MCP tool** that any agent can call.
- **A pilot with real users** and more models.
