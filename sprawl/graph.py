"""Relate tool graph for MCP sprawl bench + router.

  (:Service {name})   (:Tool {name, service, description, emb})-[:IN_SERVICE]->(:Service)
  (:Run {run_id, task, template, text, emb})-[:USED {n}]->(:Tool)     successful train runs
  (:Tool)-[:FOLLOWED_BY {n}]->(:Tool)
  vector indexes on Run.emb (the instruction) and Tool.emb (name + description)

Router (fixed per run, decided on the instruction):
  text  : k tools closest to the instruction by description
  graph : m nearest past successful runs -> tools they used (similarity-weighted) -> one
          FOLLOWED_BY hop -> top k; back-filled with text matches if the graph is thin
  find_tools(need): text match on the need + FOLLOWED_BY successors of the last tool called
"""

from __future__ import annotations

import json
import shutil
import threading
from collections import Counter, defaultdict
from pathlib import Path
from typing import Optional

from tgraph.graph import DIMS, embed


def tool_text(t: dict) -> str:
    return f"{t['name'].replace('_', ' ')}: {t['description']}"


def build(runs: list[dict], tools: list[dict], out: Path) -> dict:
    """runs: trace rows (successful ones are used) with 'instruction' and 'tool_calls'."""
    import relate

    if out.exists():
        shutil.rmtree(out) if out.is_dir() else out.unlink()
    out.parent.mkdir(parents=True, exist_ok=True)
    conn = relate.connect(str(out))
    conn.autocommit = False
    ok = [r for r in runs if r["success"]]
    services = sorted({t["service"] for t in tools})
    conn.execute("UNWIND $s AS s CREATE (:Service {name: s})", {"s": services})
    temb = embed([tool_text(t) for t in tools])
    conn.execute("UNWIND $ts AS t MATCH (s:Service {name: t.service}) "
                 "CREATE (:Tool {name: t.name, service: t.service, description: t.description, emb: t.emb})"
                 "-[:IN_SERVICE]->(s)",
                 {"ts": [{"name": t["name"], "service": t["service"], "description": t["description"], "emb": e}
                         for t, e in zip(tools, temb)]})
    remb = embed([r["instruction"] for r in ok]) if ok else []
    conn.execute("UNWIND $rs AS r CREATE (:Run {run_id: r.run_id, task: r.task, template: r.template, "
                 "text: r.text, emb: r.emb})",
                 {"rs": [{"run_id": r["run_id"], "task": r["task_id"], "template": r["template"],
                          "text": r["instruction"], "emb": e} for r, e in zip(ok, remb)]})
    used, follows = [], Counter()
    for r in ok:
        seq = [c["tool"] for c in r["tool_calls"] if c["visible"] and c["tool"] != "find_tools"]
        for a, b in zip(seq, seq[1:]):
            follows[(a, b)] += 1
        used += [{"run_id": r["run_id"], "tool": t, "n": n} for t, n in Counter(seq).items()]
    conn.execute("UNWIND $us AS u MATCH (r:Run {run_id: u.run_id}), (t:Tool {name: u.tool}) "
                 "CREATE (r)-[:USED {n: u.n}]->(t)", {"us": used})
    conn.execute("UNWIND $fs AS f MATCH (a:Tool {name: f.a}), (b:Tool {name: f.b}) "
                 "CREATE (a)-[:FOLLOWED_BY {n: f.n}]->(b)",
                 {"fs": [{"a": a, "b": b, "n": n} for (a, b), n in follows.items()]})
    for label in ("Run", "Tool"):
        conn.execute(f"CREATE VECTOR INDEX {label.lower()}_emb FOR (x:{label}) ON (x.emb) OPTIONS "
                     f"{{indexConfig: {{`vector.dimensions`: {DIMS}, `vector.similarity_function`: 'cosine'}}}}")
    conn.commit()
    stats = {k: conn.execute(q).single()["n"] for k, q in {
        "services": "MATCH (s:Service) RETURN count(s) AS n", "tools": "MATCH (t:Tool) RETURN count(t) AS n",
        "runs": "MATCH (r:Run) RETURN count(r) AS n", "used": "MATCH ()-[e:USED]->() RETURN count(e) AS n",
        "followed_by": "MATCH ()-[e:FOLLOWED_BY]->() RETURN count(e) AS n"}.items()}
    conn.close()
    return stats


