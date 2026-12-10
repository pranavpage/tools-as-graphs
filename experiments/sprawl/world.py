"""MCP sprawl bench: the Acme Outdoor world (SQLite), seeded deterministically.

Core services (tables prefixed by service):
  shop, payments, ledger, crm, helpdesk, jira, gmail, outlook, slack, calendar,
  drive, hr, inventory, shipping, marketing
Extra (distractor) services add their own tables from experiments/sprawl/extra_services.json.

  uv run python -m experiments.sprawl.world   # writes sprawl/data/world.sqlite
"""

from __future__ import annotations

import json
import random
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
WORLD = DATA / "world.sqlite"
NOW = "2026-12-01T10:00:00"

SCHEMA = """
CREATE TABLE shop_customers (id TEXT PRIMARY KEY, first_name TEXT, last_name TEXT, email TEXT,
  phone TEXT, address TEXT, city TEXT, zip TEXT, created_at TEXT);
CREATE TABLE shop_products (id TEXT PRIMARY KEY, name TEXT, category TEXT, price REAL, sku TEXT);
CREATE TABLE shop_orders (id TEXT PRIMARY KEY, customer_id TEXT, status TEXT, created_at TEXT,
  ship_address TEXT, total REAL, note TEXT);
CREATE TABLE shop_order_items (order_id TEXT, line_no INTEGER, product_id TEXT, qty INTEGER,
  unit_price REAL, PRIMARY KEY (order_id, line_no));
CREATE TABLE payments_charges (id TEXT PRIMARY KEY, order_id TEXT, customer_id TEXT, amount REAL,
  status TEXT, created_at TEXT, card_last4 TEXT);
CREATE TABLE payments_refunds (id TEXT PRIMARY KEY, charge_id TEXT, amount REAL, reason TEXT,
  created_at TEXT);
CREATE TABLE ledger_invoices (id TEXT PRIMARY KEY, account_id TEXT, amount REAL, status TEXT,
  issued_at TEXT, due_date TEXT, description TEXT);
CREATE TABLE ledger_credit_notes (id TEXT PRIMARY KEY, invoice_id TEXT, amount REAL, reason TEXT,
  created_at TEXT);
CREATE TABLE crm_accounts (id TEXT PRIMARY KEY, name TEXT, type TEXT, owner_employee_id TEXT,
  tier TEXT, customer_id TEXT);
CREATE TABLE crm_contacts (id TEXT PRIMARY KEY, account_id TEXT, name TEXT, email TEXT, phone TEXT,
  role TEXT, email_consent INTEGER);
CREATE TABLE crm_notes (id TEXT PRIMARY KEY, account_id TEXT, body TEXT, author TEXT, created_at TEXT);
CREATE TABLE helpdesk_tickets (id TEXT PRIMARY KEY, requester_email TEXT, subject TEXT,
  description TEXT, status TEXT, priority TEXT, assignee_id TEXT, tags TEXT, created_at TEXT);
CREATE TABLE helpdesk_comments (id TEXT PRIMARY KEY, ticket_id TEXT, body TEXT, public INTEGER,
  author TEXT, created_at TEXT);
CREATE TABLE jira_issues (key TEXT PRIMARY KEY, project TEXT, summary TEXT, description TEXT,
  status TEXT, assignee_id TEXT, priority TEXT, labels TEXT, created_at TEXT);
CREATE TABLE jira_comments (id TEXT PRIMARY KEY, issue_key TEXT, body TEXT, created_at TEXT);
CREATE TABLE gmail_messages (id TEXT PRIMARY KEY, mailbox TEXT, direction TEXT, from_addr TEXT,
  to_addr TEXT, cc TEXT, subject TEXT, body TEXT, thread_id TEXT, created_at TEXT, status TEXT);
CREATE TABLE outlook_messages (id TEXT PRIMARY KEY, mailbox TEXT, direction TEXT, from_addr TEXT,
  to_addr TEXT, subject TEXT, body TEXT, created_at TEXT, status TEXT);
CREATE TABLE slack_channels (id TEXT PRIMARY KEY, name TEXT, purpose TEXT);
CREATE TABLE slack_messages (id TEXT PRIMARY KEY, channel_id TEXT, user TEXT, text TEXT, ts TEXT);
CREATE TABLE calendar_events (id TEXT PRIMARY KEY, title TEXT, start TEXT, end TEXT,
  attendees TEXT, organizer TEXT, location TEXT, status TEXT);
CREATE TABLE drive_files (id TEXT PRIMARY KEY, name TEXT, folder TEXT, mime TEXT, owner TEXT,
  shared_with TEXT, url TEXT);
CREATE TABLE hr_employees (id TEXT PRIMARY KEY, name TEXT, email TEXT, title TEXT, team TEXT,
  manager_id TEXT, slack_handle TEXT, on_call INTEGER);
CREATE TABLE inventory_stock (product_id TEXT, warehouse TEXT, qty INTEGER, reserved INTEGER,
  PRIMARY KEY (product_id, warehouse));
CREATE TABLE inventory_reservations (id TEXT PRIMARY KEY, product_id TEXT, warehouse TEXT,
  qty INTEGER, order_id TEXT, status TEXT, created_at TEXT);
CREATE TABLE inventory_transfers (id TEXT PRIMARY KEY, product_id TEXT, from_warehouse TEXT,
  to_warehouse TEXT, qty INTEGER, created_at TEXT);
CREATE TABLE shipping_shipments (id TEXT PRIMARY KEY, order_id TEXT, type TEXT, carrier TEXT,
  tracking TEXT, status TEXT, address TEXT, items TEXT, label_url TEXT, created_at TEXT);
CREATE TABLE marketing_subscribers (email TEXT PRIMARY KEY, status TEXT, segments TEXT,
  updated_at TEXT);
"""

