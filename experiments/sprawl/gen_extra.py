"""Generate the extra (distractor) services once with Claude -> sprawl/extra_services.json.

Each service: tables (with a few seed rows) + ~13 tools using only the generic engine ops,
so they really work (reads return rows, writes change state) but never the state the
tasks check. Look-alike services (paypal, freshdesk, sms, quickbooks) overlap with core
capabilities on purpose.

  uv run python -m experiments.sprawl.gen_extra
"""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "extra_services.json"
MODEL = "anthropic/claude-opus-5-5"
N_TOOLS = 13

SERVICES = {
    "paypal": "PayPal merchant account: PayPal transactions, refunds of PayPal payments, disputes, payouts. (Acme's card orders are NOT paid through PayPal.)",
    "freshdesk": "legacy Freshdesk helpdesk kept read-mostly after the 2025 migration to the new Helpdesk: old tickets, replies, contacts",
    "sms": "Twilio-style SMS messaging: send SMS to phone numbers, templates, delivery status, opt-outs",
    "quickbooks": "QuickBooks bookkeeping: journal entries, bills, vendor credits, customer refunds receipts, chart of accounts",
    "github": "GitHub for the web storefront code: repos, issues, pull requests, releases, labels",
    "wiki": "Confluence-style internal wiki: spaces, pages, page search, comments, page sharing",
    "expenses": "employee expense reimbursement: expense reports, receipts, approvals, reimbursements to employees",
    "recruiting": "applicant tracking: job postings, candidates, interviews, offers",
    "procurement": "purchasing from suppliers: purchase orders, suppliers, goods receipts, supplier invoices",
    "analytics": "web/product analytics: dashboards, metrics queries, funnels, saved reports, data exports",
    "ads": "paid advertising: campaigns, ad groups, budgets, audiences, performance reports",
    "social": "social media management: scheduled posts, mentions, brand DMs, replies",
    "surveys": "customer surveys: CSAT/NPS surveys, send survey to customer, responses, results",
    "legal": "legal: contracts, NDAs, contract renewals, legal requests, document review",
    "it_assets": "IT asset management: laptops, software licenses, assignments to employees, IT access requests",
}

PROMPT = """Design the "{svc}" service of Acme Outdoor's internal tool platform: {desc}.

Return JSON in a ```json block:
{{"service": "{svc}",
  "tables": [{{"name": "{svc}_<table>", "columns": ["id", ...], "rows": [{{...}}, ...]}}],   // 2-3 tables, 3-6 seed rows each; first column is the primary key "id"; all values strings
  "tools": [ ... {n} tools ... ]}}

Each tool:
{{"name": "{svc}_<snake_case_verb_object>", "description": "<1-2 sentences, realistic API docs>",
  "params": [{{"name": "...", "type": "string"|"integer"|"number"|"boolean", "description": "...", "required": true|false}}],
  "op": <one of>
     {{"op": "get", "table": T, "key": [[param, column]]}}
     {{"op": "search", "table": T, "filters": [[param, column, "eq"|"like"], ...], "limit": 20}}
     {{"op": "create", "table": T, "id": ["id", "<prefix_>"], "fields": [[param, column], ...], "const": {{column: value}}, "now": [column]}}
     {{"op": "update", "table": T, "key": [[param, column]], "fields": [[param, column], ...], "const": {{column: value}}}}
}}
Rules: every column used must exist in that table; every param used in an op must be declared in params;
search filter params should be optional; mix reads and writes (about half writes); names realistic and
varied like a real vendor API. Seed rows should look real but must not mention Acme's shop orders (ord_...)
or customers (cus_...)."""


def _gen(svc: str, desc: str) -> dict:
    import litellm

    r = litellm.completion(model=MODEL, max_tokens=32000,
                           messages=[{"role": "user", "content": PROMPT.format(svc=svc, desc=desc, n=N_TOOLS)}])
    text = r.choices[0].message.content
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S) or re.search(r"(\{.*\})", text, re.S)
    return json.loads(m.group(1))


def validate(spec: dict) -> dict:
    tables = {t["name"]: set(t["columns"]) for t in spec["tables"]
              if t["name"].startswith(spec["service"] + "_") and t["columns"] and t["columns"][0] == "id"}
    spec["tables"] = [t for t in spec["tables"] if t["name"] in tables]
    good = []
    for t in spec["tools"]:
        op, ok = t.get("op", {}), True
        pnames = {p["name"] for p in t.get("params", [])}
        if not t["name"].startswith(spec["service"] + "_") or op.get("table") not in tables:
            continue
        cols = tables[op["table"]]
        pairs = op.get("key", []) + op.get("fields", []) + [f[:2] for f in op.get("filters", [])]
        for pair in pairs:
            if len(pair) < 2 or pair[0] not in pnames or pair[1] not in cols:
                ok = False
        for c in list(op.get("const", {})) + op.get("now", []):
            if c not in cols:
                ok = False
        if op.get("op") == "create" and op.get("id") and op["id"][0] not in cols:
            ok = False
        if op.get("op") not in ("get", "search", "create", "update"):
            ok = False
        for p in t.get("params", []):
            p.setdefault("required", True)
            if p.get("type") not in ("string", "integer", "number", "boolean"):
                p["type"] = "string"
        if ok:
            t["service"] = spec["service"]
            good.append(t)
    spec["tools"] = good
    return spec


def main() -> None:
    with ThreadPoolExecutor(8) as ex:
        futs = {s: ex.submit(_gen, s, d) for s, d in SERVICES.items()}
    services = []
    for s in SERVICES:  # fixed order
        try:
            spec = validate(futs[s].result())
        except Exception as e:  # noqa: BLE001
            print(s, "FAILED", e)
            continue
        print(s, len(spec["tables"]), "tables", len(spec["tools"]), "tools")
        services.append(spec)
    OUT.write_text(json.dumps({"generator": MODEL, "services": services}, indent=1))
    print("total extra tools", sum(len(s["tools"]) for s in services))


if __name__ == "__main__":
    main()
