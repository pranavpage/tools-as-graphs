# v0.1 report: does a merged toolbox open a gap on tau3?

Dec 9, 2026. Agent and user simulator: Claude Haiku 5.5 (`anthropic/claude-haiku-5-5`, default settings: adaptive thinking, effort medium).

**Short answer.** Seeing all three domains' tools (43) did **not** hurt Haiku 5.5's success on airline or retail. It cost 67% more agent tokens. A shortlist built from successful past runs (condition D) matched the full-tool agent's success with a third fewer tokens than A and 60% fewer than B. The brief's "right tools only" set (C, built from expected actions) is a broken ceiling: it drops the read tools the agent needs and loses 22 points. Tool sequences are very regular, which is promising for a graph. So the story so far is "same results, cheaper", not "more accurate".

Full tables: [`analysis.md`](analysis.md). Per-run traces: [`traces.jsonl`](traces.jsonl). Per condition × domain: [`results.csv`](results.csv).

## 1. What ran

| | |
|---|---|
| Benchmark | tau2-bench repo (tau3 lives there), `main` at `d9222900` (Dec 7, 2026; package version 2.0.0), text half-duplex, `base` split |
| Harness | tau's own runner (`run_domain`) with a custom agent [`experiments/tau3/agent.py`](../../experiments/tau3/agent.py). Harbor was not used (see §5) |
| Domains | airline, retail |
| Tasks | 20 per domain, a seeded random sample (seed 0) of tasks with ≥1 expected assistant action ([`task_selection.json`](task_selection.json)) |
| Attempts | 2 per task per condition. 4 conditions × 40 tasks × 2 = **320 runs**, none lost |
| Concurrency | 5 sims per process, 3–4 processes (15–20 sims in flight) |
| Agent / user model | `anthropic/claude-haiku-5-5` for both |
| Scoring | tau's evaluator and its default judge models, routed through OpenRouter because the local OpenAI key is expired: the NL-assertion judge `gpt-5.4-mini` (part of the retail reward) and the communicate-info judge `gpt-5.5` (part of the airline reward). The runs were first scored with tau's built-in `substring` scorer for communicate-info. The saved airline conversations were then re-graded with the `gpt-5.5` judge ([`experiments/tau3/rescore.py`](../../experiments/tau3/rescore.py), output in [`rescored/`](rescored/)); no conversation was re-run. Only 3 of the 20 airline tasks (3, 11, 18) include communicate-info, and the judge agreed with substring on all 24 of those runs, so no reward changed |
| Wall time | ~45 min for the batch (18:34–19:20 IST), plus a ~10 min pilot. Sum of sim durations: 184 min |
| Cost | **Kept runs: $5.06** (agent $4.25 + user sim $0.81, from token counts at $0.10/$0.50 per M). **All-in estimate: ~$10** (see the cost note below) |

Conditions:

- **A, own domain**: default tau3 (airline 14 tools, retail 16).
- **B, merged**: airline + retail + telecom agent tools, 43 in total, all prefixed (`retail_get_user_details`). Own-domain policy only. Own-domain calls are renamed back before tau sees them. Calls to another domain's tools run against a private fresh copy of that domain's DB and never touch tau's environment or trajectory; they are logged in `raw_data.shortlist`.
- **C, right tools only**: tools named in the task's expected assistant actions, plus `transfer_to_human_agents`.
- **D, trace-oracle shortlist** (added; not in the brief): C's set plus every own-domain tool used by any successful A/B run of the same task. On average 4.7 tools for airline and 5.9 for retail. This is roughly what a per-task graph shortlist would return. It is **in-sample**: it saw the A/B runs of these same tasks, so treat it as an optimistic ceiling for a graph shortlist, not a held-out result.

**Cost note.** About $4.5 was wasted. Before I noticed that retail rewards need tau's NL-assertion judge (an OpenAI model, and the local key is expired), the first retail batch ran 60 sims × 4 attempts, and tau re-runs the whole conversation on every retry. Those results are in [`discarded/`](discarded/) and none of them count. Add the pilot (~$0.3), a 1-minute restart (~$0.3) and the judge calls (<$0.1), and the total is about $10. That is at the cap, possibly a little over: these are estimates from token counts, not a billing readout.

## 2. Results per condition

| Condition | Runs | Success (95% CI) | Agent tokens / run | Tool calls / run | Turns / run | Wrong-domain calls | Calls to hidden tools | Cost |
|---|---|---|---|---|---|---|---|---|
| A own domain | 80 | **69%** (59–79) | 127k | 8.0 | 13.5 | – | 0 | $1.32 |
| B merged, 43 tools | 80 | **76%** (66–86) | 212k | 8.4 | 13.2 | 15 calls in 14 runs | 0 | $2.09 |
| C right tools only | 80 | **46%** (35–57) | 56k | 4.2 | 10.7 | – | 14 | $0.69 |
| D trace-oracle shortlist | 80 | **71%** (61–81) | 85k | 7.5 | 12.9 | – | 1 | $0.97 |

