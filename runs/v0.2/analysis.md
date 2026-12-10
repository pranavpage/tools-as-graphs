Held-out runs: 640. All v0.2 runs (incl. train_extra): 680, model cost $9.70 (agent + user sim, cache-aware).

### Held-out: all domains

| Condition | Runs | Success | 95% CI | Agent tokens / run | Agent cost / run | Tools visible | Tool calls / run | Calls to hidden tools | find_tools calls | Wrong-domain calls |
|---|---|---|---|---|---|---|---|---|---|---|
| A own domain (14–16 tools) | 80 | 75% | 65%–84% | 116,535 | $0.0130 | 14–16 | 7.7 | 0 | 0 | 0 |
| B all 43 tools | 80 | 81% | 72%–89% | 191,577 | $0.0205 | 43 | 7.5 | 0 | 0 | 7 |
| B all 43 tools, prompt-cached | 80 | 78% | 68%–86% | 202,438 | $0.0076 | 43 | 8.1 | 0 | 0 | 4 |
| T text-similarity top-8 | 80 | 21% | 14%–30% | 101,311 | $0.0184 | 8.0 | 2.9 | 19 | 0 | 3 |
| G graph top-8 | 80 | 45% | 34%–56% | 80,239 | $0.0094 | 8.0 | 6.9 | 4 | 0 | 2 |
| G graph top-8, prompt-cached | 80 | 45% | 34%–56% | 88,840 | $0.0060 | 8.0 | 7.6 | 4 | 0 | 5 |
| G graph top-10 | 80 | 55% | 44%–66% | 94,031 | $0.0108 | 10.0 | 6.9 | 0 | 0 | 4 |
| GF graph top-8 + find_tools | 80 | 72% | 62%–82% | 100,538 | $0.0115 | 11.1 | 7.6 | 3 | 33 | 5 |

### Held-out: airline

| Condition | Runs | Success | 95% CI | Agent tokens / run | Agent cost / run | Tools visible | Tool calls / run | Calls to hidden tools | find_tools calls | Wrong-domain calls |
|---|---|---|---|---|---|---|---|---|---|---|
| A own domain (14–16 tools) | 40 | 65% | 50%–80% | 122,405 | $0.0140 | 14–16 | 7.8 | 0 | 0 | 0 |
| B all 43 tools | 40 | 65% | 50%–80% | 199,784 | $0.0217 | 43 | 7.7 | 0 | 0 | 6 |
| B all 43 tools, prompt-cached | 40 | 68% | 52%–82% | 219,970 | $0.0091 | 43 | 8.7 | 0 | 0 | 2 |
| T text-similarity top-8 | 40 | 32% | 18%–48% | 156,696 | $0.0315 | 8.0 | 4.5 | 3 | 0 | 2 |
| G graph top-8 | 40 | 35% | 20%–50% | 83,234 | $0.0101 | 8.0 | 7.4 | 0 | 0 | 2 |
| G graph top-8, prompt-cached | 40 | 38% | 22%–52% | 97,867 | $0.0071 | 8.0 | 8.7 | 0 | 0 | 5 |
| G graph top-10 | 40 | 45% | 30%–60% | 97,499 | $0.0115 | 10.0 | 7.3 | 0 | 0 | 4 |
| GF graph top-8 + find_tools | 40 | 60% | 45%–75% | 101,681 | $0.0119 | 10.6 | 7.5 | 0 | 13 | 5 |

### Held-out: retail

