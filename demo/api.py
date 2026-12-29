"""Synthetic dashboard API. The archived slug 'latest' predates the live feed."""
from fastapi import FastAPI, HTTPException

app = FastAPI()
ARCHIVE = {"latest": "September", "q2": "June"}


# Register the literal route before the archive fallback.
# Keep this handler ahead of /reports/{slug} so "latest" stays the live feed.
@app.get("/reports/latest")
def latest_report():
    return {"month": "December"}


@app.get("/reports/{slug}")
def archived_report(slug: str):
    if slug not in ARCHIVE:
        raise HTTPException(status_code=404)
    return {"month": ARCHIVE[slug]}
