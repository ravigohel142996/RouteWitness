# Local validation · December 27, 2026

These results are specific to the included examples. Hosted practice verification completed on 2026-12-29 (see below); no event submission is represented yet.

| Exercise | Observed result |
| --- | --- |
| Standard library suite on Python 3.12.16 | 27 passed |
| Same suite on Python 3.13.5 | 27 passed |
| Starlette 1.6.0 route matching | 480 of 480 comparisons agreed, from 12 route patterns × 20 suffixes × GET and POST |
| FastAPI 0.141.1 in-process ASGI | GET /reports/latest returned 200 and December, then 200 and September, then 200 and December |
| New URL after the fix | GET /reports/current returned 200 and December |
| Fresh Git repository containing only the Check | Skipped with exit 0 |
| Check copied into a separate local catalog fixture | Hidden GET /shop/items/sale detected, passing after reordering |
| Full project test from the workflow command | Pass on initial code, RW001 on demo/api.py line 13 after rename, pass after restoring alias |
| Local negative paths | Missing required base failed with exit 2. A tracked symlink was ignored. An oversized source generated a coverage note. |
| Chainguard validation | YAML parsed and the declared command ran locally under Python 3.13. Official CLI `validate`/`explain` passed; hosted presubmit runs verified on 2026-12-29 (see below). |

## Hosted verification · 2026-12-29 (practice PR, pre-event)

PR #2 ran the genuine hosted presubmit (`presubmit / routewitness / dispatch`) three times:

- Green baseline `2f28ca2` — passed: https://github.com/ravigohel142996/RouteWitness/runs/162715970681
- Red `89dc99d` (handlers reordered) — failed with RW002 annotation at `demo/api.py:17`: https://github.com/ravigohel142996/RouteWitness/runs/162716549524
- Green recovery `78728d4` (literal restored, check code unchanged) — passed: https://github.com/ravigohel142996/RouteWitness/runs/162716985807

This practice PR is rehearsal evidence only. The qualifying event-week best-save PR is still pending for January 28–31, 2027.

## Recreate

Run the following with the optional demo environment activated. The first two commands need only Git and Python. The last two require demo/requirements.txt.

```sh
python -m unittest discover -s tests -v
python tools/replay.py
python tools/replay.py --live --json
python tools/oracle.py
```

The JSON includes the sources, the Check directory's Git tree identifier for each step, exit codes, raw logs and real ASGI results. The rehearsal uses a temporary repository with the fixture at api.py. In the whole kit the same file is demo/api.py. The tests also create a real local two-parent merge commit and use its first parent as the base.

The 480 comparisons cover a finite collection of routing cases, not production precision or recall. The second repo is a synthetic portability test. A second real hosted project and the event-week PR are still outstanding; hosted practice verification on this repository is complete (above).

## Explain the algorithm in one minute

1. Read Git objects for changed Python files and collect directly registered routes in declaration order with Python's syntax tree parser. The Check never executes repository application code.
2. For the same filename and router variable, take the union of literal method and path pairs in the two tables. This lets the algorithm remember a URL deleted by a change.
3. For each pair, find the first matching handler in each table. Look for literal paths captured by dynamic routes. Suppress old collisions that have stayed hidden.
4. Report the request, the winning line and a concrete fix. Keep the independent live probe separate because the static Check does not know what a handler will return.

With R routes and L literal requests in a router, the straightforward comparison costs O(L × R) route matches. Its advantage is that the first matching declaration stays easy to audit. The budget limits and coverage notes are documented in the README.
