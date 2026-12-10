"""Tables for the live-graph PoC.  uv run python -m sprawl.stream_report plain toolgraph"""

from __future__ import annotations

import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "runs" / "live"


def load(name):
    return sorted((json.loads(l) for l in open(OUT / name / "trace.jsonl")), key=lambda r: r["idx"])


def avg(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0.0


def summary(rows):
    return {"n": len(rows), "success": avg(r["success"] for r in rows), "user_up": avg(r["user_verdict"] == "up" for r in rows),
            "in_k": avg(r["input_tokens"] for r in rows) / 1000, "out": avg(r["output_tokens"] for r in rows),
            "cost": avg(r["cost"] or 0 for r in rows), "turns": avg(r["turns"] or 0 for r in rows),
            "searches": avg(r["searches"] for r in rows), "calls": avg(r["n_calls"] for r in rows),
            "errors": avg(r["n_errors"] for r in rows), "secs": avg(r["duration_s"] for r in rows)}


def fmt(s):
    return (f"{s['success']:.0%} | {s['user_up']:.0%} | {s['in_k']:.1f}k | {s['out']:.0f} | ${s['cost']:.4f} | "
            f"{s['turns']:.1f} | {s['searches']:.2f} | {s['calls']:.1f} | {s['errors']:.2f} | {s['secs']:.0f}s")


HDR = ("| Success | User 👍 | Input tokens | Output tokens | Cost | Turns | Tool searches | Tool calls | Errors | Time |\n"
       "|---|---|---|---|---|---|---|---|---|---|")


def main():
    names = sys.argv[1:] or ["plain", "toolgraph"]
    data = {n: load(n) for n in names}
    print("## Overall (per job)\n")
    print("| Stream " + HDR.replace("\n", "\n|---"))
    for n, rows in data.items():
        print(f"| {n} | {fmt(summary(rows))} |")
    print("\n## Jobs 1-2 of each kind vs the rest\n")
    print("| Stream | Repeats " + HDR.replace("\n", "\n|---|---"))
    for n, rows in data.items():
        for lab, sel in (("1st-2nd", lambda r: r["rep"] < 2), ("3rd-10th", lambda r: r["rep"] >= 2)):
            print(f"| {n} | {lab} | {fmt(summary([r for r in rows if sel(r)]))} |")
    print("\n## Per job (input tokens k / tool searches / success)\n")
    print("| # | Kind | Rep | " + " | ".join(names) + " | toolgraph suggested (match) |")
    print("|---|---|---|" + "---|" * len(names) + "---|")
    by = {n: {r["idx"]: r for r in rows} for n, rows in data.items()}
    for idx in sorted(by[names[0]]):
        r0 = by[names[0]][idx]
        cells = []
        for n in names:
            r = by[n].get(idx)
            cells.append(f"{r['input_tokens']/1000:.0f}k / {r['searches']} / {'✓' if r['success'] else '✗'}" if r else "-")
        tg = by.get("toolgraph", {}).get(idx) or next((by[n][idx] for n in names if by[n].get(idx, {}).get("suggested")), None)
        sug = f"{len(tg['suggested'])} tools ({tg['matches'][0]:.2f})" if tg and tg["suggested"] else "none"
        print(f"| {idx} | {r0['template'].split('_')[0]} | {r0['rep'] + 1} | " + " | ".join(cells) + f" | {sug} |")
    print("\n## Does the pretend user's 👍/👎 match the database checker?\n")
    for n, rows in data.items():
        agree = sum((r["user_verdict"] == "up") == r["success"] for r in rows)
        fp = sum(r["user_verdict"] == "up" and not r["success"] for r in rows)
        fn = sum(r["user_verdict"] != "up" and r["success"] for r in rows)
        print(f"- {n}: agrees on {agree}/{len(rows)}; 👍 on a failed job {fp}; 👎 on a successful job {fn}")
    for n, rows in data.items():
        bad = [r for r in rows if not r["success"]]
        if bad:
            print(f"\nFailures in {n}:")
            for r in bad:
                print(f"- job {r['idx']} ({r['template']}): {r['fails'][:2]}")


if __name__ == "__main__":
    main()
