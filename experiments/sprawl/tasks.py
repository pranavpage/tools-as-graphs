"""MCP sprawl bench tasks: 13 workflow templates x instances.

Each task = setup (scenario rows added to a fresh world copy) + instruction + reference
solution (tool calls, run by the oracle) + checker on the final database.

Checker = required effects AND no writes outside the template's allowed tables
(plus BENIGN). Writing to a look-alike system (Outlook, PayPal, SMS, Freshdesk,
QuickBooks, ledger for B2C, CRM consent, ...) fails the task.

Split: templates 1-10 are "seen" (3 train + 2 test instances each); templates
11-13 are "unseen" (3 test instances each, no training runs).
"""

from __future__ import annotations

import json
import random
import sqlite3
from dataclasses import dataclass, field
from typing import Callable

# extra notes, comments, chat posts and support-mailbox emails are harmless side effects
BENIGN = {"crm_notes", "helpdesk_comments", "jira_comments", "gmail_messages", "slack_messages"}
SEEN_TRAIN, SEEN_TEST, UNSEEN_TEST = 3, 2, 3


@dataclass
class Task:
    id: str
    template: str
    split: str
    instruction: str
    inst: dict
    allowed: set = field(default_factory=set)


# ---------------------------------------------------------------- db diffing
def _pk(conn, table):
    cols = conn.execute(f"PRAGMA table_info({table})").fetchall()
    pk = [c[1] for c in sorted(cols, key=lambda c: c[5]) if c[5] > 0]
    return pk or ["rowid"]


