"""Big toolbox for v0.3: the 43 real tau3 tools + ~220 synthetic distractors.

Generated once with Claude, saved to runs/v0.3/toolbox.json, then fixed.

Synthetic kinds
  alias      another name for a real tool, same parameters; calls are routed to
             the real tool (so tau sees and scores the real call).
  decoy      a near-duplicate in a real domain with a different scope (e.g.
             wholesale orders, legacy bookings); returns a fixed error.
  unrelated  a tool from another business system (hotel, car rental, HR, ...);
             returns a fixed error.

  uv run python -m experiments.tau3.toolbox generate
  uv run python -m experiments.tau3.toolbox stats
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs" / "v0.3" / "toolbox.json"
GEN_MODEL = "anthropic/claude-opus-5-5"

UNRELATED = {
    "hotel": "hotel reservations: search, book, modify, cancel stays, room upgrades, guest profiles",
    "car_rental": "car rental: search vehicles, book, extend, cancel rentals, damage claims, drivers",
    "loyalty": "frequent-flyer / rewards program: points balance, tier status, redeem, transfer points, partners",
    "travel_insurance": "travel insurance policies: quote, purchase, claims, coverage lookups, cancel policy",
    "payments": "payment processing: refunds, chargebacks, stored cards, invoices, payment status",
    "shipping": "parcel shipping/logistics: create shipments, track packages, reroute, returns labels, carriers",
    "warehouse": "warehouse inventory: stock levels, reserve stock, transfers between warehouses, restock orders",
    "crm": "customer relationship management: contacts, cases, notes, segments, marketing consent",
    "hr": "human resources: employees, leave requests, payroll records, org chart, onboarding",
    "it_helpdesk": "IT helpdesk: tickets, password resets, device inventory, software licenses, outages",
    "subscriptions": "subscription billing: plans, upgrades/downgrades, renewals, trials, cancellations",
    "gift_cards": "gift cards and store credit: issue, balance, redeem, transfer, void",
    "reviews": "product reviews and ratings: list, moderate, respond, flag, summarize",
    "events": "event ticketing: search events, buy tickets, seat maps, transfer tickets, refunds",
}
PER_DOMAIN = 11


def _ask(prompt: str) -> list[dict]:
    import litellm

    r = litellm.completion(model=GEN_MODEL, max_tokens=32000,
                           messages=[{"role": "user", "content": prompt}])
    text = r.choices[0].message.content
    m = re.search(r"```(?:json)?\s*(\[.*\])\s*```", text, re.S) or re.search(r"(\[.*\])", text, re.S)
    return json.loads(m.group(1))


SCHEMA_RULES = """Each tool is a JSON object:
{"name": "<prefix>_<snake_case>", "description": "<1-3 sentences, realistic API docs tone>",
 "parameters": {"type": "object", "properties": {<name>: {"type": "string"|"integer"|"number"|"boolean"|"array", "description": "..."}...}, "required": [...]},
 "error_message": "<what the backend returns when called with ids from a different system, e.g. 'No hotel reservation found with id X.' Keep generic: no {placeholders}>"}
Arrays need "items": {"type": "string"} (or another simple type). No nested objects.
Return ONLY a JSON array in a ```json block."""


def gen_unrelated(domain: str, scope: str) -> list[dict]:
    return _ask(f"""Write {PER_DOMAIN} realistic agent-callable API tools for a customer-service platform's
"{domain}" system ({scope}). Mix reads and writes. Prefix every name with "{domain}_".
Make them look like a real company's internal API, varied in naming style.
{SCHEMA_RULES}""")


def gen_near_duplicates(real: list[dict], domain: str) -> list[dict]:
    listing = "\n".join(f"- {t['name']}: {t['description'][:300]}" for t in real)
    return _ask(f"""Here are the real customer-service tools of the "{domain}" domain:
{listing}

For EACH real tool write two near-duplicate tools that a large enterprise toolbox would plausibly also contain:
1. kind "alias": a different but plausible name for exactly the same operation (e.g. a v2 endpoint or a
   synonym), with its own description wording. Set "alias_of" to the real tool name. Leave "parameters" out
   (the real tool's parameters are reused) and leave "error_message" out.
2. kind "decoy": a tool with a similar name and description but a different scope that does NOT apply to
   ordinary customers of this domain (e.g. wholesale/B2B orders, legacy pre-2020 bookings, corporate accounts,
   partner-airline segments, internal staff use). Set "similar_to" to the real tool name. Give it parameters and
   an error_message, as in the rules below.
Prefix every name with "{domain}_". Names must not equal any real tool name.
Include "kind" in every object.
{SCHEMA_RULES}""")


def generate() -> None:
    from experiments.tau3.graph import all_tools

    real = all_tools()
    tools = [{**t, "kind": "real"} for t in real]
    names = {t["name"] for t in tools}
    real_by = {t["name"]: t for t in real}

    def add(t, kind, domain):
        t["kind"] = kind
        t["domain"] = domain
        if not t["name"].startswith(domain + "_") or t["name"] in names:
            return
        if kind == "alias":
            src = real_by.get(t.get("alias_of", ""))
            if not src:
                return
            t["real_name"] = src["real_name"]
            t.pop("parameters", None)
        else:
            p = t.get("parameters") or {}
            if p.get("type") != "object":
                return
            t.setdefault("error_message", "Error: no matching record found.")
        names.add(t["name"])
        tools.append(t)

    from concurrent.futures import ThreadPoolExecutor

    jobs = {}
    with ThreadPoolExecutor(8) as ex:
        for d in ["airline", "retail", "telecom"]:
            rt = [t for t in real if t["domain"] == d
                  and t["real_name"] != "transfer_to_human_agents"]
            jobs[("dup", d)] = ex.submit(gen_near_duplicates, rt, d)
        for d, scope in UNRELATED.items():
            jobs[("unrelated", d)] = ex.submit(gen_unrelated, d, scope)
        for (kind, d), fut in jobs.items():  # fixed order -> deterministic file
            for t in fut.result():
                add(t, t.get("kind", "decoy") if kind == "dup" else "unrelated", d)
            print(kind, d, "done", len(tools), flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"generator": GEN_MODEL, "tools": tools}, indent=1))
    stats()


def load() -> list[dict]:
    return json.loads(OUT.read_text())["tools"]


def stats() -> None:
    from collections import Counter

    tools = load()
    print(len(tools), Counter(t["kind"] for t in tools))
    print(Counter(t["domain"] for t in tools))


if __name__ == "__main__":
    {"generate": generate, "stats": stats}[sys.argv[1]]()
