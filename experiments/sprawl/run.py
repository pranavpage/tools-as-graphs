"""MCP sprawl bench runner.

Conditions (what the agent sees; same handbook and instruction everywhere):
  all         all 294 tools
  right       only the tools the reference solution uses
  text        top-k tools by text similarity to the instruction
  text_find   text top-k + find_tools(need)  [text search only]
  graph       top-k from the Relate graph of past successful runs
  graph_find  graph top-k + find_tools(need) [text + graph successors]
  search      Anthropic's built-in tool search (BM25) over all 294 tools with defer_loading
              (Anthropic SDK directly; Claude models only)

  uv run python -m experiments.sprawl.run --split train --conditions all --attempts 2 --out runs/sprawl
  uv run python -m experiments.sprawl.run --split test --conditions all right text text_find graph graph_find --out runs/sprawl
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import tempfile
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from experiments.sprawl.engine import Engine, openai_schema
from experiments.sprawl.tasks import TEMPLATES_BY_NAME, build_tasks, check, reference_tools, snapshot
from experiments.sprawl.tools import HANDBOOK, all_tools
from experiments.sprawl.world import WORLD

ROOT = Path(__file__).resolve().parents[2]
MAX_STEPS = 25
SYSTEM = ("You are Acme Outdoor's operations agent. Complete the request using the tools. Nobody will answer "
          "questions, so act on your own judgement. When you are done, reply with a short summary.\n\n" + HANDBOOK)
FIND_NOTE = ("\nYour tool list is a subset of the company's ~300 tools, picked for this request. If you need a "
             "capability you don't see, call find_tools to add it.")
FIND_SCHEMA = {"type": "function", "function": {
    "name": "find_tools",
    "description": "Search the company's full tool catalog for tools you don't currently have. The tools it "
                   "returns are added to your toolset.",
    "parameters": {"type": "object", "properties": {
        "need": {"type": "string", "description": "What you need to do, e.g. 'refund a card payment'"}},
        "required": ["need"]}}}
PRICES = {  # $ per M tokens: in, out, cache_read multiplier, cache_write multiplier, long-context threshold
    "anthropic/claude-haiku-5-5": (0.10, 0.50, 0.1, 1.25, 100_000),
    "openrouter/deepseek/deepseek-v4.1-flash-1017": (0.02, 0.20, 0.05, 1.0, None),
}


def price(model, p, o, cw, cr):
    pin, pout, rd, wr, lc = PRICES.get(model, (0, 0, 1, 1, None))
    if lc and p > lc:
        pin, pout = pin * 5, pout * 5
    return ((p - cw - cr) * pin + cw * pin * wr + cr * pin * rd + o * pout) / 1e6


class Agent:
    def __init__(self, model, condition, tools, router, task, ref_tools, k):
        self.model, self.condition, self.task = model, condition, task
        self.by_name = {t["name"]: t for t in tools}
        self.router = router
        if condition == "all":
            vis = [t["name"] for t in tools]
        elif condition == "right":
            vis = sorted(set(ref_tools))
        elif condition.startswith("text"):
            vis = router.shortlist_text(task.instruction, k)
        else:
            vis = router.shortlist_graph(task.instruction, k)
        self.initial = list(vis)
        self.visible = list(vis)
        self.find = condition.endswith("_find")
        self.last_tool = None

    def schemas(self):
        s = [openai_schema(self.by_name[n]) for n in self.visible]
        return s + ([FIND_SCHEMA] if self.find else [])

    def find_tools(self, need):
        found = self.router.find_tools(need, self.last_tool, set(self.visible),
                                       use_graph=self.condition == "graph_find")
        self.visible += found
        return json.dumps([{"name": n, "description": self.by_name[n]["description"]} for n in found])


def _search_loop(model, task, tools, eng, cache):
    """Anthropic tool search: every tool deferred, Claude discovers them with BM25 search."""
    import anthropic

    client = anthropic.Anthropic()
    api_tools = [{"type": "tool_search_tool_bm25_20251119", "name": "tool_search_tool_bm25"}] + [
        {"name": t["name"], "description": t["description"],
         "input_schema": openai_schema(t)["function"]["parameters"], "defer_loading": True} for t in tools]
    by_name = {t["name"]: t for t in tools}
    msgs = [{"role": "user", "content": task.instruction}]
    calls, usage, final, discovered = [], [], None, []
    kw = {"cache_control": {"type": "ephemeral"}} if cache else {}
    for step in range(MAX_STEPS):
        for tr in range(4):
            try:
                r = client.messages.create(model=model.split("/")[-1], max_tokens=4096, system=SYSTEM,
                                           tools=api_tools, messages=msgs, **kw)
                break
            except (anthropic.RateLimitError, anthropic.APIConnectionError, anthropic.InternalServerError):
                if tr == 3:
                    raise
                time.sleep(5 * (tr + 1))
        u = r.usage
        cr, cw = u.cache_read_input_tokens or 0, u.cache_creation_input_tokens or 0
        usage.append({"p": u.input_tokens + cr + cw, "o": u.output_tokens, "cr": cr, "cw": cw,
                      "n_tools": len(discovered)})
        msgs.append({"role": "assistant", "content": r.content})
        for b in r.content:
            d = b.model_dump()
            if b.type == "server_tool_use":
                calls.append({"step": step, "tool": "tool_search", "args": d.get("input"), "visible": True,
                              "ok": True, "service": None})
            elif b.type == "tool_search_tool_result":
                refs = (d.get("content") or {}).get("tool_references") or []
                found = [x.get("tool_name") for x in refs if x.get("tool_name")]
                discovered += [n for n in found if n not in discovered]
                if calls and calls[-1]["tool"] == "tool_search":
                    calls[-1]["added"] = found
        if r.stop_reason == "pause_turn":
            continue
        uses = [b for b in r.content if b.type == "tool_use"]
        if not uses:
            final = "".join(b.text for b in r.content if b.type == "text")
            break
        results = []
        for b in uses:
            out, err = eng.call(b.name, dict(b.input))
            calls.append({"step": step, "tool": b.name, "args": dict(b.input), "visible": b.name in discovered,
                          "ok": not err, "service": by_name.get(b.name, {}).get("service")})
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": out[:4000], "is_error": err})
        msgs.append({"role": "user", "content": results})
    return calls, usage, final, discovered, msgs


def run_one(model, condition, task, attempt, tools, router, ref_tools, k, out_dir, cache):
    import litellm

    if condition == "search":
        return _run_search(model, task, attempt, tools, ref_tools, out_dir, cache)

    t0 = time.time()
    with tempfile.TemporaryDirectory() as td:
        db = Path(td) / "w.sqlite"
        shutil.copy(WORLD, db)
        conn = sqlite3.connect(db, check_same_thread=False)
        TEMPLATES_BY_NAME[task.template].setup(conn, task.inst)
        conn.commit()
        before = snapshot(conn)
        eng = Engine(conn, tools)
        agent = Agent(model, condition, tools, router, task, ref_tools, k)
        system = SYSTEM + (FIND_NOTE if agent.find else "")
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": task.instruction}]
        calls, usage, final = [], [], None
        extra = {}
        if cache and model.startswith("anthropic/"):
            extra["cache_control_injection_points"] = [{"location": "message", "role": "system"}]
        for step in range(MAX_STEPS):
            r = None
            for tr in range(4):
                try:
                    r = litellm.completion(model=model, messages=msgs, tools=agent.schemas(),
                                           max_tokens=4096, **extra)
                    break
                except Exception:  # noqa: BLE001
                    if tr == 3:
                        raise
                    time.sleep(5 * (tr + 1))
            u = r.usage
            det = getattr(u, "prompt_tokens_details", None)
            cr = (getattr(u, "cache_read_input_tokens", None) or (getattr(det, "cached_tokens", 0) if det else 0) or 0)
            cw = getattr(u, "cache_creation_input_tokens", None) or 0
            usage.append({"p": u.prompt_tokens, "o": u.completion_tokens, "cr": cr, "cw": cw,
                          "n_tools": len(agent.schemas())})
            m = r.choices[0].message
            tcs = m.tool_calls or []
            msgs.append({"role": "assistant", "content": m.content,
                         "tool_calls": [{"id": tc.id, "type": "function",
                                         "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                                        for tc in tcs] or None})
            if not tcs:
                final = m.content
                break
            for tc in tcs:
                name = tc.function.name
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                rec = {"step": step, "tool": name, "args": args, "visible": True}
                if name == "find_tools" and agent.find:
                    out, err = agent.find_tools(str(args.get("need", ""))), False
                    rec["added"] = json.loads(out)
                elif name not in agent.visible:
                    out, err = json.dumps({"error": f"Tool '{name}' not found"}), True
                    rec["visible"] = False
                else:
                    out, err = eng.call(name, args)
                    agent.last_tool = name
                rec.update({"ok": not err, "service": agent.by_name.get(name, {}).get("service")})
                calls.append(rec)
                msgs.append({"role": "tool", "tool_call_id": tc.id, "content": out[:4000]})
        ok, fails, d = check(task, before, conn)
        conn.close()
    return _row(model, condition, task, attempt, ok, fails, d, usage, final, calls, agent.initial,
                agent.visible, ref_tools, t0, out_dir, msgs)


def _run_search(model, task, attempt, tools, ref_tools, out_dir, cache):
    t0 = time.time()
    with tempfile.TemporaryDirectory() as td:
        db = Path(td) / "w.sqlite"
        shutil.copy(WORLD, db)
        conn = sqlite3.connect(db, check_same_thread=False)
        TEMPLATES_BY_NAME[task.template].setup(conn, task.inst)
        conn.commit()
        before = snapshot(conn)
        calls, usage, final, discovered, msgs = _search_loop(model, task, tools, Engine(conn, tools), cache)
        ok, fails, d = check(task, before, conn)
        conn.close()
    return _row(model, "search", task, attempt, ok, fails, d, usage, final, calls, [], discovered,
                ref_tools, t0, out_dir, msgs)


def _row(model, condition, task, attempt, ok, fails, d, usage, final, calls, initial, final_tools,
         ref_tools, t0, out_dir, msgs):
    row = {
        "run_id": f"{condition}:{task.id}:{attempt}:{model.split('/')[-1]}", "model": model,
        "condition": condition, "task_id": task.id, "template": task.template, "split": task.split,
        "attempt": attempt, "instruction": task.instruction, "success": ok, "fails": fails, "writes": d,
        "steps": len(usage), "finished": final is not None, "tool_calls": calls,
        "initial_tools": initial, "final_tools": final_tools, "ref_tools": ref_tools,
        "input_tokens": sum(x["p"] for x in usage), "output_tokens": sum(x["o"] for x in usage),
        "cache_read": sum(x["cr"] for x in usage), "cache_write": sum(x["cw"] for x in usage),
        "max_prompt": max([x["p"] for x in usage] or [0]),
        "cost": round(sum(price(model, x["p"], x["o"], x["cw"], x["cr"]) for x in usage), 6),
        "cost_uncached": round(sum(price(model, x["p"], x["o"], 0, 0) for x in usage), 6),
        "duration_s": round(time.time() - t0, 1), "final": final,
    }
    raw = out_dir / "raw" / f"{row['run_id'].replace(':', '__')}.json"
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text(json.dumps({**row, "messages": msgs}, default=lambda o: o.model_dump() if hasattr(o, "model_dump") else str(o), indent=1))
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["train", "test"], required=True)
    ap.add_argument("--conditions", nargs="+", required=True)
    ap.add_argument("--attempts", type=int, default=2)
    ap.add_argument("--model", default="anthropic/claude-haiku-5-5")
    ap.add_argument("--out", default=str(ROOT / "runs" / "sprawl"))
    ap.add_argument("--graph", default=None, help="default <out>/graph.rl")
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--no-cache", action="store_true")
    args = ap.parse_args()

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    tools = all_tools()
    tasks = [t for t in build_tasks(sqlite3.connect(WORLD)) if t.split == args.split]
    if args.limit:
        tasks = tasks[: args.limit]
    refs = {t.id: reference_tools(t, WORLD) for t in tasks}
    router = None
    if any(c not in ("all", "right", "search") for c in args.conditions):
        from experiments.sprawl.graph import Router
        router = Router(Path(args.graph) if args.graph else out / "graph.rl", k=args.k)
    traces = out / "traces.jsonl"
    done = set()
    if traces.exists():
        done = {json.loads(l)["run_id"] for l in open(traces)}
    jobs = [(c, t, a) for c in args.conditions for t in tasks for a in range(args.attempts)
            if f"{c}:{t.id}:{a}:{args.model.split('/')[-1]}" not in done]
    print(f"{len(jobs)} runs ({len(done)} already done)", flush=True)
    lock = threading.Lock()
    n_ok = n = 0
    with ThreadPoolExecutor(args.workers) as ex:
        futs = {ex.submit(run_one, args.model, c, t, a, tools, router, refs[t.id], args.k, out,
                          not args.no_cache): (c, t.id, a) for c, t, a in jobs}
        for f in as_completed(futs):
            try:
                row = f.result()
            except Exception:  # noqa: BLE001
                print("FAILED", futs[f], traceback.format_exc()[-500:], flush=True)
                continue
            with lock:
                with open(traces, "a") as fh:
                    fh.write(json.dumps(row, default=str) + "\n")
            n += 1
            n_ok += row["success"]
            print(f"[{n}/{len(jobs)}] {row['run_id']} ok={row['success']} steps={row['steps']} "
                  f"${row['cost']:.4f} {'' if row['success'] else row['fails'][:2]}", flush=True)
    print(f"done: {n_ok}/{n} succeeded", flush=True)


if __name__ == "__main__":
    main()
