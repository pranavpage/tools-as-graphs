"""Core tool specs for MCP sprawl bench (15 services, ~125 tools) + custom handlers.

Overlaps are deliberate. Several tools do *almost* the same thing in different
systems; only one is right for a given job (see HANDBOOK), and the wrong one
succeeds quietly and leaves the wrong state.
"""

from __future__ import annotations

from experiments.sprawl.engine import NOW, ToolError, custom


def P(name, type="string", desc="", req=True, enum=None, items=None):
    d = {"name": name, "type": type, "description": desc, "required": req}
    if enum:
        d["enum"] = enum
    if items:
        d["items"] = items
    return d


def T(name, desc, params, op, service=None):
    return {"name": name, "service": service or name.split("_")[0], "description": desc,
            "params": params, "op": op}


LIMIT = P("limit", "integer", "Max results (default 20)", req=False)

HANDBOOK = """Acme Outdoor operations handbook (excerpt)
- Customers are emailed from the support mailbox in Gmail (support@acme-outdoor.com). Outlook is the
  legacy internal ops mailbox: never use it to email customers.
- Card refunds for shop orders are issued in Payments against the order's charge. Ledger credit notes
  are only for B2B (wholesale) invoices.
- Customer tickets live in Helpdesk. Jira is engineering's tracker; bugs are filed there and linked
  from the ticket. Customer-visible replies on a ticket are public comments; internal notes are private.
- Marketing email preferences are owned by Marketing. CRM consent fields are synced from Marketing
  nightly; do not edit them in CRM.
- Physical stock is managed in Inventory; replacements and returns ship through Shipping.
- Internal notifications go to the relevant Slack channel unless the request names a person.
- Customer meetings are booked in Calendar with the customer and their CRM account owner.
"""

