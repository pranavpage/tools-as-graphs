# Demo: a graph that learns your recurring work, inside Claude Code

Every day the same support lead sends the same kind of morning queue: five tickets across 12 services
(helpdesk, shop, payments, inventory, shipping, Gmail, Jira, Slack, CRM, ledger, HR, calendar).
That's about 30–40 tool calls on a 294-tool MCP server. The customers change every day; the work doesn't.

The `toolgraph` plugin watches each job through Claude Code hooks and adds it to a local Relate graph.
The next morning it recognises the queue and:
- preloads the ~25 tools the last queues used, in one `ToolSearch select:` call;
- passes along argument values that were the same every time (the #eng-escalations channel id, the Jira project, …),
  so the agent doesn't look them up again;
- warns about tools that have been failing (e.g. an expired Gmail login) and clears the warning once they work.

The graph starts empty, lives on your machine (`demo/state/graph/`), and only sees this demo's prompts.

## Record it in your own Claude Code

```bash
uv sync                                   # once
demo/claude.sh reset                      # empty graph
demo/claude.sh 1                          # day 1: fresh world, prompt copied to clipboard, plugin on
#   paste the prompt, let it run, type /cost (or /context) to show tokens, then /exit
uv run python -m demo.queue check         # 5/5 items done?
demo/claude.sh 2                          # day 2: watch for "🧠 toolgraph: matched 1 past job, preloading N tools"
demo/claude.sh 3 ...
demo/claude.sh 4 --no-graph               # same kind of day without the plugin, for contrast
```

`demo/claude.sh` uses your normal Claude Code login and settings but only the demo's MCP server
(`--strict-mcp-config`), Haiku 5.5, and the company handbook appended to the system prompt.
To show a broken integration: `BROKEN=gmail demo/claude.sh 5` (Gmail tools fail with "auth expired"). After two
failed jobs the plugin shows "⚠️ toolgraph: 1 tool(s) failing lately", and it clears once Gmail works again.

## Headless race (the numbers)

```bash
uv run python -m demo.queue race --days 6     # both conditions in parallel, isolated Claude Code
uv run python -m demo.queue chart             # demo/out/chart.html
```

Measured (4 independent repeats, days 2–6): tool searches −28%, input tokens −10% to −15%, cost −2% to −5%,
5/5 items done in both conditions. Single days swing ±50%, so pick a run that matches the average rather
than the best day. Details: [`runs/live/REPORT.md`](../runs/live/REPORT.md).
