# MCP sprawl bench: graph shortlist vs Anthropic tool search

Dec 10, 2026. Agent: Claude Haiku 5.5. No user simulator: each task is a single instruction, scored on the final database state.

**Short answer.** On a 294-tool toolbox, the Relate graph shortlist with a `find_tools` fallback beats Anthropic's built-in BM25 tool search clearly:

| vs Anthropic tool search (BM25, `defer_loading`) | Success | Input tokens | Cost (cached) |
|---|---|---|---|
| **graph top-10 + find_tools** (all 29 test tasks) | **+28 pts** (+12 to +43): 97% vs 69% | **−59%** | **−28%** |
| same, workflows seen in training (20 tasks) | +42 pts: 100% vs 57% | −73% | −51% |
| same, unseen workflows (9 tasks) | −6 pts (−22 to +11, n.s.): 89% vs 94% | −13% | +39% |

Against showing all 294 tools: same success on seen workflows (100% vs 100%) with **94% fewer input tokens** (15k vs 282k per task) and 68% lower cost even with prompt caching.

But much of the gain over BM25 comes from *how* our retrieval works, not from the graph. A plain text-similarity top-10 plus the same `find_tools` (dense embeddings, no graph) also scores 100%. The graph's specific value shows on **repeated workflows**: it reaches the same 100% with **half the tokens** of the text version (15k vs 30k) and **no search calls at all**, because the shortlist already holds the whole workflow. On workflows it has never seen, it is slightly worse than text retrieval.

Tables: [`analysis.md`](analysis.md) · traces: [`traces.jsonl`](traces.jsonl) · graph: [`graph.rl`](graph.rl) · code: [`experiments/sprawl/`](../../experiments/sprawl/)

## 1. The bench

**World.** A SQLite database for a fictional outdoor-gear company, Acme Outdoor ([`experiments/sprawl/world.py`](../../experiments/sprawl/world.py)): 80 customers, 199 orders with charges and shipments, 8 B2B accounts with invoices, tickets, mailboxes, Slack, calendar, drive, HR, inventory in 2 warehouses, and marketing lists. It is generated deterministically from code.

**Tools: 294 across 30 services.**
- **15 core services, 99 tools, hand-written** ([`experiments/sprawl/tools_core.py`](../../experiments/sprawl/tools_core.py)). Overlaps are deliberate: Gmail (customer email) vs Outlook (legacy ops mailbox); Payments refunds vs Ledger credit notes (B2B only); Helpdesk tickets vs Jira; Marketing opt-outs vs CRM consent fields; `helpdesk_add_comment(public)` vs `helpdesk_add_internal_note`; `gmail_send_email` vs `gmail_create_draft`.
- **15 extra services, 195 tools, generated once by Claude Opus 5.5 and committed** ([`experiments/sprawl/extra_services.json`](../../experiments/sprawl/extra_services.json)). Some are look-alikes: `paypal_refund_captured_payment`, a legacy `freshdesk_*` helpdesk, `sms_send_message`, `quickbooks_create_refund_receipt`. The rest are unrelated: GitHub, wiki, expenses, recruiting, procurement, analytics, ads, social, surveys, legal, IT assets. **All of them work**: reads return data and writes change state. Picking a look-alike succeeds quietly and leaves the wrong state.
- A short company handbook in the system prompt says which system owns what. It is the same in every condition.

**Tasks.** 13 workflow templates ([`experiments/sprawl/tasks.py`](../../experiments/sprawl/tasks.py)), each 3–8 calls across 2–5 services. Examples: refund a damaged item and reply on the ticket; reserve stock, ship a replacement and email the tracking number; escalate a bug to Jira with a link on the ticket and a Slack post; book a call with the customer's CRM account owner; issue a B2B credit note and email accounts payable.
- **Checking:** each task has a database checker for the required effects, plus a **collateral check**: any write outside the template's allowed tables fails the task (Outlook, PayPal, SMS, Freshdesk, QuickBooks, Ledger for consumers, CRM consent, …). Harmless extras (notes, comments, Slack posts, support-mailbox emails) are allowed.
- **Validation:** every task has a reference solution. An oracle replays it, and all 59 tasks pass their checker while a do-nothing run fails all 59 ([`experiments/sprawl/oracle.py`](../../experiments/sprawl/oracle.py)).
- **Split:** 10 templates are "seen" (3 training + 2 test instances each) and 3 are "unseen" (3 test instances each, no training runs). That gives 30 training and 29 test tasks.

**Graph.** Built in Relate from the 60 training runs (all tools, 2 attempts × 30 tasks, all successful): `Tool`, `Service`, `Run` nodes; `USED`, `FOLLOWED_BY`, `IN_SERVICE` edges; vector indexes on the run instruction and the tool description ([`experiments/sprawl/graph.py`](../../experiments/sprawl/graph.py)).
- **Graph shortlist:** the 5 most similar past runs, then the tools they used weighted by similarity, then one `FOLLOWED_BY` hop, then the top 10 (back-filled with text matches if the graph is thin).
- **`find_tools(need)`:** dense text match over all 294 tools, plus the graph successors of the last tool called; adds 5 tools per call.

