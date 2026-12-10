DeepSeek V4.1 Flash runs: 399 (1 infrastructure error excluded). Agent cost at list price (no cache discount): $1.96; user sim (Haiku 5.5): $0.87.


### all

| Condition | Runs | DeepSeek success (95% CI) | Haiku 5.5 success (same tasks) | Agent input tokens / run | Agent model calls / run | Agent cost / run (list) | Wrong-domain / distractor calls | find_tools calls |
|---|---|---|---|---|---|---|---|---|
| A own domain (14–16 tools) | 80 | 82% (74%–90%) | 75% | 88,513 | 12.9 | $0.0026 | 0 | 0 |
| B all 43 tools | 80 | 81% (72%–90%) | 81% | 156,385 | 13.6 | $0.0039 | 0 | 0 |
| GF graph top-8 + find_tools (43 pool) | 80 | 75% (65%–84%) | 72% | 73,886 | 12.7 | $0.0023 | 3 | 38 |
| B all 277 tools | 79 | 85% (76%–92%) | 82% | 625,562 | 13.0 | $0.0135 | 1 | 0 |
| GF graph top-8 + find_tools (277 pool) | 80 | 80% (71%–89%) | 76% | 73,119 | 12.7 | $0.0023 | 0 | 44 |

### airline

| Condition | Runs | DeepSeek success (95% CI) | Haiku 5.5 success (same tasks) | Agent input tokens / run | Agent model calls / run | Agent cost / run (list) | Wrong-domain / distractor calls | find_tools calls |
|---|---|---|---|---|---|---|---|---|
| A own domain (14–16 tools) | 40 | 75% (62%–88%) |  | 97,562 | 13.5 | $0.0030 | 0 | 0 |
| B all 43 tools | 40 | 68% (52%–82%) |  | 171,224 | 14.1 | $0.0044 | 0 | 0 |
| GF graph top-8 + find_tools (43 pool) | 40 | 70% (55%–85%) |  | 80,853 | 13.0 | $0.0026 | 3 | 21 |
| B all 277 tools | 40 | 72% (60%–85%) |  | 649,470 | 13.4 | $0.0142 | 0 | 0 |
| GF graph top-8 + find_tools (277 pool) | 40 | 68% (52%–82%) |  | 76,139 | 12.7 | $0.0026 | 0 | 19 |

### retail

| Condition | Runs | DeepSeek success (95% CI) | Haiku 5.5 success (same tasks) | Agent input tokens / run | Agent model calls / run | Agent cost / run (list) | Wrong-domain / distractor calls | find_tools calls |
|---|---|---|---|---|---|---|---|---|
| A own domain (14–16 tools) | 40 | 90% (80%–98%) |  | 79,464 | 12.3 | $0.0022 | 0 | 0 |
| B all 43 tools | 40 | 95% (88%–100%) |  | 141,547 | 13.0 | $0.0035 | 0 | 0 |
| GF graph top-8 + find_tools (43 pool) | 40 | 80% (68%–92%) |  | 66,919 | 12.4 | $0.0020 | 0 | 17 |
| B all 277 tools | 39 | 97% (92%–100%) |  | 601,042 | 12.7 | $0.0128 | 1 | 0 |
| GF graph top-8 + find_tools (277 pool) | 40 | 92% (82%–100%) |  | 70,099 | 12.8 | $0.0021 | 0 | 25 |

### Paired (bootstrap over tasks)

| Comparison | Success Δ (pts) | Agent input tokens Δ |
|---|---|---|
| B − A | -1 (-10 to +6) | +77% (+63 to +92) |
| B_t277 − A | +2 (-4 to +9) | +607% (+539 to +681) |
| B_t277 − B | +4 (-1 to +9) | +300% (+264 to +342) |
| GF − B | -6 (-16 to +2) | -53% (-64 to -43) |
| GF_t277 − B_t277 | -5 (-12 to +1) | -88% (-99 to -79) |