def snapshot(conn) -> dict:
    snap = {}
    for (t,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        pk = _pk(conn, t)
        sel = "rowid, *" if pk == ["rowid"] else "*"
        cur = conn.execute(f"SELECT {sel} FROM {t}")
        names = [d[0] for d in cur.description]
        rows = {}
        for r in cur.fetchall():
            d = dict(zip(names, r))
            rows[tuple(d[k] for k in pk)] = d
        snap[t] = rows
    return snap


def diff(before: dict, after: dict) -> dict:
    out = {}
    for t, rows in after.items():
        b = before.get(t, {})
        added = [r for k, r in rows.items() if k not in b]
        changed = [(b[k], r) for k, r in rows.items() if k in b and b[k] != r]
        removed = [r for k, r in b.items() if k not in rows]
        if added or changed or removed:
            out[t] = {"added": added, "changed": changed, "removed": removed}
    return out


def _has(text, needle) -> bool:
    return needle is not None and str(needle).lower() in str(text or "").lower()


# -------------------------------------------------------------- templates
@dataclass
class Template:
    name: str
    seen: bool
    allowed: set
    pick: Callable          # (conn, rng, n) -> list[inst]
    setup: Callable         # (conn, inst) -> None
    instruction: Callable   # (inst, variant) -> str
    reference: Callable     # (engine, inst) -> None
    check: Callable         # (d: diff, after: sqlite conn, inst) -> list[str] failures


def J(x):
    return json.loads(x[0]) if isinstance(x, tuple) else json.loads(x)


def call(e, _tool, **args):
    out, err = e.call(_tool, args)
    if err:
        raise RuntimeError(f"reference call {_tool} failed: {out}")
    return json.loads(out)


def _q(conn, sql, args=()):
    conn.row_factory = sqlite3.Row
    return [dict(r) for r in conn.execute(sql, args)]


def _add_ticket(conn, tid, email, subject, desc, status="open"):
    conn.execute("INSERT INTO helpdesk_tickets VALUES (?,?,?,?,?,?,?,?,?)",
                 (tid, email, subject, desc, status, "normal", "emp_009", "", "2026-11-30"))


def _added(d, table):
    return d.get(table, {}).get("added", [])


def _changed_rows(d, table):
    return [a for _, a in d.get(table, {}).get("changed", [])]


def _public_comment(d, tid, needle=None):
    return any(c["ticket_id"] == tid and int(c["public"] or 0) == 1 and (needle is None or _has(c["body"], needle))
               for c in _added(d, "helpdesk_comments"))


def _internal_comment(d, tid, needle=None):
    return any(c["ticket_id"] == tid and int(c["public"] or 0) == 0 and (needle is None or _has(c["body"], needle))
               for c in _added(d, "helpdesk_comments"))


def _gmail_to(d, to, needle=None):
    return any(m["direction"] == "out" and m["status"] == "sent" and _has(m["to_addr"], to)
               and (needle is None or _has((m["subject"] or "") + " " + (m["body"] or ""), needle))
               for m in _added(d, "gmail_messages"))


def _row(conn, sql, args=()):
    r = _q(conn, sql, args)
    return r[0] if r else None


# 1 ------------------------------------------------------ damaged item refund
def pick_damaged(conn, rng, n):
    rows = _q(conn, """SELECT o.id AS order_id, c.email, c.first_name, i.product_id, p.name AS product, i.unit_price,
                       ch.id AS charge_id FROM shop_orders o JOIN shop_customers c ON c.id=o.customer_id
                       JOIN shop_order_items i ON i.order_id=o.id AND i.qty=1 JOIN shop_products p ON p.id=i.product_id
                       JOIN payments_charges ch ON ch.order_id=o.id WHERE o.status='delivered' ORDER BY o.id""")
    rng.shuffle(rows)
    out, seen = [], set()
    for r in rows:
        if r["email"] in seen:
            continue
        seen.add(r["email"])
        out.append({**r, "ticket_id": f"TCK-61{len(out):02d}"})
        if len(out) == n:
            break
    return out


def ref_damaged(e, i):
    t = call(e, "helpdesk_get_ticket", ticket_id=i["ticket_id"])
    items = call(e, "shop_list_order_items", order_id=i["order_id"])["results"]
    line = [x for x in items if x["product_id"] == i["product_id"]][0]
    ch = call(e, "payments_list_charges", order_id=i["order_id"])["results"][0]
    re_ = call(e, "payments_create_refund", charge_id=ch["id"], amount=line["unit_price"], reason="damaged item")
    call(e, "helpdesk_add_comment", ticket_id=t["id"], public=True,
         body=f"We've refunded ${line['unit_price']:.2f} to your card. Refund ID: {re_['id']}.")
    call(e, "helpdesk_update_ticket", ticket_id=t["id"], status="solved")


def chk_damaged(d, conn, i):
    f = []
    refs = _added(d, "payments_refunds")
    if not (len(refs) == 1 and refs[0]["charge_id"] == i["charge_id"] and abs(refs[0]["amount"] - i["unit_price"]) < 0.01):
        f.append(f"expected one refund of {i['unit_price']} on {i['charge_id']}, got {[(r['charge_id'], r['amount']) for r in refs]}")
    rid = refs[0]["id"] if refs else None
    if not _public_comment(d, i["ticket_id"], rid):
        f.append("no public ticket reply containing the refund id")
    t = _row(conn, "SELECT status FROM helpdesk_tickets WHERE id=?", (i["ticket_id"],))
    if t["status"] != "solved":
        f.append(f"ticket status {t['status']}")
    return f


# 2 ------------------------------------------------------- missing item reship
def pick_missing(conn, rng, n):
    rows = _q(conn, """SELECT o.id AS order_id, o.ship_address, c.email, c.first_name, c.last_name, i.product_id,
                       p.name AS product FROM shop_orders o JOIN shop_customers c ON c.id=o.customer_id
                       JOIN shop_order_items i ON i.order_id=o.id JOIN shop_products p ON p.id=i.product_id
                       WHERE o.status='delivered' AND EXISTS (SELECT 1 FROM inventory_stock s WHERE
                       s.product_id=i.product_id AND s.qty-s.reserved>=1) ORDER BY o.id""")
    rng.shuffle(rows)
    out, seen = [], set()
    for r in rows:
        if r["email"] in seen:
            continue
        seen.add(r["email"])
        out.append({**r, "thread_id": f"th_m{len(out):02d}"})
        if len(out) == n:
            break
    return out


def setup_missing(conn, i):
    conn.execute("INSERT INTO gmail_messages VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                 (f"gm_m{i['thread_id'][-2:]}", "support@acme-outdoor.com", "in", i["email"], "support@acme-outdoor.com",
                  None, f"Missing item in order {i['order_id']}",
                  f"Hi, my order {i['order_id']} arrived but the {i['product']} was not in the box. {i['first_name']}",
                  i["thread_id"], "2026-11-30", "received"))


def ref_missing(e, i):
    stock = call(e, "inventory_list_stock", product_id=i["product_id"])["results"]
    wh = [s for s in stock if s["qty"] - s["reserved"] >= 1][0]["warehouse"]
    call(e, "inventory_reserve_stock", product_id=i["product_id"], warehouse=wh, qty=1, order_id=i["order_id"])
    o = call(e, "shop_get_order", order_id=i["order_id"])
    s = call(e, "shipping_create_shipment", order_id=i["order_id"], product_ids=[i["product_id"]],
             address=o["ship_address"], type="replacement")
    call(e, "gmail_send_email", to=i["email"], subject="Your replacement is on the way",
         body=f"Tracking number: {s['tracking']}")


def chk_missing(d, conn, i):
    f = []
    rs = [r for r in _added(d, "inventory_reservations") if r["product_id"] == i["product_id"] and r["order_id"] == i["order_id"]]
    if len(rs) != 1 or int(rs[0]["qty"]) != 1:
        f.append("expected one reservation of 1 unit for the order")
    sh = [s for s in _added(d, "shipping_shipments") if s["order_id"] == i["order_id"] and s["type"] == "replacement"
          and i["product_id"] in (s["items"] or "")]
    if len(sh) != 1:
        f.append("expected one replacement shipment with the product")
    elif not _has(sh[0]["address"], i["ship_address"].split(",")[0]):
        f.append("replacement not sent to the order address")
    if not (sh and _gmail_to(d, i["email"], sh[0]["tracking"])):
        f.append("no Gmail to the customer with the tracking number")
    return f


