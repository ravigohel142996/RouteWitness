# Final submission pack · RouteWitness (Checkmate, Track 01)

Copy-ready draft for the hackathon submission form. Prepared pre-event
(December 2026). Before pressing submit, fill the bracketed placeholders and
re-check every link while signed out.

**Official cutoff:** 31 January 2027, 11:59 pm IST.
**Important:** the December 2026 PR below is *practice/rehearsal evidence only*.
The qualifying best-save PR must be opened during the event week
(January 28–31, 2027) with one planted regression, a red run, and a green
recovery on the same PR. See [CHECKMATE.md](CHECKMATE.md).

---

## Form fields (copy-paste)

**Project title**
RouteWitness — Chainguard Check for FastAPI Route Shadowing

**Tagline**
Catches the "200 OK, wrong report" bug that regular tests miss — on every pull request, before merge.

**GitHub repository**
https://github.com/ravigohel142996/RouteWitness

**Problem**
A dashboard calls `GET /reports/latest`. A pull request renames that endpoint
to `/reports/current`, or a developer reorders handlers so a dynamic archive
route (`/reports/{slug}`) is registered before the literal live route. The old
URL now matches the archive handler, whose dataset contains an old report
named "latest". The response is still HTTP 200 — with September's report
instead of the live December one. Tests that only assert status codes stay
green, so the regression silently ships.

**Solution**
RouteWitness is a custom Chainguard presubmit check
(`.chainguard/ci/routewitness.yaml`, runs `git` + `python-3.13`) that carries
literal requests from the Git base tree into the proposed merge tree and
verifies each one still reaches its original handler. It is a purely static
AST model: it never imports or executes application code and needs no pip
dependencies, network access, tokens or caches.

- **RW001** — a previously reachable literal disappears and a dynamic route
  now accepts the same method and path.
- **RW002** — a literal route sits behind an earlier matching dynamic route.

Findings appear as precise PR annotations (request, winning handler, file,
line and a concrete fix) and a short Markdown summary. Exit codes: `0` pass,
`1` route regression, `2` missing base / analysis failure.

**How Chainguard Checks is used**
The repository is connected to a Chainguard Starter organization with Checks
turned on and the Chainguard GitHub App installed on the `ravigohel142996`
account. The workflow is validated with `chainctl checks validate .` and
inspectable with `chainctl checks explain .` (presubmit trigger, 2m timeout,
command `python3 -I -B .chainguard/routewitness/check.py --ci`). Every pull
request gets a `presubmit / routewitness / dispatch` run before merge.

**Hosted evidence (practice PR #2, December 2026 — rehearsal only)**
- ✅ Green baseline (commit `2f28ca2`): https://github.com/ravigohel142996/RouteWitness/runs/162715970681
- ❌ Red RW002 failure (commit `89dc99d`, annotation `demo/api.py:17`):
  https://github.com/ravigohel142996/RouteWitness/runs/162716549524
- ✅ Green recovery (commit `78728d4`, check code unchanged):
  https://github.com/ravigohel142996/RouteWitness/runs/162716985807

**Local verification**
- 27 unit tests pass (`python -m unittest discover -s tests -v`)
- Rehearsal replay: red RW001 fails, green passes with the identical check tree
- Oracle: 480 Starlette routing comparisons passed (Starlette 1.6.0)
- Live probe: base December → red September (HTTP 200) → green December

**Run locally**
```sh
python tools/replay.py
python -m unittest discover -s tests -v
python tools/probe.py        # optional demo environment, see README
```

**Tech stack**
Python, FastAPI/Starlette (demo only — the check itself is stdlib-only),
Chainguard Checks, GitHub.

**Honest scope & limits**
Direct top-level FastAPI/APIRouter registrations in changed Python files;
whole-segment converters plus terminal `{rest:path}`. It is a static dispatch
model: it cannot judge response bodies or business intent, and patterns such
as factories, indirect registrations and `include_router` compositions get
coverage notes rather than guesses. The demo data is fictional and every
planted regression is disclosed in its PR. License: MIT.

**Event-week additions (fill in during Jan 28–31)**
- [ ] New functionality built during the event: _[describe, e.g. multi-file
      imported-router resolution with parent/child ordering]_
- [ ] Best-save PR (event week, planted regression disclosed):
  _[PR link]_ — red run: _[link]_ — green recovery: _[link]_
- [ ] Demo video (≤ 3 minutes): _[link]_
- [ ] Firsthand Chainguard feedback: one thing that worked, one friction
      point, one concrete improvement: _[text]_

---

## Pre-submit checklist

- [x] Public repository with the check, README, MIT license and setup instructions
- [x] Hosted Chainguard activation complete (org linked, GitHub App installed, Checks ON)
- [x] `chainctl checks validate .` / `explain` pass; hosted presubmit verified green→red→green (practice)
- [ ] Event-week commits and new functionality listed separately from starter work
- [ ] Event-week best-save PR: planted regression disclosed, red + green on the same PR, check code unchanged between them
- [ ] Demo video ≤ 3 minutes, no secrets or personal data on screen
- [ ] All links verified while signed out