**Conditions** (29 test tasks × 2 attempts = 58 runs each):

| Condition | What the agent sees |
|---|---|
| all | all 294 tools (prompt-cached) |
| search | Anthropic's `tool_search_tool_bm25`, all 294 tools `defer_loading: true` (Anthropic SDK directly) |
| text | the 10 tools whose descriptions are closest to the instruction |
| text_find | text top-10 + `find_tools` (text only) |
| graph | graph top-10 |
| graph_find | graph top-10 + `find_tools` (text + graph successors) |
| right | only the tools in the reference solution |

## 2. Results (test, 58 runs per condition)

| Condition | Success | Seen (40) | Unseen (18) | Input tokens / task | Prompt / call | Cost / task cached (uncached) | Search/find calls |
|---|---|---|---|---|---|---|---|
| all 294 tools | **100%** | 100% | 100% | 274k | 54k | $0.0037 ($0.0279) | – |
| Anthropic tool search | 69% | 57% | 94% | 50k | 11k | $0.0023 ($0.0058) | 4.5 |
| text top-10 | 3% | 5% | 0% | 8k | 3k | $0.0009 | – |
| text top-10 + find_tools | **100%** | 100% | 100% | 29k | 6k | $0.0024 ($0.0035) | 2.0 |
| graph top-10 | 69% | **100%** | 0% | 13k | 3k | $0.0012 | – |
| **graph top-10 + find_tools** | **97%** | **100%** | 89% | **20k** | 4k | **$0.0016** ($0.0026) | 0.7 |
| right tools only | 83% | 75% | 100% | 9k | 3k | $0.0009 | – |

Average time per task was 8–12 s in every condition; tool search was the slowest (12 s).

## 3. What the traces show

- **Haiku 5.5 is not confused by 294 tools here either.** With all tools it solved 58/58 and never wrote to a look-alike system. Only one run in the whole test set, under tool search, wrote to a wrong system (Freshdesk). The accuracy story is still not "too many tools confuse the model"; it is **"retrieval that misses the right tool breaks the task."**
- **BM25 tool search fails by not finding the right tool.** Its 18 failures are all retrieval misses that end with the agent giving up politely:
  - A search for "send email Gmail support customer" surfaced `gmail_create_draft` but not `gmail_send_email`, so the agent saved a draft and stopped (3 runs).
  - It never surfaced the HR lookup, so it couldn't find the account owner's email.
  - It pulled in the legacy `freshdesk_*` tools for tickets (22 calls to look-alike services in total).
  - It did best on unseen workflows (94%), which have short, distinctive tool names.
- **The graph wins on repeated workflows.** On seen templates the top-10 graph shortlist already contained every tool needed: 100% success with zero `find_tools` calls, ~15k tokens per task. The offline check predicted this (top-10 covered every needed tool in 20/20 seen test tasks, against 10% for text similarity).
- **On unseen workflows the graph has nothing to offer.** Without the fallback, graph top-10 scores 0/18. With `find_tools` it recovers to 16/18. The two misses were `oncall_page`, where the agent never DMed the on-call engineer the issue key. Here the graph's start set is a worse place to begin than the text top-10: 31k vs 24k tokens and 89% vs 100% success.
- **"Right tools only" is again not a ceiling** (83%). The reference solution can skip lookups because it knows the product id from the task setup, so the right-tools agent can't find the product in missing-item and return tasks. Same lesson as tau3: a real agent needs the lookup tools too.

## 4. Verdict

- **vs Anthropic BM25 tool search:** graph + `find_tools` is **better on accuracy (+28 pts) and tokens (−59%)**, mostly on repeated workflows (+42 pts, −73% tokens). It is level or slightly worse on unseen workflows.
- **vs all tools:** −3 pts (not significant), −92% tokens, −55% cost even with prompt caching; −94% tokens on seen workflows at equal success.
- **Where the graph itself adds value:** compared with the same retriever without the graph (text + `find_tools`), it halves tokens on repeated workflows at the same success. It costs a little on brand-new ones.
- **A practical design follows:** graph start set when the request looks like a known workflow (high similarity to past runs), otherwise the text start set, with `find_tools` always on. This wasn't tested here.

## 5. Caveats

- **The bench is ours.** It is designed around overlapping services, and the tool descriptions, handbook and tasks were written by the same people testing the method. Small: 29 test tasks × 2 attempts.
- **Haiku 5.5 is strong on it:** all tools gets 100%, so the bench doesn't separate methods by how hard the tasks are, only by retrieval.
- **The BM25 baseline uses Anthropic's tool search as is**, with our tool names and descriptions. It returns about 3–5 tools per search. Richer descriptions or the regex variant might do better. Our `find_tools` uses dense embeddings (`bge-small-en-v1.5`) and returns 5 tools.
- **The 60 training runs are from the same model with all tools.** In production, the graph would come from logged agent traffic.
- **Cost:** ~$1 of Haiku for all 466 bench runs (cached). Generating the extra services with Opus 5.5 cost ~$1–2 (not tracked).
