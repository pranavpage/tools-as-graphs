"""Look inside a toolgraph Relate store, without an API key.

  uv run python -m toolgraph.show                      # the committed store: store/toolgraph.rl
  uv run python -m toolgraph.show path/to/graph.rl "a new request to try"

Prints what the graph holds and the Cypher behind a suggestion, runs one suggestion, and writes a picture
of the graph to <store>.html. (The first run downloads the small embedding model, ~70 MB.)
"""

from __future__ import annotations

import html
import json
import sys
from collections import defaultdict
from pathlib import Path

from toolgraph.graph import LiveGraph

ROOT = Path(__file__).resolve().parent.parent
DEFAULT = ROOT / "store" / "toolgraph.rl"
TRY = ("Release check for flask (PyPI) and vue (npm): latest versions and publish dates, last week's npm downloads "
       "for vue, and any known vulnerabilities in those versions.")

SIMILAR = ("CALL db.index.vector.queryNodes('job_emb', $n, $v) YIELD node, score\n"
           "WHERE node.signal > 0\n"
           "RETURN node.id AS id, node.text AS text, node.signal AS signal, score")
VOTES = ("UNWIND $js AS j\n"
         "MATCH (:Job {id: j.id})-[u:USED]->(t:Tool)\n"
         "RETURN t.name AS tool, sum(j.w) AS s, avg(u.pos) AS pos")
HEALTH = "MATCH (t:Tool) RETURN t.name AS name, t.ok_n AS ok, t.err_n AS err, t.fail_streak AS streak"


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    request = sys.argv[2] if len(sys.argv) > 2 else TRY
    g = LiveGraph(path, read_only=True)
    st = g.stats()
    print(f"\n{path}  (Relate, single-file store)")
    print(f"  {st['jobs']} Job nodes · {st['tools']} Tool nodes · {st['used']} USED · {st['followed_by']} FOLLOWED_BY"
          " · vector index job_emb (384-d)\n")

    rows = g.q("MATCH (j:Job)-[u:USED]->(t:Tool) RETURN j.id AS job, j.text AS text, j.signal AS signal, "
               "t.name AS tool, u.pos AS pos")
    jobs = defaultdict(lambda: {"text": "", "signal": 0, "tools": []})
    for r in rows:
        j = jobs[r["job"]]
        j["text"], j["signal"] = r["text"], r["signal"]
        j["tools"].append((r["pos"], r["tool"]))
    print("Jobs it has learned (weight · request · tools in order):")
    for jid, j in sorted(jobs.items(), key=lambda x: x[1]["text"])[:12]:
        tools = " → ".join(t for _, t in sorted(j["tools"]))
        print(f"  {j['signal']:.1f}  {j['text'][:58].strip()!r:62} {tools}")
    if len(jobs) > 12:
        print(f"  … {len(jobs) - 12} more")

    print("\nTool health (ok / failed):")
    health = sorted(g.q(HEALTH), key=lambda r: -(r["ok"] or 0))
    print("  " + ", ".join(f"{r['name']} {r['ok']}/{r['err']}" for r in health[:10]) + (" …" if len(health) > 10 else ""))

    print("\nThe Cypher behind a suggestion:")
    print("  1. similar past jobs (vector search on the request's embedding)\n     " + SIMILAR.replace("\n", "\n     "))
    print("  2. their tools, voted by similarity × outcome\n     " + VOTES.replace("\n", "\n     "))

    print(f"\nTry it on a new request:\n  {request!r}")
    s = g.suggest(request)
    if s["tools"]:
        print(f"  → {len(s['jobs'])} similar past job(s), best match {s['jobs'][0]['score']:.2f}")
        print("  → preload: " + " → ".join(s["tools"]))
        if s["facts"]:
            print("  → remembered values: " + "; ".join(f"{t}({a}={v!r})" for t, a, v in s["facts"]))
    else:
        print("  → nothing similar yet: the agent searches as usual")

    out = path.with_suffix(".html")
    out.write_text(picture(jobs, health, path.name))
    print(f"\nPicture of the graph: {out}\n")
    g.close()


