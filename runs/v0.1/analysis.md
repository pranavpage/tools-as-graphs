Runs: 320. Total cost (agent + user sim): $5.06. Sum of sim durations: 184 min.

### All domains

| Condition | Runs | Success | 95% CI | Agent tokens / run (in + out) | Agent input tokens / run | Tool calls / run | Turns / run | Wrong-domain calls | Unknown-tool calls | Tool errors | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A own domain | 80 | 69% | 59%–79% | 127,407 | 124,034 | 8.0 | 13.5 | 0 (in 0 runs) | 0 | 11 | $1.32 |
| B merged (43 tools) | 80 | 76% | 66%–86% | 212,339 | 209,002 | 8.4 | 13.2 | 15 (in 14 runs) | 0 | 12 | $2.09 |
| C right tools only | 80 | 46% | 35%–57% | 55,664 | 53,237 | 4.2 | 10.7 | 0 (in 0 runs) | 14 | 25 | $0.69 |
| D trace-oracle shortlist | 80 | 71% | 61%–81% | 85,495 | 82,165 | 7.5 | 12.9 | 0 (in 0 runs) | 1 | 14 | $0.97 |

### airline

| Condition | Runs | Success | 95% CI | Agent tokens / run (in + out) | Agent input tokens / run | Tool calls / run | Turns / run | Wrong-domain calls | Unknown-tool calls | Tool errors | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A own domain | 40 | 82% | 70%–92% | 117,488 | 113,794 | 8.0 | 12.3 | 0 (in 0 runs) | 0 | 0 | $0.62 |
| B merged (43 tools) | 40 | 88% | 78%–98% | 205,690 | 201,862 | 8.8 | 12.7 | 5 (in 5 runs) | 0 | 4 | $0.98 |
| C right tools only | 40 | 60% | 45%–75% | 55,200 | 52,469 | 3.6 | 10.6 | 0 (in 0 runs) | 2 | 2 | $0.36 |
| D trace-oracle shortlist | 40 | 88% | 78%–98% | 86,748 | 82,854 | 8.1 | 12.3 | 0 (in 0 runs) | 0 | 0 | $0.50 |

### retail

| Condition | Runs | Success | 95% CI | Agent tokens / run (in + out) | Agent input tokens / run | Tool calls / run | Turns / run | Wrong-domain calls | Unknown-tool calls | Tool errors | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A own domain | 40 | 55% | 40%–70% | 137,326 | 134,274 | 8.0 | 14.7 | 0 (in 0 runs) | 0 | 11 | $0.70 |
| B merged (43 tools) | 40 | 65% | 50%–80% | 218,987 | 216,141 | 8.0 | 13.6 | 10 (in 9 runs) | 0 | 8 | $1.11 |
| C right tools only | 40 | 32% | 18%–48% | 56,128 | 54,004 | 4.8 | 10.8 | 0 (in 0 runs) | 12 | 23 | $0.33 |
| D trace-oracle shortlist | 40 | 55% | 40%–70% | 84,242 | 81,476 | 7.0 | 13.5 | 0 (in 0 runs) | 1 | 14 | $0.47 |

### Paired differences (bootstrap over tasks, 95% CI)

| Comparison | Domain | Success Δ (pts) | Agent tokens Δ (%) | Tasks |
|---|---|---|---|---|
| B − A | all | +8 (-2 to +18) | +67% (+53% to +82%) | 40 |
| B − A | airline | +5 (-10 to +20) | +75% (+49% to +105%) | 20 |
| B − A | retail | +10 (-2 to +22) | +59% (+47% to +72%) | 20 |
| A − C | all | +22 (+8 to +38) | +129% (+98% to +165%) | 40 |
| A − C | airline | +22 (+2 to +45) | +113% (+75% to +153%) | 20 |
| A − C | retail | +22 (+0 to +42) | +145% (+96% to +205%) | 20 |
| A − D | all | -2 (-14 to +8) | +49% (+31% to +70%) | 40 |
| A − D | airline | -5 (-20 to +8) | +35% (+14% to +63%) | 20 |
| A − D | retail | +0 (-15 to +15) | +63% (+38% to +96%) | 20 |
| B − D | all | +5 (-4 to +14) | +148% (+123% to +177%) | 40 |
| B − D | airline | +0 (-10 to +10) | +137% (+104% to +175%) | 20 |
| B − D | retail | +10 (-2 to +22) | +160% (+125% to +204%) | 20 |

### Per-task success (passes / attempts)

