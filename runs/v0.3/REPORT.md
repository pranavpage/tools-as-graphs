# v0.3 report: 277 tools

Dec 10, 2026. Same 40 held-out tau3 tasks (20 airline, 20 retail) × 2 attempts as v0.2, and the same graph built from training runs only. Agent and user simulator: Claude Haiku 5.5. Judges: tau's pinned OpenAI models via OpenRouter.

**Short answer.** Even with 277 tools, including 40 near-duplicate decoys, 40 aliases and 154 tools from 14 unrelated business systems, **Haiku 5.5 is not confused**. Seeing all 277 tools gives 82% success, the same as 43 tools (81%) and above its own domain alone (75%). In 80 runs it called a decoy or an unrelated tool only twice. What changes is the size of each request: every call carries ~81k prompt tokens. The **graph shortlist + `find_tools`** keeps 76% success (−6 pts, CI −15 to +2, not significant) with **89% fewer tokens** and ~14k-token prompts. With prompt caching on both, it costs **$0.0065 per run against $0.0156** (−58%). At this scale, caching no longer closes the cost gap on its own, and the graph route also keeps the context small. Adding an instruction to use `find_tools` before giving up did not help.

Tables: [`analysis.md`](analysis.md) · toolbox: [`toolbox.json`](toolbox.json) · graph: [`graph.rl`](graph.rl) · traces: [`traces.jsonl`](traces.jsonl)

## 1. The toolbox

[`experiments/tau3/toolbox.py`](../../experiments/tau3/toolbox.py) generated the specs once with Claude Opus 5.5. They are committed and fixed.

| Kind | n | What happens when called |
|---|---|---|
| real (airline, retail, telecom) | 43 | tau runs it (other-domain tools run in a private sandbox, as in v0.1) |
| alias, e.g. `airline_fetch_reservation`, `airline_create_booking` | 40 | routed to the real tool with the same parameters, so tau sees and scores the real call |
| decoy, e.g. `airline_book_group_charter_reservation`, `retail_get_legacy_order_details` | 40 | a fixed backend error ("No legacy order found…") |
| unrelated: hotel, car_rental, loyalty, travel_insurance, payments, shipping, warehouse, crm, hr, it_helpdesk, subscriptions, gift_cards, reviews, events | 154 | a fixed backend error |

All 277 tool definitions come to **~70k tokens**.

## 2. Results (held-out, 80 runs each)

| Condition | Success (95% CI) | Agent tokens / run | Prompt per call | Cost / run, cached | Cost / run, uncached |
|---|---|---|---|---|---|
| A own domain (v0.2) | 75% (65–84) | 117k | 12k | – | $0.0130 |
| B all 43 tools (v0.2) | 81% (72–89) | 192k | 20k | $0.0076 | $0.0205 |
| GF graph + find_tools, 43-tool pool (v0.2) | 72% (62–82) | 101k | 14k | – | $0.0115 |
| **B all 277 tools** | **82%** (74–90) | **903k** | **81k** | **$0.0156** | $0.0959 |
| **GF graph top-8 + find_tools, 277-tool pool** | **76%** (66–85) | **98k** | **14k** | **$0.0065** | $0.0112 |
| GFn same + "call find_tools before giving up" | 74% (64–82) | 106k | 15k | $0.0072 | $0.0121 |

"Uncached" is the same runs priced without the cache discount. The model saw identical prompts, so it is exact, not an estimate. Costs use Haiku 5.5's long-context rate (5×) for any call above 100k prompt tokens. Conversation time was ~35 s on average in every condition, so caching hides the latency of the bigger prompts.

Paired (bootstrap over 40 tasks):

| | Success Δ | Agent tokens Δ |
|---|---|---|
| 277 tools vs 43 tools | +1 (−10 to +12) | +372% |
| 277 tools vs own domain | +8 (−1 to +18) | +675% |
| GF (277 pool) vs all 277 tools | −6 (−15 to +2) | **−89%** |
| GFn vs GF | −2 (−14 to +9) | +8% |
| GF at 277 vs GF at 43 | +4 (−4 to +12) | −2% |

By domain, all 277 tools vs GF: airline 75% vs 62%, retail 90% vs 90%.

## 3. What the traces show

- **Distractors barely registered.** In the 277-tool runs, decoy and unrelated tools were called twice in 80 runs, both `gift_cards_*` in one run. **Aliases** were used 190 times (`airline_fetch_reservation` ×88). Haiku picks whichever name reads best, and because aliases work, that costs nothing. A real toolbox where aliases behaved slightly differently would be harsher.
- **GF at 277 tools works like GF at 43.** `find_tools` searches all 277 tools by text plus graph neighbours. It returned aliases a few times (`airline_create_booking` ×4), which work, and never a decoy that got called.
- **GF still fails by not asking.** `find_tools` was used in 32 of 80 runs. In 17 of 19 GF failures the agent never called it, usually because the shortlist lacked a write tool and the agent transferred or refused. The one-sentence instruction (GFn) did not change this (17 of 21). This is now the main known weakness, and it has to be fixed some other way: per-step routing, or giving the agent the domain's write tools up front.

## 4. Verdict

| Brief's question | Answer after v0.3 |
|---|---|
| Does a big toolbox hurt success? | **No**, for Haiku 5.5, up to 277 tools with decoys. The "accuracy" premise is not supported on tau3. |
| Does the graph beat text similarity? | Yes (v0.2: 45% vs 21% fixed; 86% vs 40% offline recall) |
| Does a graph shortlist match all tools on success? | Fixed shortlist: no (−36, v0.2). With `find_tools`: close (−6 at 277, −9 at 43; neither significant, both lean negative) |
| Is it cheaper? | At 43 tools, caching alone beats it. **At 277 tools, GF + caching is 58% cheaper than caching all tools, and 88% cheaper uncached; each call is 14k tokens instead of 81k.** |

The honest pitch for the hackathon: **"tools as a graph" is a context and cost tool for big toolboxes, not an accuracy tool.** A graph of past runs, held in Relate, plus on-demand `find_tools`, lets an agent work over 277 tools with a 14k-token prompt. Success is within noise of showing everything (−6 pts), at less than half the cost of the best caching setup. It clearly beats text-based tool retrieval. Its weak spot is that the agent doesn't always ask for a tool it lacks.

## 5. Caveats

- 40 tasks × 2 attempts; differences under about 10 points are noise. GF's −6 leans negative and might be real.
- Decoys return an immediate, clear error, which makes them cheap to recover from. Decoys that half-work, or aliases with different semantics, would be harder.
- The graph knows nothing about the 234 synthetic tools except their descriptions. There are no usage edges, since no training run had them. The graph shortlist itself is the same as v0.2's; only `find_tools` sees the bigger pool.
- Cost: v0.3 used **$2.83** of Anthropic spend, plus the one-off Opus 5.5 generation of the toolbox (~$1–2, not tracked) and OpenRouter judge calls.
