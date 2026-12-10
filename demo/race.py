"""Live race in the terminal: the same task, two agents in parallel, without and with toolgraph memory.

Both are the real-API agent from experiments/realapis (Haiku 5.5, 363 tools behind Anthropic's tool search).
Every number on screen is the real API usage of that run.

  uv run python -m demo.race                      # release check; memory = what the benchmark learned
  uv run python -m demo.race --task research      # or: trip
  uv run python -m demo.race --fresh              # start memory empty and teach it one similar job first, on screen
"""

from __future__ import annotations

import argparse
import shutil
import threading
import time
from pathlib import Path

from rich.align import Align
from rich.console import Console, Group
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from experiments.realapis.bench import run_job

ROOT = Path(__file__).resolve().parent.parent
LEARNED = ROOT / "runs" / "real" / "search_mem_v2" / "graph.rl"
STATE = ROOT / "demo" / "state" / "race"

TASKS = {
    "release": ("release_watch",
                "Hey, before our upgrade run: what are the latest versions of flask on PyPI and vue on npm, and when was each "
                "published? Also last week's npm download count for vue, and any known vulnerabilities in those latest versions.",
                "Release check for httpx (PyPI) and react (npm): latest version of each and its publish date, last week's npm "
                "downloads for react, and any known vulnerabilities in those latest versions."),
    "research": ("research_brief",
                 "Quick brief before reading group on speculative decoding: the 5 newest arXiv papers on it, Hacker News stories "
                 "about it from the past week, the most-starred GitHub repo for it, and a short Wikipedia summary of "
                 "'Speculative decoding'.",
                 "Research brief on vector databases: the 5 newest arXiv papers on it, Hacker News stories about it from the past "
                 "week, the most-starred GitHub repository for it, and a short Wikipedia summary of 'Vector database'."),
    "trip": ("trip_check",
             "Pre-trip check for Prague, Czechia, Dec 14 to 18: daily weather forecast for those dates, any public holidays in "
             "Czechia during the trip, 400 USD converted to CZK at today's rate, and the air quality forecast for Prague.",
             "Pre-trip check for Lisbon, Portugal, from 2026-12-14 to 2026-12-18: the daily weather forecast for those dates, "
             "any public holidays in Portugal during the trip, 500 USD converted to EUR at today's rate, and the air quality "
             "forecast for Lisbon."),
}


class Lane:
    def __init__(self, title, color):
        self.title, self.color = title, color
        self.tokens = self.shown = 0
        self.steps = self.searches = self.loaded = self.calls = 0
        self.log: list[Text] = []
        self.pending: list[str] = []
        self.t0 = self.t1 = None
        self.done = self.success = False
        self.lock = threading.Lock()

    def on_event(self, kind, d):
        with self.lock:
            if kind == "suggest":
                if d["tools"]:
                    self.add(f"🧠 matched a past job ({d['match']:.2f}): preloaded {len(d['tools'])} tools", "bold " + self.color)
                    self.loaded = len(d["tools"])
                elif self.title.startswith("with"):
                    self.add("🧠 nothing similar yet: searching as usual", "dim")
                else:
                    self.add("tools hidden behind search", "dim")
            elif kind == "search":
                self.pending.append(d["query"])
            elif kind == "found":
                q = self.pending.pop(0) if self.pending else ""
                self.add(f"🔎 “{q[:30]}” → +{len(d['tools'])} tools", "yellow")
            elif kind == "usage":
                self.tokens, self.steps, self.searches, self.loaded = d["tokens"], d["steps"], d["searches"], d["loaded"]
            elif kind == "call":
                args = ", ".join(f"{v}" for v in list(d["args"].values())[:2])
                self.calls += 1
                self.add(f"{'✓' if d['ok'] else '✗'} {d['tool']}({args[:34]})", "green" if d["ok"] else "red")
            elif kind == "done":
                self.done, self.success, self.t1 = True, d["success"], time.time()
                self.add("✅ done: every part answered" if d["success"] else "⚠ done: some part missing", "bold")

    def add(self, msg, style=""):
        self.log.append(Text(msg, style=style, no_wrap=True, overflow="ellipsis"))
        self.log = self.log[-9:]

    def tick(self):
        with self.lock:
            gap = self.tokens - self.shown
            self.shown = self.tokens if abs(gap) < 50 else self.shown + int(gap * 0.18)

    def render(self, scale):
        with self.lock:
            el = ((self.t1 or time.time()) - self.t0) if self.t0 else 0
            bar_w = 30
            filled = int(bar_w * min(1, self.shown / scale)) if scale else 0
            head = Table.grid(padding=(0, 1))
            head.add_column(justify="left"); head.add_column(justify="right")
            head.add_row(Text("input tokens", style="dim"), Text(f"{self.shown:,}", style=f"bold {self.color}"))
            bar = Text("█" * filled + "░" * (bar_w - filled), style=self.color)
            stats = Text.assemble(("searches ", "dim"), (f"{self.searches}", "bold"), ("   tools loaded ", "dim"),
                                  (f"{self.loaded}", "bold"), ("   calls ", "dim"), (f"{self.calls}", "bold"),
                                  (f"   {el:4.1f}s", "dim"), no_wrap=True, overflow="ellipsis")
            body = Group(head, bar, Text(""), stats, Text(""), *self.log)
            return Panel(body, title=f"[bold]{self.title}[/]", border_style=self.color, padding=(1, 2), height=20)


