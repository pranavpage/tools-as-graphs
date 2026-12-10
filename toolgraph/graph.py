"""A tool graph that learns while you work (Relate).

  (:Job {id, text, emb, ts, signal, facts})   one per finished request; signal in [0, 1];
                                              facts = "tool|arg|value" for short argument values that
                                              didn't come from the request (e.g. a Slack channel id)
  (:Tool {name, ok_n, err_n, fail_streak, last_error, last_ts})
  (:Job)-[:USED {n, pos}]->(:Tool)            tools that worked in the job; pos = first-call index
  (:Tool)-[:FOLLOWED_BY {n}]->(:Tool)         consecutive successful calls
  vector index on Job.emb

suggest(): the most similar past jobs (above a similarity floor; Relate's cosine score is (1+cos)/2,
so 0.88 = cosine 0.76, positive signal) -> the
tools they used, weighted by similarity x signal -> ordered by typical position, minus
tools that keep failing. Nothing is shipped in the graph: it starts empty and fills
from the user's own jobs, on their machine.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections import defaultdict
from pathlib import Path

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
DIMS = 384
FAIL_STREAK_OUT = 2     # a tool that failed this many times in a row is treated as broken
MIN_SHARE = 0.34        # share of the (similarity-weighted) similar jobs that used a tool (0.15 tested worse: more calls)
RETRY_AFTER_S = 3600    # ...until this long after its last failure (a successful call resets it)

_embedder = None


def embed(texts: list[str]) -> list[list[float]]:
    global _embedder
    if _embedder is None:
        from fastembed import TextEmbedding
        _embedder = TextEmbedding(EMBED_MODEL)
    return [list(map(float, v)) for v in _embedder.embed(texts)]


def default_path() -> Path:
    return Path(os.environ.get("TOOLGRAPH_DB") or Path.home() / ".toolgraph" / "graph.rl")


class LiveGraph:
    def __init__(self, path: Path | None = None, read_only: bool = False):
        import relate

        self.path = Path(path or default_path())
        new = not self.path.exists()
        if read_only and new:
            raise FileNotFoundError(self.path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = relate.connect(str(self.path), read_only=read_only) if read_only else relate.connect(str(self.path))
        if new:
            self.conn.execute(
                f"CREATE VECTOR INDEX job_emb FOR (x:Job) ON (x.emb) OPTIONS {{indexConfig: "
                f"{{`vector.dimensions`: {DIMS}, `vector.similarity_function`: 'cosine'}}}}")

    def close(self):
        self.conn.close()

    def q(self, cypher, params=None):
        return [r.data() for r in self.conn.execute(cypher, params or {})]

    # ------------------------------------------------------------- reading
    def similar_jobs(self, text: str, m: int = 5, min_sim: float = 0.88) -> list[dict]:
        if not self.q("MATCH (j:Job) RETURN count(j) AS n")[0]["n"]:
            return []
        rows = self.q("CALL db.index.vector.queryNodes('job_emb', $n, $v) YIELD node, score "
                      "WHERE node.signal > 0 RETURN node.id AS id, node.text AS text, node.signal AS signal, score",
                      {"n": m + 10, "v": embed([text])[0]})
        return [r for r in rows if r["score"] >= min_sim][:m]

    def broken_tools(self, now: float | None = None) -> dict[str, str]:
        now = now or time.time()
        return {r["name"]: r["err"] for r in self.q(
            "MATCH (t:Tool) WHERE t.fail_streak >= $k AND t.last_ts > $since "
            "RETURN t.name AS name, t.last_error AS err", {"k": FAIL_STREAK_OUT, "since": now - RETRY_AFTER_S})}

    def suggest(self, text: str, k: int = 30, m: int = 5, min_sim: float = 0.88) -> dict:
        jobs = self.similar_jobs(text, m, min_sim)
        broken = self.broken_tools()
        if not jobs:
            return {"jobs": [], "tools": [], "broken": broken, "facts": []}
        rows = self.q("UNWIND $js AS j MATCH (:Job {id: j.id})-[u:USED]->(t:Tool) "
                      "RETURN t.name AS tool, sum(j.w) AS s, avg(u.pos) AS pos",
                      {"js": [{"id": j["id"], "w": j["score"] * j["signal"]} for j in jobs]})
        tot = sum(j["score"] * j["signal"] for j in jobs)
        # keep tools used in at least ~a third of the (weighted) similar jobs, then order like a workflow
        keep = [r for r in rows if r["s"] / tot >= MIN_SHARE and r["tool"] not in broken]
        keep = sorted(keep, key=lambda r: -r["s"])[:k]
        keep.sort(key=lambda r: r["pos"])
        tools = [r["tool"] for r in keep]
        return {"jobs": jobs, "tools": tools, "broken": broken, "facts": self._facts(jobs, set(tools))}

    def _facts(self, jobs: list[dict], tools: set, max_n: int = 15) -> list[tuple[str, str, str]]:
        """Argument values that recurred across the similar jobs: in >= 2 of them and >= 60% of them."""
        rows = self.q("UNWIND $ids AS id MATCH (j:Job {id: id}) RETURN j.facts AS f", {"ids": [j["id"] for j in jobs]})
        cnt = defaultdict(int)
        for r in rows:
            for f in set(json.loads(r["f"] or "[]")):
                cnt[f] += 1
        need = max(2, 0.6 * len(rows))
        out, seen = [], set()
        for f, c in sorted(cnt.items(), key=lambda x: -x[1]):
            tool, arg, val = f.split("|", 2)
            if c >= need and (tool, arg) not in seen:  # one value per argument: never contradictory hints
                seen.add((tool, arg))
                out.append((tool, arg, val))
        return [f for f in out if f[0] in tools][:max_n]

    # ------------------------------------------------------------- writing
    def observe_call(self, tool: str, ok: bool, error: str = "", ts: float | None = None):
        """Tool health, updated on every call."""
        self.q("MERGE (t:Tool {name: $name}) ON CREATE SET t.ok_n = 0, t.err_n = 0, t.fail_streak = 0 "
               "SET t.last_ts = $ts, "
               "t.ok_n = t.ok_n + $ok, t.err_n = t.err_n + (1 - $ok), "
               "t.fail_streak = CASE WHEN $ok = 1 THEN 0 ELSE t.fail_streak + 1 END, "
               "t.last_error = CASE WHEN $ok = 1 THEN t.last_error ELSE $err END",
               {"name": tool, "ok": int(ok), "err": error[:300], "ts": ts or time.time()})

    def record_job(self, job_id: str, text: str, calls: list[dict], signal: float):
        """calls: [{"tool", "ok", "args"?}] in order. Only tools that worked at least once count as used."""
        seq = [c["tool"] for c in calls if c["ok"]]
        if not seq:
            return
        low = text.lower()
        facts = sorted({f"{c['tool']}|{k}|{v}" for c in calls if c["ok"] for k, v in (c.get("args") or {}).items()
                        if isinstance(v, (str, int, float, bool)) and 0 < len(str(v)) <= 40
                        and not re.search(r"(?<!\w)" + re.escape(str(v).lower()) + r"(?!\w)", low)})
        self.q("MERGE (j:Job {id: $id}) SET j.text = $text, j.emb = $emb, j.ts = $ts, j.signal = $signal, "
               "j.facts = $facts",
               {"id": job_id, "text": text, "emb": embed([text])[0], "ts": time.time(), "signal": signal,
                "facts": json.dumps(facts)})
        first, n = {}, defaultdict(int)
        for i, t in enumerate(seq):
            first.setdefault(t, i)
            n[t] += 1
        self.q("UNWIND $us AS u MERGE (t:Tool {name: u.tool}) ON CREATE SET t.ok_n = 0, t.err_n = 0, t.fail_streak = 0 "
               "WITH t, u MATCH (j:Job {id: $id}) MERGE (j)-[e:USED]->(t) SET e.n = u.n, e.pos = u.pos",
               {"id": job_id, "us": [{"tool": t, "n": n[t], "pos": first[t]} for t in first]})
        pairs = defaultdict(int)
        for a, b in zip(seq, seq[1:]):
            if a != b:
                pairs[(a, b)] += 1
        self.q("UNWIND $ps AS p MATCH (a:Tool {name: p.a}), (b:Tool {name: p.b}) "
               "MERGE (a)-[f:FOLLOWED_BY]->(b) ON CREATE SET f.n = 0 SET f.n = f.n + p.n",
               {"ps": [{"a": a, "b": b, "n": c} for (a, b), c in pairs.items()]})

    DOWN = 0.4  # a 👎 is often about the answer (missing data), not the tools: weaken the job, don't erase it

    def feedback(self, job_id: str, signal: float):
        """User feedback overrides the implicit signal (1 = 👍, LiveGraph.DOWN = 👎, 0 = 'never use this job')."""
        self.q("MATCH (j:Job {id: $id}) SET j.signal = $s", {"id": job_id, "s": signal})

    def stats(self) -> dict:
        return {k: self.q(c)[0]["n"] for k, c in {
            "jobs": "MATCH (j:Job) RETURN count(j) AS n", "tools": "MATCH (t:Tool) RETURN count(t) AS n",
            "used": "MATCH ()-[e:USED]->() RETURN count(e) AS n",
            "followed_by": "MATCH ()-[e:FOLLOWED_BY]->() RETURN count(e) AS n"}.items()}
