"""Demo: a support lead's morning queue, every day, in Claude Code. Five tickets per request across
12 services (~35-45 tool calls). New customers every day, same kinds of work.

Headless race (both conditions, isolated Claude Code, Haiku 5.5):
  uv run python -m demo.queue race --days 6
  uv run python -m demo.queue chart                 # demo/out/chart.html

Interactive, in your own Claude Code (see demo/README.md):
  uv run python -m demo.queue setup --day 1         # fresh world for day 1 -> demo/state/world.sqlite
  uv run python -m demo.queue prompt --day 1        # the request to paste
  uv run python -m demo.queue check --day 1         # did it all get done?
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sprawl.tasks import BENIGN, TEMPLATES_BY_NAME, diff, snapshot
from sprawl.tools import HANDBOOK
from sprawl.world import WORLD

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
STATE = HERE / "state"
KINDS = ["damaged_item_refund", "missing_item_reship", "bug_escalation", "b2b_invoice_credit", "callback_meeting"]
SYSTEM = ("You are helping Acme Outdoor's support lead with day-to-day operations using the company's tools. "
          "Nobody will answer questions mid-task, so act on your own judgement and finish every item. "
          "When you are done, reply with a short summary per item.\n\n" + HANDBOOK)
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "Monday", "Tuesday", "Wednesday"]


def instances(n_days=10, seed=11) -> list[dict]:
    """One instance of each kind per day; no customer appears twice in a day."""
    world = sqlite3.connect(WORLD)
    pools = {k: TEMPLATES_BY_NAME[k].pick(world, random.Random(seed * 100 + j), 30) for j, k in enumerate(KINDS)}
    days = []
    for d in range(n_days):
        used, day = set(), {}
        for k in KINDS:
            pool = pools[k]
            if k == "b2b_invoice_credit":  # only a handful of wholesale accounts: cycle through them
                i = pool[d % len(pool)]
            else:
                i = next(x for x in pool if x["email"] not in used)
                pool.remove(i)
            used.add(i.get("email", i.get("ap_email")))
            if k == "callback_meeting":  # Claude Code's clock says Dec 10: keep the call in the future
                i = {**i, "day": 14 + d % 14}
            day[k] = i
        days.append(day)
    return days


def prompt(day_idx: int, day: dict) -> str:
    v = day_idx % 2
    items = [TEMPLATES_BY_NAME[k].instruction(day[k], v) for k in KINDS]
    return (f"Morning queue for {DAYS[day_idx]}. Please work through all five:\n"
            + "\n".join(f"{n}. {t}" for n, t in enumerate(items, 1)))


def setup(day: dict):
    def s(conn):
        for k in KINDS:
            TEMPLATES_BY_NAME[k].setup(conn, day[k])
    return s


def check(day: dict):
    allowed = set(BENIGN).union(*(TEMPLATES_BY_NAME[k].allowed for k in KINDS))

    def c(before, conn):
        d = diff(before, snapshot(conn))
        fails = {k: TEMPLATES_BY_NAME[k].check(d, conn, day[k]) for k in KINDS}
        stray = sorted(t for t in d if t not in allowed)
        flat = [f"{k}: {f}" for k, fs in fails.items() for f in fs] + ([f"writes outside allowed systems: {stray}"] if stray else [])
        return not flat, flat, {"done": sum(not fs for fs in fails.values()),
                                "tables": {t: {kk: len(v) for kk, v in x.items()} for t, x in d.items()}}
    return c


# ---------------------------------------------------------------- headless race
def race(days: int, conds: list[str], tag: str, model: str):
    from sprawl.cc import run

    all_days = instances()
    OUT.mkdir(parents=True, exist_ok=True)

    def stream(cond):
        sdir = OUT / f"{cond}{tag}"
        trace = sdir / "trace.jsonl"
        done = {json.loads(l)["day"] for l in open(trace)} if trace.exists() else set()
        for d in range(days):
            if d in done:
                continue
            day = all_days[d]
            row = run(prompt(d, day), setup(day), check(day), cond, sdir, SYSTEM, model=model,
                      save_raw=sdir / "raw" / f"day{d + 1}.jsonl")
            row.pop("env", None)
            row["day"] = d
            sdir.mkdir(parents=True, exist_ok=True)
            with open(trace, "a") as f:
                f.write(json.dumps(row) + "\n")
            print(f"[{cond}{tag} day {d + 1}] items done {row['writes']['done']}/5 in={row['input_tokens']/1000:.0f}k "
                  f"${row['cost']:.4f} turns={row['turns']} searches={row['searches']} calls={row['n_calls']} "
                  f"suggested={len(row['suggested'])} {row['matches'][:1]}", flush=True)

    with ThreadPoolExecutor(len(conds)) as ex:
        for f in [ex.submit(stream, c) for c in conds]:
            f.result()


# ---------------------------------------------------------------- interactive helpers
def cmd_setup(d: int, broken: str):
    from sprawl.cc import mcp_config

    STATE.mkdir(parents=True, exist_ok=True)
    day = instances()[d]
    db = STATE / "world.sqlite"
    shutil.copy(WORLD, db)
    conn = sqlite3.connect(db)
    setup(day)(conn)
    conn.commit()
    conn.close()
    (STATE / "day.txt").write_text(str(d + 1))
    shutil.copy(db, STATE / "world_before.sqlite")
    (STATE / "mcp.json").write_text(json.dumps(mcp_config(db, broken), indent=1))
    (STATE / "system.txt").write_text(SYSTEM)
    print(f"day {d + 1} world ready: {db}")


def cmd_check(d: int | None):
    set_up = int((STATE / "day.txt").read_text())
    if d is not None and d + 1 != set_up:
        sys.exit(f"the demo world is set up for day {set_up}, not day {d + 1}")
    d = set_up - 1
    day = instances()[d]
    before = snapshot(sqlite3.connect(STATE / "world_before.sqlite"))
    ok, fails, info = check(day)(before, sqlite3.connect(STATE / "world.sqlite"))
    print(f"day {d + 1}: {info['done']}/5 items done" + ("" if ok else "\n" + "\n".join(f"  - {f}" for f in fails)))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("race")
    r.add_argument("--days", type=int, default=6)
    r.add_argument("--cond", nargs="+", default=["plain", "toolgraph"])
    r.add_argument("--tag", default="")
    r.add_argument("--model", default="claude-haiku-5-5")
    for name in ("setup", "prompt", "check"):
        s = sub.add_parser(name)
        s.add_argument("--day", type=int, required=name != "check")
        if name == "setup":
            s.add_argument("--broken", default="")
    sub.add_parser("chart")
    a = ap.parse_args()
    if a.cmd == "race":
        race(a.days, a.cond, a.tag, a.model)
    elif a.cmd == "setup":
        cmd_setup(a.day - 1, a.broken)
    elif a.cmd == "prompt":
        print(prompt(a.day - 1, instances()[a.day - 1]))
    elif a.cmd == "check":
        cmd_check(a.day - 1 if a.day else None)
    elif a.cmd == "chart":
        from demo.chart import main as chart
        chart()


if __name__ == "__main__":
    sys.exit(main())