def race(kind, request, mem_graph: Path, svg: Path | None = None):
    console = Console()
    left, right = Lane("without memory", "bright_blue"), Lane("with toolgraph memory", "dark_orange")
    job = {"idx": 0, "kind": kind, "rep": 1, "request": request}
    out = {}

    def go(lane, cond, graph):
        lane.t0 = time.time()
        out[cond] = run_job(job, cond, graph, on_event=lane.on_event, feedback=False)

    def view():
        scale = max(left.tokens, right.tokens, 8000) * 1.05
        lay = Layout()
        lay.split_column(Layout(name="h", size=5), Layout(name="b"), Layout(name="f", size=3))
        lay["h"].update(Panel(Text.assemble(("Same task, two agents, live.  ", "bold"),
                                            ("Claude Haiku 5.5 · 363 tools behind tool search\n", "dim"),
                                            (request[:150] + ("…" if len(request) > 150 else ""), "italic")), border_style="dim"))
        lay["b"].split_row(Layout(left.render(scale)), Layout(right.render(scale)))
        if left.done and right.done and left.tokens:
            saved = 100 * (left.tokens - right.tokens) / left.tokens
            msg = Text.assemble(("Memory used ", ""), (f"{saved:.0f}% fewer input tokens", "bold dark_orange"),
                                (f"   ({left.tokens:,} → {right.tokens:,})   searches {left.searches} → {right.searches}", "dim"))
        else:
            msg = Text("running…", style="dim")
        lay["f"].update(Align.center(msg, vertical="middle"))
        return lay

    threads = [threading.Thread(target=go, args=(left, "search", None), daemon=True),
               threading.Thread(target=go, args=(right, "search_mem", mem_graph), daemon=True)]
    with Live(view(), console=console, refresh_per_second=12, screen=False) as live:
        for t in threads:
            t.start()
        while any(t.is_alive() for t in threads) or left.shown != left.tokens or right.shown != right.tokens:
            left.tick(); right.tick()
            live.update(view())
            time.sleep(1 / 12)
        live.update(view())
    if svg:  # save the final frame as a terminal screenshot
        rec = Console(record=True, width=118, height=31, file=open("/dev/null", "w"))
        rec.print(view())
        svg.write_text(rec.export_svg(title="uv run python -m demo.race"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", choices=list(TASKS), default="release")
    ap.add_argument("--request", help="your own wording for the task")
    ap.add_argument("--fresh", action="store_true", help="start memory empty and teach it one similar job first")
    ap.add_argument("--svg", type=Path, help="also save the final frame as an SVG screenshot")
    a = ap.parse_args()
    kind, request, teach = TASKS[a.task]
    request = a.request or request
    console = Console()
    if STATE.exists():
        shutil.rmtree(STATE)
    STATE.mkdir(parents=True)
    graph = STATE / "graph.rl"
    if a.fresh:
        console.print(Panel(Text.assemble(("Teaching memory with one earlier job…\n", "bold dark_orange"), (teach, "italic dim")),
                            border_style="dark_orange"))
        r = run_job({"idx": 0, "kind": kind, "rep": 0, "request": teach}, "search_mem", graph, feedback=False)
        console.print(f"[dim]learned: {r['n_calls']} tool calls, {r['input_tokens']:,} tokens[/]\n")
    else:
        (shutil.copytree if LEARNED.is_dir() else shutil.copy)(LEARNED, graph)
    race(kind, request, graph, a.svg)


if __name__ == "__main__":
    main()