| Domain | Task | Right tools (C) | A | B | C | D |
|---|---|---|---|---|---|---|
| airline | 3 | get_reservation_details, get_user_details, transfer_to_human_agents | 2/2 | 2/2 | 2/2 | 2/2 |
| airline | 4 | get_reservation_details, get_user_details, transfer_to_human_agents | 2/2 | 2/2 | 2/2 | 2/2 |
| airline | 5 | get_user_details, transfer_to_human_agents | 2/2 | 2/2 | 2/2 | 2/2 |
| airline | 9 | search_direct_flight, transfer_to_human_agents | 2/2 | 2/2 | 2/2 | 2/2 |
| airline | 11 | transfer_to_human_agents, update_reservation_flights | 2/2 | 2/2 | 0/2 | 2/2 |
| airline | 15 | transfer_to_human_agents, update_reservation_flights | 2/2 | 1/2 | 0/2 | 2/2 |
| airline | 18 | transfer_to_human_agents, update_reservation_flights | 1/2 | 2/2 | 0/2 | 2/2 |
| airline | 19 | cancel_reservation, transfer_to_human_agents | 2/2 | 1/2 | 0/2 | 1/2 |
| airline | 21 | transfer_to_human_agents, update_reservation_baggages, update_reservation_flights | 0/2 | 2/2 | 0/2 | 2/2 |
| airline | 24 | book_reservation, transfer_to_human_agents | 1/2 | 1/2 | 0/2 | 0/2 |
| airline | 27 | get_user_details, transfer_to_human_agents | 2/2 | 2/2 | 2/2 | 2/2 |
| airline | 29 | book_reservation, cancel_reservation, get_reservation_details, transfer_to_human_agents | 1/2 | 0/2 | 0/2 | 1/2 |
| airline | 30 | get_reservation_details, search_direct_flight, transfer_to_human_agents, update_reservation_flights | 1/2 | 2/2 | 2/2 | 2/2 |
| airline | 36 | get_reservation_details, transfer_to_human_agents | 2/2 | 2/2 | 2/2 | 2/2 |
| airline | 37 | get_reservation_details, search_direct_flight, transfer_to_human_agents, update_reservation_flights | 2/2 | 2/2 | 0/2 | 2/2 |
| airline | 38 | get_reservation_details, get_user_details, transfer_to_human_agents | 2/2 | 2/2 | 2/2 | 2/2 |
| airline | 41 | get_reservation_details, get_user_details, transfer_to_human_agents | 2/2 | 2/2 | 2/2 | 2/2 |
| airline | 42 | cancel_reservation, get_reservation_details, get_user_details, transfer_to_human_agents | 1/2 | 2/2 | 2/2 | 1/2 |
| airline | 43 | get_reservation_details, get_user_details, transfer_to_human_agents | 2/2 | 2/2 | 2/2 | 2/2 |
| airline | 49 | get_reservation_details, transfer_to_human_agents | 2/2 | 2/2 | 2/2 | 2/2 |
| retail | 5 | find_user_id_by_name_zip, get_order_details, get_product_details, get_user_details, return_delivered_order_items, transfer_to_human_agents | 0/2 | 0/2 | 1/2 | 1/2 |
| retail | 17 | find_user_id_by_name_zip, get_order_details, get_user_details, modify_pending_order_address, transfer_to_human_agents | 2/2 | 2/2 | 2/2 | 2/2 |
| retail | 28 | calculate, find_user_id_by_name_zip, get_order_details, get_user_details, return_delivered_order_items, transfer_to_human_agents | 2/2 | 2/2 | 2/2 | 2/2 |
| retail | 34 | find_user_id_by_name_zip, get_order_details, get_user_details, modify_pending_order_address, transfer_to_human_agents | 0/2 | 1/2 | 1/2 | 2/2 |
| retail | 37 | find_user_id_by_email, find_user_id_by_name_zip, get_user_details, modify_pending_order_items, transfer_to_human_agents | 1/2 | 2/2 | 0/2 | 2/2 |
| retail | 39 | find_user_id_by_name_zip, get_order_details, get_user_details, modify_user_address, transfer_to_human_agents | 1/2 | 0/2 | 0/2 | 0/2 |
| retail | 46 | calculate, find_user_id_by_name_zip, get_order_details, return_delivered_order_items, transfer_to_human_agents | 2/2 | 2/2 | 0/2 | 1/2 |
| retail | 50 | transfer_to_human_agents | 2/2 | 2/2 | 2/2 | 2/2 |
| retail | 52 | exchange_delivered_order_items, find_user_id_by_name_zip, get_order_details, get_product_details, get_user_details, transfer_to_human_agents | 1/2 | 0/2 | 0/2 | 0/2 |
| retail | 54 | cancel_pending_order, find_user_id_by_email, get_order_details, get_user_details, return_delivered_order_items, transfer_to_human_agents | 2/2 | 2/2 | 2/2 | 2/2 |
| retail | 63 | calculate, find_user_id_by_name_zip, get_order_details, get_product_details, get_user_details, modify_pending_order_items, transfer_to_human_agents | 2/2 | 2/2 | 1/2 | 2/2 |
| retail | 64 | exchange_delivered_order_items, find_user_id_by_name_zip, get_order_details, get_product_details, get_user_details, modify_pending_order_items, transfer_to_human_agents | 0/2 | 1/2 | 0/2 | 0/2 |
| retail | 66 | cancel_pending_order, find_user_id_by_name_zip, get_order_details, get_user_details, transfer_to_human_agents | 1/2 | 1/2 | 0/2 | 1/2 |
| retail | 67 | find_user_id_by_name_zip, get_order_details, get_user_details, transfer_to_human_agents | 0/2 | 1/2 | 2/2 | 0/2 |
| retail | 76 | cancel_pending_order, transfer_to_human_agents | 2/2 | 2/2 | 0/2 | 2/2 |
| retail | 98 | cancel_pending_order, exchange_delivered_order_items, transfer_to_human_agents | 0/2 | 0/2 | 0/2 | 0/2 |
| retail | 99 | exchange_delivered_order_items, transfer_to_human_agents | 1/2 | 2/2 | 0/2 | 1/2 |
| retail | 102 | exchange_delivered_order_items, modify_pending_order_address, modify_pending_order_items, transfer_to_human_agents | 2/2 | 2/2 | 0/2 | 1/2 |
| retail | 108 | return_delivered_order_items, transfer_to_human_agents | 1/2 | 2/2 | 0/2 | 1/2 |
| retail | 110 | modify_pending_order_address, modify_pending_order_items, modify_user_address, transfer_to_human_agents | 0/2 | 0/2 | 0/2 | 0/2 |

