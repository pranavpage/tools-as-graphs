v0.3 held-out runs: 240; model cost $2.83 (agent + user sim, cache-aware, Haiku 5.5 long-context rate above 100K prompt tokens).

### Held-out: all domains

| Condition | Runs | Success (95% CI) | Agent tokens / run | Max prompt / call | Agent cost / run, cached | Agent cost / run, uncached | Tool calls / run | Distractor calls (runs) | Alias calls | find_tools calls | Calls to hidden tools |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A own domain (14–16 tools) | 80 | 75% (65%–84%) | 116,535 | 12,337 | – | $0.0130 | 7.7 | 0 (0) | 0 | 0 | 0 |
| B all 43 tools | 80 | 81% (72%–89%) | 191,577 | 19,760 | – | $0.0205 | 7.5 | 0 (0) | 0 | 0 | 0 |
| B all 43 tools, cached | 80 | 78% (68%–86%) | 202,438 | 19,846 | $0.0076 | $0.0217 | 8.1 | 0 (0) | 0 | 0 | 0 |
| G graph top-8 (43-tool pool) | 80 | 45% (34%–56%) | 80,239 | 9,871 | – | $0.0094 | 6.9 | 0 (0) | 0 | 0 | 4 |
| GF graph top-8 + find_tools (43-tool pool) | 80 | 72% (62%–82%) | 100,538 | 13,873 | – | $0.0115 | 7.6 | 0 (0) | 0 | 33 | 3 |
| B all 277 tools, cached | 80 | 82% (74%–90%) | 903,462 | 81,475 | $0.0156 | $0.0959 | 8.1 | 2 (1) | 190 | 0 | 2 |
| GF graph top-8 + find_tools (277-tool pool), cached | 80 | 76% (66%–85%) | 98,126 | 14,241 | $0.0065 | $0.0112 | 7.5 | 0 (0) | 10 | 34 | 5 |
| GFn same + 'use find_tools before giving up' (277), cached | 80 | 74% (64%–82%) | 105,537 | 15,294 | $0.0072 | $0.0121 | 8.9 | 0 (0) | 12 | 36 | 7 |

### Held-out: airline

| Condition | Runs | Success (95% CI) | Agent tokens / run | Max prompt / call | Agent cost / run, cached | Agent cost / run, uncached | Tool calls / run | Distractor calls (runs) | Alias calls | find_tools calls | Calls to hidden tools |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A own domain (14–16 tools) | 40 | 65% (50%–80%) | 122,405 | 12,808 | – | $0.0140 | 7.8 | 0 (0) | 0 | 0 | 0 |
| B all 43 tools | 40 | 65% (50%–80%) | 199,784 | 20,818 | – | $0.0217 | 7.7 | 0 (0) | 0 | 0 | 0 |
| B all 43 tools, cached | 40 | 68% (52%–82%) | 219,970 | 20,556 | $0.0091 | $0.0240 | 8.7 | 0 (0) | 0 | 0 | 0 |
| G graph top-8 (43-tool pool) | 40 | 35% (20%–50%) | 83,234 | 9,953 | – | $0.0101 | 7.4 | 0 (0) | 0 | 0 | 0 |
| GF graph top-8 + find_tools (43-tool pool) | 40 | 60% (45%–75%) | 101,681 | 14,080 | – | $0.0119 | 7.5 | 0 (0) | 0 | 13 | 0 |
| B all 277 tools, cached | 40 | 75% (60%–88%) | 946,334 | 82,369 | $0.0170 | $0.1016 | 8.7 | 2 (1) | 147 | 0 | 0 |
| GF graph top-8 + find_tools (277-tool pool), cached | 40 | 62% (48%–78%) | 95,324 | 13,827 | $0.0067 | $0.0112 | 7.3 | 0 (0) | 7 | 13 | 0 |
| GFn same + 'use find_tools before giving up' (277), cached | 40 | 62% (48%–78%) | 111,761 | 15,175 | $0.0083 | $0.0132 | 10.1 | 0 (0) | 6 | 14 | 0 |

### Held-out: retail