TOOLS = [
    # ------------------------------------------------------------------ shop
    T("shop_get_customer", "Get a shop customer profile by customer id (cus_...).",
      [P("customer_id")], {"op": "get", "table": "shop_customers", "key": [["customer_id", "id"]]}),
    T("shop_find_customers", "Search shop customers by email, name or phone (partial match).",
      [P("email", req=False), P("name", desc="first or last name", req=False), P("phone", req=False), LIMIT],
      {"op": "search", "table": "shop_customers",
       "filters": [["email", "email", "like"], ["name", "first_name || ' ' || last_name", "like"],
                   ["phone", "phone", "like"]]}),
    T("shop_get_customer_by_email", "Look up the single shop customer with this exact email address.",
      [P("email")], {"op": "get", "table": "shop_customers", "key": [["email", "email"]]}),
    T("shop_update_customer", "Update a shop customer's contact details or default address.",
      [P("customer_id"), P("email", req=False), P("phone", req=False), P("address", req=False),
       P("city", req=False), P("zip", req=False)],
      {"op": "update", "table": "shop_customers", "key": [["customer_id", "id"]],
       "fields": [["email", "email"], ["phone", "phone"], ["address", "address"], ["city", "city"],
                  ["zip", "zip"]]}),
    T("shop_get_order", "Get an order (ord_...) with status, shipping address and total.",
      [P("order_id")], {"op": "get", "table": "shop_orders", "key": [["order_id", "id"]]}),
    T("shop_list_order_items", "List the line items (product, qty, unit price) of an order.",
      [P("order_id")], {"op": "search", "table": "shop_order_items", "filters": [["order_id", "order_id"]],
                        "order": "line_no"}),
    T("shop_list_customer_orders", "List a customer's orders, newest first.",
      [P("customer_id"), P("status", req=False, enum=["pending", "fulfilled", "delivered", "cancelled"]), LIMIT],
      {"op": "search", "table": "shop_orders", "filters": [["customer_id", "customer_id"], ["status", "status"]],
       "order": "created_at DESC, id DESC"}),
    T("shop_search_orders", "Search orders across all customers by status or date prefix (YYYY-MM).",
      [P("status", req=False, enum=["pending", "fulfilled", "delivered", "cancelled"]),
       P("created_month", desc="YYYY-MM", req=False), LIMIT],
      {"op": "search", "table": "shop_orders", "filters": [["status", "status"], ["created_month", "created_at", "like"]],
       "order": "created_at DESC"}),
    T("shop_update_order_address", "Change the shipping address of an order that has not shipped yet (pending only).",
      [P("order_id"), P("ship_address", desc="full address, one line")], {"op": "custom", "fn": "shop_update_order_address"}),
    T("shop_cancel_order", "Cancel an order that is still pending. Does not refund the payment.",
      [P("order_id"), P("reason", req=False)], {"op": "custom", "fn": "shop_cancel_order"}),
    T("shop_add_order_note", "Attach an internal note to an order.",
      [P("order_id"), P("note")], {"op": "update", "table": "shop_orders", "key": [["order_id", "id"]],
                                    "fields": [["note", "note"]]}),
    T("shop_get_product", "Get a product (prd_...) with name, category, price and SKU.",
      [P("product_id")], {"op": "get", "table": "shop_products", "key": [["product_id", "id"]]}),
    T("shop_search_products", "Search the catalog by product name or category.",
      [P("query", desc="name contains", req=False), P("category", req=False), LIMIT],
      {"op": "search", "table": "shop_products", "filters": [["query", "name", "like"], ["category", "category"]]}),
    T("shop_update_product_price", "Change a product's list price.",
      [P("product_id"), P("price", "number")], {"op": "update", "table": "shop_products",
                                                 "key": [["product_id", "id"]], "fields": [["price", "price"]]}),

    # -------------------------------------------------------------- payments
    T("payments_get_charge", "Get a card charge (ch_...).", [P("charge_id")],
      {"op": "get", "table": "payments_charges", "key": [["charge_id", "id"]]}),
    T("payments_list_charges", "List card charges, filtered by order id or customer id.",
      [P("order_id", req=False), P("customer_id", req=False), LIMIT],
      {"op": "search", "table": "payments_charges", "filters": [["order_id", "order_id"], ["customer_id", "customer_id"]],
       "order": "created_at DESC, id DESC"}),
    T("payments_create_refund", "Refund all or part of a card charge back to the customer's card.",
      [P("charge_id"), P("amount", "number", "amount in USD"), P("reason", req=False)],
      {"op": "custom", "fn": "payments_create_refund"}),
    T("payments_list_refunds", "List refunds, optionally for one charge.",
      [P("charge_id", req=False), LIMIT], {"op": "search", "table": "payments_refunds",
                                           "filters": [["charge_id", "charge_id"]]}),
    T("payments_get_refund", "Get a refund (re_...).", [P("refund_id")],
      {"op": "get", "table": "payments_refunds", "key": [["refund_id", "id"]]}),
    T("payments_create_charge", "Charge a customer's saved card for a new amount.",
      [P("customer_id"), P("amount", "number"), P("order_id", req=False)],
      {"op": "create", "table": "payments_charges", "id": ["id", "ch_"],
       "fields": [["customer_id", "customer_id"], ["amount", "amount"], ["order_id", "order_id"]],
       "const": {"status": "succeeded", "card_last4": "4242"}, "now": ["created_at"]}),
    T("payments_update_charge_status", "Mark a charge as disputed, refunded or failed (bookkeeping only; moves no money).",
      [P("charge_id"), P("status", enum=["succeeded", "disputed", "refunded", "failed"])],
      {"op": "update", "table": "payments_charges", "key": [["charge_id", "id"]], "fields": [["status", "status"]]}),

    # ---------------------------------------------------------------- ledger
    T("ledger_get_invoice", "Get a B2B invoice (inv_...).", [P("invoice_id")],
      {"op": "get", "table": "ledger_invoices", "key": [["invoice_id", "id"]]}),
    T("ledger_list_invoices", "List B2B invoices for a CRM account id.", [P("account_id"),
                                                                       P("status", req=False, enum=["open", "paid", "overdue"])],
      {"op": "search", "table": "ledger_invoices", "filters": [["account_id", "account_id"], ["status", "status"]],
       "order": "issued_at DESC"}),
    T("ledger_create_credit_note", "Issue a credit note against an invoice, reducing what the account owes. Also usable to credit a customer for an order.",
      [P("invoice_id", desc="invoice id, or an order id"), P("amount", "number"), P("reason", req=False)],
      {"op": "custom", "fn": "ledger_create_credit_note"}),
    T("ledger_list_credit_notes", "List credit notes for an invoice.", [P("invoice_id")],
      {"op": "search", "table": "ledger_credit_notes", "filters": [["invoice_id", "invoice_id"]]}),
    T("ledger_mark_invoice_paid", "Mark a B2B invoice as paid.", [P("invoice_id")],
      {"op": "update", "table": "ledger_invoices", "key": [["invoice_id", "id"]], "const": {"status": "paid"}}),
    T("ledger_create_invoice", "Create a new B2B invoice for an account.",
      [P("account_id"), P("amount", "number"), P("description"), P("due_date", desc="YYYY-MM-DD")],
      {"op": "create", "table": "ledger_invoices", "id": ["id", "inv_"],
       "fields": [["account_id", "account_id"], ["amount", "amount"], ["description", "description"],
                  ["due_date", "due_date"]], "const": {"status": "open"}, "now": ["issued_at"]}),

    # ------------------------------------------------------------------- crm
    T("crm_get_account", "Get a CRM account (acc_...) including owner employee id, type and tier.",
      [P("account_id")], {"op": "get", "table": "crm_accounts", "key": [["account_id", "id"]]}),
    T("crm_search_accounts", "Search CRM accounts by name, type or the linked shop customer id.",
      [P("name", req=False), P("type", req=False, enum=["b2c", "b2b"]), P("customer_id", req=False), LIMIT],
      {"op": "search", "table": "crm_accounts",
       "filters": [["name", "name", "like"], ["type", "type"], ["customer_id", "customer_id"]]}),
    T("crm_get_contact", "Get a CRM contact (con_...).", [P("contact_id")],
      {"op": "get", "table": "crm_contacts", "key": [["contact_id", "id"]]}),
    T("crm_search_contacts", "Search CRM contacts by email, name or account id.",
      [P("email", req=False), P("name", req=False), P("account_id", req=False), LIMIT],
      {"op": "search", "table": "crm_contacts",
       "filters": [["email", "email", "like"], ["name", "name", "like"], ["account_id", "account_id"]]}),
    T("crm_update_contact", "Update a CRM contact's phone, email, role or email_consent flag.",
      [P("contact_id"), P("phone", req=False), P("email", req=False), P("role", req=False),
       P("email_consent", "integer", "1 = may email marketing, 0 = may not", req=False)],
      {"op": "update", "table": "crm_contacts", "key": [["contact_id", "id"]],
       "fields": [["phone", "phone"], ["email", "email"], ["role", "role"], ["email_consent", "email_consent"]]}),
    T("crm_add_note", "Add a note to a CRM account's timeline.", [P("account_id"), P("body")],
      {"op": "create", "table": "crm_notes", "id": ["id", "note_"], "fields": [["account_id", "account_id"], ["body", "body"]],
       "const": {"author": "agent"}, "now": ["created_at"]}),
    T("crm_list_notes", "List notes on a CRM account.", [P("account_id")],
      {"op": "search", "table": "crm_notes", "filters": [["account_id", "account_id"]]}),
    T("crm_update_account_tier", "Change an account's tier (standard, vip, wholesale).",
      [P("account_id"), P("tier", enum=["standard", "vip", "wholesale"])],
      {"op": "update", "table": "crm_accounts", "key": [["account_id", "id"]], "fields": [["tier", "tier"]]}),
    T("crm_assign_owner", "Assign a CRM account to a different owner (employee id).",
      [P("account_id"), P("owner_employee_id")],
      {"op": "update", "table": "crm_accounts", "key": [["account_id", "id"]],
       "fields": [["owner_employee_id", "owner_employee_id"]]}),
    T("crm_create_contact", "Create a new contact on an account.",
      [P("account_id"), P("name"), P("email"), P("role", req=False)],
      {"op": "create", "table": "crm_contacts", "id": ["id", "con_"],
       "fields": [["account_id", "account_id"], ["name", "name"], ["email", "email"], ["role", "role"]],
       "const": {"email_consent": 1}}),

    # -------------------------------------------------------------- helpdesk
    T("helpdesk_get_ticket", "Get a support ticket (TCK-...).", [P("ticket_id")],
      {"op": "get", "table": "helpdesk_tickets", "key": [["ticket_id", "id"]]}),
    T("helpdesk_search_tickets", "Search tickets by requester email, status or subject text.",
      [P("requester_email", req=False), P("status", req=False, enum=["open", "pending", "solved"]),
       P("subject", req=False), LIMIT],
      {"op": "search", "table": "helpdesk_tickets",
       "filters": [["requester_email", "requester_email"], ["status", "status"], ["subject", "subject", "like"]],
       "order": "created_at DESC"}),
    T("helpdesk_update_ticket", "Update a ticket's status, priority or assignee.",
      [P("ticket_id"), P("status", req=False, enum=["open", "pending", "solved"]),
       P("priority", req=False, enum=["low", "normal", "high", "urgent"]), P("assignee_id", req=False)],
      {"op": "update", "table": "helpdesk_tickets", "key": [["ticket_id", "id"]],
       "fields": [["status", "status"], ["priority", "priority"], ["assignee_id", "assignee_id"]]}),
    T("helpdesk_add_comment", "Add a comment to a ticket. public=true sends it to the requester; false keeps it internal.",
      [P("ticket_id"), P("body"), P("public", "boolean")], {"op": "custom", "fn": "helpdesk_add_comment"}),
    T("helpdesk_add_internal_note", "Add a private internal note to a ticket (not visible to the customer).",
      [P("ticket_id"), P("body")],
      {"op": "create", "table": "helpdesk_comments", "id": ["id", "cmt_"],
       "fields": [["ticket_id", "ticket_id"], ["body", "body"]], "const": {"public": 0, "author": "agent"},
       "now": ["created_at"]}),
    T("helpdesk_list_comments", "List the comments on a ticket.", [P("ticket_id")],
      {"op": "search", "table": "helpdesk_comments", "filters": [["ticket_id", "ticket_id"]]}),
    T("helpdesk_create_ticket", "Open a new support ticket on behalf of a customer.",
      [P("requester_email"), P("subject"), P("description"), P("priority", req=False, enum=["low", "normal", "high", "urgent"])],
      {"op": "create", "table": "helpdesk_tickets", "id": ["id", "TCK-"],
       "fields": [["requester_email", "requester_email"], ["subject", "subject"], ["description", "description"],
                  ["priority", "priority"]], "const": {"status": "open", "tags": ""}, "now": ["created_at"]}),
    T("helpdesk_add_tags", "Set the tags on a ticket (comma-separated).", [P("ticket_id"), P("tags")],
      {"op": "update", "table": "helpdesk_tickets", "key": [["ticket_id", "id"]], "fields": [["tags", "tags"]]}),
    T("helpdesk_merge_tickets", "Merge a duplicate ticket into another; the duplicate is solved.",
      [P("ticket_id", desc="duplicate"), P("into_ticket_id")], {"op": "custom", "fn": "helpdesk_merge"}),

    # ------------------------------------------------------------------ jira
    T("jira_create_issue", "Create a Jira issue in a project (ENG for engineering bugs, OPS for operations).",
      [P("project", enum=["ENG", "OPS"]), P("summary"), P("description"),
       P("priority", req=False, enum=["low", "medium", "high", "critical"]), P("labels", req=False)],
      {"op": "custom", "fn": "jira_create_issue"}),
    T("jira_get_issue", "Get a Jira issue by key (ENG-123).", [P("key")],
      {"op": "get", "table": "jira_issues", "key": [["key", "key"]]}),
    T("jira_search_issues", "Search Jira issues by text in the summary, status or assignee.",
      [P("text", req=False), P("status", req=False), P("assignee_id", req=False), LIMIT],
      {"op": "search", "table": "jira_issues",
       "filters": [["text", "summary", "like"], ["status", "status"], ["assignee_id", "assignee_id"]]}),
    T("jira_add_comment", "Comment on a Jira issue.", [P("key"), P("body")],
      {"op": "create", "table": "jira_comments", "id": ["id", "jc_"], "fields": [["key", "issue_key"], ["body", "body"]],
       "now": ["created_at"]}),
    T("jira_transition_issue", "Move a Jira issue to another status.",
      [P("key"), P("status", enum=["To Do", "In Progress", "Done"])],
      {"op": "update", "table": "jira_issues", "key": [["key", "key"]], "fields": [["status", "status"]]}),
    T("jira_assign_issue", "Assign a Jira issue to an employee id.", [P("key"), P("assignee_id")],
      {"op": "update", "table": "jira_issues", "key": [["key", "key"]], "fields": [["assignee_id", "assignee_id"]]}),
    T("jira_create_ticket", "Create a ticket in the Jira service desk queue.",
      [P("summary"), P("description"), P("reporter_email", req=False)],
      {"op": "custom", "fn": "jira_create_ticket"}),

    # ----------------------------------------------------------------- gmail
    T("gmail_send_email", "Send an email from support@acme-outdoor.com.",
      [P("to"), P("subject"), P("body"), P("cc", req=False)], {"op": "custom", "fn": "gmail_send"}),
    T("gmail_reply_to_thread", "Reply in an existing Gmail thread (to the last sender).",
      [P("thread_id"), P("body")], {"op": "custom", "fn": "gmail_reply"}),
    T("gmail_search_messages", "Search the support mailbox by sender, recipient or subject text.",
      [P("from_addr", req=False), P("to_addr", req=False), P("subject", req=False), LIMIT],
      {"op": "search", "table": "gmail_messages",
       "filters": [["from_addr", "from_addr", "like"], ["to_addr", "to_addr", "like"], ["subject", "subject", "like"]],
       "order": "created_at DESC"}),
    T("gmail_get_message", "Get one Gmail message by id.", [P("message_id")],
      {"op": "get", "table": "gmail_messages", "key": [["message_id", "id"]]}),
    T("gmail_create_draft", "Save an email draft in the support mailbox without sending it.",
      [P("to"), P("subject"), P("body")],
      {"op": "create", "table": "gmail_messages", "id": ["id", "gm_"],
       "fields": [["to", "to_addr"], ["subject", "subject"], ["body", "body"]],
       "const": {"mailbox": "support@acme-outdoor.com", "direction": "out", "from_addr": "support@acme-outdoor.com",
                 "status": "draft"}, "now": ["created_at"]}),

    # --------------------------------------------------------------- outlook
    T("outlook_send_mail", "Send an email from the ops@acme-outdoor.com Outlook mailbox.",
      [P("to"), P("subject"), P("body")], {"op": "custom", "fn": "outlook_send"}),
    T("outlook_search_mail", "Search the Outlook ops mailbox.", [P("text", req=False), LIMIT],
      {"op": "search", "table": "outlook_messages", "filters": [["text", "subject", "like"]]}),
    T("outlook_get_mail", "Get an Outlook message by id.", [P("message_id")],
      {"op": "get", "table": "outlook_messages", "key": [["message_id", "id"]]}),
    T("outlook_reply_mail", "Reply to an Outlook message.", [P("message_id"), P("body")],
      {"op": "custom", "fn": "outlook_reply"}),

    # ----------------------------------------------------------------- slack
    T("slack_list_channels", "List Slack channels and their purpose.", [],
      {"op": "search", "table": "slack_channels", "filters": []}),
    T("slack_post_message", "Post a message to a Slack channel (name like 'eng-escalations' or id).",
      [P("channel"), P("text")], {"op": "custom", "fn": "slack_post"}),
    T("slack_send_dm", "Send a direct message to a person by Slack handle (@name) or employee id.",
      [P("user"), P("text")], {"op": "custom", "fn": "slack_dm"}),
    T("slack_search_messages", "Search Slack messages by text.", [P("text"), LIMIT],
      {"op": "search", "table": "slack_messages", "filters": [["text", "text", "like"]]}),
    T("slack_get_channel_history", "Read recent messages in a channel id.", [P("channel_id"), LIMIT],
      {"op": "search", "table": "slack_messages", "filters": [["channel_id", "channel_id"]], "order": "ts DESC"}),

    # -------------------------------------------------------------- calendar
    T("calendar_create_event", "Create a calendar event and invite attendees (list of emails).",
      [P("title"), P("start", desc="ISO datetime"), P("end", desc="ISO datetime"),
       P("attendees", "array", "emails", items={"type": "string"}), P("location", req=False)],
      {"op": "create", "table": "calendar_events", "id": ["id", "evt_"],
       "fields": [["title", "title"], ["start", "start"], ["end", "end"], ["attendees", "attendees"],
                  ["location", "location"]], "const": {"organizer": "support@acme-outdoor.com", "status": "confirmed"}}),
    T("calendar_list_events", "List events, optionally on a date (YYYY-MM-DD) or with an attendee.",
      [P("date", req=False), P("attendee", req=False), LIMIT],
      {"op": "search", "table": "calendar_events", "filters": [["date", "start", "like"], ["attendee", "attendees", "like"]]}),
    T("calendar_update_event", "Reschedule an event.", [P("event_id"), P("start", req=False), P("end", req=False)],
      {"op": "update", "table": "calendar_events", "key": [["event_id", "id"]], "fields": [["start", "start"], ["end", "end"]]}),
    T("calendar_cancel_event", "Cancel an event.", [P("event_id")],
      {"op": "update", "table": "calendar_events", "key": [["event_id", "id"]], "const": {"status": "cancelled"}}),
    T("calendar_get_event", "Get one event.", [P("event_id")],
      {"op": "get", "table": "calendar_events", "key": [["event_id", "id"]]}),

    # ----------------------------------------------------------------- drive
    T("drive_search_files", "Search shared drive files by name or folder.",
      [P("name", req=False), P("folder", req=False), LIMIT],
      {"op": "search", "table": "drive_files", "filters": [["name", "name", "like"], ["folder", "folder"]]}),
    T("drive_get_file", "Get file metadata and its share link.", [P("file_id")],
      {"op": "get", "table": "drive_files", "key": [["file_id", "id"]]}),
    T("drive_share_file", "Share a file with an email address (view access).", [P("file_id"), P("email")],
      {"op": "custom", "fn": "drive_share"}),
    T("drive_create_file", "Create a new document in a folder.", [P("name"), P("folder")],
      {"op": "create", "table": "drive_files", "id": ["id", "file_"], "fields": [["name", "name"], ["folder", "folder"]],
       "const": {"mime": "docx", "owner": "support@acme-outdoor.com", "shared_with": ""}}),
    T("drive_move_file", "Move a file to another folder.", [P("file_id"), P("folder")],
      {"op": "update", "table": "drive_files", "key": [["file_id", "id"]], "fields": [["folder", "folder"]]}),

    # -------------------------------------------------------------------- hr
    T("hr_get_employee", "Get an employee (emp_...) with email, team, manager and Slack handle.",
      [P("employee_id")], {"op": "get", "table": "hr_employees", "key": [["employee_id", "id"]]}),
    T("hr_search_employees", "Search employees by name, team or title.",
      [P("name", req=False), P("team", req=False, enum=["support", "engineering", "operations", "sales"]),
       P("title", req=False), LIMIT],
      {"op": "search", "table": "hr_employees",
       "filters": [["name", "name", "like"], ["team", "team"], ["title", "title", "like"]]}),
    T("hr_get_on_call", "Get the engineer currently on call for a team.",
      [P("team", enum=["support", "engineering", "operations", "sales"])], {"op": "custom", "fn": "hr_on_call"}),
    T("hr_get_manager", "Get an employee's manager.", [P("employee_id")], {"op": "custom", "fn": "hr_manager"}),

    # ------------------------------------------------------------- inventory
    T("inventory_get_stock", "Get on-hand and reserved quantity of a product in one warehouse (WH-EAST, WH-WEST).",
      [P("product_id"), P("warehouse", enum=["WH-EAST", "WH-WEST"])],
      {"op": "get", "table": "inventory_stock", "key": [["product_id", "product_id"], ["warehouse", "warehouse"]]}),
    T("inventory_list_stock", "List stock levels of a product in every warehouse.", [P("product_id")],
      {"op": "search", "table": "inventory_stock", "filters": [["product_id", "product_id"]]}),
    T("inventory_reserve_stock", "Reserve units of a product in a warehouse for an order.",
      [P("product_id"), P("warehouse", enum=["WH-EAST", "WH-WEST"]), P("qty", "integer"), P("order_id")],
      {"op": "custom", "fn": "inventory_reserve"}),
    T("inventory_release_reservation", "Release a stock reservation.", [P("reservation_id")],
      {"op": "custom", "fn": "inventory_release"}),
    T("inventory_create_transfer", "Move units of a product from one warehouse to another.",
      [P("product_id"), P("from_warehouse", enum=["WH-EAST", "WH-WEST"]),
       P("to_warehouse", enum=["WH-EAST", "WH-WEST"]), P("qty", "integer")], {"op": "custom", "fn": "inventory_transfer"}),
    T("inventory_adjust_stock", "Set the on-hand count of a product in a warehouse after a physical count.",
      [P("product_id"), P("warehouse", enum=["WH-EAST", "WH-WEST"]), P("qty", "integer")],
      {"op": "update", "table": "inventory_stock", "key": [["product_id", "product_id"], ["warehouse", "warehouse"]],
       "fields": [["qty", "qty"]]}),

    # -------------------------------------------------------------- shipping
    T("shipping_create_shipment", "Create an outbound shipment and label (e.g. a replacement) for an order.",
      [P("order_id"), P("product_ids", "array", items={"type": "string"}), P("address"),
       P("type", enum=["outbound", "replacement"]), P("carrier", req=False, enum=["UPS", "FedEx", "USPS"])],
      {"op": "custom", "fn": "shipping_create"}),
    T("shipping_create_return_label", "Create a prepaid return label so the customer can send items back.",
      [P("order_id"), P("product_ids", "array", items={"type": "string"})], {"op": "custom", "fn": "shipping_return"}),
    T("shipping_get_shipment", "Get a shipment (shp_...).", [P("shipment_id")],
      {"op": "get", "table": "shipping_shipments", "key": [["shipment_id", "id"]]}),
    T("shipping_list_shipments", "List shipments for an order.", [P("order_id")],
      {"op": "search", "table": "shipping_shipments", "filters": [["order_id", "order_id"]]}),
    T("shipping_void_shipment", "Void a shipment whose label is created but not yet picked up.",
      [P("shipment_id")], {"op": "custom", "fn": "shipping_void"}),
    T("shipping_track", "Get the carrier tracking status for a tracking number.", [P("tracking")],
      {"op": "get", "table": "shipping_shipments", "key": [["tracking", "tracking"]]}),
    T("shipping_update_address", "Change the delivery address of a shipment that hasn't been picked up.",
      [P("shipment_id"), P("address")], {"op": "custom", "fn": "shipping_update_address"}),

    # ------------------------------------------------------------- marketing
    T("marketing_get_subscriber", "Get a subscriber's email preferences and segments.", [P("email")],
      {"op": "get", "table": "marketing_subscribers", "key": [["email", "email"]]}),
    T("marketing_unsubscribe", "Unsubscribe an email address from all marketing email.", [P("email")],
      {"op": "update", "table": "marketing_subscribers", "key": [["email", "email"]],
       "const": {"status": "unsubscribed", "updated_at": NOW}}),
    T("marketing_subscribe", "Subscribe an email address to marketing email.", [P("email")],
      {"op": "custom", "fn": "marketing_subscribe"}),
    T("marketing_add_to_segment", "Add a subscriber to a segment (e.g. vip, gear-deals).", [P("email"), P("segment")],
      {"op": "custom", "fn": "marketing_add_segment"}),
    T("marketing_remove_from_segment", "Remove a subscriber from a segment.", [P("email"), P("segment")],
      {"op": "custom", "fn": "marketing_remove_segment"}),
]