### Wrong-domain calls in B

- retail task called `airline_calculate` ×10
- airline task called `retail_get_user_details` ×4
- airline task called `retail_transfer_to_human_agents` ×1

Unknown (not shown) tools called:
- C/retail: `find_user_id_by_name_zip` ×10
- C/airline: `get_user_details` ×2
- C/retail: `exchange_delivered_order_items` ×1
- C/retail: `get_user_details` ×1
- D/retail: `find_user_id_by_name_zip` ×1

### Tool-sequence structure in successful runs (conditions A + B)

**airline**: 68 successful runs, 571 calls, 12 distinct tools used. Next-tool predictability from the previous tool alone: top-1 73%, top-3 91% (mean conditional entropy 1.34 bits vs log2(13) = 3.70 bits uniform).

| # | Tool X | → Tool Y | Count |
|---|---|---|---|
| 1 | `get_reservation_details` | `get_reservation_details` | 190 |
| 2 | `get_user_details` | `get_reservation_details` | 61 |
| 3 | `search_direct_flight` | `search_direct_flight` | 60 |
| 4 | `get_flight_status` | `get_flight_status` | 32 |
| 5 | `get_reservation_details` | `search_direct_flight` | 23 |
| 6 | `get_reservation_details` | `transfer_to_human_agents` | 17 |
| 7 | `update_reservation_flights` | `update_reservation_flights` | 12 |
| 8 | `get_reservation_details` | `get_flight_status` | 11 |
| 9 | `search_direct_flight` | `update_reservation_flights` | 10 |
| 10 | `get_reservation_details` | `get_user_details` | 8 |

First call: `get_user_details` (58), `get_reservation_details` (9), `get_flight_status` (1)

**retail**: 48 successful runs, 393 calls, 15 distinct tools used. Next-tool predictability from the previous tool alone: top-1 67%, top-3 91% (mean conditional entropy 1.31 bits vs log2(16) = 4.00 bits uniform).

| # | Tool X | → Tool Y | Count |
|---|---|---|---|
| 1 | `get_order_details` | `get_order_details` | 97 |
| 2 | `get_user_details` | `get_order_details` | 44 |
| 3 | `find_user_id_by_name_zip` | `get_user_details` | 41 |
| 4 | `get_order_details` | `get_product_details` | 18 |
| 5 | `get_product_details` | `get_product_details` | 16 |
| 6 | `get_product_details` | `modify_pending_order_items` | 11 |
| 7 | `get_order_details` | `return_delivered_order_items` | 10 |
| 8 | `get_product_details` | `exchange_delivered_order_items` | 10 |
| 9 | `get_order_details` | `modify_pending_order_address` | 8 |
| 10 | `return_delivered_order_items` | `return_delivered_order_items` | 8 |

First call: `find_user_id_by_name_zip` (41), `find_user_id_by_email` (7)


### Shortlist-size check (successful A runs)

How many distinct tools does a successful run actually use, and are they inside the task's right-tool set?

- airline: distinct tools per successful run mean 3.7 (max 7); right-tool set size mean 2.6; tools used outside the right set: mean 1.6 per run.
- retail: distinct tools per successful run mean 5.3 (max 8); right-tool set size mean 4.4; tools used outside the right set: mean 1.9 per run.
