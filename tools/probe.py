"""Show what the trusted demo app currently returns, without starting a server."""
import asyncio
import json
import runpy
from replay import ROOT, URL, request


async def main():
    app = runpy.run_path(str(ROOT / "demo/api.py"))["app"]
    response = await request(app, URL)
    print("GET", URL)
    print("HTTP", response["status"])
    print("Handler", response["handler"])
    print("Response", json.dumps(response["body"]))
    if response["body"] != {"month": "December"}:
        print("Dashboard expected December.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