FIRST = ["Maya", "Liam", "Ava", "Noah", "Zoe", "Ethan", "Priya", "Lucas", "Chloe", "Omar", "Elena",
         "Jonah", "Aisha", "Mateo", "Hannah", "Kenji", "Sofia", "Daniel", "Leah", "Ravi", "Grace",
         "Felix", "Nora", "Tariq", "Ivy", "Samuel", "Mei", "Oscar", "Lina", "Diego"]
LAST = ["Patel", "Nguyen", "Garcia", "Okafor", "Schmidt", "Rossi", "Kim", "Silva", "Cohen",
        "Haddad", "Larsen", "Moreau", "Tanaka", "Brooks", "Ivanova", "Mensah", "Novak", "Reyes",
        "Walsh", "Fischer"]
CITIES = [("Portland", "97201"), ("Denver", "80202"), ("Boulder", "80301"), ("Seattle", "98101"),
          ("Bend", "97701"), ("Salt Lake City", "84101"), ("Missoula", "59801"), ("Asheville", "28801")]
STREETS = ["Pine St", "Cedar Ave", "Summit Rd", "River Ln", "Aspen Way", "Ridge Dr", "Lake Blvd"]
PRODUCTS = [
    ("Trailblazer 2P Tent", "tents", 289.0), ("Summit 4P Tent", "tents", 449.0),
    ("Ultralight Bivy", "tents", 179.0), ("Alpine Down Sleeping Bag", "sleep", 329.0),
    ("Synthetic 30F Sleeping Bag", "sleep", 149.0), ("Insulated Sleeping Pad", "sleep", 119.0),
    ("Foam Sleeping Pad", "sleep", 39.0), ("Ridge 55L Backpack", "packs", 239.0),
    ("Daypack 24L", "packs", 89.0), ("Hydration Vest", "packs", 129.0),
    ("Rain Shell Jacket", "apparel", 199.0), ("Merino Base Layer", "apparel", 85.0),
    ("Down Puffy Jacket", "apparel", 259.0), ("Trail Running Shoes", "footwear", 139.0),
    ("Waterproof Hiking Boots", "footwear", 219.0), ("Wool Hiking Socks", "footwear", 22.0),
    ("Backpacking Stove", "cooking", 69.0), ("Titanium Pot Set", "cooking", 79.0),
    ("Water Filter", "cooking", 45.0), ("Trekking Poles", "gear", 99.0),
    ("Headlamp 400lm", "gear", 49.0), ("Solar Charger", "gear", 89.0),
    ("Camp Chair", "camp", 75.0), ("Camp Table", "camp", 110.0), ("Cooler 45qt", "camp", 249.0),
    ("Climbing Harness", "climb", 69.0), ("Dynamic Rope 60m", "climb", 229.0),
    ("Belay Device", "climb", 29.0), ("Kayak Paddle", "water", 159.0), ("PFD Life Vest", "water", 99.0),
]
TEAMS = {"support": 8, "engineering": 7, "operations": 5, "sales": 5}
WAREHOUSES = ["WH-EAST", "WH-WEST"]
CHANNELS = [("C01", "support", "Customer support coordination"),
            ("C02", "eng-escalations", "Bugs escalated from support to engineering"),
            ("C03", "ops-inventory", "Stock alerts and warehouse transfers"),
            ("C04", "sales-accounts", "Key-account updates for account owners"),
            ("C05", "general", "Company-wide announcements"),
            ("C06", "random", "Off-topic"),
            ("C07", "shipping-issues", "Carrier problems and lost packages"),
            ("C08", "finance", "Refund approvals and invoice questions")]