def picture(jobs, health, name) -> str:
    """Jobs on the left, tools on the right, USED edges between them."""
    # group jobs that used the same tools, then order tools by where their jobs sit (fewer crossings)
    jl = sorted(jobs.items(), key=lambda x: (tuple(sorted(t for _, t in x[1]["tools"])), x[1]["text"]))
    idx = {jid: i for i, (jid, _) in enumerate(jl)}
    users = defaultdict(list)
    for jid, j in jl:
        for _, t in j["tools"]:
            users[t].append(idx[jid])
    tools = sorted(users, key=lambda t: (sum(users[t]) / len(users[t]), t))
    H = max(len(jl), len(tools)) * 34 + 60
    jy = {jid: 40 + i * (H - 70) / max(1, len(jl) - 1) for i, (jid, _) in enumerate(jl)}
    ty = {t: 40 + i * (H - 70) / max(1, len(tools) - 1) for i, t in enumerate(tools)}
    pal = ["#257de0", "#f47230", "#00b894", "#6a4ce2", "#ee7fac", "#f2a600", "#008a17", "#ec4647"]
    groups = sorted({tuple(sorted(t for _, t in j["tools"])) for _, j in jl}, key=lambda g: min(idx[k] for k, j in jl
                    if tuple(sorted(t for _, t in j["tools"])) == g))
    gcol = {g: pal[i % len(pal)] for i, g in enumerate(groups)}
    jcol = {jid: gcol[tuple(sorted(t for _, t in j["tools"]))] for jid, j in jl}
    tcol = {t: jcol[jl[min(users[t])][0]] for t in tools}
    e = []
    for jid, j in jl:
        for _, t in j["tools"]:
            e.append(f'<path d="M430,{jy[jid]:.0f} C560,{jy[jid]:.0f} 600,{ty[t]:.0f} 720,{ty[t]:.0f}" stroke="{jcol[jid]}" '
                     f'stroke-opacity=".55" stroke-width="{1 + 1.5 * j["signal"]:.1f}" fill="none"/>')
    n = []
    for jid, j in jl:
        n.append(f'<g><title>{html.escape(j["text"])}</title><rect x="10" y="{jy[jid] - 13:.0f}" width="420" height="26" rx="5" '
                 f'fill="#eef4fd" stroke="#257de0"/><text x="20" y="{jy[jid] + 5:.0f}">{html.escape(j["text"][:58])}</text></g>')
    hp = {r["name"]: r for r in health}
    for t in tools:
        h = hp.get(t, {})
        n.append(f'<g><title>{t}: {h.get("ok")} ok / {h.get("err")} failed</title><rect x="720" y="{ty[t] - 13:.0f}" width="230" '
                 f'height="26" rx="13" fill="#fff" stroke="{tcol[t]}" stroke-width="2"/>'
                 f'<text x="734" y="{ty[t] + 5:.0f}">{t}</text></g>')
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>{name}</title>
<style>body{{font:13px -apple-system,Segoe UI,sans-serif;margin:24px;color:#1a1a1a}} svg text{{font-size:12px}}</style></head>
<body><h2 style="margin:0 0 4px">{name}: what the memory has learned</h2>
<p style="color:#666;margin:0 0 12px">Left: Job nodes (past requests). Right: Tool nodes. Lines: (Job)-[:USED]-&gt;(Tool), thicker = higher
weight. Hover for full text and tool health.</p>
<svg viewBox="0 0 960 {H:.0f}" width="960">{''.join(e)}{''.join(n)}</svg>
<script type="application/json" id="data">{html.escape(json.dumps({k: v for k, v in jobs.items()}))}</script></body></html>"""


if __name__ == "__main__":
    main()
