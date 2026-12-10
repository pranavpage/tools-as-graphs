# toolgraph (Claude Code plugin, proof of concept)

Learns which MCP tools your recurring requests need, and tells Claude to preload them next time.
It also notices tools that keep failing (for example an integration whose login expired) and tells
Claude to stop retrying them and say which one needs reconnecting.

How it works (hooks only, no extra tools in the prompt):
- `UserPromptSubmit`: looks up past requests similar to this one in a local Relate graph. If any
  match closely (Relate score >= 0.88, i.e. cosine >= 0.76, and not marked bad), it adds one line of context: the tools those
  jobs used, in order, plus a `ToolSearch select:` query that loads them all at once.
- `PostToolUse` / `PostToolUseFailure` on `mcp__*` tools: logs the call and updates the tool's health.
- `Stop`: adds the finished job to the graph with an implicit signal (1 if no errors, 0.7 if the
  agent recovered from errors, 0.3 if some tool never worked).
- `python -m toolgraph.hooks feedback <session_id> up|down`: user feedback overrides that signal.

The graph starts empty and lives at `$TOOLGRAPH_DB` (default `~/.toolgraph/graph.rl`). Nothing is shipped in it.

```bash
claude --plugin-dir plugin/toolgraph        # needs this repo's .venv (uv sync), or set TOOLGRAPH_PYTHON
```