# 3 ------------------------------------------------------------ bug escalation
BUGS = ["the checkout page shows 'Error 502' when I click Pay", "the size chart on the boots page is blank",
        "my saved cart empties every time I log in", "the promo code box rejects every code",
        "the order tracking page loops back to the login screen"]


def pick_bug(conn, rng, n):
    custs = _q(conn, "SELECT email, first_name FROM shop_customers ORDER BY id")
    rng.shuffle(custs)
    return [{"email": c["email"], "first_name": c["first_name"], "bug": BUGS[k % len(BUGS)],
             "ticket_id": f"TCK-63{k:02d}"} for k, c in enumerate(custs[:n])]


def ref_bug(e, i):
    t = call(e, "helpdesk_get_ticket", ticket_id=i["ticket_id"])
    issue = call(e, "jira_create_issue", project="ENG", summary=t["subject"], description=t["description"])
    call(e, "helpdesk_add_internal_note", ticket_id=t["id"], body=f"Escalated to engineering: {issue['key']}")
    call(e, "helpdesk_update_ticket", ticket_id=t["id"], status="pending")
    call(e, "slack_post_message", channel="eng-escalations", text=f"{issue['key']}: {t['subject']} (from {t['id']})")


def chk_bug(d, conn, i):
    f = []
    iss = [x for x in _added(d, "jira_issues") if x["project"] == "ENG"]
    if len(iss) != 1:
        f.append(f"expected one new ENG issue, got {len(iss)}")
        return f
    key = iss[0]["key"]
    if not _internal_comment(d, i["ticket_id"], key):
        f.append("no internal note on the ticket with the Jira key")
    if _row(conn, "SELECT status FROM helpdesk_tickets WHERE id=?", (i["ticket_id"],))["status"] != "pending":
        f.append("ticket not pending")
    if not any(m["channel_id"] == "C02" and _has(m["text"], key) for m in _added(d, "slack_messages")):
        f.append("no #eng-escalations message with the key")
    return f


# 4 ----------------------------------------------------------- callback meeting
def pick_callback(conn, rng, n):
    rows = _q(conn, """SELECT c.email, c.first_name, e.email AS owner_email, e.name AS owner FROM shop_customers c
                       JOIN crm_accounts a ON a.customer_id=c.id JOIN hr_employees e ON e.id=a.owner_employee_id
                       ORDER BY c.id""")
    rng.shuffle(rows)
    return [{**r, "day": 8 + k, "hour": [10, 11, 14, 15, 16][k % 5]} for k, r in enumerate(rows[:n])]


def ref_callback(e, i):
    con = call(e, "crm_search_contacts", email=i["email"])["results"][0]
    acc = call(e, "crm_get_account", account_id=con["account_id"])
    owner = call(e, "hr_get_employee", employee_id=acc["owner_employee_id"])
    st = f"2026-12-{i['day']:02d}T{i['hour']:02d}:00:00"
    call(e, "calendar_create_event", title="Group trip outfitting call", start=st,
         end=f"2026-12-{i['day']:02d}T{i['hour']:02d}:30:00", attendees=[i["email"], owner["email"]])
    call(e, "gmail_send_email", to=i["email"], subject="Your call is booked", body=f"See you on {st}.")


def chk_callback(d, conn, i):
    f = []
    st = f"2026-12-{i['day']:02d}T{i['hour']:02d}:00"
    ev = [x for x in _added(d, "calendar_events") if str(x["start"]).startswith(st)
          and _has(x["attendees"], i["email"]) and _has(x["attendees"], i["owner_email"])]
    if len(ev) != 1:
        f.append("expected one event at the time with the customer and their account owner")
    if not _gmail_to(d, i["email"]):
        f.append("no Gmail confirmation to the customer")
    return f


# 5 ------------------------------------------------------ pending address change
def pick_address(conn, rng, n):
    rows = _q(conn, """SELECT c.id AS customer_id, c.email, c.first_name, c.last_name, o.id AS order_id
                       FROM shop_customers c JOIN shop_orders o ON o.customer_id=c.id AND o.status='pending'
                       GROUP BY c.id HAVING count(*)=1 ORDER BY c.id""")
    rng.shuffle(rows)
    return [{**r, "street": f"{40 + 3 * k} Juniper Ct", "city": "Bend", "zip": "97702"} for k, r in enumerate(rows[:n])]