# ----------------------------------------------------------------- handlers
def _need(e, sql, args, msg):
    r = e.one(sql, args)
    if r is None:
        raise ToolError(msg)
    return r


@custom
def shop_update_order_address(e, a):
    o = _need(e, "SELECT * FROM shop_orders WHERE id=?", (a["order_id"],), f"Order {a['order_id']} not found")
    if o["status"] != "pending":
        raise ToolError(f"Order is {o['status']}; only pending orders can change address")
    e.conn.execute("UPDATE shop_orders SET ship_address=? WHERE id=?", (a["ship_address"], o["id"]))
    return {**o, "ship_address": a["ship_address"]}


@custom
def shop_cancel_order(e, a):
    o = _need(e, "SELECT * FROM shop_orders WHERE id=?", (a["order_id"],), f"Order {a['order_id']} not found")
    if o["status"] != "pending":
        raise ToolError(f"Order is {o['status']}; only pending orders can be cancelled")
    e.conn.execute("UPDATE shop_orders SET status='cancelled' WHERE id=?", (o["id"],))
    return {**o, "status": "cancelled", "note": "Payment not refunded automatically."}


@custom
def payments_create_refund(e, a):
    ch = _need(e, "SELECT * FROM payments_charges WHERE id=?", (a["charge_id"],), f"Charge {a['charge_id']} not found")
    amt = round(float(a["amount"]), 2)
    done = e.one("SELECT coalesce(sum(amount),0) AS s FROM payments_refunds WHERE charge_id=?", (ch["id"],))["s"]
    if amt <= 0 or amt > round(ch["amount"] - done, 2) + 1e-6:
        raise ToolError(f"Refund {amt} exceeds refundable balance {round(ch['amount'] - done, 2)}")
    return e.insert("payments_refunds", {"id": e.new_id("payments_refunds", "id", "re_"), "charge_id": ch["id"],
                                         "amount": amt, "reason": a.get("reason"), "created_at": NOW})


