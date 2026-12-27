# Checkmate playbook · Track 01

## The most important decision

Give the judges a real problem they can reproduce in another repository. Lead with a dashboard showing the wrong month despite HTTP 200. Then show the exact URL and the line that changed its meaning. Avoid claims about guaranteed wins, security, universal framework coverage or production incidents.

**Before the event** · Keep this version as a transparent starting point. The organizers allow advance preparation and coding agents. They require significant new work during the event for existing projects. Document which changes you actually made during January 28–31. The local rehearsal and preview do not qualify as the event's best save. See the [official rules](https://www.wemakedevs.org/hackathons/checkmate/rules), [scorecard](https://www.wemakedevs.org/hackathons/checkmate) and [schedule](https://www.wemakedevs.org/hackathons/checkmate/schedule).

### Today

1. Run `python tools/replay.py` in the extracted folder. Explain why GET /reports/latest can still match after its decorator vanishes. Try changing the fallback in a scratch example from `{slug}` to `{slug:int}`. "latest" no longer matches that converter.
2. Review the proposed MIT license with your team. When ready to publish, create an empty public GitHub repository you control. Use a clean copy of this folder, with no personal credentials or unrelated files. Initialize a local repository, stage the files and review the staged diff before committing. Ensure the hidden .chainguard folder is included. Use GitHub's displayed instructions to connect and push the repository. Keep this pre-event history intact.
3. From that repository, install the [official CLI](https://www.wemakedevs.org/hackathons/checkmate/resources) and run `chainctl develop init`. Link the intended GitHub account and grant the app access to the intended repository. Check the workflow layout in the README, then run `chainctl checks validate .` and `chainctl checks explain .`. A valid configuration alone does not prove the VM can run it.
4. Open a setup PR that makes an innocuous comment edit to demo/api.py and confirm a passing hosted run. If the platform reports an error, record the exact wording and fix it before staging the demonstration. Check each teammate's registration. Pick one track.
5. Attend the Jan 14 workshop at 11:30 pm IST or the Jan 25 livestream at 9:30 pm IST if useful. Recheck times on the official schedule.

## Significant event-week work

**January 28 · Make route order visible across files.** The current prototype analyzes a single module at a time. Implement a narrow resolver for imported routers, including aliases and a literal prefix. Limit it to project-local Python modules, with no application imports. A decisive test has a parent `app.py` including `archive.router` and `live.router` under `/v1`. The first owns `/reports/{slug}` and the second owns `/reports/latest`. Swapping the two include calls should produce RW002 at the parent and identify both child files. No individual child file has a conflict.

**January 29 · Test the new feature where it could fail.** Read the relevant dependency graph in both commits even when the parent file is unchanged. Test a child-only rename and a parent-only reorder. Verify both with real FastAPI requests. Include negative cases for a distinct prefix, distinct method, import cycle and unresolved dynamic prefix. Emit a precise coverage note instead of guessing. A passing change to unrelated documentation should stay quiet.

**January 30 · Prove reuse and capture the best save.** Merge the working detection feature first. Transplant only .chainguard into a second authorized repository. Record what had to change, even if the answer is nothing. Open a fresh event-week PR in your own public demo repository to plant a regression. Prefer the new multi-file feature if reliable. Use the simpler rehearsal below if necessary and demonstrate your new work separately.

**January 31 · Record and submit.** Aim for 9 pm IST as a personal buffer. The published cutoff is **11:59 pm IST on January 31, 2027**. Verify the repo, red result, green result, PR and demo links while signed out. Update the README with event-week changes and a clear planting disclosure. Give honest feedback based on your hosted runs.

## Rehearse the two-commit save

The repository base must contain the Check and the original demo/api.py. Use one branch and one PR. A green setup PR alone does not demonstrate a save.

1. Start a new branch from the up-to-date default branch. In demo/api.py change only `@app.get("/reports/latest")` to `@app.get("/reports/current")`. If you installed the optional demo environment, run `python tools/probe.py` there. It should return HTTP 200 with September and exit 1. This probe is for the trusted demo only.
2. Commit that change, push, and open the PR. State that the regression is intentional. Wait for the Chainguard **RW001** failure and save its URL. The failing annotation should point at the parameterized archive route. Do not push the fix until this has completed.
3. Keep the new URL and restore the old one on the same handler. Put both decorators above the archive route.

```python
@app.get("/reports/current")
@app.get("/reports/latest")
def latest_report():
    return {"month": "December"}
```

4. Run the probe again. It should return December. Commit only the change to demo/api.py on the same branch. Push and wait for green on that same PR. Confirm that `git diff HEAD~1 HEAD -- .chainguard` is empty and that both results belong to the intended commits. Save the PR and both result URLs. A rerun, configuration error, changed rule or bypass is not a save.

## Demo script · about 105 seconds

Use your own words and show the real browser and terminal. Speak only to results you reproduced.

| Time | Screen and narration |
| --- | --- |
| 0–12 s | Show both responses side by side. “Our dashboard asked for the latest report. It got September instead of December. Both requests returned 200.” |
| 12–28 s | Show the planted rename. “FastAPI checks routes in order. When the exact URL disappeared, the archive accepted 'latest' as a slug.” |
| 28–48 s | Open the red run. “RouteWitness reads the Git base and the proposed merge without starting the app. It carries the old request forward and names the handler that now wins.” Point to the actual annotation and file. |
| 48–65 s | Show the compatibility alias, rerun the real fixture, and open green on the same PR. “We restored the old contract. We kept the new path and left the Check unchanged.” |
| 65–87 s | Show what you added during the event. For the proposed multi-file feature, demonstrate how changing only include order changes the first match. Use actual evidence, or replace this segment with your real feature. |
| 87–105 s | Show the other repo and exactly what you copied. State current limits. “This helps teams reviewing FastAPI changes. The Check uses Git and Python, requests no network access and tells reviewers which request to test.” |

## Before submitting

- Public repo with the Check, README, agreed open-source license and clear installation instructions.
- Actual event-week commits, new functionality and tests listed separately from the starter work.
- One public best-save PR with links to its red and green commits and disclosure of the planted case.
- Public demo lasting no more than three minutes. No secrets, personal data or private repository content on screen.
- Firsthand feedback for Chainguard. Describe one thing that worked, one point of friction and a concrete improvement. Do not invent feedback.
- Explain the design yourself. The checker models dispatch. A 200 or an incorrect body comes from the independent running fixture. A generic 404, dynamic factory or unrelated change can fall outside this Check.
