Model: anthropic/claude-haiku-5-5. Train runs: 60 (60 successful), test runs: 406. Model cost: $0.98 (cached).

### Test: all 29 tasks

| Condition | Runs | Success (95% CI) | Input tokens / run | Prompt / call (max) | Cost / run cached | Cost / run uncached | Model calls | Tool calls | Search/find calls | Wrong-system write runs | Calls to non-core services |
|---|---|---|---|---|---|---|---|---|---|---|---|
| all 294 tools | 58 | 100% (100%–100%) | 274,339 | 53,530 | $0.0037 | $0.0279 | 5.2 | 6.7 | 0.0 | 0 | 0 |
| Anthropic tool search (BM25, deferred) | 58 | 69% (57%–81%) | 49,580 | 11,196 | $0.0023 | $0.0058 | 6.1 | 7.4 | 4.5 | 1 | 22 |
| text top-10 | 58 | 3% (0%–9%) | 7,772 | 2,709 | $0.0009 | $0.0013 | 3.1 | 2.6 | 0.0 | 0 | 10 |
| text top-10 + find_tools | 58 | 100% (100%–100%) | 28,586 | 5,873 | $0.0024 | $0.0035 | 6.3 | 6.6 | 2.0 | 0 | 2 |
| graph top-10 | 58 | 69% (57%–81%) | 13,243 | 3,385 | $0.0012 | $0.0019 | 4.9 | 5.7 | 0.0 | 0 | 0 |
| graph top-10 + find_tools | 58 | 97% (91%–100%) | 19,775 | 4,417 | $0.0016 | $0.0026 | 5.7 | 6.5 | 0.7 | 0 | 0 |
| right tools only (oracle) | 58 | 83% (72%–91%) | 8,759 | 2,613 | $0.0009 | $0.0013 | 4.6 | 4.9 | 0.0 | 0 | 0 |

### Test: seen workflows (20 tasks, templates with training runs)

| Condition | Runs | Success (95% CI) | Input tokens / run | Prompt / call (max) | Cost / run cached | Cost / run uncached | Model calls | Tool calls | Search/find calls | Wrong-system write runs | Calls to non-core services |
|---|---|---|---|---|---|---|---|---|---|---|---|
| all 294 tools | 40 | 100% (100%–100%) | 282,088 | 53,584 | $0.0038 | $0.0287 | 5.3 | 6.8 | 0.0 | 0 | 0 |
| Anthropic tool search (BM25, deferred) | 40 | 57% (42%–72%) | 55,797 | 12,442 | $0.0025 | $0.0065 | 6.6 | 7.8 | 4.8 | 1 | 14 |
| text top-10 | 40 | 5% (0%–12%) | 7,247 | 2,677 | $0.0009 | $0.0012 | 3.0 | 2.4 | 0.0 | 0 | 8 |
| text top-10 + find_tools | 40 | 100% (100%–100%) | 30,495 | 5,916 | $0.0025 | $0.0037 | 6.5 | 6.9 | 2.0 | 0 | 2 |
| graph top-10 | 40 | 100% (100%–100%) | 14,387 | 3,569 | $0.0012 | $0.0019 | 5.2 | 6.4 | 0.0 | 0 | 0 |
| graph top-10 + find_tools | 40 | 100% (100%–100%) | 14,863 | 3,733 | $0.0012 | $0.0020 | 5.1 | 6.3 | 0.0 | 0 | 0 |
| right tools only (oracle) | 40 | 75% (60%–88%) | 8,844 | 2,595 | $0.0009 | $0.0014 | 4.6 | 4.7 | 0.0 | 0 | 0 |

### Test: unseen workflows (9 tasks, no training runs)

| Condition | Runs | Success (95% CI) | Input tokens / run | Prompt / call (max) | Cost / run cached | Cost / run uncached | Model calls | Tool calls | Search/find calls | Wrong-system write runs | Calls to non-core services |
|---|---|---|---|---|---|---|---|---|---|---|---|
| all 294 tools | 18 | 100% (100%–100%) | 257,119 | 53,412 | $0.0034 | $0.0262 | 4.9 | 6.4 | 0.0 | 0 | 0 |
| Anthropic tool search (BM25, deferred) | 18 | 94% (83%–100%) | 35,766 | 8,425 | $0.0019 | $0.0042 | 5.0 | 6.4 | 3.8 | 0 | 8 |
| text top-10 | 18 | 0% (0%–0%) | 8,938 | 2,781 | $0.0010 | $0.0015 | 3.5 | 2.9 | 0.0 | 0 | 2 |
| text top-10 + find_tools | 18 | 100% (100%–100%) | 24,345 | 5,776 | $0.0021 | $0.0030 | 5.7 | 5.9 | 2.1 | 0 | 0 |
| graph top-10 | 18 | 0% (0%–0%) | 10,703 | 2,977 | $0.0011 | $0.0018 | 4.3 | 4.3 | 0.0 | 0 | 0 |
| graph top-10 + find_tools | 18 | 89% (72%–100%) | 30,688 | 5,937 | $0.0026 | $0.0038 | 6.9 | 6.9 | 2.3 | 0 | 0 |
| right tools only (oracle) | 18 | 100% (100%–100%) | 8,570 | 2,654 | $0.0008 | $0.0013 | 4.4 | 5.2 | 0.0 | 0 | 0 |