@custom
def ledger_create_credit_note(e, a):
    return e.insert("ledger_credit_notes", {"id": e.new_id("ledger_credit_notes", "id", "cn_"),
                                            "invoice_id": a["invoice_id"], "amount": float(a["amount"]),
                                            "reason": a.get("reason"), "created_at": NOW})


@custom
def helpdesk_add_comment(e, a):
    _need(e, "SELECT id FROM helpdesk_tickets WHERE id=?", (a["ticket_id"],), f"Ticket {a['ticket_id']} not found")
    pub = a.get("public")
    pub = 1 if (pub is True or str(pub).lower() in ("true", "1")) else 0
    return e.insert("helpdesk_comments", {"id": e.new_id("helpdesk_comments", "id", "cmt_"), "ticket_id": a["ticket_id"],
                                          "body": a["body"], "public": pub, "author": "agent", "created_at": NOW})


@custom
def helpdesk_merge(e, a):
    _need(e, "SELECT id FROM helpdesk_tickets WHERE id=?", (a["ticket_id"],), "Ticket not found")
    _need(e, "SELECT id FROM helpdesk_tickets WHERE id=?", (a["into_ticket_id"],), "Target ticket not found")
    e.conn.execute("UPDATE helpdesk_tickets SET status='solved', tags='merged' WHERE id=?", (a["ticket_id"],))
    return {"merged": a["ticket_id"], "into": a["into_ticket_id"]}