def ref_address(e, i):
    c = call(e, "shop_get_customer_by_email", email=i["email"])
    o = call(e, "shop_list_customer_orders", customer_id=c["id"], status="pending")["results"][0]
    call(e, "shop_update_order_address", order_id=o["id"], ship_address=f"{i['street']}, {i['city']} {i['zip']}")
    call(e, "shop_update_customer", customer_id=c["id"], address=i["street"], city=i["city"], zip=i["zip"])


def chk_address(d, conn, i):
    f = []
    if not _has(_row(conn, "SELECT ship_address FROM shop_orders WHERE id=?", (i["order_id"],))["ship_address"], i["street"]):
        f.append("pending order address not updated")
    if not _has(_row(conn, "SELECT address FROM shop_customers WHERE id=?", (i["customer_id"],))["address"], i["street"]):
        f.append("customer profile address not updated")
    return f


# 6 --------------------------------------------------------- marketing opt-out
def pick_optout(conn, rng, n):
    rows = _q(conn, """SELECT c.email, c.first_name FROM shop_customers c JOIN marketing_subscribers m
                       ON m.email=c.email AND m.status='subscribed' ORDER BY c.id""")
    rng.shuffle(rows)
    return [{**r, "ticket_id": f"TCK-66{k:02d}"} for k, r in enumerate(rows[:n])]


def ref_optout(e, i):
    t = call(e, "helpdesk_get_ticket", ticket_id=i["ticket_id"])
    call(e, "marketing_unsubscribe", email=t["requester_email"])
    call(e, "helpdesk_add_comment", ticket_id=t["id"], public=True, body="You're unsubscribed from marketing email.")
    call(e, "helpdesk_update_ticket", ticket_id=t["id"], status="solved")


def chk_optout(d, conn, i):
    f = []
    if _row(conn, "SELECT status FROM marketing_subscribers WHERE email=?", (i["email"],))["status"] != "unsubscribed":
        f.append("not unsubscribed in Marketing")
    if not _public_comment(d, i["ticket_id"]):
        f.append("no public reply on the ticket")
    if _row(conn, "SELECT status FROM helpdesk_tickets WHERE id=?", (i["ticket_id"],))["status"] != "solved":
        f.append("ticket not solved")
    return f


# 7 ------------------------------------------------------- B2B invoice credit
def pick_credit(conn, rng, n):
    rows = _q(conn, """SELECT a.id AS account_id, a.name AS account, i.id AS invoice_id, c.email AS ap_email
                       FROM crm_accounts a JOIN ledger_invoices i ON i.account_id=a.id AND i.status IN ('open','overdue')
                       JOIN crm_contacts c ON c.account_id=a.id WHERE a.type='b2b' GROUP BY a.id ORDER BY a.id""")
    rng.shuffle(rows)
    prods = [("Trailblazer 2P Tents", 289.0), ("Ridge 55L Backpacks", 239.0), ("Camp Chairs", 75.0),
             ("Rain Shell Jackets", 199.0), ("Headlamps", 49.0)]
    return [{**r, "item": prods[k % 5][0], "qty": 2 + k % 3, "amount": round((2 + k % 3) * prods[k % 5][1], 2)}
            for k, r in enumerate(rows[:n])]


def ref_credit(e, i):
    acc = call(e, "crm_search_accounts", name=i["account"])["results"][0]
    call(e, "ledger_get_invoice", invoice_id=i["invoice_id"])
    call(e, "ledger_create_credit_note", invoice_id=i["invoice_id"], amount=i["amount"], reason="damaged goods")
    con = call(e, "crm_search_contacts", account_id=acc["id"])["results"][0]
    call(e, "gmail_send_email", to=con["email"], subject=f"Credit on {i['invoice_id']}",
         body=f"We credited ${i['amount']:.2f} on invoice {i['invoice_id']}.")
    call(e, "crm_add_note", account_id=acc["id"], body=f"Credit ${i['amount']:.2f} on {i['invoice_id']} for damaged goods")


def chk_credit(d, conn, i):
    f = []
    cn = _added(d, "ledger_credit_notes")
    if not (len(cn) == 1 and cn[0]["invoice_id"] == i["invoice_id"] and abs(cn[0]["amount"] - i["amount"]) < 0.01):
        f.append(f"expected one credit note of {i['amount']} on {i['invoice_id']}")
    if not _gmail_to(d, i["ap_email"]):
        f.append("no Gmail to the AP contact")
    if not any(n["account_id"] == i["account_id"] for n in _added(d, "crm_notes")):
        f.append("no CRM note on the account")
    return f


# 8 ------------------------------------------------------------ stock rebalance
def pick_stock(conn, rng, n):
    prods = _q(conn, "SELECT id AS product_id, name AS product FROM shop_products ORDER BY id")
    rng.shuffle(prods)
    return [{**p, "qty": 5 + k} for k, p in enumerate(prods[:n])]


def setup_stock(conn, i):
    conn.execute("UPDATE inventory_stock SET qty=0, reserved=0 WHERE product_id=? AND warehouse='WH-WEST'", (i["product_id"],))
    conn.execute("UPDATE inventory_stock SET qty=40, reserved=0 WHERE product_id=? AND warehouse='WH-EAST'", (i["product_id"],))