### Paired vs Anthropic tool search (BM25, deferred) (bootstrap over tasks, 95% CI)

| Condition | Subset | Success Δ (pts) | Input tokens Δ | Cost Δ (cached) |
|---|---|---|---|---|
| all 294 tools | all (29) | +31 (+19 to +45) | +437% (+403 to +472) | +60% (+47 to +72) |
| all 294 tools | seen (20) | +42 (+28 to +57) | +391% (+353 to +430) | +53% (+37 to +67) |
| all 294 tools | unseen (9) | +6 (+0 to +17) | +597% (+534 to +670) | +82% (+61 to +104) |
| text top-10 | all (29) | -66 (-79 to -52) | -83% (-100 to -66) | -61% (-73 to -50) |
| text top-10 | seen (20) | -52 (-68 to -35) | -86% (-104 to -67) | -66% (-79 to -52) |
| text top-10 | unseen (9) | -94 (-100 to -83) | -73% (-99 to -56) | -48% (-61 to -38) |
| text top-10 + find_tools | all (29) | +31 (+19 to +45) | -42% (-58 to -27) | +4% (-11 to +19) |
| text top-10 + find_tools | seen (20) | +42 (+28 to +57) | -45% (-62 to -29) | +1% (-18 to +21) |
| text top-10 + find_tools | unseen (9) | +6 (+0 to +17) | -31% (-56 to -15) | +14% (-3 to +28) |
| graph top-10 | all (29) | +0 (-26 to +24) | -72% (-89 to -56) | -49% (-60 to -38) |
| graph top-10 | seen (20) | +42 (+28 to +57) | -73% (-91 to -57) | -51% (-62 to -41) |
| graph top-10 | unseen (9) | -94 (-100 to -83) | -67% (-100 to -44) | -40% (-65 to -20) |
| graph top-10 + find_tools | all (29) | +28 (+12 to +43) | -59% (-79 to -40) | -28% (-47 to -9) |
| graph top-10 + find_tools | seen (20) | +42 (+28 to +57) | -73% (-90 to -56) | -51% (-62 to -41) |
| graph top-10 + find_tools | unseen (9) | -6 (-22 to +11) | -13% (-46 to +11) | +39% (+4 to +71) |
| right tools only (oracle) | all (29) | +14 (+0 to +28) | -81% (-98 to -65) | -62% (-73 to -52) |
| right tools only (oracle) | seen (20) | +18 (+0 to +38) | -83% (-101 to -65) | -64% (-76 to -52) |
| right tools only (oracle) | unseen (9) | +6 (+0 to +17) | -75% (-100 to -57) | -57% (-70 to -49) |

### Paired vs all 294 tools (bootstrap over tasks, 95% CI)

