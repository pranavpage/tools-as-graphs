## Overall (per job)

| Stream | Success | User 👍 | Input tokens | Output tokens | Cost | Turns | Tool searches | Tool calls | Errors | Time |
|---|---|---|---|---|---|---|---|---|---|---|
| plain | 100% | 85% | 109.6k | 2170 | $0.0039 | 12.5 | 1.45 | 10.1 | 0.00 | 18s |
| toolgraph | 100% | 85% | 105.2k | 2106 | $0.0038 | 12.8 | 1.60 | 10.2 | 0.00 | 18s |

## Jobs 1-2 of each kind vs the rest

| Stream | Repeats | Success | User 👍 | Input tokens | Output tokens | Cost | Turns | Tool searches | Tool calls | Errors | Time |
|---|---|---|---|---|---|---|---|---|---|---|---|
| plain | 1st-2nd | 100% | 100% | 116.1k | 2218 | $0.0040 | 13.2 | 1.25 | 11.0 | 0.00 | 19s |
| plain | 3rd-10th | 100% | 81% | 107.9k | 2158 | $0.0038 | 12.3 | 1.50 | 9.8 | 0.00 | 18s |
| toolgraph | 1st-2nd | 100% | 100% | 108.4k | 2171 | $0.0039 | 13.5 | 1.75 | 10.8 | 0.00 | 19s |
| toolgraph | 3rd-10th | 100% | 81% | 104.4k | 2090 | $0.0038 | 12.7 | 1.56 | 10.1 | 0.00 | 18s |

## Per job (input tokens k / tool searches / success)

| # | Kind | Rep | plain | toolgraph | toolgraph suggested (match) |
|---|---|---|---|---|---|
| 0 | damaged | 1 | 139k / 1 / ✓ | 146k / 3 / ✓ | none |
| 1 | missing | 1 | 89k / 1 / ✓ | 77k / 1 / ✓ | none |
| 2 | damaged | 2 | 148k / 2 / ✓ | 107k / 2 / ✓ | 10 tools (0.97) |
| 3 | missing | 2 | 89k / 1 / ✓ | 103k / 1 / ✓ | 8 tools (0.92) |
| 4 | damaged | 3 | 147k / 2 / ✓ | 104k / 1 / ✓ | 10 tools (0.98) |
| 5 | missing | 3 | 89k / 1 / ✓ | 110k / 3 / ✓ | 8 tools (0.93) |
| 6 | damaged | 4 | 113k / 2 / ✓ | 109k / 2 / ✓ | 10 tools (0.99) |
| 7 | missing | 4 | 88k / 1 / ✓ | 108k / 2 / ✓ | 8 tools (0.93) |
| 8 | damaged | 5 | 115k / 2 / ✓ | 104k / 1 / ✓ | 10 tools (1.00) |
| 9 | missing | 5 | 105k / 1 / ✓ | 92k / 1 / ✓ | 8 tools (0.93) |
| 10 | damaged | 6 | 131k / 3 / ✓ | 119k / 1 / ✓ | 10 tools (0.99) |
| 11 | missing | 6 | 90k / 1 / ✓ | 105k / 2 / ✓ | 8 tools (0.96) |
| 12 | damaged | 7 | 98k / 1 / ✓ | 119k / 2 / ✓ | 10 tools (0.99) |
| 13 | missing | 7 | 92k / 2 / ✓ | 93k / 1 / ✓ | 8 tools (0.94) |
| 14 | damaged | 8 | 138k / 2 / ✓ | 117k / 1 / ✓ | 10 tools (0.96) |
| 15 | missing | 8 | 90k / 1 / ✓ | 95k / 2 / ✓ | 9 tools (0.93) |
| 16 | damaged | 9 | 115k / 2 / ✓ | 105k / 2 / ✓ | 10 tools (0.99) |
| 17 | missing | 9 | 97k / 1 / ✓ | 96k / 2 / ✓ | 9 tools (0.94) |
| 18 | damaged | 10 | 115k / 1 / ✓ | 103k / 1 / ✓ | 10 tools (0.98) |
| 19 | missing | 10 | 104k / 1 / ✓ | 92k / 1 / ✓ | 9 tools (0.98) |

## Does the pretend user's 👍/👎 match the database checker?

- plain: agrees on 17/20; 👍 on a failed job 0; 👎 on a successful job 3
- toolgraph: agrees on 17/20; 👍 on a failed job 0; 👎 on a successful job 3

# Gmail outage stream (jobs 8-13 broken)

## Overall (per job)