By domain (success / agent tokens per run):

| | A | B | C | D |
|---|---|---|---|---|
| airline | 82% / 117k | 88% / 206k | 60% / 55k | 88% / 87k |
| retail | 55% / 137k | 65% / 219k | 32% / 56k | 55% / 84k |

Wrong-tool calls in B were rare and mostly harmless. Retail runs called `airline_calculate` 10 times (it is identical to `retail_calculate`). Airline runs called `retail_get_user_details` 4 times; these all errored, and the agent recovered in 3 of the 4. One airline run called `retail_transfer_to_human_agents`. 10 of the 14 B runs with a wrong-domain call still succeeded.

"Calls to hidden tools" means the model called a real tool from its own domain that was not on its list. In C, that was mostly `find_user_id_by_name_zip` in retail tasks whose expected actions use `find_user_id_by_email`.

## 3. Gap verdict

Paired by task (mean over 2 attempts per task, then bootstrap over 40 tasks):

| | Success Δ | Agent-token Δ |
|---|---|---|
| B vs A (cost of merging) | +8 pts (−2 to +18) | **+67%** (+53 to +82) |
| A vs C | +22 pts (+8 to +38) | +129% |
| A vs D | −2 pts (−14 to +8) | **+49%** (+31 to +70), so D uses ~33% fewer than A |
| B vs D | +5 pts (−4 to +14) | **+148%** (+123 to +177), so D uses ~60% fewer than B |

- **Success: no gap.** Neither A nor B does worse than a good shortlist (D). B is even slightly ahead, but within noise. Haiku 5.5 is not confused by 43 prefixed tools. The A − C gap points the wrong way and only shows that C is a bad ceiling.
- **Tokens: a large, clear gap.** Tool schemas sit in every request (~13 turns), so the cost scales with toolbox size. Merging adds 67%. A good shortlist removes a third of A's tokens and 60% of B's, at the same success.
- **Confidence.** The token result is solid: the CIs are tight and the effect is mechanical. The success comparisons are low-powered. With 40 tasks × 2 attempts, a ±10-point difference is inside the noise, and the user simulator (also Haiku) adds more. I'm fairly confident that merging does not *hurt* at this size. I am not confident about the sign of the small B > A difference. D is in-sample, so a held-out graph shortlist will do somewhat worse on recall.

## 4. Repeated tool sequences (successful A + B runs)

The traces are very regular. Given only the previous tool (or the start of the run), the next tool is the single most common successor 67–73% of the time, and among the top 3 successors 91% of the time. That is 1.3 bits of uncertainty against 3.7–4.0 bits for a uniform choice. A caveat: same-tool repeats (`get_order_details` → `get_order_details`) make up much of that, and a graph should collapse them.

Top 10 bigrams: airline (68 successful runs, 571 calls)

| # | X → Y | n |
|---|---|---|
| 1 | get_reservation_details → get_reservation_details | 190 |
| 2 | get_user_details → get_reservation_details | 61 |
| 3 | search_direct_flight → search_direct_flight | 60 |
| 4 | get_flight_status → get_flight_status | 32 |
| 5 | get_reservation_details → search_direct_flight | 23 |
| 6 | get_reservation_details → transfer_to_human_agents | 17 |
| 7 | update_reservation_flights → update_reservation_flights | 12 |
| 8 | get_reservation_details → get_flight_status | 11 |
| 9 | search_direct_flight → update_reservation_flights | 10 |
| 10 | get_reservation_details → get_user_details | 8 |

First call: `get_user_details` in 58 of 68 runs.

Top 10 bigrams: retail (48 successful runs, 393 calls)

| # | X → Y | n |
|---|---|---|
| 1 | get_order_details → get_order_details | 97 |
| 2 | get_user_details → get_order_details | 44 |
| 3 | find_user_id_by_name_zip → get_user_details | 41 |
| 4 | get_order_details → get_product_details | 18 |
| 5 | get_product_details → get_product_details | 16 |
| 6 | get_product_details → modify_pending_order_items | 11 |
| 7 | get_order_details → return_delivered_order_items | 10 |
| 8 | get_product_details → exchange_delivered_order_items | 10 |
| 9 | get_order_details → modify_pending_order_address | 8 |
| 10 | return_delivered_order_items → return_delivered_order_items | 8 |