| Condition | Subset | Success Δ (pts) | Input tokens Δ | Cost Δ (cached) |
|---|---|---|---|---|
| Anthropic tool search (BM25, deferred) | all (29) | -31 (-45 to -19) | -81% (-88 to -75) | -37% (-45 to -29) |
| Anthropic tool search (BM25, deferred) | seen (20) | -42 (-57 to -28) | -80% (-88 to -72) | -34% (-44 to -24) |
| Anthropic tool search (BM25, deferred) | unseen (9) | -6 (-17 to +0) | -86% (-96 to -77) | -45% (-57 to -34) |
| text top-10 | all (29) | -97 (-100 to -90) | -97% (-104 to -90) | -76% (-85 to -67) |
| text top-10 | seen (20) | -95 (-100 to -85) | -97% (-106 to -88) | -78% (-89 to -66) |
| text top-10 | unseen (9) | -100 (-100 to -100) | -96% (-107 to -86) | -72% (-84 to -59) |
| text top-10 + find_tools | all (29) | +0 (+0 to +0) | -89% (-95 to -83) | -35% (-43 to -26) |
| text top-10 + find_tools | seen (20) | +0 (+0 to +0) | -89% (-96 to -81) | -34% (-44 to -21) |
| text top-10 + find_tools | unseen (9) | +0 (+0 to +0) | -90% (-101 to -81) | -37% (-48 to -25) |
| graph top-10 | all (29) | -31 (-48 to -14) | -95% (-102 to -88) | -68% (-75 to -61) |
| graph top-10 | seen (20) | +0 (+0 to +0) | -95% (-103 to -87) | -68% (-75 to -62) |
| graph top-10 | unseen (9) | -100 (-100 to -100) | -95% (-107 to -85) | -67% (-84 to -50) |
| graph top-10 + find_tools | all (29) | -3 (-9 to +0) | -92% (-100 to -85) | -55% (-66 to -43) |
| graph top-10 + find_tools | seen (20) | +0 (+0 to +0) | -94% (-103 to -86) | -68% (-75 to -61) |
| graph top-10 + find_tools | unseen (9) | -11 (-28 to +0) | -88% (-100 to -77) | -24% (-47 to +0) |
| right tools only (oracle) | all (29) | -17 (-31 to -3) | -96% (-104 to -90) | -76% (-84 to -70) |
| right tools only (oracle) | seen (20) | -25 (-45 to -5) | -97% (-105 to -88) | -76% (-86 to -68) |
| right tools only (oracle) | unseen (9) | +0 (+0 to +0) | -96% (-107 to -87) | -77% (-86 to -67) |

### Success by template

| Template | all | search | text | text_find | graph | graph_find | right |
|---|---|---|---|---|---|---|---|
| b2b_invoice_credit | 4/4 | 1/4 | 0/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| bug_escalation | 4/4 | 3/4 | 0/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| callback_meeting | 4/4 | 1/4 | 0/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| cancel_and_refund | 4/4 | 2/4 | 0/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| damaged_item_refund | 4/4 | 4/4 | 0/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| marketing_optout | 4/4 | 4/4 | 0/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| missing_item_reship | 4/4 | 1/4 | 0/4 | 4/4 | 4/4 | 4/4 | 0/4 |
| pending_address_change | 4/4 | 4/4 | 2/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| return_label | 4/4 | 1/4 | 0/4 | 4/4 | 4/4 | 4/4 | 0/4 |
| stock_rebalance | 4/4 | 2/4 | 0/4 | 4/4 | 4/4 | 4/4 | 2/4 |
| oncall_page (unseen) | 6/6 | 6/6 | 0/6 | 6/6 | 0/6 | 4/6 | 6/6 |
| share_policy_doc (unseen) | 6/6 | 5/6 | 0/6 | 6/6 | 0/6 | 6/6 | 6/6 |
| vip_upgrade (unseen) | 6/6 | 6/6 | 0/6 | 6/6 | 0/6 | 6/6 | 6/6 |

### Why runs failed (first failure reason, test)

- **search**: no Gmail to the customer with the tracking number ×3; no Gmail to the AP contact ×3; expected one event at the time with the customer and their account own ×2; expected one return label for the item ×2; no Gmail with the refund id ×2
- **text**: CRM tier not vip ×6; document not shared with the customer ×6; expected one ENG issue ×6; expected one reservation of 1 unit for the order ×4; expected one event at the time with the customer and their account own ×4
- **graph**: CRM tier not vip ×6; document not shared with the customer ×6; issue not critical and assigned to on-call ×6
- **graph_find**: on-call not DMed the key ×2
- **right**: expected one reservation of 1 unit for the order ×4; expected one return label for the item ×4; no #ops-inventory message ×2

### Calls to look-alike / unrelated services (test)

- **all**: `ledger_create_credit_note` ×4
- **search**: `freshdesk_get_ticket` ×6, `wiki_search_pages` ×4, `ledger_create_credit_note` ×4, `freshdesk_search_contacts` ×3, `freshdesk_search_tickets` ×3, `freshdesk_list_ticket_conversations` ×2, `freshdesk_update_ticket_status` ×2, `freshdesk_add_private_note` ×1
- **text**: `procurement_search_supplier_invoices` ×6, `procurement_get_supplier_invoice` ×2, `freshdesk_list_ticket_conversations` ×2
- **text_find**: `ledger_create_credit_note` ×4, `procurement_get_supplier_invoice` ×2
- **graph**: `ledger_create_credit_note` ×4
- **graph_find**: `ledger_create_credit_note` ×4
- **right**: `ledger_create_credit_note` ×4