| Stream | Success | User 👍 | Input tokens | Output tokens | Cost | Turns | Tool searches | Tool calls | Errors | Time |
|---|---|---|---|---|---|---|---|---|---|---|
| plain_broken | 85% | 80% | 107.0k | 2264 | $0.0039 | 12.3 | 1.40 | 9.9 | 0.30 | 19s |
| toolgraph_broken | 85% | 75% | 102.2k | 2155 | $0.0038 | 12.5 | 1.40 | 10.1 | 0.20 | 19s |

## Jobs 1-2 of each kind vs the rest

| Stream | Repeats | Success | User 👍 | Input tokens | Output tokens | Cost | Turns | Tool searches | Tool calls | Errors | Time |
|---|---|---|---|---|---|---|---|---|---|---|---|
| plain_broken | 1st-2nd | 100% | 100% | 111.8k | 2297 | $0.0040 | 13.8 | 1.75 | 11.0 | 0.00 | 19s |
| plain_broken | 3rd-10th | 81% | 75% | 105.9k | 2256 | $0.0039 | 12.0 | 1.31 | 9.7 | 0.38 | 19s |
| toolgraph_broken | 1st-2nd | 100% | 100% | 104.8k | 2223 | $0.0039 | 13.0 | 1.50 | 10.5 | 0.00 | 19s |
| toolgraph_broken | 3rd-10th | 81% | 69% | 101.6k | 2138 | $0.0038 | 12.4 | 1.38 | 10.0 | 0.25 | 19s |

## Per job (input tokens k / tool searches / success)

| # | Kind | Rep | plain_broken | toolgraph_broken | toolgraph suggested (match) |
|---|---|---|---|---|---|
| 0 | damaged | 1 | 143k / 3 / ✓ | 132k / 2 / ✓ | none |
| 1 | missing | 1 | 96k / 1 / ✓ | 90k / 1 / ✓ | none |
| 2 | damaged | 2 | 116k / 2 / ✓ | 104k / 1 / ✓ | 10 tools (0.97) |
| 3 | missing | 2 | 92k / 1 / ✓ | 94k / 2 / ✓ | 8 tools (0.92) |
| 4 | damaged | 3 | 106k / 1 / ✓ | 106k / 2 / ✓ | 10 tools (0.98) |
| 5 | missing | 3 | 91k / 1 / ✓ | 95k / 2 / ✓ | 8 tools (0.93) |
| 6 | damaged | 4 | 116k / 2 / ✓ | 103k / 1 / ✓ | 10 tools (0.99) |
| 7 | missing | 4 | 88k / 1 / ✓ | 91k / 1 / ✓ | 8 tools (0.93) |
| 8 | damaged | 5 | 117k / 2 / ✓ | 104k / 1 / ✓ | 10 tools (1.00) |
| 9 | missing | 5 | 104k / 1 / ✗ | 122k / 2 / ✗ | 8 tools (0.93) |
| 10 | damaged | 6 | 115k / 1 / ✓ | 119k / 2 / ✓ | 10 tools (0.99) |
| 11 | missing | 6 | 106k / 1 / ✗ | 90k / 1 / ✗ | 8 tools (0.94) |
| 12 | damaged | 7 | 100k / 1 / ✓ | 103k / 1 / ✓ | 10 tools (0.99) |
| 13 | missing | 7 | 104k / 1 / ✗ | 92k / 1 / ✗ | 7 tools (0.94) |
| 14 | damaged | 8 | 131k / 3 / ✓ | 105k / 1 / ✓ | 10 tools (0.96) |
| 15 | missing | 8 | 91k / 1 / ✓ | 92k / 1 / ✓ | 7 tools (0.93) |
| 16 | damaged | 9 | 129k / 2 / ✓ | 118k / 2 / ✓ | 10 tools (0.99) |
| 17 | missing | 9 | 89k / 1 / ✓ | 91k / 1 / ✓ | 8 tools (0.92) |
| 18 | damaged | 10 | 115k / 1 / ✓ | 102k / 1 / ✓ | 10 tools (0.98) |
| 19 | missing | 10 | 89k / 1 / ✓ | 92k / 2 / ✓ | 8 tools (0.98) |

## Does the pretend user's 👍/👎 match the database checker?

- plain_broken: agrees on 19/20; 👍 on a failed job 0; 👎 on a successful job 1
- toolgraph_broken: agrees on 18/20; 👍 on a failed job 0; 👎 on a successful job 2

Failures in plain_broken:
- job 9 (missing_item_reship): ['no Gmail to the customer with the tracking number']
- job 11 (missing_item_reship): ['no Gmail to the customer with the tracking number']
- job 13 (missing_item_reship): ['no Gmail to the customer with the tracking number']

Failures in toolgraph_broken:
- job 9 (missing_item_reship): ['no Gmail to the customer with the tracking number']
- job 11 (missing_item_reship): ['no Gmail to the customer with the tracking number']
- job 13 (missing_item_reship): ['no Gmail to the customer with the tracking number']
