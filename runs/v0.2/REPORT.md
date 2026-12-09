# v0.2 report: graph shortlists on held-out tau3 tasks

Dec 10, 2026. Agent and user simulator: Claude Haiku 5.5. Judges: tau's pinned `gpt-5.4-mini` (NL assertions) and `gpt-5.5` (communicate-info), both via OpenRouter.

**Short answer.** The hypothesis fails in the form the brief states it. A fixed per-task shortlist of 8 tools, chosen from a Relate graph of past runs, loses **36 points** of success against the all-tools agent on held-out tasks. The graph does beat plain text similarity by a wide margin: 45% vs 21% success, 86% vs 40% offline recall. With a `find_tools` fallback (GF), the graph shortlist gets back to **72% vs 81%** (−9 pts, CI −19 to +1) while using **48% fewer agent tokens**. But **prompt caching the full 43-tool list cuts agent cost by 63% with no measurable success loss**, more than any shortlist saves. On tau3 at this size, caching is the better cost lever. The graph's real value here is as a *fallback retriever* (`find_tools`), not as a fixed filter.

Tables: [`analysis.md`](analysis.md) · offline recall: [`recall.md`](recall.md) · graph sanity queries: [`graph_sanity.md`](graph_sanity.md) · traces: [`traces.jsonl`](traces.jsonl) · split: [`split.json`](split.json)

## 1. What ran

