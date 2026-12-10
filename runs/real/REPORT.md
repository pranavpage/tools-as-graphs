# Tool-call memory on real public APIs

Dec 10, 2026. Agent: Claude Haiku 5.5 through the Anthropic API, with **363 tools**: 69 real tools over 18
public, key-free APIs (Wikipedia, arXiv, Hacker News, GitHub, Open-Meteo, ECB rates, OpenStreetMap, public
holidays, PyPI, npm, OSV, deps.dev, Crossref, Open Library, CoinGecko, dictionary, Datamuse, USGS), plus
Acme's 294 internal tools as the rest of a large toolbox. Tools are found with Anthropic's BM25 tool search:
every tool is deferred and the names are hidden.

Memory is `toolgraph.graph.LiveGraph`, the same graph the Claude Code plugin uses. It starts empty. Before
each job it preloads the tools that similar past jobs used and passes on values that repeated across those
jobs. After each job it records the tools, their order and their health, and the pretend user's 👍/👎 adjusts
the weight. Three pretend users (Haiku personas) each send one recurring job 6 times, phrased differently each
time:
- a research brief: arXiv, Hacker News, GitHub, Wikipedia;
- a release check: PyPI, npm, downloads, OSV;
- a pre-trip check: weather, holidays, exchange rate, air quality.

That's 18 jobs per stream, 2 independent streams per condition, 72 jobs in all.

## Results (fixed tools, 2 streams per condition)

| Repeat jobs (2nd–6th of each kind), paired | Without memory | With memory | Change (95% CI) |
|---|---|---|---|
| Input tokens per job | 16.8k | 7.9k | **−53%** (−61% to −43%) |
| Cost per job | $0.0018 | $0.0012 | **−35%** (−40% to −29%) |
| Tool searches per job | 4.0 | 0.1 | **−97%** |
| Tool calls per job | 5.3 | 4.8 | −11% (−17% to −4%) |
| Model calls per job | 2.9 | 2.7 | −8% (n.s.) |
| Jobs that covered every part | 93% | 93% | the same: both miss Thai holidays (trace 3) |

- **It learns after one example.** The first job of each kind is no better with memory (19k vs 16k tokens,
  noise). From the second one on, memory matched the job, preloaded the right 4–5 tools, and made no
  searches in 28 of 30 repeat jobs.
- **Per kind:**

  | Job | Tokens without memory | Tokens with memory |
  |---|---|---|
  | Research brief | 22k | 8k |
  | Release check | 14k | 6k |
  | Trip check | 14k | 9k |

- **No look-alike calls in either condition.** BM25 search pulled about 19 tool definitions into each job,
  ~3 of them Acme internal tools. The agent never called one.
- This is the regime where memory matters. Here tool names are hidden and BM25 search costs a full round of
  tool definitions per need. In Claude Code ([`runs/live`](../live/REPORT.md)) every tool name is listed, and
  the same memory saved only ~10–15%.
- **The first run** (before the fixes below; `*_r2` and un-suffixed folders) gave −44% tokens (−54% to −33%)
  and −28% cost. The trace reviews below come from that run, because that's where the problems showed up.
  Tables: [`analysis.md`](analysis.md) (fixed) and [`analysis_first_run.md`](analysis_first_run.md).

Readable timeline of any job: `uv run python -m experiments.realapis.bench trace search_mem_v2 4`.

## Trace reviews (8 traces, first run)

