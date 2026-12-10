Repeats: 2 (_r1, _r2); paired jobs: 36

| Jobs | Condition | Success | User 👍 | Input tokens | Cost | Model calls | Tool searches | Tool calls | Errors |
|---|---|---|---|---|---|---|---|---|---|
| all | BM25 search | 100% | 36% | 26.3k | $0.0022 | 3.5 | 3.9 | 6.7 | 0.17 |
| all | search + memory | 94% | 33% | 16.4k | $0.0017 | 3.3 | 0.7 | 5.8 | 0.17 |
| 1st of each kind | BM25 search | 100% | 33% | 28.3k | $0.0025 | 3.5 | 3.8 | 7.2 | 0.00 |
| 1st of each kind | search + memory | 100% | 33% | 25.3k | $0.0022 | 3.2 | 4.0 | 6.2 | 0.00 |
| 2nd–6th of each kind | BM25 search | 100% | 37% | 25.9k | $0.0022 | 3.5 | 4.0 | 6.6 | 0.20 |
| 2nd–6th of each kind | search + memory | 93% | 33% | 14.6k | $0.0016 | 3.3 | 0.1 | 5.7 | 0.20 |

Memory vs no memory on repeat jobs (2nd–6th of each kind), paired, 95% bootstrap CI:

- input tokens: -44% (-54% to -33%)
- cost: -28% (-37% to -20%)
- model calls: -5% (-13% to +3%)
- tool searches: -98% (-100% to -96%)
- tool calls: -13% (-20% to -7%)

By job kind (repeat jobs):

| Kind | Success no mem / mem | Input tokens no mem → mem | Searches | Model calls |
|---|---|---|---|---|
| research_brief | 100% / 100% | 48k → 28k | 4.0 → 0.0 | 4.6 → 4.1 |
| release_watch | 100% / 100% | 14k → 6k | 3.9 → 0.0 | 3.1 → 3.0 |
| trip_check | 100% / 80% | 15k → 9k | 4.0 → 0.2 | 2.7 → 2.8 |

Learning curve (mean input tokens by repeat number, both kinds pooled):

| Repeat | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| BM25 search | 28k | 21k | 28k | 28k | 26k | 26k |
| search + memory | 25k | 14k | 19k | 12k | 16k | 11k |

Pretend user's 👍/👎 agrees with the coverage check on 27/72 jobs.
Calls to Acme internal look-alikes (internal github/wiki/...): 0