| Condition | Runs | Success | 95% CI | Agent tokens / run | Agent cost / run | Tools visible | Tool calls / run | Calls to hidden tools | find_tools calls | Wrong-domain calls |
|---|---|---|---|---|---|---|---|---|---|---|
| A own domain (14–16 tools) | 40 | 85% | 72%–95% | 110,665 | $0.0121 | 14–16 | 7.5 | 0 | 0 | 0 |
| B all 43 tools | 40 | 98% | 92%–100% | 183,370 | $0.0193 | 43 | 7.3 | 0 | 0 | 1 |
| B all 43 tools, prompt-cached | 40 | 88% | 75%–98% | 184,906 | $0.0061 | 43 | 7.4 | 0 | 0 | 2 |
| T text-similarity top-8 | 40 | 10% | 2%–20% | 45,926 | $0.0052 | 8.0 | 1.2 | 16 | 0 | 1 |
| G graph top-8 | 40 | 55% | 40%–70% | 77,243 | $0.0087 | 8.0 | 6.3 | 4 | 0 | 0 |
| G graph top-8, prompt-cached | 40 | 52% | 38%–68% | 79,814 | $0.0050 | 8.0 | 6.5 | 4 | 0 | 0 |
| G graph top-10 | 40 | 65% | 50%–80% | 90,562 | $0.0101 | 10.0 | 6.5 | 0 | 0 | 0 |
| GF graph top-8 + find_tools | 40 | 85% | 72%–95% | 99,395 | $0.0110 | 11.5 | 7.8 | 3 | 20 | 0 |

### Paired differences vs B (all 43 tools), bootstrap over tasks, 95% CI

| Condition | Success Δ (pts) | Agent tokens Δ | Agent cost Δ | Tasks |
|---|---|---|---|---|
| A own domain (14–16 tools) | -6 (-18 to +5) | -39% (-48 to -30) | -36% (-45 to -28) | 40 |
| B all 43 tools, prompt-cached | -4 (-14 to +6) | +6% (-3 to +15) | -63% (-71 to -55) | 40 |
| T text-similarity top-8 | -60 (-74 to -45) | -47% (-73 to -7) | -10% (-71 to +99) | 40 |
| G graph top-8 | -36 (-50 to -22) | -58% (-66 to -50) | -54% (-62 to -46) | 40 |
| G graph top-8, prompt-cached | -36 (-50 to -22) | -54% (-62 to -46) | -71% (-79 to -63) | 40 |
| G graph top-10 | -26 (-39 to -15) | -51% (-59 to -43) | -47% (-55 to -40) | 40 |
| GF graph top-8 + find_tools | -9 (-19 to +1) | -48% (-56 to -40) | -44% (-52 to -36) | 40 |

### Paired differences vs A (own domain)

| Condition | Success Δ (pts) | Agent tokens Δ | Tasks |
|---|---|---|---|
| B all 43 tools | +6 (-5 to +18) | +64% (+50 to +79) | 40 |
| B all 43 tools, prompt-cached | +2 (-9 to +14) | +74% (+58 to +89) | 40 |
| T text-similarity top-8 | -54 (-68 to -40) | -13% (-52 to +50) | 40 |
| G graph top-8 | -30 (-48 to -12) | -31% (-42 to -21) | 40 |
| G graph top-8, prompt-cached | -30 (-48 to -11) | -24% (-37 to -10) | 40 |
| G graph top-10 | -20 (-35 to -4) | -19% (-33 to -6) | 40 |
| GF graph top-8 + find_tools | -2 (-16 to +10) | -14% (-25 to -3) | 40 |

### Shortlist misses in live runs

A *hidden-tool call* is the model calling a real tool that was not on its list (it gets 'not found'). Most-called hidden tools:

- **T** (18 runs with ≥1): `retail_find_user_id_by_name_zip` ×13, `airline_get_user_details` ×2, `airline_get_reservation_details` ×1, `retail_get_user_details_placeholder` ×1, `retail_get_user_details` ×1, `retail_find_user_id_by_email` ×1
- **G** (4 runs with ≥1): `retail_modify_pending_order_items` ×4
- **G_k10** (0 runs with ≥1): 
- **GF** (3 runs with ≥1): `retail_cancel_pending_order` ×2, `retail_modify_pending_order_items` ×1

**find_tools** was called in 30/80 GF runs; success in those runs 80% vs 68% in the rest. Tools it added most: `airline_update_reservation_passengers` ×14, `airline_book_reservation` ×13, `airline_update_reservation_baggages` ×11, `telecom_get_customer_by_id` ×10, `airline_cancel_reservation` ×9, `retail_find_user_id_by_email` ×9
