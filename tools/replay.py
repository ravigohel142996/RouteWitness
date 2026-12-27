"""Rehearse in a fresh local Git repository. No remote, credentials or network."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CHECK = Path(".chainguard/routewitness/check.py")
OLD = '@app.get("/reports/latest")'
NEW = '@app.get("/reports/current")'
URL = "/reports/latest"


def versions():
    source = (ROOT / "demo/api.py").read_text(encoding="utf-8")
    if source.count(OLD) != 1 or NEW in source:
        raise RuntimeError("The rehearsal requires the original demo/api.py from the kit.")
    return {
        "base": source,
        "red": source.replace(OLD, NEW),
        "green": source.replace(OLD, NEW + "\n" + OLD),
    }


async def request(app, path):
    """Send a real in-process ASGI request to the synthetic fixture only."""
    events = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        events.append(message)

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
             "method": "GET", "path": path, "raw_path": path.encode(),
             "query_string": b"", "headers": [], "scheme": "http", "root_path": "",
             "server": ("fixture.local", 80), "client": ("127.0.0.1", 5050)}
    await app(scope, receive, send)
    body = b"".join(m["body"] for m in events if m["type"] == "http.response.body")
    return {"status": events[0]["status"], "handler": scope["endpoint"].__name__,
            "body": json.loads(body)}


def local_env():
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_AUTHOR_NAME="Local rehearsal", GIT_AUTHOR_EMAIL="fixture@example.invalid",
               GIT_COMMITTER_NAME="Local rehearsal", GIT_COMMITTER_EMAIL="fixture@example.invalid",
               GIT_TERMINAL_PROMPT="0")
    env.pop("CHAINGUARD_BASE_REVISION", None)
    return env


def replay(live=False):
    data = []
    env = local_env()
    with tempfile.TemporaryDirectory(prefix="routewitness-") as tmp:
        dst = Path(tmp)
        shutil.copytree(ROOT / ".chainguard", dst / ".chainguard",
                        ignore=shutil.ignore_patterns("__pycache__"))

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=dst, env=env, text=True).strip()

        git("init", "-q")
        for stage, source in versions().items():
            (dst / "api.py").write_bytes(source.encode())
            git("add", ".")
            git("commit", "-qm", stage)
            if stage == "base":
                env["CHAINGUARD_BASE_REVISION"] = git("rev-parse", "HEAD")
                check_tree = git("rev-parse", "HEAD:.chainguard")
            if git("rev-parse", "HEAD:.chainguard") != check_tree:
                raise RuntimeError("The Check changed during the rehearsal.")
            cmd = [sys.executable, "-I", "-B", str(CHECK), "--ci"]
            if stage == "base":
                cmd[-1] = "--snapshot"
            run = subprocess.run(cmd, cwd=dst, env=env, capture_output=True, text=True)
            expected = int(stage == "red")
            if run.returncode != expected:
                raise RuntimeError(f"Unexpected result for {stage}\n{run.stdout}{run.stderr}")
            item = {"stage": stage, "source": source, "exit": run.returncode, "log": run.stdout,
                    "check_tree": check_tree, "revision": git("rev-parse", "HEAD")}
            if live:
                # Only these three trusted, local fixture strings are executed.
                scope = {"__name__": "local_fixture"}
                exec(compile(source, "demo/api.py", "exec"), scope)
                item["request"] = asyncio.run(request(scope["app"], URL))
                if stage != "base":
                    item["current"] = asyncio.run(request(scope["app"], "/reports/current"))
                    if item["current"]["body"] != {"month": "December"}:
                        raise RuntimeError("New URL stopped working.")
                expected_body = {"month": "September" if stage == "red" else "December"}
                if item["request"]["status"] != 200 or item["request"]["body"] != expected_body:
                    raise RuntimeError("Fixture did not reproduce the reported behavior.")
            data.append(item)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="also run the trusted FastAPI fixture")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    results = replay(args.live)
    if args.json:
        print(json.dumps(results, indent=2))
        return
    print("LOCAL REHEARSAL / temporary Git history / no hosted runs")
    for row in results:
        print(f"\n{row['stage'].upper()}  {row['revision'][:8]}  exit {row['exit']}")
        if args.live:
            reply = row["request"]
            print(f"GET {URL} -> {reply['status']}  {reply['handler']}  {reply['body']}")
        # Indent CI commands so running the rehearsal cannot emit live annotations.
        for line in row["log"].splitlines():
            print("  " + line)
    print("\nPASS  Same Check throughout. Red failed as intended. Green passed.")
    if not args.live:
        print("Static replay only. Add --live with the optional demo dependencies for real responses.")


if __name__ == "__main__":
    main()