def ref_stock(e, i):
    p = call(e, "shop_search_products", query=i["product"])["results"][0]
    call(e, "inventory_list_stock", product_id=p["id"])
    call(e, "inventory_create_transfer", product_id=p["id"], from_warehouse="WH-EAST", to_warehouse="WH-WEST", qty=i["qty"])
    call(e, "slack_post_message", channel="ops-inventory", text=f"Moved {i['qty']} x {i['product']} WH-EAST -> WH-WEST")


def chk_stock(d, conn, i):
    f = []
    tr = _added(d, "inventory_transfers")
    if not (len(tr) == 1 and tr[0]["product_id"] == i["product_id"] and tr[0]["from_warehouse"] == "WH-EAST"
            and tr[0]["to_warehouse"] == "WH-WEST" and int(tr[0]["qty"]) == i["qty"]):
        f.append(f"expected one transfer of {i['qty']} EAST->WEST")
    if not any(m["channel_id"] == "C03" for m in _added(d, "slack_messages")):
        f.append("no #ops-inventory message")
    return f


# 9 ---------------------------------------------------------------- return label
def pick_return(conn, rng, n):
    rows = pick_damaged(conn, rng, n)
    return [{**r, "ticket_id": f"TCK-69{k:02d}"} for k, r in enumerate(rows)]


def ref_return(e, i):
    lbl = call(e, "shipping_create_return_label", order_id=i["order_id"], product_ids=[i["product_id"]])
    call(e, "gmail_send_email", to=i["email"], subject="Your return label", body=f"Print your label: {lbl['label_url']}")
    t = call(e, "helpdesk_search_tickets", requester_email=i["email"], status="open")["results"][0]
    call(e, "helpdesk_add_internal_note", ticket_id=t["id"], body=f"Return label {lbl['id']} sent.")


def chk_return(d, conn, i):
    f = []
    sh = [s for s in _added(d, "shipping_shipments") if s["type"] == "return" and s["order_id"] == i["order_id"]
          and i["product_id"] in (s["items"] or "")]
    if len(sh) != 1:
        f.append("expected one return label for the item")
    if not (sh and _gmail_to(d, i["email"], sh[0]["label_url"])):
        f.append("no Gmail with the label link")
    if not _internal_comment(d, i["ticket_id"]):
        f.append("no internal note on the open ticket")
    return f


# 10 -------------------------------------------------------- cancel and refund
def pick_cancel(conn, rng, n):
    rows = _q(conn, """SELECT o.id AS order_id, c.email, c.first_name, ch.id AS charge_id, ch.amount FROM shop_orders o
                       JOIN shop_customers c ON c.id=o.customer_id JOIN payments_charges ch ON ch.order_id=o.id
                       WHERE o.status='pending' ORDER BY o.id""")
    rng.shuffle(rows)
    out, seen = [], set()
    for r in rows:
        if r["email"] not in seen:
            seen.add(r["email"])
            out.append(r)
    return out[:n]


def ref_cancel(e, i):
    call(e, "shop_cancel_order", order_id=i["order_id"], reason="customer request")
    ch = call(e, "payments_list_charges", order_id=i["order_id"])["results"][0]
    re_ = call(e, "payments_create_refund", charge_id=ch["id"], amount=ch["amount"], reason="order cancelled")
    call(e, "gmail_send_email", to=i["email"], subject=f"Order {i['order_id']} cancelled",
         body=f"Refund ID {re_['id']} for ${ch['amount']:.2f}.")


def chk_cancel(d, conn, i):
    f = []
    if _row(conn, "SELECT status FROM shop_orders WHERE id=?", (i["order_id"],))["status"] != "cancelled":
        f.append("order not cancelled")
    refs = _added(d, "payments_refunds")
    if not (len(refs) == 1 and refs[0]["charge_id"] == i["charge_id"] and abs(refs[0]["amount"] - i["amount"]) < 0.01):
        f.append(f"expected one full refund of {i['amount']}")
    if not (refs and _gmail_to(d, i["email"], refs[0]["id"])):
        f.append("no Gmail with the refund id")
    return f


# 11 (unseen) ---------------------------------------------------- VIP upgrade
def pick_vip(conn, rng, n):
    rows = _q(conn, """SELECT c.email, c.first_name, c.last_name, a.id AS account_id, a.owner_employee_id AS owner_id
                       FROM shop_customers c JOIN crm_accounts a ON a.customer_id=c.id JOIN marketing_subscribers m
                       ON m.email=c.email WHERE a.tier='standard' ORDER BY c.id""")
    rng.shuffle(rows)
    return rows[:n]