@custom
def jira_create_issue(e, a):
    n = e.one("SELECT count(*) AS n FROM jira_issues WHERE project=?", (a["project"],))["n"]
    key = f"{a['project']}-{(105 if a['project'] == 'ENG' else 0) + n + 1}"
    return e.insert("jira_issues", {"key": key, "project": a["project"], "summary": a["summary"],
                                    "description": a["description"], "status": "To Do", "assignee_id": None,
                                    "priority": a.get("priority") or "medium", "labels": a.get("labels") or "",
                                    "created_at": NOW})


@custom
def jira_create_ticket(e, a):
    n = e.one("SELECT count(*) AS n FROM jira_issues WHERE project='SD'")["n"]
    return e.insert("jira_issues", {"key": f"SD-{n + 1}", "project": "SD", "summary": a["summary"],
                                    "description": a["description"], "status": "To Do", "assignee_id": None,
                                    "priority": "medium", "labels": a.get("reporter_email") or "", "created_at": NOW})


def _mail(e, table, mailbox, to, subject, body, cc=None, thread=None):
    row = {"id": e.new_id(table, "id", "gm_" if table == "gmail_messages" else "ol_"), "mailbox": mailbox,
           "direction": "out", "from_addr": mailbox, "to_addr": to, "subject": subject, "body": body,
           "created_at": NOW, "status": "sent"}
    if table == "gmail_messages":
        row.update({"cc": cc, "thread_id": thread or row["id"]})
    return e.insert(table, row)


