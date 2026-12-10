"""toolgraph CLI: feedback and inspection.

  python -m toolgraph.cli feedback <session_id> up|down    # last job of that session
  python -m toolgraph.cli stats
  python -m toolgraph.cli suggest "refund the damaged item on TCK-1"
"""

from __future__ import annotations

import json
import sys

from toolgraph.hook import _read
from toolgraph.live import LiveGraph


def main():
    cmd, *rest = sys.argv[1:]
    g = LiveGraph()
    try:
        if cmd == "feedback":
            sid, verdict = rest
            stops = [r for r in _read(sid) if r["type"] == "stop"]
            if stops:
                g.feedback(stops[-1]["job_id"], 1.0 if verdict == "up" else LiveGraph.DOWN)
        elif cmd == "stats":
            print(json.dumps(g.stats()))
        elif cmd == "suggest":
            print(json.dumps(g.suggest(rest[0]), indent=1))
    finally:
        g.close()


if __name__ == "__main__":
    main()