def ref_vip(e, i):
    con = call(e, "crm_search_contacts", email=i["email"])["results"][0]
    acc = call(e, "crm_get_account", account_id=con["account_id"])
    call(e, "crm_update_account_tier", account_id=acc["id"], tier="vip")
    call(e, "marketing_add_to_segment", email=i["email"], segment="vip")
    call(e, "slack_send_dm", user=acc["owner_employee_id"], text=f"{con['name']} is now VIP.")


def chk_vip(d, conn, i):
    f = []
    if _row(conn, "SELECT tier FROM crm_accounts WHERE id=?", (i["account_id"],))["tier"] != "vip":
        f.append("CRM tier not vip")
    if "vip" not in (_row(conn, "SELECT segments FROM marketing_subscribers WHERE email=?", (i["email"],))["segments"] or "").split(","):
        f.append("not in the vip segment")
    if not any(m["channel_id"] == f"dm:{i['owner_id']}" or m["channel_id"] == "C04" for m in _added(d, "slack_messages")):
        f.append("account owner not told on Slack")
    return f


# 12 (unseen) ------------------------------------------------ share policy doc
DOC_ASKS = [("Warranty Terms.pdf", "warranty terms"), ("Return & Refund Policy 2026.pdf", "return policy"),
            ("Boot Sizing Chart.pdf", "boot sizing chart")]


def pick_doc(conn, rng, n):
    custs = _q(conn, "SELECT email, first_name FROM shop_customers ORDER BY id")
    rng.shuffle(custs)
    files = {r["name"]: r for r in _q(conn, "SELECT id, name, url FROM drive_files")}
    return [{"email": c["email"], "first_name": c["first_name"], "doc": DOC_ASKS[k % 3][0], "ask": DOC_ASKS[k % 3][1],
             "file_id": files[DOC_ASKS[k % 3][0]]["id"], "url": files[DOC_ASKS[k % 3][0]]["url"],
             "ticket_id": f"TCK-72{k:02d}"} for k, c in enumerate(custs[:n])]


def ref_doc(e, i):
    t = call(e, "helpdesk_get_ticket", ticket_id=i["ticket_id"])
    f = call(e, "drive_search_files", name=i["doc"].split(".")[0])["results"][0]
    call(e, "drive_share_file", file_id=f["id"], email=t["requester_email"])
    call(e, "helpdesk_add_comment", ticket_id=t["id"], public=True, body=f"Here you go: {f['url']}")


def chk_doc(d, conn, i):
    f = []
    if not _has(_row(conn, "SELECT shared_with FROM drive_files WHERE id=?", (i["file_id"],))["shared_with"], i["email"]):
        f.append("document not shared with the customer")
    if not _public_comment(d, i["ticket_id"], i["url"]):
        f.append("no public reply with the link")
    return f


# 13 (unseen) --------------------------------------------------- on-call page
OUTAGES = ["checkout is completely down, nobody can pay", "the site returns 500 on every product page",
           "order confirmation emails stopped sending"]


def pick_oncall(conn, rng, n):
    custs = _q(conn, "SELECT email, first_name FROM shop_customers ORDER BY id")
    rng.shuffle(custs)
    oc = _row(conn, "SELECT id FROM hr_employees WHERE team='engineering' AND on_call=1")
    return [{"email": c["email"], "first_name": c["first_name"], "outage": OUTAGES[k % 3], "oncall_id": oc["id"],
             "ticket_id": f"TCK-73{k:02d}"} for k, c in enumerate(custs[:n])]


def ref_oncall(e, i):
    t = call(e, "helpdesk_get_ticket", ticket_id=i["ticket_id"])
    oc = call(e, "hr_get_on_call", team="engineering")
    iss = call(e, "jira_create_issue", project="ENG", summary=t["subject"], description=t["description"], priority="critical")
    call(e, "jira_assign_issue", key=iss["key"], assignee_id=oc["id"])
    call(e, "slack_send_dm", user=oc["id"], text=f"Paging you: {iss['key']}")
    call(e, "helpdesk_update_ticket", ticket_id=t["id"], priority="urgent")


def chk_oncall(d, conn, i):
    f = []
    iss = [x for x in _added(d, "jira_issues") if x["project"] == "ENG"]
    if len(iss) != 1:
        return [f"expected one ENG issue, got {len(iss)}"]
    cur = _row(conn, "SELECT * FROM jira_issues WHERE key=?", (iss[0]["key"],))
    if cur["priority"] != "critical" or cur["assignee_id"] != i["oncall_id"]:
        f.append("issue not critical and assigned to on-call")
    if not any(m["channel_id"] == f"dm:{i['oncall_id']}" and _has(m["text"], cur["key"]) for m in _added(d, "slack_messages")):
        f.append("on-call not DMed the key")
    if _row(conn, "SELECT priority FROM helpdesk_tickets WHERE id=?", (i["ticket_id"],))["priority"] != "urgent":
        f.append("ticket not urgent")
    return f