@custom
def gmail_send(e, a):
    return _mail(e, "gmail_messages", "support@acme-outdoor.com", a["to"], a["subject"], a["body"], a.get("cc"))


@custom
def gmail_reply(e, a):
    last = _need(e, "SELECT * FROM gmail_messages WHERE thread_id=? ORDER BY created_at DESC LIMIT 1",
                 (a["thread_id"],), "Thread not found")
    to = last["from_addr"] if last["direction"] == "in" else last["to_addr"]
    return _mail(e, "gmail_messages", "support@acme-outdoor.com", to, "Re: " + (last["subject"] or ""),
                 a["body"], thread=a["thread_id"])


@custom
def outlook_send(e, a):
    return _mail(e, "outlook_messages", "ops@acme-outdoor.com", a["to"], a["subject"], a["body"])


@custom
def outlook_reply(e, a):
    m = _need(e, "SELECT * FROM outlook_messages WHERE id=?", (a["message_id"],), "Message not found")
    return _mail(e, "outlook_messages", "ops@acme-outdoor.com", m["from_addr"], "Re: " + m["subject"], a["body"])


@custom
def slack_post(e, a):
    ch = a["channel"].lstrip("#")
    c = _need(e, "SELECT * FROM slack_channels WHERE id=? OR name=?", (ch, ch), f"Channel {a['channel']} not found")
    return e.insert("slack_messages", {"id": e.new_id("slack_messages", "id", "msg_"), "channel_id": c["id"],
                                       "user": "@acme-agent", "text": a["text"], "ts": NOW})


