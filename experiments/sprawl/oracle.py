"""Validate tasks: reference solution must pass, doing nothing must fail.

  uv run python -m experiments.sprawl.oracle
"""

import shutil
import sqlite3
import tempfile
from collections import Counter
from pathlib import Path

from experiments.sprawl.engine import Engine
from experiments.sprawl.tasks import TEMPLATES_BY_NAME, build_tasks, check, snapshot
from experiments.sprawl.tools import all_tools
from experiments.sprawl.world import WORLD


def fresh(task, tmpdir) -> sqlite3.Connection:
    p = Path(tmpdir) / f"{task.id}.sqlite"
    shutil.copy(WORLD, p)
    conn = sqlite3.connect(p)
    TEMPLATES_BY_NAME[task.template].setup(conn, task.inst)
    conn.commit()
    return conn


def main():
    tools = all_tools()
    tasks = build_tasks(sqlite3.connect(WORLD))
    print(len(tasks), "tasks", Counter(t.split for t in tasks))
    bad = 0
    with tempfile.TemporaryDirectory() as td:
        for t in tasks:
            conn = fresh(t, td)
            before = snapshot(conn)
            ok0, _, _ = check(t, before, conn)          # do nothing
            e = Engine(conn, tools)
            TEMPLATES_BY_NAME[t.template].reference(e, t.inst)
            ok, fails, d = check(t, before, conn)
            if not ok or ok0:
                bad += 1
                print("BAD", t.id, "noop_passes" if ok0 else "", fails, d)
    print("bad tasks:", bad)
    print("\nexample instructions:")
    for t in tasks[::7]:
        print(f"- [{t.split}] {t.id}: {t.instruction}")


if __name__ == "__main__":
    main()