**1. Release check #2, fastapi + express (`search` vs `search_mem`, job 4): the clean A/B.**
Both agents made the same 5 calls with the same arguments, in the same 3 model calls, and wrote the same
answer. The only difference was the first turn. Without memory the agent fired 4 BM25 searches ("PyPI
package latest version", "npm weekly download count", …), and each returned 5 tool definitions. Some were
irrelevant (`inventory_adjust_stock`, `analytics_request_data_export`). That's about 20 schemas in the context
for the rest of the job. With memory the 4 right tools were preloaded ("matched 0.96: pypi_get_package →
npm_get_package → npm_downloads → osv_query_vulns"). **13.7k → 6.0k tokens.** The saving is purely retrieval
overhead, not fewer turns. BM25 searches run on the server inside a model call, so they add tokens but not
round trips.

**2. Research brief #2, GNNs (`_r2`, job 3): memory doesn't fix a bad tool.**
With memory, the agent skipped all 4 searches and opened with the same 4 calls the no-memory agent ended up
making (36k → 21k tokens). Both then hit the same wall:
- `arxiv_search` with `sort_by=submittedDate` returned the newest papers on *anything*. My wrapper sent
  `all:graph neural networks`, which arXiv reads as any-of-the-words.
- The Hacker News search for the past week was empty.

Both agents noticed the results were off-topic and retried. The no-memory agent salvaged 5 plausible GNN
papers from a wider query. The memory agent said plainly that it couldn't find them. Both got 👎. The tool is
now fixed to search the exact phrase. This run used the broken version in both conditions, so the comparison
is fair, but the brief quality wasn't.

**3. Pre-trip check, Bangkok (job 17, both repeats): the "memory regression" that isn't one.**
- **Both conditions failed to get Thai holidays.** Nager.Date doesn't cover Thailand and returns an empty
  body. My wrapper reported that as "bad arguments … JSONDecodeError", which misled both agents into retrying.
- **The no-memory run counted as a success only by accident.** Its third attempt used `holidays_long_weekends`,
  which returned `[]` without an error, and my coverage check counts any successful holidays call.
- **The memory run didn't try that tool, so it counted as a failure.**

So the trip "success" dropping from 100% to 80% in the first run was a checker artifact. Two real memory flaws show up here:
- **Contradictory hints.** Memory passed on `weather_air_quality(days='9'); weather_air_quality(days='16')`.
  Retries get recorded as values too, and 16 is beyond what the API serves. *Fixed:* one value per argument.
- **Health is too coarse.** After two failures, `holidays_public` would be flagged as broken for *every*
  country. An unsupported input isn't an outage. *Not fixed:* health should be keyed on the kind of error.
  The wrapper now says "country not covered".

**4. Research brief #6, mixture of experts (`_r2`, job 15): what gets remembered.**
The request fell back to template wording, and memory matched 3 past briefs at 0.89–0.90. The remembered
values were a mix: `gh_search_repos(sort='stars')`, `hn_search(since_days='7')` and
`arxiv_search(sort_by='submittedDate')` are genuinely stable. `max_results='10'` and `limit='10'`, though,
are leftovers from earlier retries. The agent used some, ignored others, made a single pass and flagged the
noisy results instead of retrying. 6.5k tokens, the cheapest research brief in the set. Values that are only
the same across jobs aren't always intended. "Was this value used on the first try?" would be a better test.

**5. Pre-trip checks in general: 21 of 47 👎 mention air quality.**
Open-Meteo's air-quality forecast covers about 5 days, so a trip from Dec 14–18 asked on Dec 10 can't be fully
answered. Agents with and without memory often retried with `days=16`, which made no difference. This is
the kind of thing memory *should* learn ("this tool tops out at 5 days, don't retry") but doesn't yet. It
learns which tools and values to use, not what their limits are.

**6. The pretend user's 👍/👎 is about the answer, not the tools (47 of 72 jobs got 👎).**
- **What the 👎 were about:** air-quality horizons (21), thin arXiv results (17), unsupported holidays (16),
  "Dec 9 rate, not today's" (5; ECB publishes daily). Only 27/72 verdicts matched the coverage check.
- **The bug this caused:** in my first run, 👎 set a job's memory weight to 0. So the research and trip jobs
  were erased from memory the moment they finished, and memory never kicked in for them.
- **The fix:** 👎 now *weakens* a job (weight 0.4) instead of erasing it, in both the benchmark and the plugin's
  feedback command.

Lesson: a single 👍/👎 mixes "wrong tools" with "the data wasn't there". Tool memory should listen mainly to
tool-level signals: errors, and whether the agent had to search again.

**7. BM25 search pulls in look-alikes, but the agent stays disciplined.**
Without memory, the agent's searches pulled in 2.9 Acme internal tools per job on average. These were
`github_create_issue`, `github_create_pull_request` and `jira_create_ticket` whenever it searched "GitHub
search repositories", and `procurement_search_suppliers` for holidays. In 72 jobs it never called one. As on
the Acme bench, retrieval misses are the risk, not confusion. Memory reduced that exposure to 0.6 per job.

**8. The first job of each kind: memory costs nothing.**
On an empty graph the memory condition behaves exactly like plain search: 4 searches, and 28k vs 25k tokens,
which is noise. The only overhead is one embedding lookup before the job and one graph write after it.

## Fixes made after the first run (re-measured above)

- `arxiv_search` searches the exact phrase.
- The holidays tools say "country not covered" instead of a JSON error.
- Memory passes on one value per argument (the most common).

## Caveats

- Real APIs change between runs, so the conditions were paired on the same jobs and responses were cached to
  disk. Both conditions saw identical data for identical calls.
- Success is a coverage check (each part answered by at least one successful call of a tool that can answer
  it), not a judgement of quality. Trace 3 shows how that can mislead.
- The jobs and pretend users are ours, and the sample is small (36 paired jobs). Cost: about $0.14 of Haiku for
  all 72 jobs, plus a few cents for pretend users.