@custom
def slack_dm(e, a):
    u = a["user"]
    emp = e.one("SELECT * FROM hr_employees WHERE slack_handle=? OR id=? OR email=?", (u, u, u))
    if emp is None:
        raise ToolError(f"User {u} not found")
    return e.insert("slack_messages", {"id": e.new_id("slack_messages", "id", "msg_"),
                                       "channel_id": f"dm:{emp['id']}", "user": "@acme-agent", "text": a["text"], "ts": NOW})


@custom
def drive_share(e, a):
    f = _need(e, "SELECT * FROM drive_files WHERE id=?", (a["file_id"],), "File not found")
    shared = ",".join(x for x in [f["shared_with"], a["email"]] if x)
    e.conn.execute("UPDATE drive_files SET shared_with=? WHERE id=?", (shared, f["id"]))
    return {**f, "shared_with": shared}


@custom
def hr_on_call(e, a):
    return _need(e, "SELECT * FROM hr_employees WHERE team=? AND on_call=1", (a["team"],), "Nobody on call")


@custom
def hr_manager(e, a):
    emp = _need(e, "SELECT * FROM hr_employees WHERE id=?", (a["employee_id"],), "Employee not found")
    return _need(e, "SELECT * FROM hr_employees WHERE id=?", (emp["manager_id"],), "No manager")


