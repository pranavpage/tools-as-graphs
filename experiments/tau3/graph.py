"""Tool graph in Relate, built from successful past runs, plus the shortlist router.

Graph (one .rl file):
  (:Tool {name, domain, real_name, description, emb, starts})   name = "<domain>_<tool>"
  (:Domain {name})                 (:Tool)-[:IN_DOMAIN]->(:Domain)
  (:Run {run_id, task, domain, condition, text, emb})   one per *successful* run;
                                   text = the user's first message
  (:Run)-[:USED {n}]->(:Tool)      how many times the run called the tool
  (:Tool)-[:FOLLOWED_BY {n}]->(:Tool)   consecutive calls, summed over runs
  vector indexes on Run.emb and Tool.emb (cosine, bge-small-en-v1.5, 384 dims)

Router (per task, fixed for the whole run, decided on the user's first message):
  text  : the k tools whose descriptions are closest to the message.
  graph : the m most similar past successful runs -> tools they used, weighted
          by similarity -> one FOLLOWED_BY hop -> top k.
Both add the transfer tool of the domain they lean towards (the agent's only
self-ending action).

  uv run python -m experiments.tau3.graph build --traces runs/v0.1/traces.jsonl [--traces ...] --out runs/v0.2/graph.rl
"""

from __future__ import annotations

import argparse
import json
import threading
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable, Optional

ROOT = Path(__file__).resolve().parents[2]
EMBED_MODEL = "BAAI/bge-small-en-v1.5"
DIMS = 384
DOMAINS = ["airline", "retail", "telecom"]

_embedder = None
_embed_lock = threading.Lock()


def embed(texts: list[str]) -> list[list[float]]:
    global _embedder
    with _embed_lock:
        if _embedder is None:
            from fastembed import TextEmbedding
            _embedder = TextEmbedding(EMBED_MODEL)
        return [list(map(float, v)) for v in _embedder.embed(texts)]


def all_tools() -> list[dict]:
    """The merged 43-tool pool with prefixed names and descriptions."""
    from experiments.tau3.agent import DOMAIN_ENVS

    out = []
    for d in DOMAINS:
        for t in DOMAIN_ENVS[d]().get_tools():
            desc = t.openai_schema["function"]["description"]
            out.append({"name": f"{d}_{t.name}", "domain": d, "real_name": t.name,
                        "description": desc})
    return out


def first_user_message(sim: dict) -> str:
    for m in sim["messages"]:
        if m["role"] == "user" and m.get("content"):
            return m["content"]
    return ""


