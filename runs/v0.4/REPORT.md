# v0.4 report: a cheaper model (DeepSeek V4.1 Flash) on tau3

Dec 10, 2026. Agent: `deepseek/deepseek-v4.1-flash-1017` via OpenRouter ($0.02 / $0.20 per M tokens). The user simulator stays Claude Haiku 5.5, and the judges are tau's pinned models via OpenRouter. Same 40 held-out tasks × 2 attempts, the same graphs (v0.2's for 43 tools, v0.3's for 277) and the same 277-tool toolbox as v0.3.

**Short answer.** DeepSeek V4.1 Flash isn't confused by a big toolbox either. All 277 tools gives 85% success, against 82% with its own domain alone and 81% with 43 tools. Graph + `find_tools` follows the same pattern as with Haiku: −5 pts at 277 tools (CI −12 to +1) for **−88% input tokens**. A "weaker model" didn't open an accuracy gap on tau3; DeepSeek actually scored at or above Haiku 5.5 in every condition.

| Condition | DeepSeek success | Haiku 5.5 (v0.2/v0.3) | Agent input tokens / run | Agent cost / run (list price) |
|---|---|---|---|---|
| A own domain | 82% | 75% | 89k | $0.0026 |
| B all 43 tools | 81% | 81% | 156k | $0.0039 |
| GF graph + find_tools (43 pool) | 75% | 72% | 74k | $0.0023 |
| B all 277 tools | 85% | 82% | 626k | $0.0135 |
| GF graph + find_tools (277 pool) | 80% | 76% | 73k | $0.0023 |

- DeepSeek makes about the same number of model calls as Haiku in tau (~13 per conversation).
- Distractors: 1 call to a decoy or unrelated tool in 79 runs with all 277 tools.
- `find_tools` was called in about half the GF runs (38–44 calls per 80 runs).
- Cost: $1.96 agent (list price; OpenRouter cached most of the prompt, so the real bill is lower), $0.87 user simulator (Haiku).
- One run (a 277-tool retail run) hit an infrastructure error, an empty DeepSeek message, and is excluded.

Tables: [`analysis.md`](analysis.md).