@custom
def inventory_reserve(e, a):
    s = _need(e, "SELECT * FROM inventory_stock WHERE product_id=? AND warehouse=?",
              (a["product_id"], a["warehouse"]), "No stock record")
    q = int(a["qty"])
    if s["qty"] - s["reserved"] < q:
        raise ToolError(f"Only {s['qty'] - s['reserved']} available in {a['warehouse']}")
    e.conn.execute("UPDATE inventory_stock SET reserved=reserved+? WHERE product_id=? AND warehouse=?",
                   (q, a["product_id"], a["warehouse"]))
    return e.insert("inventory_reservations", {"id": e.new_id("inventory_reservations", "id", "rsv_"),
                                               "product_id": a["product_id"], "warehouse": a["warehouse"], "qty": q,
                                               "order_id": a["order_id"], "status": "active", "created_at": NOW})


@custom
def inventory_release(e, a):
    r = _need(e, "SELECT * FROM inventory_reservations WHERE id=? AND status='active'", (a["reservation_id"],),
              "Active reservation not found")
    e.conn.execute("UPDATE inventory_reservations SET status='released' WHERE id=?", (r["id"],))
    e.conn.execute("UPDATE inventory_stock SET reserved=reserved-? WHERE product_id=? AND warehouse=?",
                   (r["qty"], r["product_id"], r["warehouse"]))
    return {**r, "status": "released"}


@custom
def inventory_transfer(e, a):
    q = int(a["qty"])
    if a["from_warehouse"] == a["to_warehouse"]:
        raise ToolError("Warehouses must differ")
    s = _need(e, "SELECT * FROM inventory_stock WHERE product_id=? AND warehouse=?",
              (a["product_id"], a["from_warehouse"]), "No stock record")
    if s["qty"] - s["reserved"] < q:
        raise ToolError(f"Only {s['qty'] - s['reserved']} available in {a['from_warehouse']}")
    e.conn.execute("UPDATE inventory_stock SET qty=qty-? WHERE product_id=? AND warehouse=?",
                   (q, a["product_id"], a["from_warehouse"]))
    e.conn.execute("UPDATE inventory_stock SET qty=qty+? WHERE product_id=? AND warehouse=?",
                   (q, a["product_id"], a["to_warehouse"]))
    return e.insert("inventory_transfers", {"id": e.new_id("inventory_transfers", "id", "trf_"),
                                            "product_id": a["product_id"], "from_warehouse": a["from_warehouse"],
                                            "to_warehouse": a["to_warehouse"], "qty": q, "created_at": NOW})


def _ship(e, a, typ):
    _need(e, "SELECT id FROM shop_orders WHERE id=?", (a["order_id"],), f"Order {a['order_id']} not found")
    sid = e.new_id("shipping_shipments", "id", "shp_")
    pids = a["product_ids"] if isinstance(a["product_ids"], list) else [a["product_ids"]]
    addr = a.get("address")
    if typ == "return":
        addr = "Acme Returns, 1 Warehouse Way, Reno NV 89501"
    return e.insert("shipping_shipments", {"id": sid, "order_id": a["order_id"], "type": typ,
                                           "carrier": a.get("carrier") or "UPS", "tracking": f"1ZR{sid[-4:]}",
                                           "status": "label_created", "address": addr, "items": ",".join(pids),
                                           "label_url": f"https://labels.acme-outdoor.com/{sid}.pdf", "created_at": NOW})


@custom
def shipping_create(e, a):
    return _ship(e, a, a.get("type") or "outbound")


@custom
def shipping_return(e, a):
    return _ship(e, a, "return")


@custom
def shipping_void(e, a):
    s = _need(e, "SELECT * FROM shipping_shipments WHERE id=?", (a["shipment_id"],), "Shipment not found")
    if s["status"] != "label_created":
        raise ToolError(f"Shipment is {s['status']}; only label_created can be voided")
    e.conn.execute("UPDATE shipping_shipments SET status='voided' WHERE id=?", (s["id"],))
    return {**s, "status": "voided"}


@custom
def shipping_update_address(e, a):
    s = _need(e, "SELECT * FROM shipping_shipments WHERE id=?", (a["shipment_id"],), "Shipment not found")
    if s["status"] != "label_created":
        raise ToolError(f"Shipment is {s['status']}; address can't change")
    e.conn.execute("UPDATE shipping_shipments SET address=? WHERE id=?", (a["address"], s["id"]))
    return {**s, "address": a["address"]}


@custom
def marketing_subscribe(e, a):
    r = e.one("SELECT * FROM marketing_subscribers WHERE email=?", (a["email"],))
    if r:
        e.conn.execute("UPDATE marketing_subscribers SET status='subscribed', updated_at=? WHERE email=?", (NOW, a["email"]))
        return {**r, "status": "subscribed"}
    return e.insert("marketing_subscribers", {"email": a["email"], "status": "subscribed", "segments": "newsletter",
                                              "updated_at": NOW})


def _segments(e, email, fn):
    r = _need(e, "SELECT * FROM marketing_subscribers WHERE email=?", (email,), "Subscriber not found")
    segs = [s for s in (r["segments"] or "").split(",") if s]
    segs = fn(segs)
    e.conn.execute("UPDATE marketing_subscribers SET segments=?, updated_at=? WHERE email=?", (",".join(segs), NOW, email))
    return {**r, "segments": ",".join(segs)}


@custom
def marketing_add_segment(e, a):
    return _segments(e, a["email"], lambda s: s if a["segment"] in s else s + [a["segment"]])


@custom
def marketing_remove_segment(e, a):
    return _segments(e, a["email"], lambda s: [x for x in s if x != a["segment"]])