# ---------------------------------------------------------------------- build
def build(trace_files: Iterable[Path], out: Path, conditions=("A", "B"),
          exclude_tasks: Optional[set[str]] = None, toolbox: Optional[list[dict]] = None) -> dict:
    import relate

    exclude_tasks = exclude_tasks or set()
    rows = [json.loads(l) for f in trace_files for l in open(f)]
    rows = [r for r in rows if r["condition"] in conditions and (r["reward"] or 0) >= 1
            and f"{r['domain']}/{r['task_id']}" not in exclude_tasks]
    # first user message per run, from tau's raw results
    texts = {}
    for f in {r.get("scored_file") or r["raw_file"] for r in rows}:
        for sim in json.loads((ROOT / f).read_text())["simulations"]:
            texts[sim["id"]] = first_user_message(sim)

    tools = all_tools()
    extra_domains = []
    if toolbox:  # v0.3: synthetic tools become Tool nodes too (no usage edges)
        for x in toolbox:
            if x["kind"] == "real":
                continue
            tools.append({"name": x["name"], "domain": x["domain"],
                          "real_name": x["name"].split("_", 1)[1] if x["domain"] in DOMAINS
                          else x["name"][len(x["domain"]) + 1:],
                          "description": x["description"]})
        extra_domains = sorted({x["domain"] for x in toolbox} - set(DOMAINS))
    if out.exists():
        import shutil
        shutil.rmtree(out) if out.is_dir() else out.unlink()
    out.parent.mkdir(parents=True, exist_ok=True)
    conn = relate.connect(str(out))
    conn.autocommit = False

    starts = Counter()
    used = []
    follows = Counter()
    for r in rows:
        seq = [f"{c['tool_domain']}_{c['tool']}" for c in r["tool_calls"] if not c["unknown_tool"]]
        if seq:
            starts[seq[0]] += 1
        for a, b in zip(seq, seq[1:]):
            follows[(a, b)] += 1
        for name, n in Counter(seq).items():
            used.append({"run_id": r["run_id"], "tool": name, "n": n})

    temb = embed([f"{t['real_name'].replace('_', ' ')}: {t['description']}" for t in tools])
    conn.execute("UNWIND $ds AS d CREATE (:Domain {name: d})", {"ds": DOMAINS + extra_domains})
    conn.execute(
        "UNWIND $ts AS t MATCH (d:Domain {name: t.domain}) "
        "CREATE (:Tool {name: t.name, domain: t.domain, real_name: t.real_name, "
        "description: t.description, emb: t.emb, starts: t.starts})-[:IN_DOMAIN]->(d)",
        {"ts": [{**t, "emb": e, "starts": starts.get(t["name"], 0)} for t, e in zip(tools, temb)]})
    remb = embed([texts.get(r["run_id"], "") or "(empty)" for r in rows]) if rows else []
    conn.execute(
        "UNWIND $rs AS r CREATE (:Run {run_id: r.run_id, task: r.task, domain: r.domain, "
        "condition: r.condition, text: r.text, emb: r.emb})",
        {"rs": [{"run_id": r["run_id"], "task": f"{r['domain']}/{r['task_id']}",
                 "domain": r["domain"], "condition": r["condition"],
                 "text": texts.get(r["run_id"], ""), "emb": e} for r, e in zip(rows, remb)]})
    conn.execute(
        "UNWIND $us AS u MATCH (r:Run {run_id: u.run_id}), (t:Tool {name: u.tool}) "
        "CREATE (r)-[:USED {n: u.n}]->(t)", {"us": used})
    conn.execute(
        "UNWIND $fs AS f MATCH (a:Tool {name: f.a}), (b:Tool {name: f.b}) "
        "CREATE (a)-[:FOLLOWED_BY {n: f.n}]->(b)",
        {"fs": [{"a": a, "b": b, "n": n} for (a, b), n in follows.items()]})
    for label in ("Run", "Tool"):
        conn.execute(
            f"CREATE VECTOR INDEX {label.lower()}_emb FOR (x:{label}) ON (x.emb) OPTIONS "
            f"{{indexConfig: {{`vector.dimensions`: {DIMS}, `vector.similarity_function`: 'cosine'}}}}")
    conn.commit()
    stats = {k: conn.execute(q).single()["n"] for k, q in {
        "tools": "MATCH (t:Tool) RETURN count(t) AS n",
        "runs": "MATCH (r:Run) RETURN count(r) AS n",
        "used_edges": "MATCH ()-[e:USED]->() RETURN count(e) AS n",
        "followed_by_edges": "MATCH ()-[e:FOLLOWED_BY]->() RETURN count(e) AS n"}.items()}
    conn.close()
    return stats


