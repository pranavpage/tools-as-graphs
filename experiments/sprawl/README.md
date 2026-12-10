# MCP sprawl bench

A 294-tool, 30-service enterprise toolbox over one SQLite company world (Acme Outdoor), with
59 single-instruction tasks checked against the final database state. It's built to test tool
retrieval: overlapping services (Gmail vs Outlook, Payments vs Ledger vs PayPal, Helpdesk vs
Freshdesk vs Jira, Marketing vs CRM consent) where the wrong tool succeeds and leaves the wrong state.

```bash
uv run python -m experiments.sprawl.world        # build experiments/sprawl/data/world.sqlite (deterministic)
uv run python -m experiments.sprawl.oracle       # every reference solution passes, do-nothing fails
uv run python -m experiments.sprawl.run --split train --conditions all --attempts 2 --out runs/sprawl
uv run python -m experiments.sprawl.recall runs/sprawl            # builds runs/sprawl/graph.rl (Relate) + offline recall
uv run python -m experiments.sprawl.run --split test --conditions all search text text_find graph graph_find right --out runs/sprawl
uv run python -m experiments.sprawl.analyze runs/sprawl haiku > runs/sprawl/analysis.md
```

Files: `world.py` (schema + seed), `engine.py` (generic tool executor), `tools_core.py` (99 core tools,
handbook, business logic), `extra_services.json` (195 generated tools; `gen_extra.py` made it),
`tasks.py` (13 templates, setup, reference solutions, checkers), `graph.py` (Relate graph + router),
`run.py` (agent loop, 7 conditions incl. Anthropic tool search), `recall.py`, `analyze.py`.
Results: `runs/sprawl/REPORT.md`.