DOCS = [("Return & Refund Policy 2026.pdf", "policies"), ("Warranty Terms.pdf", "policies"),
        ("Tent Setup Guide.pdf", "guides"), ("Sleeping Bag Care Guide.pdf", "guides"),
        ("Boot Sizing Chart.pdf", "guides"), ("Stove Safety Instructions.pdf", "guides"),
        ("B2B Wholesale Price List Q4.xlsx", "sales"), ("Holiday Shipping Deadlines.pdf", "policies"),
        ("Q3 Board Deck.pptx", "internal"), ("Support Macros.docx", "internal")]


def _rows(conn, table, rows):
    if not rows:
        return
    cols = list(rows[0].keys())
    conn.executemany(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                     [tuple(r[c] for c in cols) for r in rows])


def build(path: Path = WORLD, seed: int = 0) -> Path:
    rng = random.Random(seed)
    DATA.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)

    # --- HR
    emps, eid = [], 1
    for team, n in TEAMS.items():
        for i in range(n):
            fn, ln = FIRST[(eid * 7) % len(FIRST)], LAST[(eid * 3) % len(LAST)]
            emps.append({"id": f"emp_{eid:03d}", "name": f"{fn} {ln}",
                         "email": f"{fn.lower()}.{ln.lower()}@acme-outdoor.com",
                         "title": ("Team Lead" if i == 0 else
                                   {"support": "Support Specialist", "engineering": "Software Engineer",
                                    "operations": "Operations Coordinator", "sales": "Account Manager"}[team]),
                         "team": team, "manager_id": None, "slack_handle": f"@{fn.lower()}{ln[0].lower()}",
                         "on_call": 1 if (team == "engineering" and i == 3) else 0})
            eid += 1
    for team in TEAMS:
        members = [e for e in emps if e["team"] == team]
        for e in members[1:]:
            e["manager_id"] = members[0]["id"]
    _rows(conn, "hr_employees", emps)
    sales = [e for e in emps if e["team"] == "sales"]
    support = [e for e in emps if e["team"] == "support"]
    eng = [e for e in emps if e["team"] == "engineering"]

    # --- products, inventory
    prods = [{"id": f"prd_{i + 1:02d}", "name": n, "category": c, "price": p,
              "sku": f"ACM-{c[:3].upper()}-{i + 1:03d}"} for i, (n, c, p) in enumerate(PRODUCTS)]
    _rows(conn, "shop_products", prods)
    stock = [{"product_id": p["id"], "warehouse": w, "qty": rng.randint(0, 40), "reserved": 0}
             for p in prods for w in WAREHOUSES]
    _rows(conn, "inventory_stock", stock)

    # --- customers, crm, marketing
    custs = []
    for i in range(80):
        fn, ln = FIRST[i % len(FIRST)], LAST[(i * 7 + i // len(FIRST)) % len(LAST)]
        city, zp = CITIES[i % len(CITIES)]
        custs.append({"id": f"cus_{i + 1:03d}", "first_name": fn, "last_name": ln,
                      "email": f"{fn.lower()}.{ln.lower()}{i + 1}@example.com",
                      "phone": f"555-01{i:02d}", "address": f"{100 + i * 7} {STREETS[i % len(STREETS)]}",
                      "city": city, "zip": zp, "created_at": f"2025-{1 + i % 12:02d}-{1 + i % 27:02d}"})
    _rows(conn, "shop_customers", custs)
    accts, contacts = [], []
    for i, c in enumerate(custs):
        accts.append({"id": f"acc_{i + 1:03d}", "name": f"{c['first_name']} {c['last_name']}",
                      "type": "b2c", "owner_employee_id": sales[i % len(sales)]["id"],
                      "tier": "vip" if i % 13 == 0 else "standard", "customer_id": c["id"]})
        contacts.append({"id": f"con_{i + 1:03d}", "account_id": f"acc_{i + 1:03d}",
                         "name": f"{c['first_name']} {c['last_name']}", "email": c["email"],
                         "phone": c["phone"], "role": "customer", "email_consent": 1})
    b2b = ["Summit Guides LLC", "Cascade Outfitters", "Rocky Trail Rentals", "Blue Ridge Scouts",
           "Northwind Lodge", "Desert Peak Tours", "Glacier Adventure Co", "Riverbend Camps"]
    for j, name in enumerate(b2b):
        aid = f"acc_b{j + 1:02d}"
        accts.append({"id": aid, "name": name, "type": "b2b", "owner_employee_id": sales[j % len(sales)]["id"],
                      "tier": "wholesale", "customer_id": None})
        slug = name.lower().replace(" ", "")[:12]
        contacts.append({"id": f"con_b{j + 1:02d}", "account_id": aid, "name": f"{FIRST[j + 3]} {LAST[j + 5]}",
                         "email": f"ap@{slug}.com", "phone": f"555-09{j:02d}", "role": "accounts payable",
                         "email_consent": 1})
    _rows(conn, "crm_accounts", accts)
    _rows(conn, "crm_contacts", contacts)
    _rows(conn, "marketing_subscribers", [
        {"email": c["email"], "status": "subscribed" if i % 4 else "unsubscribed",
         "segments": "newsletter" + (",gear-deals" if i % 3 == 0 else ""), "updated_at": "2026-06-01"}
        for i, c in enumerate(custs)])

    # --- B2B invoices
    invs = []
    for j in range(len(b2b)):
        for k in range(3):
            invs.append({"id": f"inv_{j + 1:02d}{k + 1}", "account_id": f"acc_b{j + 1:02d}",
                         "amount": float(rng.choice([1200, 2450, 3890, 5600, 780])),
                         "status": rng.choice(["open", "paid", "overdue"]),
                         "issued_at": f"2026-{8 + k:02d}-05", "due_date": f"2026-{9 + k:02d}-05",
                         "description": f"Wholesale order batch {k + 1}"})
    _rows(conn, "ledger_invoices", invs)

    # --- orders, items, charges, shipments
    orders, items, charges, ships = [], [], [], []
    oid = 1001
    for i, c in enumerate(custs):
        for k in range(rng.randint(1, 4)):
            status = rng.choices(["pending", "fulfilled", "delivered", "cancelled"], [3, 2, 6, 1])[0]
            lines = rng.sample(prods, rng.randint(1, 3))
            total = 0.0
            for ln, p in enumerate(lines, 1):
                q = rng.choice([1, 1, 1, 2])
                items.append({"order_id": f"ord_{oid}", "line_no": ln, "product_id": p["id"], "qty": q,
                              "unit_price": p["price"]})
                total += q * p["price"]
            addr = f"{c['address']}, {c['city']} {c['zip']}"
            day = f"2026-{9 + (oid % 3):02d}-{1 + oid % 28:02d}"
            orders.append({"id": f"ord_{oid}", "customer_id": c["id"], "status": status, "created_at": day,
                           "ship_address": addr, "total": round(total, 2), "note": None})
            charges.append({"id": f"ch_{oid}A", "order_id": f"ord_{oid}", "customer_id": c["id"],
                            "amount": round(total, 2), "status": "succeeded", "created_at": day,
                            "card_last4": f"{4000 + i:04d}"[-4:]})
            if status in ("fulfilled", "delivered"):
                ships.append({"id": f"shp_{oid}", "order_id": f"ord_{oid}", "type": "outbound",
                              "carrier": rng.choice(["UPS", "FedEx", "USPS"]), "tracking": f"1Z{oid}{i:03d}",
                              "status": "delivered" if status == "delivered" else "in_transit",
                              "address": addr, "items": ",".join(p["id"] for p in lines),
                              "label_url": f"https://labels.acme-outdoor.com/shp_{oid}.pdf", "created_at": day})
            oid += 1
    _rows(conn, "shop_orders", orders)
    _rows(conn, "shop_order_items", items)
    _rows(conn, "payments_charges", charges)
    _rows(conn, "shipping_shipments", ships)

    # --- helpdesk background tickets + gmail inbound
    tickets, msgs = [], []
    subjects = ["Where is my order?", "Question about sizing", "Promo code not working",
                "Change delivery date?", "Product recommendation", "Account login issue"]
    for t in range(40):
        c = custs[(t * 5) % len(custs)]
        tid = f"TCK-{3000 + t}"
        subj = subjects[t % len(subjects)]
        tickets.append({"id": tid, "requester_email": c["email"], "subject": subj,
                        "description": f"Hi, {subj.lower()} Thanks, {c['first_name']}",
                        "status": rng.choice(["open", "pending", "solved", "solved"]),
                        "priority": "normal", "assignee_id": support[t % len(support)]["id"], "tags": "",
                        "created_at": f"2026-11-{1 + t % 28:02d}"})
        msgs.append({"id": f"gm_{t + 1:04d}", "mailbox": "support@acme-outdoor.com", "direction": "in",
                     "from_addr": c["email"], "to_addr": "support@acme-outdoor.com", "cc": None,
                     "subject": subj, "body": f"Hi, {subj.lower()}", "thread_id": f"th_{t + 1:04d}",
                     "created_at": f"2026-11-{1 + t % 28:02d}", "status": "received"})
    _rows(conn, "helpdesk_tickets", tickets)
    _rows(conn, "gmail_messages", msgs)
    _rows(conn, "outlook_messages", [
        {"id": f"ol_{k + 1:03d}", "mailbox": "ops@acme-outdoor.com", "direction": "in",
         "from_addr": rng.choice(emps)["email"], "to_addr": "ops@acme-outdoor.com",
         "subject": s, "body": s, "created_at": f"2026-11-{1 + k:02d}", "status": "received"}
        for k, s in enumerate(["Weekly ops sync notes", "Carrier rate update", "Warehouse audit",
                               "Holiday staffing plan", "Printer out of toner"])])

    # --- jira background
    _rows(conn, "jira_issues", [
        {"key": f"ENG-{100 + k}", "project": "ENG", "summary": s, "description": s, "status": st,
         "assignee_id": eng[k % len(eng)]["id"], "priority": "medium", "labels": "", "created_at": "2026-10-01"}
        for k, (s, st) in enumerate([("Checkout times out on mobile", "In Progress"),
                                     ("Promo codes case-sensitive", "Done"),
                                     ("Order history pagination broken", "To Do"),
                                     ("Size chart images missing", "To Do"),
                                     ("Tracking links 404 for USPS", "In Progress")])])

    # --- slack, calendar, drive
    _rows(conn, "slack_channels", [{"id": a, "name": b, "purpose": c} for a, b, c in CHANNELS])
    _rows(conn, "slack_messages", [
        {"id": f"msg_{k + 1:03d}", "channel_id": CHANNELS[k % 6][0], "user": emps[k % len(emps)]["slack_handle"],
         "text": t, "ts": f"2026-11-{1 + k:02d}T09:00:00"}
        for k, t in enumerate(["Morning all", "Queue is light today", "Deploy at 3pm", "Stock count done",
                               "New price list uploaded", "Lunch?", "Reminder: holiday cutoffs"])])
    _rows(conn, "calendar_events", [
        {"id": f"evt_{k + 1:03d}", "title": t, "start": f"2026-12-{2 + k:02d}T15:00:00",
         "end": f"2026-12-{2 + k:02d}T15:30:00", "attendees": emps[k]["email"], "organizer": emps[k]["email"],
         "location": "Zoom", "status": "confirmed"}
        for k, t in enumerate(["Support standup", "Eng planning", "Ops review", "QBR prep"])])
    _rows(conn, "drive_files", [
        {"id": f"file_{k + 1:03d}", "name": n, "folder": f, "mime": n.rsplit(".", 1)[1],
         "owner": support[0]["email"], "shared_with": "", "url": f"https://drive.acme-outdoor.com/f/file_{k + 1:03d}"}
        for k, (n, f) in enumerate(DOCS)])

    conn.commit()
    _add_extra_services(conn)
    conn.commit()
    conn.close()
    return path


def _add_extra_services(conn) -> None:
    """Tables + seed rows for the distractor services (sprawl/extra_services.json)."""
    spec_path = HERE / "extra_services.json"
    if not spec_path.exists():
        return
    for svc in json.loads(spec_path.read_text())["services"]:
        for t in svc["tables"]:
            cols = ", ".join(f"{c} TEXT" + (" PRIMARY KEY" if k == 0 else "")
                             for k, c in enumerate(t["columns"]))
            conn.execute(f"CREATE TABLE {t['name']} ({cols})")
            for row in t.get("rows", []):
                conn.execute(f"INSERT INTO {t['name']} ({','.join(t['columns'])}) VALUES "
                             f"({','.join('?' * len(t['columns']))})",
                             tuple(str(row.get(c, "")) if row.get(c) is not None else None
                                   for c in t["columns"]))


if __name__ == "__main__":
    p = build()
    conn = sqlite3.connect(p)
    for (t,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
        print(t, conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0])
