"""Sanity queries on the Relate tool graph (brief step 5). Prints markdown.

  uv run python -m experiments.tau3.sanity runs/v0.2/graph.rl
"""

import sys

import relate

Q = {
    "Graph size": "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY label",
    "Most-used tools per domain (number of successful runs that used it)":
        "MATCH (r:Run)-[:USED]->(t:Tool) WITH t.domain AS domain, t.real_name AS tool, count(r) AS runs "
        "ORDER BY domain, runs DESC WITH domain, collect({tool: tool, runs: runs})[0..5] AS top "
        "UNWIND top AS x RETURN domain, x.tool AS tool, x.runs AS runs",
    "Strongest FOLLOWED_BY edges (excluding repeats of the same tool)":
        "MATCH (a:Tool)-[f:FOLLOWED_BY]->(b:Tool) WHERE a <> b "
        "RETURN a.name AS from, b.name AS to, f.n AS n ORDER BY n DESC LIMIT 10",
    "Most common 3-tool chains":
        "MATCH (a:Tool)-[f:FOLLOWED_BY]->(b:Tool)-[g:FOLLOWED_BY]->(c:Tool) "
        "WHERE a <> b AND b <> c AND a <> c "
        "RETURN a.real_name + ' -> ' + b.real_name + ' -> ' + c.real_name AS chain, "
        "a.domain AS domain, CASE WHEN f.n < g.n THEN f.n ELSE g.n END AS min_count "
        "ORDER BY min_count DESC LIMIT 8",
    "Tools never used by a successful run":
        "MATCH (t:Tool) WHERE t.domain <> 'telecom' AND NOT EXISTS { MATCH (:Run)-[:USED]->(t) } "
        "RETURN t.name AS tool ORDER BY tool",
    "Cross-domain USED edges (a run used another domain's tool)":
        "MATCH (r:Run)-[:USED]->(t:Tool) WHERE r.domain <> t.domain "
        "RETURN r.domain AS run_domain, t.name AS tool, count(*) AS runs",
}


def main():
    conn = relate.connect(sys.argv[1], read_only=True)
    for title, q in Q.items():
        rows = [r.data() for r in conn.execute(q)]
        print(f"\n#### {title}\n")
        print(f"```cypher\n{q}\n```\n")
        if not rows:
            print("(none)\n")
            continue
        keys = list(rows[0].keys())
        print("| " + " | ".join(keys) + " |\n|" + "---|" * len(keys))
        for r in rows:
            print("| " + " | ".join(str(r[k]) for k in keys) + " |")


if __name__ == "__main__":
    main()