# --------------------------------------------------------------------- router
class Router:
    """Read-only shortlist queries against a graph file. Thread-safe."""

    def __init__(self, path: Path, k: int = 8, m: int = 5, hop_weight: float = 0.5,
                 prior_weight: float = 0.0):
        self.path = str(path)
        self._local = threading.local()  # Relate connections are thread-affine
        self.k, self.m, self.hop_weight = k, m, hop_weight
        self.prior_weight = prior_weight
        self._prior: dict[str, dict[str, float]] = {}
        self.tool_domain = {r["name"]: r["domain"] for r in
                            self.q("MATCH (t:Tool) RETURN t.name AS name, t.domain AS domain")}

    def q(self, cypher: str, params: Optional[dict] = None) -> list[dict]:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            import relate
            conn = self._local.conn = relate.connect(self.path, read_only=True)
        return [r.data() for r in conn.execute(cypher, params or {})]

    def _with_transfer(self, ranked: list[str], k: int, domain: Optional[str]) -> list[str]:
        if domain is None and ranked:
            domain = Counter(self.tool_domain[t] for t in ranked[:k]).most_common(1)[0][0]
        transfer = f"{domain}_transfer_to_human_agents" if domain else None
        out = [t for t in ranked if t != transfer][: k - (1 if transfer else 0)]
        return out + ([transfer] if transfer else [])

    def text_scores(self, text: str, emb=None) -> list[tuple[str, float]]:
        emb = emb or embed([text])[0]
        rows = self.q("CALL db.index.vector.queryNodes('tool_emb', $n, $v) YIELD node, score "
                      "RETURN node.name AS name, score", {"n": len(self.tool_domain), "v": emb})
        return [(r["name"], r["score"]) for r in rows]

    def shortlist_text(self, text: str, k: Optional[int] = None, emb=None) -> list[str]:
        k = k or self.k
        return self._with_transfer([n for n, _ in self.text_scores(text, emb=emb)], k, None)

    def domain_prior(self, domain: str) -> dict[str, float]:
        if domain not in self._prior:
            rows = self.q("MATCH (:Run)-[u:USED]->(t:Tool {domain: $d}) "
                          "RETURN t.name AS name, count(u) AS n", {"d": domain})
            tot = sum(r["n"] for r in rows) or 1
            self._prior[domain] = {r["name"]: r["n"] / tot for r in rows}
        return self._prior[domain]

    def graph_scores(self, text: str, m: Optional[int] = None, emb=None,
                     exclude_task: Optional[str] = None,
                     prior_weight: Optional[float] = None) -> tuple[dict, Optional[str], list]:
        m = m or self.m
        emb = emb or embed([text])[0]
        # similar past successful runs (over-fetch so an excluded task can be dropped)
        runs = self.q("CALL db.index.vector.queryNodes('run_emb', $n, $v) YIELD node, score "
                      "RETURN node.run_id AS run_id, node.task AS task, node.domain AS domain, score",
                      {"n": m + 40, "v": emb})
        runs = [r for r in runs if r["task"] != exclude_task][:m]
        if not runs:
            return {}, None, []
        domain = Counter(r["domain"] for r in runs).most_common(1)[0][0]
        rows = self.q(
            "UNWIND $runs AS r MATCH (:Run {run_id: r.run_id})-[:USED]->(t:Tool) "
            "RETURN t.name AS tool, sum(r.score) AS s",
            {"runs": [{"run_id": r["run_id"], "score": r["score"]} for r in runs]})
        score = defaultdict(float, {r["tool"]: r["s"] for r in rows})
        # normalise, then mix in the domain prior (share of all USED calls in the
        # predicted domain): a per-task signal on top of "what this domain usually needs"
        tot = sum(score.values()) or 1.0
        score = defaultdict(float, {t: v / tot for t, v in score.items()})
        pw = self.prior_weight if prior_weight is None else prior_weight
        if pw:
            for t, p in self.domain_prior(domain).items():
                score[t] += pw * p
        # one FOLLOWED_BY hop: P(next | tool), scaled by the tool's score
        ts = {"ts": [{"name": n, "s": s} for n, s in score.items()]}
        hop = self.q("UNWIND $ts AS t MATCH (a:Tool {name: t.name})-[f:FOLLOWED_BY]->(b:Tool) "
                     "WHERE a.name <> b.name RETURN a.name AS a, b.name AS b, f.n AS n, t.s AS s", ts)
        tot = Counter()
        for h in hop:
            tot[h["a"]] += h["n"]
        for h in hop:
            score[h["b"]] += self.hop_weight * h["s"] * h["n"] / tot[h["a"]]
        return dict(score), domain, runs

    def shortlist_graph(self, text: str, k: Optional[int] = None,
                        exclude_task: Optional[str] = None, emb=None,
                        m: Optional[int] = None,
                        prior_weight: Optional[float] = None) -> list[str]:
        k = k or self.k
        emb = emb or embed([text])[0]
        score, domain, _ = self.graph_scores(text, m=m, emb=emb, exclude_task=exclude_task,
                                             prior_weight=prior_weight)
        ranked = sorted(score, key=lambda t: -score[t])
        if len(ranked) < k:  # thin graph: back-fill with text similarity
            ranked += [n for n, _ in self.text_scores(text, emb=emb) if n not in ranked]
        return self._with_transfer(ranked, k, domain)

    def shortlist_hybrid(self, text: str, k: Optional[int] = None, j: int = 2,
                         exclude_task: Optional[str] = None, emb=None,
                         m: Optional[int] = None,
                         prior_weight: Optional[float] = None) -> list[str]:
        """Graph for the workflow (lookups and what usually follows), text similarity
        for the specific action asked for: graph top (k - j) + the j best text
        matches inside the graph's predicted domain, then the transfer tool."""
        k = k or self.k
        emb = emb or embed([text])[0]
        score, domain, _ = self.graph_scores(text, m=m, emb=emb, exclude_task=exclude_task,
                                             prior_weight=prior_weight)
        transfer = f"{domain}_transfer_to_human_agents"
        g = [t for t in sorted(score, key=lambda t: -score[t]) if t != transfer]
        txt = [n for n, _ in self.text_scores(text, emb=emb)
               if self.tool_domain[n] == domain and n != transfer]
        out = g[: k - 1 - j]
        for n in txt + g:
            if len(out) >= k - 1:
                break
            if n not in out:
                out.append(n)
        return out + [transfer]

    def find_tools(self, need: str, last_tool: Optional[str], exclude: set[str],
                   n: int = 5) -> list[str]:
        """For the find_tools meta-tool: text match on the need, plus graph
        successors of the last tool called."""
        score = defaultdict(float)
        for name, s in self.text_scores(need):
            score[name] += s
        if last_tool:
            for h in self.q("MATCH (a:Tool {name: $a})-[f:FOLLOWED_BY]->(b:Tool) "
                            "RETURN b.name AS b, f.n AS n", {"a": last_tool}):
                score[h["b"]] += 0.1 * h["n"] ** 0.5
        return [t for t in sorted(score, key=lambda t: -score[t]) if t not in exclude][:n]

    def describe(self, names: list[str]) -> list[dict]:
        return self.q("UNWIND $ns AS n MATCH (t:Tool {name: n}) "
                      "RETURN t.name AS name, t.description AS description", {"ns": names})


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--traces", nargs="+", required=True)
    b.add_argument("--out", required=True)
    b.add_argument("--conditions", nargs="+", default=["A", "B"])
    b.add_argument("--only-tasks", help="json file with list of domain/task keys to include")
    b.add_argument("--toolbox", help="runs/v0.3/toolbox.json: add synthetic tools as nodes")
    args = ap.parse_args()
    if args.cmd == "build":
        only = None
        excl = set()
        if args.only_tasks:
            only = set(json.loads(Path(args.only_tasks).read_text()))
            allkeys = {f"{json.loads(l)['domain']}/{json.loads(l)['task_id']}"
                       for f in args.traces for l in open(f)}
            excl = allkeys - only
        tb = json.loads(Path(args.toolbox).read_text())["tools"] if args.toolbox else None
        print(build([Path(t) for t in args.traces], Path(args.out),
                    tuple(args.conditions), excl, tb))


if __name__ == "__main__":
    main()
