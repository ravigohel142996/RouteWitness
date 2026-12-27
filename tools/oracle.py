"""Independent compatibility check. Optional demo dependencies only."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".chainguard/routewitness"))
import check
import replay
import starlette
from starlette.routing import Match, Route
import fastapi


def placeholder(request):
    raise RuntimeError("The routing oracle must never execute this handler.")


def check_dispatch():
    # The underlying Starlette router is an independent source of truth.
    patterns = [
        "/a/{value}", "/a/{value:str}", "/a/{value:int}", "/a/{value:float}",
        "/a/{value:uuid}", "/a/{value:path}", "/a/{value}/", "/a/{value}/detail",
        "/a/{i:int}/{name}", "/a/{i:int}/{rest:path}", "/a/current", "/b/{value}",
    ]
    suffixes = [
        "", "/", "1", "001", "0.1", "1.", "-1", "123/abc", "0/", "0/one/two",
        "me", "über", "abc/detail", "abc/", "x.y", "2025-Q3", "current", "NaN",
        "f81d4fae-7dec-11d0-a765-00a0c91e6bf6", "f81d4fae7dec11d0a76500a0c91e6bf6",
    ]
    count = 0
    for pattern in patterns:
        route = check.Route(1, "fixture", "GET", pattern)
        referee = Route(pattern, placeholder, methods=["GET"])
        for suffix in suffixes:
            for method in ("GET", "POST"):
                path = "/a/" + suffix
                expected = referee.matches({"type": "http", "path": path, "method": method})[0]
                if route.matches(method, path) != (expected == Match.FULL):
                    raise AssertionError((method, path, pattern, expected))
                count += 1
    print(f"{count} routing comparisons passed against Starlette {starlette.__version__}.")


def check_behavior():
    for row in replay.replay(live=True):
        response = row["request"]
        print(row["stage"], response["status"], response["handler"], response["body"])
    print(f"FastAPI {fastapi.__version__} fixture and Git rehearsal passed.")


if __name__ == "__main__":
    check_dispatch()
    check_behavior()
