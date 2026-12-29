<p align="center">
  <img src="assets/banner.svg" alt="RouteWitness — 200 OK. Wrong report." width="840">
</p>

# RouteWitness

**200 OK. Wrong report.**

RouteWitness is a custom [Chainguard Check](https://www.chainguard.dev/docs/chainguard/checks) that catches FastAPI route changes which silently send a familiar URL to a different handler — before the pull request merges.

<p align="center">
  <a href="https://github.com/ravigohel142996/RouteWitness/runs/162716985807"><img alt="Chainguard presubmit verified" src="https://img.shields.io/badge/Chainguard%20Presubmit-Verified-brightgreen"></a>
  <a href="docs/VALIDATION.md"><img alt="27 tests passing" src="https://img.shields.io/badge/Tests-27%20passing-blue"></a>
  <a href="LICENSE"><img alt="License MIT" src="https://img.shields.io/badge/License-MIT-yellow.svg"></a>
</p>

> **Status:** Pre-event prototype for Checkmate (WeMakeDevs × Chainguard), Track 01. Hosted practice verification is complete — [see it catch an RW002 regression, then pass once fixed](https://github.com/ravigohel142996/RouteWitness/runs/162716985807). The qualifying event-week best-save PR is pending for January 28–31, 2027.

|  |  |
| --- | --- |
| **Problem** | A route rename or reorder makes `GET /reports/latest` match the archive handler `/reports/{slug}`. The response is still HTTP 200 — with last September's report instead of the live December one. Status-only tests stay green. |
| **Solution** | A static presubmit check carries literal requests from the Git base tree into the proposed merge tree and verifies each one still reaches its original handler. No application code is executed. |
| **Verified** | Genuine hosted Chainguard runs on PR #2: green baseline → **RW002 failure** → green recovery (check code unchanged). Details below. |

**Contents** · [The bug in 30 seconds](#the-bug-in-30-seconds) · [What it catches](#what-it-catches) · [Hosted verification](#hosted-verification-real-chainguard-runs) · [Quickstart](#quickstart-reproduce-in-under-a-minute) · [How it works](#how-it-works) · [Add to your repository](#add-routewitness-to-your-repository) · [Scope and limits](#scope-and-limits) · [Validation](#validation-at-a-glance)

---

## The bug in 30 seconds

A dashboard calls `GET /reports/latest`, expecting the live feed. A pull request renames that endpoint to `/reports/current`. The old URL no longer has an exact route, so `/reports/{slug}` accepts `"latest"` as a slug — and the archive happens to contain an old report with that name.

| Local rehearsal (sample API) | First matching handler | Response | Check result |
| --- | --- | --- | --- |
| Base | `latest_report` | `200 · December` | ✅ Pass |
| After rename | `archived_report` | `200 · September` | ❌ Fail (RW001) |
| With compatibility alias | `latest_report` | `200 · December` | ✅ Pass |

The dataset is fictional and the regression is planted deliberately for demonstration — but the failure mode is real: **HTTP 200 is not evidence that the right handler ran.**

## What it catches

| Rule | Trigger | Review fix |
| --- | --- | --- |
| **RW001** | A previously reachable literal route disappears, and a dynamic route now accepts the same method and path. | Restore a literal alias before the fallback — or retire the old URL explicitly with an intentional response. |
| **RW002** | A literal route sits behind an earlier matching dynamic route, so it can never win. | Register the literal first. Assert on the matched handler or response body, not only the status code. |

### What a failure tells you

- The exact request (method + path) whose meaning changed.
- The handler that now wins, with its file and line — and the handler that should win.
- A concrete repair: register the literal first, restore an alias, or retire the URL deliberately.

That is enough for a reviewer — or a coding agent — to repair the change without running the application. Every finding names the request, the winning handler, the source location and the repair. The full list appears in the check logs; the first 50 findings become PR annotations with a short Markdown summary.

## Hosted verification (real Chainguard runs)

Verified on pull request [#2](https://github.com/ravigohel142996/RouteWitness/pull/2) with `presubmit / routewitness / dispatch` running in Chainguard's hosted environment:

| Stage | Commit | Result |
| --- | --- | --- |
| Green baseline (literal registered first) | `2f28ca2` | ✅ Passed — [run](https://github.com/ravigohel142996/RouteWitness/runs/162715970681) |
| Red (archive handler moved above the literal) | `89dc99d` | ❌ Failed (exit 1) — [run](https://github.com/ravigohel142996/RouteWitness/runs/162716549524) |
| Green recovery (correct order restored) | `78728d4` | ✅ Passed — [run](https://github.com/ravigohel142996/RouteWitness/runs/162716985807) |

The red run produced this annotation on the pull request:

> **RouteWitness RW002** · `demo/api.py:17` — GET /reports/latest matches `archived_report` (/reports/{slug}, line 8) before reaching `latest_report` (line 17). Register `latest_report` before `archived_report` on app. Test the response body on this URL.

The recovery commit has the **identical tree to the green baseline** — only `demo/api.py` changed between red and green, so the save is attributable to the application fix, not to weakening the check. Locally, the same reorder is caught before pushing:

```sh
python .chainguard/routewitness/check.py --base <baseline-sha> --head <head-sha> --json
# red tree  -> status "failed", rule RW002, exit 1
# green tree -> status "passed", findings [], exit 0
```

## Quickstart: reproduce in under a minute

Requires Git and Python 3.11+ on `PATH` (use `python3` where `python` is unavailable):

```sh
python tools/replay.py
python -m unittest discover -s tests -v
```

The rehearsal creates an isolated temporary Git repository containing only the check and a sample API, then evaluates three commits: the middle run must fail with RW001, and the final run must pass with the identical check tree. It never touches your working tree, connects to a remote, or needs a GitHub account.

To see **actual response bodies**, use the optional demo environment (the check itself has no pip dependencies):

```sh
python -m venv .venv
# macOS / Linux
.venv/bin/python -m pip install -r demo/requirements.txt
.venv/bin/python tools/replay.py --live
.venv/bin/python tools/oracle.py
```

> On Windows, replace `.venv/bin/python` with `.venv\Scripts\python.exe`. Run live mode only with this trusted sample — it executes `demo/api.py` locally. The static check never imports application code.

Current local results: **27 unit tests pass**, replay passes red→green, and the oracle agrees with Starlette on **480/480 routing comparisons** (Starlette 1.6.0). Full methodology: [docs/VALIDATION.md](docs/VALIDATION.md).

## How it works

1. **Read both Git trees.** For changed and newly added Python files, collect directly registered routes in declaration order using Python's AST parser. Nothing is executed.
2. **Remember deleted URLs.** For each file and router variable, take the union of literal method+path pairs from the base and head tables — so a literal removed by the change is still modelled.
3. **Replay first-match dispatch.** For every literal request, find the first matching handler in each tree (whole-segment string/int/float/UUID converters and terminal `{rest:path}` supported). Pre-existing collisions that stay hidden are suppressed.
4. **Report only regressions.** A finding is emitted only when the winning handler changes — with the request, winner, location and fix. Unrelated or unchanged code stays quiet.

```mermaid
flowchart LR
  A["Base tree routes"] --> C["Union of literal requests"]
  B["Merge tree routes"] --> C
  C --> D["First-match replay"]
  D --> E{"Handler changed?"}
  E -->|"Yes"| F["RW001 / RW002 annotation"]
  E -->|"No"| G["Pass"]
```

**Exit status:** `0` — no finding (partial coverage still exits 0, with warnings) · `1` — route regression · `2` — missing required base or analysis failure. A clean result is a review aid alongside integration tests, not proof that a whole service is correct.

## Add RouteWitness to your repository

**1. Connect the repository to Chainguard Checks** (once per organization/account):

```sh
chainctl develop init
```

Follow the interactive flow: sign in, select or create the organization, accept the terms yourself, link the GitHub account and install the Chainguard GitHub App. See the [official setup guide](https://www.wemakedevs.org/hackathons/checkmate/resources).

**2. Copy the check into your repository root.** There is nothing to configure:

```sh
cp -R .chainguard /path/to/other-repo/
cd /path/to/other-repo
chainctl checks validate .
chainctl checks explain .
```

No tokens, project paths or configuration edits are required.

- **Existing `.chainguard/ci/` layout?** Merge the directories without replacing existing files. Workflow: `.chainguard/ci/routewitness.yaml`; script: `.chainguard/routewitness/check.py`.
- **Existing `.chainguard/ci.yaml` layout?** Keep that file. Place our workflow directly at `.chainguard/routewitness.yaml` instead of under `ci/`, and copy the script to the same path as above. Do not mix the layouts.
- Commit both files and open a pull request. Look for **presubmit / routewitness / dispatch**. Findings block by default; for an advisory trial, add `advisory: true` under `dispatch` first — and keep the configuration fixed throughout any evaluation.

The hosted workflow requests only Git and Python 3.13 — no egress hosts, tokens, external services, caches, model calls or application installation, and no baseline file to maintain.

## Command line

Run inside a Git repository. The CLI reads **committed blobs**, so unsaved local edits do not affect results. Choose a base revision available locally:

```sh
python .chainguard/routewitness/check.py --base HEAD~1
python .chainguard/routewitness/check.py --base main --head HEAD --json
python .chainguard/routewitness/check.py --snapshot
```

In hosted presubmit mode the workflow compares `CHAINGUARD_BASE_REVISION` against the test merge at `HEAD`. `--snapshot` can find RW002 only, and CI mode refuses to silently fall back to snapshot when the required base is unavailable.

## Scope and limits

RouteWitness models direct FastAPI/APIRouter registrations statically — it cannot judge response bodies, business intent or middleware effects, and patterns it cannot model safely produce coverage notes instead of guesses. Planned migrations can legitimately produce a finding; that is the review working as intended.

<details>
<summary><strong>Full scope details</strong></summary>

- Covers direct top-level FastAPI and APIRouter assignments, simple constructor aliases, literal router prefixes, method decorators, literal `api_route` methods and direct `add_api_route` calls with named endpoints. Each route table is identified by source path and variable name, in declaration order.
- A Python annotation such as `id: int` does **not** constrain matching; a path converter such as `{id:int}` does.
- Out of comparison scope: deleted files, file moves, router renames, duplicate static routes, intentionally missing 404s and changed response implementations. There is **no inter-module import resolution yet**; child routers are analysed on their own, without parent prefixes or sibling order.
- Factories, indirect registrations, router-object aliases, plugin behaviour, generated endpoints and custom dispatch can be missed. Known compositions such as `include_router` skip the affected parent with a coverage note instead of guessing; computed paths, unsupported mixed segments and conditionals can skip a table entirely.
- Git symlinks and the check's own directory are excluded. Files over 2 MiB and tables over 1,500 entries produce coverage notes; input over 96 MiB of unique compared Python blobs fails analysis. UTF-8 Python source is expected.

</details>

## Validation at a glance

| Exercise | Result |
| --- | --- |
| Unit suite | 27 passed |
| Rehearsal replay (isolated repo) | Red RW001 → green, identical check tree |
| Starlette oracle | 480/480 comparisons agree (Starlette 1.6.0) |
| Live probe | base December → red September (HTTP 200) → green December |
| Hosted presubmit (PR #2) | ✅ green → ❌ RW002 → ✅ green, check code unchanged |
| Negative paths | Missing base exits 2; symlink ignored; oversized input noted |

## Submission and status

Form-ready submission draft and checklist: [docs/SUBMISSION.md](docs/SUBMISSION.md) · Event playbook and demo script: [docs/CHECKMATE.md](docs/CHECKMATE.md) · Local methodology: [docs/VALIDATION.md](docs/VALIDATION.md)

## License and credits

MIT — see [LICENSE](LICENSE). Platform setup and reporting conventions follow [Chainguard Docs](https://www.chainguard.dev/docs/chainguard/checks/configuration) and [Erika Heidi's checks-examples](https://github.com/erikaheidi/checks-examples). The routing model follows [FastAPI's path-order rules](https://fastapi.tiangolo.com/tutorial/path-params/#order-matters) and [Starlette's routing documentation](https://www.starlette.io/routing/). Tools such as [routecheck](https://github.com/JSLEEKR/routecheck) also check route conflicts; RouteWitness focuses on carrying a concrete request across Git versions — including a literal completely absent from the new tree.