| Condition | Runs | Success (95% CI) | Agent tokens / run | Max prompt / call | Agent cost / run, cached | Agent cost / run, uncached | Tool calls / run | Distractor calls (runs) | Alias calls | find_tools calls | Calls to hidden tools |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A own domain (14–16 tools) | 40 | 85% (72%–95%) | 110,665 | 11,867 | – | $0.0121 | 7.5 | 0 (0) | 0 | 0 | 0 |
| B all 43 tools | 40 | 98% (92%–100%) | 183,370 | 18,703 | – | $0.0193 | 7.3 | 0 (0) | 0 | 0 | 0 |
| B all 43 tools, cached | 40 | 88% (75%–98%) | 184,906 | 19,137 | $0.0061 | $0.0195 | 7.4 | 0 (0) | 0 | 0 | 0 |
| G graph top-8 (43-tool pool) | 40 | 55% (40%–70%) | 77,243 | 9,788 | – | $0.0087 | 6.3 | 0 (0) | 0 | 0 | 4 |
| GF graph top-8 + find_tools (43-tool pool) | 40 | 85% (72%–95%) | 99,395 | 13,666 | – | $0.0110 | 7.8 | 0 (0) | 0 | 20 | 3 |
| B all 277 tools, cached | 40 | 90% (80%–98%) | 860,591 | 80,580 | $0.0143 | $0.0902 | 7.4 | 0 (0) | 43 | 0 | 2 |
| GF graph top-8 + find_tools (277-tool pool), cached | 40 | 90% (80%–98%) | 100,927 | 14,656 | $0.0063 | $0.0112 | 7.7 | 0 (0) | 3 | 21 | 5 |
| GFn same + 'use find_tools before giving up' (277), cached | 40 | 85% (72%–95%) | 99,313 | 15,413 | $0.0061 | $0.0110 | 7.8 | 0 (0) | 6 | 22 | 7 |

### Paired differences (bootstrap over 40 tasks, 95% CI)

| Comparison | Success Δ (pts) | Agent tokens Δ | Tasks |
|---|---|---|---|
| v0.3:Bc − v0.2:B | +1 (-10 to +12) | +372% (+331 to +418) | 40 |
| v0.3:Bc − v0.2:A | +8 (-1 to +18) | +675% (+606 to +757) | 40 |
| v0.3:GFc − v0.3:Bc | -6 (-15 to +2) | -89% (-100 to -80) | 40 |
| v0.3:GFnc − v0.3:Bc | -9 (-19 to +1) | -88% (-99 to -80) | 40 |
| v0.3:GFnc − v0.3:GFc | -2 (-14 to +9) | +8% (-5 to +22) | 40 |
| v0.3:GFc − v0.2:GF | +4 (-4 to +12) | -2% (-11 to +7) | 40 |

### Which distractors got called (v0.3)

- **v0.3:Bc** decoy/unrelated: `gift_cards_get_balance` ×1, `gift_cards_search_by_customer` ×1; aliases: `airline_fetch_reservation` ×88, `retail_fetch_product_inventory` ×21, `airline_check_flight_status` ×19, `airline_create_booking` ×11, `airline_change_reservation_itinerary` ×8, `airline_find_connecting_flights` ×8
- **v0.3:GFc** decoy/unrelated: none; aliases: `airline_create_booking` ×4, `airline_edit_reservation_travelers` ×1, `airline_modify_reservation_bags` ×1, `airline_find_connecting_flights` ×1, `retail_get_product_catalog` ×1, `retail_fetch_product_inventory` ×1
- **v0.3:GFnc** decoy/unrelated: none; aliases: `airline_create_booking` ×5, `retail_cancel_order_v2` ×3, `retail_lookup_user_by_email` ×2, `airline_modify_reservation_bags` ×1, `retail_fetch_product_inventory` ×1
- **v0.3:GFc**: find_tools used in 32/80 runs; 17/19 failures never called it
- **v0.3:GFnc**: find_tools used in 32/80 runs; 17/21 failures never called it
- **v0.2:GF**: find_tools used in 30/80 runs; 16/22 failures never called it
