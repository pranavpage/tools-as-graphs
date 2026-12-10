#!/bin/sh
# Open your own Claude Code on the Acme demo world, with the toolgraph plugin.
#   demo/claude.sh 1            # day 1: fresh world, prompt copied to clipboard, plugin on
#   demo/claude.sh 2 --no-graph # day 2 without the plugin (for the side-by-side)
#   demo/claude.sh reset        # forget everything the graph learned
#   BROKEN=gmail demo/claude.sh 5  # day 5 with the Gmail integration "logged out"
# After the run: uv run python -m demo.queue check
set -e
DEMO="$(cd "$(dirname "$0")" && pwd)"; REPO="$(dirname "$DEMO")"; cd "$REPO"
if [ "$1" = "reset" ]; then rm -rf "$DEMO/state/graph"; echo "graph cleared"; exit 0; fi
DAY="${1:-1}"; shift || true
PLUGIN="--plugin-dir $REPO/plugin/toolgraph"
if [ "$1" = "--no-graph" ]; then PLUGIN=""; shift; fi
.venv/bin/python -m demo.queue setup --day "$DAY" --broken "${BROKEN:-}" >/dev/null
.venv/bin/python -m demo.queue prompt --day "$DAY" | tee /dev/tty | pbcopy
echo "\n(prompt copied: paste it into Claude Code; /cost shows tokens; then run: uv run python -m demo.queue check)\n"
export TOOLGRAPH_DB="$DEMO/state/graph/graph.rl"
exec claude --model claude-haiku-5-5 $PLUGIN --strict-mcp-config --mcp-config "$DEMO/state/mcp.json" \
  --allowedTools mcp__acme --append-system-prompt "$(cat "$DEMO/state/system.txt")" "$@"
