# RouteWitness

**200 OK. Wrong report.** This Chainguard Check catches FastAPI route changes that silently send a familiar URL to a different handler.

A dashboard calls `GET /reports/latest`. A pull request renames the endpoint to `/reports/current`. The old URL now matches `/reports/{slug}`. In our small example, the archive has an old report named "latest". A test that checks only HTTP status stays green.

| Local FastAPI run | First matching handler | Response | Check |
| --- | --- | --- | --- |
| Base | `latest_report` | 200 · December | Pass |
| After rename | `archived_report` | 200 · September | Fail at `api.py:13` |
| With alias | `latest_report` | 200 · December | Pass |

**Status** · Pre-event prototype for Checkmate, Track 01. The example is deliberately planted in fictional data. Local rehearsal and hosted Chainguard validation are complete (December 2026 practice PR: green baseline → RW002 failure → green recovery). The event-week best-save PR and final submission are pending for January 28–31, 2027 — see [docs/SUBMISSION.md](docs/SUBMISSION.md).

## Reproduce in under a minute

From the extracted RouteWitness directory, with Git and Python 3.11+ on PATH, run the following. Use `python3` in place of `python` if needed.

```sh
python tools/replay.py
python -m unittest discover -s tests -v
```

The rehearsal creates an isolated temporary Git repo, copies only the Check and a sample API, then checks three commits. The middle run must fail with RW001. The last must pass with the identical Check tree. The script does not touch your working tree, connect to a remote or require a GitHub account.

To also see the **actual response bodies**, use an optional virtual environment. Installing the demo dependencies requires a package registry. The Check itself has no pip dependencies.

```sh
python -m venv .venv
# macOS / Linux
.venv/bin/python -m pip install -r demo/requirements.txt
.venv/bin/python tools/replay.py --live
.venv/bin/python tools/oracle.py
```

On Windows replace `.venv/bin/python` with `.venv\Scripts\python.exe`. Only use live mode with the trusted sample in this kit. It executes demo/api.py locally. The static Check never imports application code.

## Add to another repository

For a project new to Checks, **copy the entire hidden .chainguard folder** to the other repository's root. No tokens, project paths or configuration edits are required. If you use Git Bash, Linux or macOS, run this in the kit and replace the target path.

```sh
cp -R .chainguard /path/to/other-repo/
cd /path/to/other-repo
chainctl checks validate .
chainctl checks explain .
```

- New to Chainguard? First connect that repository with `chainctl develop init`. Review any files it creates. [Official setup guide](https://www.wemakedevs.org/hackathons/checkmate/resources).
- Existing `.chainguard/ci/` layout? Merge the two directories without replacing existing files. The workflow is `.chainguard/ci/routewitness.yaml`. The Python file stays in `.chainguard/routewitness/check.py`.
- Existing `.chainguard/ci.yaml` layout? Keep that file. Put our workflow directly at `.chainguard/routewitness.yaml` instead of under `ci/`. Copy the Python file to the same path as above. Do not mix the two layouts.
- Commit both files and open a PR. Look for **presubmit / routewitness / dispatch** when the Check reports a result. Its default is blocking on findings. For an advisory trial add `advisory: true` under `dispatch` before the trial. Keep the configuration fixed throughout any comparison.
- The workflow asks for Git and Python 3.13. No egress hosts, tokens, external services, caches, model calls or application installation. There is no baseline file to maintain.

## Use the CLI

Run inside a Git repository. The CLI reads committed blobs, even when local files have unsaved or uncommitted changes. Pick a base revision available locally.

```sh
python .chainguard/routewitness/check.py --base HEAD~1
python .chainguard/routewitness/check.py --base main --head HEAD --json
python .chainguard/routewitness/check.py --snapshot
```

The PR workflow compares `CHAINGUARD_BASE_REVISION` against the test merge at `HEAD`. Snapshot mode can find RW002 only. CI refuses to silently fall back to snapshot mode when the base is unavailable.

| Code | Trigger | Fix to review |
| --- | --- | --- |
| RW001 | A previously reachable literal disappears. A dynamic route now accepts the same method and path. | Restore a literal alias before the fallback, or explicitly retire the old URL with an intentional response. |
| RW002 | A new or previously reachable literal sits behind a matching dynamic route. | Register the literal first. Test the matched handler or response body. |

Each finding gives the request, winning handler, source location and repair. Logs include all findings. The first 50 annotations and a short Markdown summary go to Checks. A pre-existing hidden literal does not block unrelated work.

**Exit status** · 0 for no finding, no relevant input, or partial coverage without findings. A partial result includes warnings. 1 for a route regression. 2 for a missing required base or an analysis failure. No clean result establishes that a whole service is correct.

## Scope and limits

- Direct top-level FastAPI and APIRouter assignments, simple constructor aliases, literal router prefixes, method decorators, literal `api_route` methods, and direct `add_api_route` calls with named endpoints. Each table is identified by source path and variable name, in declaration order.
- Supports whole-segment string, integer, float and UUID converters, plus terminal `{rest:path}`. A Python parameter annotation such as `id: int` alone does not constrain route matching. A path converter such as `{id:int}` does.
- This is a static dispatch model. It cannot determine the returned status, body, business intent or effects of middleware. Only the optional live fixture measures responses. Planned migrations can legitimately trigger a finding.
- It checks changed and newly added Python files. A deleted file, file move, router rename, duplicate static route, intentionally missing 404, or changed response implementation is outside the comparison. No inter-module import resolution yet. Child routers are analyzed on their own, without parent prefixes or sibling order.
- Factories, indirect registrations, aliases of router objects, plugin behavior, generated endpoints and custom dispatch can be missed. Known compositions such as `include_router` skip the affected parent with a coverage note. Detected computed paths, unsupported mixed segments and conditionals can skip a table. Some unrecognized patterns may be invisible.
- Git symlinks and the Check's own directory are excluded. Files over 2 MiB and tables over 1,500 entries get a coverage note. An input over 96 MiB of unique compared Python blobs fails analysis. UTF-8 Python source is expected. This is a review aid alongside integration tests.

## Evidence and next steps

- [Local validation and reproduction](docs/VALIDATION.md)
- [Final submission pack (form-ready draft + checklist)](docs/SUBMISSION.md)
- [Checkmate plan, demo script and submission checklist](docs/CHECKMATE.md)
- [MIT license](LICENSE)

The pre-event build was developed with coding-agent assistance. Review the code and explain each decision before presenting it. Credit for platform setup, configuration and reporting conventions goes to [Chainguard Docs](https://www.chainguard.dev/docs/chainguard/checks/configuration) and [Erika Heidi's examples](https://github.com/erikaheidi/checks-examples). The routing model follows [FastAPI's order rules](https://fastapi.tiangolo.com/tutorial/path-params/#order-matters) and [Starlette's routing documentation](https://www.starlette.io/routing/). Other tools such as [routecheck](https://github.com/JSLEEKR/routecheck) also check for route conflicts. The focus here is a concrete request carried across Git versions, including an old literal completely absent from the new tree.