First call: `find_user_id_by_name_zip` in 41 of 48 runs.

A successful run uses 3.7 distinct tools on average for airline (max 7) and 5.3 for retail (max 8). That is about 1.6–1.9 more than the expected-action set. So "~5 tools" is the right shortlist size, but it needs the read/lookup tools that expected actions leave out.

## 5. Surprises, broken things, and where the brief was wrong

1. **"Right tools = expected actions" is not a valid ceiling.** Many airline tasks list only the write (for example only `update_reservation_flights`), so a C agent can't read the reservation, refuses or transfers, and fails. A graph shortlist must favor **recall** over precision. Missing one tool costs much more than 3 extra tools.
2. **No confusion from distractors at 43 tools for Haiku 5.5.** The brief expected merged tools to stress the model. Here they don't, at least not for a model this strong. Most of the cross-domain "distractors" are also obviously named (`airline_*` vs `retail_*`).
3. **Harbor was skipped after ~10 minutes, not 45.** Both known problems are still open as of today: PR #54 (pin tau2-bench, verifier broken on 2.0.0) is **unmerged**, and issue #56 (sidecar adapters fail on Harbor ≥0.25.0, fix in PR #55) is **open**. Every condition also needs to change the tool list inside the MCP sidecar per task. tau's own runner with a custom agent class did this in-process, so tau's evaluator stays untouched.
4. **tau3 evaluation calls OpenAI models even when you run Claude.** The communicate-info judge (`gpt-5.5`) and the NL-assertion judge (`gpt-5.4-mini`, part of the retail reward) are both OpenAI models. The local `OPENAI_API_KEY` is expired. tau retries a failed evaluation by re-running the **whole conversation** 3 more times, which is where the ~$4.5 went. I fixed it by routing both judges through OpenRouter, with the same models tau pins. Airline was first scored with tau's substring scorer, then re-graded with the `gpt-5.5` judge with no change (see §1). The agent and user simulator are Haiku 5.5 rather than the leaderboard setup, so absolute numbers are still not leaderboard-comparable, but conditions are comparable with each other.
5. **Brief facts that held up:** the repo is `sierra-research/tau2-bench`. Per-domain agent tools are airline 14, retail 16 and telecom 13, so "13–16" is right. Harbor's tau3 adapter is at `harbor-framework/adapters/src/tau3-bench`. The brief's "~100 tools" does not apply to the merged tau3 set, which is only 43.
6. **Haiku 5.5's thinking is not replayed between turns.** tau's message conversion drops thinking blocks. This is the same in every condition, but it is a deviation from how Anthropic recommends running the model.
7. **Telecom has user-side tools.** Skipping it was right. Its agent tools are still in the B toolbox as distractors.
8. **One sim hung for 8+ minutes** (retail D, task 37). I killed it and tau's resume re-ran just that sim.
9. **Absolute retail success is low** (55% for A). With the user simulator also Haiku, some failures are the user's fault; tau's `review` field could separate those.

## 6. Recommendation for v0.2

**Go on to the graph, but frame it as cost: "same success, ~⅓–⅔ fewer tokens".** Also run one cheap check for whether accuracy pressure appears at all:

1. **Build the graph on a train split and test on held-out tasks.** D's result is in-sample. Split the tau3 tasks (for example 60 train / 40 test across airline + retail), collect A/B traces on train only, then compare held-out success and tokens for: all tools (B), text-similarity top-k, graph top-k, and graph top-k + `find_tools` fallback. Step 6 of the brief (offline recall check) costs nothing and should come first. The metric is recall of the tools a successful run uses, not of expected actions.
2. **Default shortlist size: k≈6–8, not 5.** Successful retail runs use up to 8 tools. Also add the start tools (`get_user_details`, `find_user_id_by_*`) and the end tool every time.
3. **Distractors: test harder ones, not just more.** Cross-domain prefixed tools are easy to tell apart. If you want an accuracy gap, add near-duplicate same-domain tools (`get_order`, `lookup_order`, `get_order_details_v2`) to reach ~100–200 tools, or drop the domain prefixes. Run that pilot with A vs B only, ~$1.
4. **Model.** Haiku 5.5 is too robust to show confusion here. If you want an accuracy story, run a weaker model (Haiku 4.5, ~10× the price per token) on a small A/B subset. Otherwise stay on Haiku 5.5 for cost.
5. **Eval setup.** Keep both judges on OpenRouter (`gpt-5.4-mini` for NL assertions, `gpt-5.5` for communicate-info), set from the start in v0.2's runner. Run one judge call as a smoke test before each batch, so a judge failure can't silently re-run conversations.
