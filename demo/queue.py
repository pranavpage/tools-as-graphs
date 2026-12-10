"""Demo: a support lead's morning queue, every day, in Claude Code. Five tickets per request across
12 services (~35-45 tool calls). New customers every day, same kinds of work.

Headless race (both conditions, isolated Claude Code, Haiku 5.5):
  uv run python -m demo.queue race --days 6
  uv run python -m demo.queue chart [tags]          # demo/out/chart.html (tags: "" _r2 ...; default all)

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

from experiments.sprawl.tasks import BENIGN, TEMPLATES_BY_NAME, diff, snapshot
from experiments.sprawl.tools import HANDBOOK
from experiments.sprawl.world import WORLD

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
    from experiments.sprawl.claude_code import run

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


# ---------------------------------------------------------------- chart: tokens per day, with vs without
HTML = """<!doctype html><html><head><meta charset="utf-8"><title>toolgraph: tokens per day</title>
<style>
.viz-root{color-scheme:light;--surface-1:#ffffff;--text-primary:#191919;--text-secondary:#666666;--grid:#e6e6e6;
 --series-1:#257de0;--series-2:#f47230;font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
 background:var(--surface-1);color:var(--text-primary);padding:24px;max-width:900px;margin:auto}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;
 --surface-1:#191919;--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#333333;--series-1:#338ced;--series-2:#e76624}}
:root[data-theme="dark"] .viz-root{color-scheme:dark;--surface-1:#191919;--text-primary:#efefef;--text-secondary:#9c9c9c;
 --grid:#333333;--series-1:#338ced;--series-2:#e76624}
body{margin:0;background:var(--surface-1)}
h1{font-size:20px;margin:0 0 4px} .sub{color:var(--text-secondary);margin:0 0 20px}
.tiles{display:flex;gap:16px;margin-bottom:20px;flex-wrap:wrap}
.tile{border:1px solid var(--grid);border-radius:8px;padding:12px 16px;min-width:150px}
.tile .v{font-size:28px;font-weight:600} .tile .l{color:var(--text-secondary);font-size:12px}
.legend{display:flex;gap:16px;margin:0 0 8px;color:var(--text-secondary);font-size:13px}
.sw{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:-1px}
svg text{fill:var(--text-secondary);font-size:12px}
#tip{position:fixed;pointer-events:none;background:var(--surface-1);border:1px solid var(--grid);border-radius:6px;
 padding:8px 10px;font-size:12px;box-shadow:0 2px 8px rgba(0,0,0,.15);display:none;color:var(--text-primary)}
table{border-collapse:collapse;margin-top:16px;font-size:13px;width:100%}
td,th{border-bottom:1px solid var(--grid);padding:4px 8px;text-align:right} td:first-child,th:first-child{text-align:left}
details{margin-top:12px;color:var(--text-secondary)}
</style></head><body><div class="viz-root">
<h1>Same morning queue every day, with and without the learning tool graph</h1>
<p class="sub">Claude Code + Haiku 5.5, 294 MCP tools, 5 tickets per request across 12 services. Input tokens per day (all prompt tokens, cached or not), mean of <span id="nrep"></span> independent runs; thin lines show the range.</p>
<div class="tiles" id="tiles"></div>
<div class="legend"><span><span class="sw" style="background:var(--series-1)"></span>Without plugin (Claude Code tool search)</span>
<span><span class="sw" style="background:var(--series-2)"></span>With toolgraph plugin</span></div>
<svg id="c" width="100%" viewBox="0 0 860 340" role="img" aria-label="Input tokens per day, with and without the plugin"></svg>
<div id="tip"></div>
<details><summary>Table view</summary><table id="t"></table></details>
</div>
<script>
const D = __DATA__;
const W=860,H=340,L=56,R=10,T=24,B=40, svg=document.getElementById('c'), tip=document.getElementById('tip');
const days=D.days, n=days.length, max=Math.ceil(Math.max(...days.flatMap(d=>[d.plain?.hi||0,d.toolgraph?.hi||0]))*1.08/100000)*100000;
const y=v=>T+(H-T-B)*(1-v/max), TT=T+8, gw=(W-L-R)/n, bw=Math.min(28,gw*0.32);
let s='';
for(let k=0;k<=4;k++){const v=max*k/4, yy=y(v); s+=`<line x1="${L}" x2="${W-R}" y1="${yy}" y2="${yy}" stroke="var(--grid)"/>`+
 `<text x="${L-8}" y="${yy+4}" text-anchor="end">${Math.round(v/1000)}k</text>`;}
const bar=(x,v,col,attrs)=>{const yy=y(v),h=H-B-yy,r=Math.min(4,h);
 return `<path d="M${x},${H-B} V${yy+r} Q${x},${yy} ${x+r},${yy} H${x+bw-r} Q${x+bw},${yy} ${x+bw},${yy+r} V${H-B} Z" fill="${col}" ${attrs}/>`;};
days.forEach((d,i)=>{const cx=L+gw*i+gw/2;
 if(d.plain) s+=bar(cx-bw-1,d.plain.in,'var(--series-1)',`data-i="${i}" data-c="plain"`);
 if(d.toolgraph) s+=bar(cx+1,d.toolgraph.in,'var(--series-2)',`data-i="${i}" data-c="toolgraph"`);
 s+=`<text x="${cx}" y="${H-B+18}" text-anchor="middle">Day ${i+1}</text>`;
 if(d.plain&&d.toolgraph&&i>0){const p=Math.round(100*(d.toolgraph.in-d.plain.in)/d.plain.in);
  s+=`<text x="${cx}" y="${y(Math.max(d.plain.hi,d.toolgraph.hi))-6}" text-anchor="middle" style="fill:var(--text-primary)">${p>0?'+':''}${p}%</text>`;}
 s+=`<rect x="${cx-gw/2}" y="${T}" width="${gw}" height="${H-T-B}" fill="transparent" data-i="${i}" class="hit"/>`;});