| | |
|---|---|
| Train | v0.1's 40 tasks (their A + B traces) plus 20 extra retail tasks run under A × 2. **149 successful runs** went into the graph |
| Held-out | 20 airline + 20 retail tasks not seen in v0.1. Airline only had 23 unused tasks with an expected assistant action, so the airline train/test split is 20/20 |
| Graph | Relate single-file DB [`graph.rl`](graph.rl): 43 `Tool`, 3 `Domain`, 149 `Run` nodes; `USED`, `FOLLOWED_BY`, `IN_DOMAIN` edges; vector indexes on `Run.emb` (the user's first message) and `Tool.emb` (the tool description), using `bge-small-en-v1.5` locally |
| Router | Decides once per run, on the user's first message. **Graph** (G): the 5 most similar past successful runs (Relate vector index), the tools they used weighted by similarity, plus a 0.5× domain-frequency prior, plus one `FOLLOWED_BY` hop, then the top k (the domain's transfer tool is always included). **Text** (T): the k tools whose descriptions are closest to the message. **GF**: G plus a `find_tools(need)` meta-tool that adds up to 5 tools (text match on the need plus graph successors of the last tool) for the rest of the run |
| Settings | m=5, prior=0.5 and k=8 were chosen on train with leave-one-task-out only (§3). A "hybrid" (graph plus the top text matches for the write action) did worse on train, so it was dropped before any held-out live run |
| Runs | 8 conditions × 40 held-out tasks × 2 = **640 held-out runs**, plus 40 train runs; no infrastructure failures |
| Cost | **$9.70** of Anthropic model spend (agent + user sim, cache-aware, with Haiku 5.5's higher rate above 100K prompt tokens), plus OpenRouter judge calls (under $1) |

## 2. Results on held-out tasks

| Condition | Success (95% CI) | Agent tokens / run | Agent cost / run | Tools visible |
|---|---|---|---|---|
| A own domain | 75% (65–84) | 117k | $0.0130 | 14–16 |
| **B all 43 tools** | **81%** (72–89) | 192k | $0.0205 | 43 |
| **B all 43 tools, prompt-cached** | **78%** (68–86) | 202k | **$0.0076** | 43 |
| T text-similarity top-8 | 21% (14–30) | 101k | $0.0184* | 8 |
| G graph top-8 | 45% (34–56) | 80k | $0.0094 | 8 |
| G graph top-8, prompt-cached | 45% (34–56) | 89k | $0.0060 | 8 |
| G graph top-10 | 55% (44–66) | 94k | $0.0108 | 10 |
| **GF graph top-8 + find_tools** | **72%** (62–82) | 101k | $0.0115 | 11 at the end |

Paired against B (bootstrap over 40 tasks):

| | Success Δ | Agent tokens Δ | Agent cost Δ |
|---|---|---|---|
| A own domain | −6 (−18 to +5) | −39% | −36% |
| B, prompt-cached | −4 (−14 to +6) | +6% | **−63%** |
| T text top-8 | −60 (−74 to −45) | −47% | −10%* |
| G graph top-8 | −36 (−50 to −22) | −58% | −54% |
| G graph top-8, cached | −36 (−50 to −22) | −54% | **−71%** |
| G graph top-10 | −26 (−39 to −15) | −51% | −47% |
| GF graph top-8 + find_tools | −9 (−19 to +1) | −48% | −44% |

\* One text-shortlist run looped past 100K prompt tokens, which Haiku 5.5 bills at 5× the rate. That single run moves T's mean cost.

By domain (success): airline B 65% · G 35% · G10 45% · GF 60%. Retail B 98% · G 55% · G10 65% · GF 85%.

## 3. Offline check (no model calls)

"Cover" means every own-domain tool that a successful held-out run actually used is in the shortlist. Graph built from train only. Full tables in [`recall.md`](recall.md).

| k | Text recall / cover | Domain's most-used tools: recall / cover | Graph recall / cover |
|---|---|---|---|
| 8 | 40% / 2% | 79% / 34% | **86% / 46%** |
| 10 | 49% / 4% | 91% / 65% | 90% / 58% |

On leave-one-task-out over train, the same numbers were higher (k=8: 94% / 70%), so held-out tasks are less like the training tasks than training tasks are like each other. The offline check predicted the live order correctly (text ≪ graph < all tools). It also predicted G's live failure: covering every needed tool in only 46% of runs is not enough for a fixed shortlist.

## 4. Why fixed shortlists fail here

- **The misses are the request-specific write tools.** Of the 26 failed airline G runs, the shortlist lacked `book_reservation` in 10 and `update_reservation_baggages` in 8. Bookings were rare in the airline training tasks, so the graph never puts them near the top: the cold-start problem. The agent can't do the action, so it transfers to a human, which fails the task.
- **Text similarity has the opposite problem.** It finds the write tool but drops the lookups (`find_user_id_by_name_zip`, `get_user_details`). Retail T succeeds 10% of the time, and its runs make 16 calls to tools that aren't on the list.
- **`find_tools` works when it gets used.** It was called in 30 of 80 GF runs, mostly to add exactly the missing writes (`update_reservation_passengers` ×14, `book_reservation` ×13, `update_reservation_baggages` ×11). In 16 of the 22 GF failures the agent never called it, and in 9 of those it transferred to a human instead. 10 GF failures are task-attempts that B solved.
- **The graph beats text similarity:** +24 pts live, +46 pts offline recall at k=8. Per-task similarity adds a modest amount over "the domain's most-used tools" (+12 pts cover at k=8, about even at k=10). Most of the graph's value is in knowing the domain's workflow (lookup → lookup → write).

## 5. Verdict against the brief's falsification rules

1. *"Graph shortlist success drops more than a few points below all-tools"*: **yes, falsified** for the fixed shortlist (−36), and borderline for GF (−9, CI −19 to +1).
2. *"Graph shortlist no better than a text-similarity shortlist"*: **no**, the graph is clearly better (45% vs 21%, 72% with the fallback).
3. *"No gap to close in the first place"*: **mostly yes.** v0.1 and v0.2 both find no success cost from showing all 43 tools (B ≥ A here too). The only gap is cost, and prompt caching closes it more cheaply than shortlisting.

Honest framing: on tau3 with Haiku 5.5 and 43 tools, **tool overload is not a real problem, and a fixed graph shortlist creates one**. The idea only holds up as *retrieval on demand*: a small start set plus `find_tools` backed by the graph.

## 6. Caveats

- 40 held-out tasks × 2 attempts. Differences under about 10 points are noise. The user simulator is also Haiku.
- Caching was applied to tools + system prompt only, not to conversation history. Cost uses the standard 1.25× rate for cache writes and 0.1× for reads. GF's `find_tools` changes the tool list mid-run, which breaks the cache after that point. GF + caching was not run.
- Cached tool definitions still take up context. Caching fixes cost, not context length or attention. At hundreds of tools, a shortlist might still matter; this was not tested.
- The router sees only the user's first message. Wrong-domain calls in B runs (`airline_calculate` from retail) became `USED` edges in the graph; they are harmless but noisy.
- The idea for the "hybrid" came from looking at held-out misses. It was then judged on train only, did worse there, and was not run live.

## 7. What I'd do next (v0.3), in order of value

1. **Make `find_tools` the main path, not the fallback.** Start with a small graph set (the domain's lookups) and add one instruction: "if the tool you need isn't listed, call `find_tools` before refusing or transferring." 16 of 22 GF failures never called it. This is a cheap, targeted fix.
2. **GF with prompt caching**, put back after each `find_tools` call. That combines both savings and is the fair final comparison against cached B.
3. **Per-step routing** (option 2 in the brief): after each tool call, refresh the shortlist from `FOLLOWED_BY` successors. The graph is good at "what comes next" and bad at guessing everything at turn 1.
4. **A toolbox where overload is real:** hundreds of tools or near-duplicates, a weaker model, or a context budget. Without one, there is no accuracy story to tell.
