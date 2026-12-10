Repeats: 2 (_v2, _v2r2); paired jobs: 36

| Jobs | Condition | Success | User 👍 | Input tokens | Cost | Model calls | Tool searches | Tool calls | Errors |
|---|---|---|---|---|---|---|---|---|---|
| all | BM25 search | 94% | 44% | 16.6k | $0.0018 | 2.9 | 3.9 | 5.3 | 0.06 |
| all | search + memory | 94% | 47% | 9.8k | $0.0013 | 2.8 | 0.8 | 4.9 | 0.06 |
| 1st of each kind | BM25 search | 100% | 17% | 15.8k | $0.0016 | 2.8 | 3.8 | 5.2 | 0.00 |
| 1st of each kind | search + memory | 100% | 33% | 18.9k | $0.0018 | 3.2 | 4.0 | 5.5 | 0.00 |
| 2nd–6th of each kind | BM25 search | 93% | 50% | 16.8k | $0.0018 | 2.9 | 4.0 | 5.3 | 0.07 |
| 2nd–6th of each kind | search + memory | 93% | 50% | 7.9k | $0.0012 | 2.7 | 0.1 | 4.8 | 0.07 |

Memory vs no memory on repeat jobs (2nd–6th of each kind), paired, 95% bootstrap CI:

- input tokens: -53% (-61% to -43%)
- cost: -35% (-40% to -29%)
- model calls: -8% (-17% to +1%)
- tool searches: -97% (-100% to -93%)
- tool calls: -11% (-17% to -4%)

By job kind (repeat jobs):

| Kind | Success no mem / mem | Input tokens no mem → mem | Searches | Model calls |
|---|---|---|---|---|
| research_brief | 100% / 100% | 22k → 8k | 4.0 → 0.0 | 3.1 → 2.4 |
| release_watch | 100% / 100% | 14k → 6k | 3.9 → 0.0 | 3.1 → 3.0 |
| trip_check | 80% / 80% | 14k → 9k | 4.0 → 0.3 | 2.5 → 2.6 |

Learning curve (mean input tokens by repeat number, both kinds pooled):

| Repeat | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| BM25 search | 16k | 17k | 19k | 14k | 17k | 18k |
| search + memory | 19k | 8k | 6k | 7k | 8k | 11k |

Pretend user's 👍/👎 agrees with the coverage check on 37/72 jobs.
Calls to Acme internal look-alikes (internal github/wiki/...): 0