days.forEach((d,i)=>{const cx=L+gw*i+gw/2;[[d.plain,cx-bw/2-1],[d.toolgraph,cx+bw/2+1]].forEach(([r,x])=>{if(r&&r.n>1)
 s+=`<line x1="${x}" x2="${x}" y1="${y(r.hi)}" y2="${y(r.lo)}" stroke="var(--text-secondary)" stroke-width="1.5"/>`;});});
svg.innerHTML=s; document.getElementById('nrep').textContent=D.repeats;
const fmt=r=>r?`${(r.in/1000).toFixed(0)}k tokens (range ${(r.lo/1000).toFixed(0)}–${(r.hi/1000).toFixed(0)}k, ${r.n} runs) · ${r.turns} turns · ${r.searches} searches · ${r.done}/5 done`:'–';
svg.querySelectorAll('.hit').forEach(el=>{el.addEventListener('mousemove',e=>{const d=days[+el.dataset.i];
 tip.innerHTML=`<b>Day ${+el.dataset.i+1}</b><br><span class="sw" style="background:var(--series-1)"></span>Without: ${fmt(d.plain)}<br>`+
 `<span class="sw" style="background:var(--series-2)"></span>With: ${fmt(d.toolgraph)}`+(d.toolgraph&&d.toolgraph.sugg?`<br>Graph preloaded ${d.toolgraph.sugg} tools`:'');
 tip.style.display='block';tip.style.left=(e.clientX+14)+'px';tip.style.top=(e.clientY+14)+'px';});
 el.addEventListener('mouseleave',()=>tip.style.display='none');});
document.getElementById('tiles').innerHTML=D.tiles.map(t=>`<div class="tile"><div class="v">${t.v}</div><div class="l">${t.l}</div></div>`).join('');
document.getElementById('t').innerHTML='<tr><th>Day</th><th>Without: tokens</th><th>turns</th><th>searches</th><th>With: tokens</th><th>turns</th><th>searches</th><th>preloaded</th></tr>'+
 days.map((d,i)=>`<tr><td>${i+1}</td><td>${d.plain?d.plain.in.toLocaleString():'–'}</td><td>${d.plain?.turns??'–'}</td><td>${d.plain?.searches??'–'}</td>`+
 `<td>${d.toolgraph?d.toolgraph.in.toLocaleString():'–'}</td><td>${d.toolgraph?.turns??'–'}</td><td>${d.toolgraph?.searches??'–'}</td><td>${d.toolgraph?.sugg??'–'}</td></tr>`).join('');
</script></body></html>"""


def _load_trace(name):
    p = OUT / name / "trace.jsonl"
    return {json.loads(l)["day"]: json.loads(l) for l in open(p)} if p.exists() else {}


def _agg(rs: list[dict]) -> dict:
    m = lambda k: sum(r[k] for r in rs) / len(rs)
    return {"in": round(m("input_tokens")), "lo": min(r["input_tokens"] for r in rs),
            "hi": max(r["input_tokens"] for r in rs), "n": len(rs),
            "turns": round(m("turns"), 1), "searches": round(m("searches"), 1), "calls": round(m("n_calls"), 1),
            "done": round(sum(r["writes"]["done"] for r in rs) / len(rs), 1),
            "sugg": round(sum(len(r["suggested"]) for r in rs) / len(rs)), "cost": m("cost")}


def chart(tags=None):
    tags = tags or sorted({d.name.split("plain")[1] for d in OUT.glob("plain*") if (d / "trace.jsonl").exists()})
    runs = {c: [_load_trace(c + t) for t in tags] for c in ("plain", "toolgraph")}
    n = max(len(r) for rs in runs.values() for r in rs)
    days = []
    for d in range(n):
        e = {}
        for c, rs in runs.items():
            got = [r[d] for r in rs if d in r]
            if got:
                e[c] = _agg(got)
        days.append(e)
    both = [d for d in days[1:] if "plain" in d and "toolgraph" in d]
    tiles = []
    if both:
        p, t = sum(d["plain"]["in"] for d in both), sum(d["toolgraph"]["in"] for d in both)
        pc, tc = sum(d["plain"]["cost"] for d in both), sum(d["toolgraph"]["cost"] for d in both)
        tiles.append({"v": f"{100 * (t - p) / p:+.0f}%", "l": f"input tokens, days 2–{n} (with vs without)"})
        tiles.append({"v": f"{100 * (tc - pc) / pc:+.0f}%", "l": "cost with prompt caching, days 2+"})
        tiles.append({"v": f"{sum(d['plain']['searches'] for d in both) / len(both):.1f} → "
                           f"{sum(d['toolgraph']['searches'] for d in both) / len(both):.1f}",
                      "l": "tool searches per day (avg, days 2+)"})
        tiles.append({"v": f"{sum(d['plain']['done'] for d in both) / len(both):.1f} / {sum(d['toolgraph']['done'] for d in both) / len(both):.1f}",
                      "l": "items done of 5, without / with"})
    out = OUT / "chart.html"
    out.write_text(HTML.replace("__DATA__", json.dumps({"days": days, "tiles": tiles, "repeats": len(tags)})))
    print(out, "repeats:", tags)


# ---------------------------------------------------------------- interactive helpers
def cmd_setup(d: int, broken: str):
    from experiments.sprawl.claude_code import mcp_config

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
    ch = sub.add_parser("chart")
    ch.add_argument("tags", nargs="*")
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
        chart([t if t != "_r1" else "" for t in a.tags] or None)


if __name__ == "__main__":
    sys.exit(main())