class Router:
    def __init__(self, path: Path, k: int = 10, m: int = 5, hop_weight: float = 0.5):
        self.path, self.k, self.m, self.hop_weight = str(path), k, m, hop_weight
        self._local = threading.local()
        self.n_tools = self.q("MATCH (t:Tool) RETURN count(t) AS n")[0]["n"]

    def q(self, cypher, params=None):
        conn = getattr(self._local, "conn", None)
        if conn is None:
            import relate
            conn = self._local.conn = relate.connect(self.path, read_only=True)
        return [r.data() for r in conn.execute(cypher, params or {})]

    def text_scores(self, text: str, emb=None) -> list[tuple[str, float]]:
        emb = emb or embed([text])[0]
        return [(r["name"], r["score"]) for r in self.q(
            "CALL db.index.vector.queryNodes('tool_emb', $n, $v) YIELD node, score "
            "RETURN node.name AS name, score", {"n": self.n_tools, "v": emb})]

    def shortlist_text(self, text: str, k: Optional[int] = None) -> list[str]:
        return [n for n, _ in self.text_scores(text)][: k or self.k]

    def graph_scores(self, text: str, emb=None, exclude_task: Optional[str] = None) -> dict:
        emb = emb or embed([text])[0]
        runs = self.q("CALL db.index.vector.queryNodes('run_emb', $n, $v) YIELD node, score "
                      "RETURN node.run_id AS run_id, node.task AS task, score", {"n": self.m + 20, "v": emb})
        runs = [r for r in runs if r["task"] != exclude_task][: self.m]
        if not runs:
            return {}
        rows = self.q("UNWIND $rs AS r MATCH (:Run {run_id: r.run_id})-[:USED]->(t:Tool) "
                      "RETURN t.name AS tool, sum(r.score) AS s",
                      {"rs": [{"run_id": r["run_id"], "score": r["score"]} for r in runs]})
        tot = sum(r["s"] for r in rows) or 1.0
        score = defaultdict(float, {r["tool"]: r["s"] / tot for r in rows})
        hop = self.q("UNWIND $ts AS t MATCH (a:Tool {name: t.name})-[f:FOLLOWED_BY]->(b:Tool) "
                     "WHERE a.name <> b.name RETURN a.name AS a, b.name AS b, f.n AS n, t.s AS s",
                     {"ts": [{"name": n, "s": s} for n, s in score.items()]})
        out_n = Counter()
        for h in hop:
            out_n[h["a"]] += h["n"]
        for h in hop:
            score[h["b"]] += self.hop_weight * h["s"] * h["n"] / out_n[h["a"]]
        return dict(score)

    def shortlist_graph(self, text: str, k: Optional[int] = None, exclude_task: Optional[str] = None) -> list[str]:
        k = k or self.k
        emb = embed([text])[0]
        score = self.graph_scores(text, emb=emb, exclude_task=exclude_task)
        ranked = sorted(score, key=lambda t: -score[t])[:k]
        for n, _ in self.text_scores(text, emb=emb):
            if len(ranked) >= k:
                break
            if n not in ranked:
                ranked.append(n)
        return ranked

    def find_tools(self, need: str, last_tool: Optional[str], exclude: set, n: int = 5,
                   use_graph: bool = True) -> list[str]:
        score = defaultdict(float)
        for name, s in self.text_scores(need):
            score[name] += s
        if use_graph and last_tool:
            for h in self.q("MATCH (a:Tool {name: $a})-[f:FOLLOWED_BY]->(b:Tool) RETURN b.name AS b, f.n AS n",
                            {"a": last_tool}):
                score[h["b"]] += 0.1 * h["n"] ** 0.5
        return [t for t in sorted(score, key=lambda t: -score[t]) if t not in exclude][:n]