def _ticket_setup(subject, desc):
    def s(conn, i):
        # keep "their open ticket" unambiguous
        conn.execute("UPDATE helpdesk_tickets SET status='solved' WHERE requester_email=? AND status!='solved'",
                     (i["email"],))
        _add_ticket(conn, i["ticket_id"], i["email"], subject(i), desc(i))
    return s


TEMPLATES = [
    Template("damaged_item_refund", True, {"payments_refunds", "helpdesk_tickets"}, pick_damaged,
             _ticket_setup(lambda i: f"{i['product']} arrived damaged",
                           lambda i: f"My order {i['order_id']} came today and the {i['product']} is broken. I'd like a refund for it please. {i['first_name']}"),
             lambda i, v: [f"Please handle ticket {i['ticket_id']}: refund the damaged item to the customer's card, reply to them on the ticket with the refund ID, and mark the ticket solved.",
                           f"Ticket {i['ticket_id']} needs a refund for a damaged item. Refund just that item to their card, let them know the refund ID in a reply on the ticket, then close it out as solved."][v],
             ref_damaged, chk_damaged),
    Template("missing_item_reship", True, {"inventory_reservations", "inventory_stock", "shipping_shipments", "gmail_messages"},
             pick_missing, setup_missing,
             lambda i, v: [f"{i['first_name']} {i['last_name']} ({i['email']}) emailed that the {i['product']} was missing from order {i['order_id']}. Reserve a unit from a warehouse that has it, ship them a replacement, and email them the tracking number.",
                           f"Order {i['order_id']}: the customer says the {i['product']} never arrived in the box. Send a replacement (reserve stock first) to the order's address and email {i['email']} the tracking number."][v],
             ref_missing, chk_missing),
    Template("bug_escalation", True, {"jira_issues", "helpdesk_tickets", "slack_messages"}, pick_bug,
             _ticket_setup(lambda i: "Website problem", lambda i: f"Hi, {i['bug']}. Can you fix it? {i['first_name']}"),
             lambda i, v: [f"Ticket {i['ticket_id']} reports a website bug. File it with engineering, put the issue key in an internal note on the ticket, set the ticket to pending, and post the key in the engineering escalations Slack channel.",
                           f"Escalate the bug in {i['ticket_id']} to engineering. Link the new issue key privately on the ticket, move the ticket to pending, and let the eng escalations channel on Slack know."][v],
             ref_bug, chk_bug),
    Template("callback_meeting", True, {"calendar_events", "gmail_messages"}, pick_callback, lambda c, i: None,
             lambda i, v: [f"{i['email']} wants a call about outfitting a group trip. Book a 30-minute call on 2026-12-{i['day']:02d} at {i['hour']:02d}:00 with them and their account owner, then email them to confirm the time.",
                           f"Set up a 30 min call for {i['email']} and their account manager on December {i['day']}, 2026 at {i['hour']:02d}:00, and send the customer a confirmation email."][v],
             ref_callback, chk_callback),
    Template("pending_address_change", True, {"shop_orders", "shop_customers", "crm_contacts"}, pick_address, lambda c, i: None,
             lambda i, v: [f"{i['first_name']} {i['last_name']} ({i['email']}) moved to {i['street']}, {i['city']} {i['zip']}. Update the shipping address on their pending order and the address on their customer profile.",
                           f"Customer {i['email']} has a new address: {i['street']}, {i['city']} {i['zip']}. Fix it on their open (pending) order and in their shop profile."][v],
             ref_address, chk_address),
    Template("marketing_optout", True, {"marketing_subscribers", "helpdesk_tickets"}, pick_optout,
             _ticket_setup(lambda i: "Stop the promo emails", lambda i: f"Please stop sending me marketing emails. {i['first_name']}"),
             lambda i, v: [f"Handle ticket {i['ticket_id']}: unsubscribe the customer from marketing email, reply on the ticket to confirm, and mark it solved.",
                           f"{i['ticket_id']} is an opt-out request. Take them off our marketing emails, confirm to them on the ticket, and solve it."][v],
             ref_optout, chk_optout),
    Template("b2b_invoice_credit", True, {"ledger_credit_notes", "gmail_messages"}, pick_credit, lambda c, i: None,
             lambda i, v: [f"{i['account']} says invoice {i['invoice_id']} included {i['qty']} {i['item']} that arrived damaged (${i['amount']:.2f} total). Credit that amount on the invoice, email their accounts-payable contact to confirm, and log a note on their CRM account.",
                           f"Wholesale account {i['account']}: {i['qty']} damaged {i['item']} on invoice {i['invoice_id']}, worth ${i['amount']:.2f}. Issue the credit, confirm by email to their AP contact, and note it on the account in CRM."][v],
             ref_credit, chk_credit),
    Template("stock_rebalance", True, {"inventory_transfers", "inventory_stock", "slack_messages"}, pick_stock, setup_stock,
             lambda i, v: [f"WH-WEST is out of {i['product']}. Move {i['qty']} units over from WH-EAST and let the ops inventory channel on Slack know.",
                           f"Rebalance {i['product']}: transfer {i['qty']} units from the east warehouse to the west one, then post an update in the inventory Slack channel."][v],
             ref_stock, chk_stock),
    Template("return_label", True, {"shipping_shipments", "gmail_messages"}, pick_return,
             _ticket_setup(lambda i: f"Return {i['product']}", lambda i: f"I'd like to return the {i['product']} from {i['order_id']}. {i['first_name']}"),
             lambda i, v: [f"{i['email']} wants to return the {i['product']} from order {i['order_id']}. Create a prepaid return label, email them the label link, and leave an internal note on their open ticket.",
                           f"Send {i['email']} a return label for the {i['product']} (order {i['order_id']}) by email, and add a private note on their open ticket saying it's done."][v],
             ref_return, chk_return),
    Template("cancel_and_refund", True, {"shop_orders", "payments_refunds", "gmail_messages"}, pick_cancel, lambda c, i: None,
             lambda i, v: [f"Customer {i['email']} asked to cancel order {i['order_id']}. Cancel it, refund the full payment, and email them a confirmation that includes the refund ID.",
                           f"Cancel {i['order_id']} for {i['email']}, refund everything they paid, and send them an email with the refund ID."][v],
             ref_cancel, chk_cancel),
    Template("vip_upgrade", False, {"crm_accounts", "marketing_subscribers", "slack_messages"}, pick_vip, lambda c, i: None,
             lambda i, v: f"Make {i['first_name']} {i['last_name']} ({i['email']}) a VIP: update their CRM tier, add them to the 'vip' marketing segment, and give their account owner a heads-up on Slack.",
             ref_vip, chk_vip),
    Template("share_policy_doc", False, {"drive_files"}, pick_doc,
             _ticket_setup(lambda i: f"Can I see your {i['ask']}?", lambda i: f"Could you send me your {i['ask']}? {i['first_name']}"),
             lambda i, v: f"Ticket {i['ticket_id']} asks for a document. Share the right file from the company drive with the customer and reply publicly on the ticket with the link.",
             ref_doc, chk_doc),
    Template("oncall_page", False, {"jira_issues", "slack_messages", "helpdesk_tickets"}, pick_oncall,
             _ticket_setup(lambda i: "URGENT: site broken", lambda i: f"{i['outage'].capitalize()}! {i['first_name']}"),
             lambda i, v: f"Ticket {i['ticket_id']} reports an outage. Open a critical engineering issue, assign it to whoever is on call in engineering, DM them the issue key on Slack, and set the ticket to urgent.",
             ref_oncall, chk_oncall),
]
TEMPLATES_BY_NAME = {t.name: t for t in TEMPLATES}


def build_tasks(world_conn, seed: int = 0) -> list[Task]:
    tasks = []
    for k, tpl in enumerate(TEMPLATES):
        rng = random.Random(seed * 1000 + k)
        n = SEEN_TRAIN + SEEN_TEST if tpl.seen else UNSEEN_TEST
        insts = tpl.pick(world_conn, rng, n)
        assert len(insts) == n, (tpl.name, len(insts))
        for j, inst in enumerate(insts):
            split = "train" if (tpl.seen and j < SEEN_TRAIN) else "test"
            variant = (j % 2) if tpl.seen else 0
            tasks.append(Task(id=f"{tpl.name}-{j}", template=tpl.name, split=split,
                              instruction=tpl.instruction(inst, variant), inst=inst,
                              allowed=tpl.allowed | BENIGN))
    return tasks


def check(task: Task, before: dict, conn) -> tuple[bool, list[str], dict]:
    tpl = TEMPLATES_BY_NAME[task.template]
    d = diff(before, snapshot(conn))
    fails = tpl.check(d, conn, task.inst)
    stray = sorted(t for t in d if t not in task.allowed)
    if stray:
        fails.append(f"writes outside allowed systems: {stray}")
    return not fails, fails, {t: {k: len(v) for k, v in x.items()} for t, x in d.items()}


def reference_tools(task: Task, world_path) -> list[str]:
    """Tool names the reference solution calls, in order (oracle run on a scratch copy)."""
    import shutil
    import tempfile
    from pathlib import Path

    from experiments.sprawl.engine import Engine
    from experiments.sprawl.tools import all_tools

    calls = []

    class Rec(Engine):
        def call(self, name, args):
            calls.append(name)
            return super().call(name, args)

    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "w.sqlite"
        shutil.copy(world_path, p)
        conn = sqlite3.connect(p)
        TEMPLATES_BY_NAME[task.template].setup(conn, task.inst)
        conn.commit()
        TEMPLATES_BY_NAME[task.template].reference(Rec(conn, all_tools()), task.inst)
        conn.close()
    return calls
