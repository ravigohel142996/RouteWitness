"""RouteWitness. Model literal HTTP requests against two Git trees, offline."""

import argparse
import ast
from dataclasses import asdict, dataclass
import io
import json
import os
import re
import subprocess
import sys
from typing import NamedTuple

VERBS = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
CONVERTERS = {
    "str": re.compile(r"[^/]+"),
    "int": re.compile(r"[0-9]+"),
    "float": re.compile(r"[0-9]+(?:\.[0-9]+)?"),
    "uuid": re.compile(r"[0-9a-fA-F]{8}(?:-?[0-9a-fA-F]{4}){3}-?[0-9a-fA-F]{12}"),
}
PARAM = re.compile(r"\{[a-zA-Z_][a-zA-Z0-9_]*(?::([a-zA-Z_][a-zA-Z0-9_]*))?\}")
MAX_SOURCE = 2 * 1024 * 1024
MAX_TOTAL = 96 * 1024 * 1024
MAX_ROUTES = 1500
MISSING = object()


class CheckFailure(Exception):
    """Infrastructure failure. A failed analysis cannot count as a pass."""


@dataclass(frozen=True)
class Route:
    line: int
    name: str
    method: str
    path: str

    @property
    def dynamic(self):
        return "{" in self.path

    def matches(self, method, path):
        """Segment matching only. Never turn arbitrary repository text into regex."""
        if self.method != method:
            return False
        if not self.dynamic:
            return self.path == path
        parts = path.split("/")
        for index, part in enumerate(self.path.split("/")):
            if index >= len(parts):
                return False
            if "{" not in part:
                if part != parts[index]:
                    return False
                continue
            token = PARAM.fullmatch(part)
            kind = token.group(1) or "str"
            if kind == "path":  # Supported only in final position.
                return "\n" not in "/".join(parts[index:])
            if not CONVERTERS[kind].fullmatch(parts[index]):
                return False
        return len(parts) == index + 1


def supported(path):
    if (not isinstance(path, str) or not path.startswith("/") or len(path) > 512
            or any(c in path for c in "?#%\r\n\t") or not path.isprintable()):
        return False
    parts = path.split("/")
    for i, part in enumerate(parts):
        if "{" not in part and "}" not in part:
            continue
        token = PARAM.fullmatch(part)
        if not token:
            return False
        kind = token.group(1) or "str"
        if kind == "path" and i == len(parts) - 1:
            continue
        if kind not in CONVERTERS:
            return False
    return True


@dataclass(frozen=True)
class Finding:
    rule: str
    file: str
    router: str
    method: str
    path: str
    previous: Route | None
    literal: Route | None
    winner: Route
    fix: str

    @property
    def line(self):
        return (self.literal or self.winner).line

    def message(self):
        winner = f"{self.winner.name} ({self.winner.path}, line {self.winner.line})"
        request = f"{self.method} {self.path}"
        if self.literal:
            return (f"{request} matches {winner} before reaching "
                    f"{self.literal.name} (line {self.literal.line}). {self.fix}")
        return (f"{request} used to reach {self.previous.name} (base line "
                f"{self.previous.line}). It now matches {winner}. {self.fix}")


def compare(filename, router, old, new):
    """A concrete witness is a literal from either version of this router."""
    requests = {(r.method, r.path) for r in old + new if not r.dynamic}
    for method, path in sorted(requests):
        winner = next((r for r in new if r.matches(method, path)), None)
        if winner is None or not winner.dynamic:
            continue
        before = next((r for r in old if r.matches(method, path)), None)
        literal = next((r for r in new if r.method == method and r.path == path), None)
        existed = any(r.method == method and r.path == path for r in old)
        if literal:
            if existed and before.dynamic:  # Already hidden in the base.
                continue
            rule = "RW002"
            fix = (f"Register {literal.name} before {winner.name} on {router}. "
                   "Test the response body on this URL.")
        elif before and not before.dynamic:
            rule = "RW001"
            fix = (f"Restore the literal {method} {path} before {winner.name} "
                   "as a compatibility alias or an explicit retirement response.")
        else:
            continue
        yield Finding(rule, filename, router, method, path, before, literal, winner, fix)


def arg(call, key, pos=None, default=MISSING):
    for kw in call.keywords:
        if kw.arg == key:
            return kw.value
    if pos is not None and pos < len(call.args):
        return call.args[pos]
    return default


def string(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def methods(call, op):
    if op in VERBS:
        return [op.upper()]
    values = arg(call, "methods")
    if values is MISSING or (isinstance(values, ast.Constant) and values.value is None):
        return ["GET"]
    if not isinstance(values, (ast.List, ast.Set, ast.Tuple)) or not values.elts:
        return []
    names = [string(elt) for elt in values.elts]
    if any(not s or s.lower() not in VERBS for s in names):
        return []
    return sorted({s.upper() for s in names})


class Model:
    """Collect direct, module-level declarations for one source file."""

    def __init__(self):
        self.modules = set()
        self.constructors = {}
        self.prefix = {}
        self.routes = {}
        self.unknown = set()
        self.builtins = {}
        self.notes = set()

    def skip(self, key, line, reason):
        self.unknown.add(key)
        self.notes.add((line, f"Skipped {key} ({reason})"))

    def bind(self, name, value, line):
        if name in self.routes:
            self.skip(name, line, "router reassigned")
        kind = None
        if isinstance(value, ast.Call):
            fn = value.func
            if isinstance(fn, ast.Name):
                kind = self.constructors.get(fn.id)
            elif (isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name)
                  and fn.value.id in self.modules and fn.attr in ("FastAPI", "APIRouter")):
                kind = fn.attr
        self.constructors.pop(name, None)
        self.modules.discard(name)
        if not kind:
            return
        self.routes.setdefault(name, [])
        prefix = string(arg(value, "prefix", default=ast.Constant(value="")))
        if (any(kw.arg in (None, "routes", "route_class") for kw in value.keywords)
                or prefix is None or (prefix and (not prefix.startswith("/") or prefix.endswith("/")))):
            self.skip(name, line, "custom construction or computed prefix")
            return
        self.prefix[name] = prefix if kind == "APIRouter" else ""
        if kind == "FastAPI":
            defaults = {"openapi_url": "/openapi.json", "docs_url": "/docs",
                        "redoc_url": "/redoc", "swagger_ui_oauth2_redirect_url": "/docs/oauth2-redirect"}
            self.builtins[name] = set()
            for kw, default in defaults.items():
                setting = arg(value, kw, default=ast.Constant(value=default))
                if not isinstance(setting, ast.Constant):
                    self.skip(name, line, "computed built-in path")
                    return
                if string(setting):
                    self.builtins[name].add(string(setting))

    def register(self, call, handler=None):
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
            return
        fn = call.func
        if not isinstance(fn.value, ast.Name):
            return
        key, op = fn.value.id, fn.attr
        if key not in self.routes or key in self.unknown:
            return
        if op in {"include_router", "mount", "add_route", "route", "host"}:
            self.skip(key, call.lineno, "composed routing")
            return
        if op not in VERBS | {"api_route", "add_api_route"}:
            return
        if op == "add_api_route":
            endpoint = arg(call, "endpoint", 1)
            handler = endpoint.id if isinstance(endpoint, ast.Name) else None
        path = string(arg(call, "path", 0))
        verbs = methods(call, op)
        if (not handler or path is None or not verbs or any(kw.arg is None for kw in call.keywords)
                or not supported(self.prefix[key] + path)):
            self.skip(key, call.lineno, "unsupported path, handler or method")
            return
        for method in verbs:
            self.routes[key].append(Route(call.lineno, handler, method, self.prefix[key] + path))
        if len(self.routes[key]) > MAX_ROUTES:
            self.skip(key, call.lineno, "route budget exceeded")

    def read(self, body):
        for node in body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "fastapi":
                        self.modules.add(alias.asname or "fastapi")
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                if node.module in ("fastapi", "fastapi.routing", "fastapi.applications"):
                    for alias in node.names:
                        if alias.name in ("FastAPI", "APIRouter"):
                            self.constructors[alias.asname or alias.name] = alias.name
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if isinstance(target, ast.Name):
                        self.bind(target.id, node.value, node.lineno)
                        if len(targets) > 1 and target.id in self.routes:
                            self.skip(target.id, node.lineno, "shared app aliases")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # Decorators are applied from the innermost one out.
                for dec in reversed(node.decorator_list):
                    self.register(dec, node.name)
            elif isinstance(node, ast.Expr):
                self.register(node.value)
            elif isinstance(node, (ast.If, ast.For, ast.With, ast.Try, ast.TryStar, ast.While, ast.Match)):
                for item in ast.walk(node):
                    if (isinstance(item, ast.Attribute) and isinstance(item.value, ast.Name)
                            and item.value.id in self.routes
                            and item.attr in VERBS | {"add_api_route", "api_route", "include_router", "mount"}):
                        self.skip(item.value.id, item.lineno, "conditional registration")
        return self


def model(data):
    m = Model()
    if b"fastapi" not in data:
        return m
    try:
        tree = ast.parse(data.decode("utf-8-sig"))
    except (ValueError, SyntaxError, RecursionError) as exc:
        m.notes.add((max(getattr(exc, "lineno", 1) or 1, 1), "Unparsed Python source"))
        return m
    return m.read(tree.body)


class Blob(NamedTuple):
    oid: str
    size: int


def git(*args, data=None):
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(["git", "--no-replace-objects", *args], input=data,
                            capture_output=True, timeout=40, env=env)
    if result.returncode:
        raise CheckFailure(f"git {args[0]} failed. Run inside a Git repository with both commits available.")
    return result.stdout


def tree(ref):
    rev = git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").strip().decode("ascii")
    blobs = {}
    for rec in git("ls-tree", "-rlz", "--full-tree", rev).split(b"\0"):
        if not rec:
            continue
        meta, raw = rec.split(b"\t", 1)
        mode, kind, oid, size = meta.split()
        if (kind != b"blob" or mode not in {b"100644", b"100755"}
                or not raw.endswith(b".py") or raw.startswith(b".chainguard/")):
            continue
        blobs[os.fsdecode(raw)] = Blob(oid.decode("ascii"), int(size))
    return rev, blobs


def read_blobs(objects):
    if not objects:
        return {}
    request = "".join(oid + "\n" for oid in objects).encode("ascii")
    stream = io.BytesIO(git("cat-file", "--batch", data=request))
    blobs = {}
    for oid, size in objects.items():
        header = stream.readline().split()
        if header != [oid.encode(), b"blob", str(size).encode()]:
            raise CheckFailure("Unexpected Git blob metadata.")
        data = stream.read(size)
        if len(data) != size or stream.read(1) != b"\n":
            raise CheckFailure("Git returned incomplete source.")
        blobs[oid] = data
    return blobs


def scan(base, head):
    old_rev, old = tree(base) if base else (None, {})
    new_rev, new = tree(head)
    notes, findings, objects, paths = [], [], {}, []
    for file, blob in sorted(new.items()):
        prior = old.get(file)
        if blob == prior:
            continue
        if blob.size > MAX_SOURCE or (prior and prior.size > MAX_SOURCE):
            notes.append((file, 1, "Skipped file larger than 2 MiB"))
            continue
        objects[blob.oid] = blob.size
        if prior:
            objects[prior.oid] = prior.size
        paths.append(file)
    if sum(objects.values()) > MAX_TOTAL:
        raise CheckFailure("Changed Python source exceeds the 96 MiB comparison budget.")
    blobs = read_blobs(objects)
    checked = 0
    for file in paths:
        prior = model(blobs[old[file].oid]) if file in old else Model()
        current = model(blobs[new[file].oid])
        for label, view in (("base", prior), ("head", current)):
            for line, note in sorted(view.notes):
                notes.append((file, line if label == "head" else 1, f"{label} line {line} - {note}"))
        for name, routes in sorted(current.routes.items()):
            if name in current.unknown or name in prior.unknown or not routes:
                continue
            checked += 1
            reserved = prior.builtins.get(name, set()) | current.builtins.get(name, set())
            for hit in compare(file, name, prior.routes.get(name, []), routes):
                # Framework-generated GET handlers run before user declarations.
                if hit.method != "GET" or hit.path not in reserved:
                    findings.append(hit)
    status = "failed" if findings else "partial" if notes else "passed" if checked else "skipped"
    return {
        "status": status, "base": old_rev, "head": new_rev, "files": len(paths),
        "routers": checked, "notes": notes, "findings": findings,
    }


def safe(value):
    """Keep each datum on one output line, including unusual Git filenames."""
    return ascii(value)[1:-1].replace("\x60", r"\x60").replace("::", r":\x3a")


def annotate(level, file, line, title, text):
    # GitHub workflow command data and property escaping.
    path = file.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    path = path.replace(",", "%2C").replace(":", "%3A")
    if not path.isprintable():
        path = safe(path)
        print(f"  {path}:{line} {safe(text)}")
        return
    data = safe(text).replace("%", "%25")
    print(f"::{level} file={path},line={line},title={title}::{data}")


def render(report):
    hits, notes = report["findings"], report["notes"]
    mode = "base vs test tree" if report["base"] else "snapshot only"
    for item in hits:
        print(f"  {item.rule} {safe(item.file)}:{item.line} {safe(item.message())}")
    for file, line, message in notes:
        print(f"  Coverage {safe(file)}:{line} {safe(message)}")
    for item in hits[:50]:
        annotate("error", item.file, item.line, "RouteWitness " + item.rule, item.message())
    for file, line, note in notes[:max(0, 50 - len(hits))]:
        annotate("warning", file, line, "RouteWitness coverage", note)
    print("::sandbox-summary::")
    print(f"### RouteWitness / {report['status'].upper()} / {mode}\n")
    print(f"{report['files']} Python file(s) scanned · {report['routers']} route table(s) checked "
          f"· {len(hits)} finding(s) · {len(notes)} coverage note(s).")
    if report["status"] == "skipped":
        print("\nNo relevant changed FastAPI routes.")
    if notes:
        print("\nCoverage is incomplete. See the log for skipped declarations.")
    for item in hits[:8]:
        print(f"\n- **{item.rule}** \x60{safe(item.file)}:{item.line}\x60 "
              f"\x60{safe(item.message())}\x60")
    if len(hits) > 8 or len(notes) + len(hits) > 50:
        print("\nFull results are in the log. At most 50 annotations are emitted.")
    print("::end-sandbox-summary::")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--base", help="Git revision to compare against")
    group.add_argument("--snapshot", action="store_true", help="only find hidden literals")
    group.add_argument("--ci", action="store_true", help="require the Chainguard base commit")
    parser.add_argument("--head", default="HEAD", help="test revision (defaults to HEAD)")
    parser.add_argument("--json", action="store_true", help="emit machine-readable evidence")
    args = parser.parse_args()
    base = None if args.snapshot else args.base or os.environ.get("CHAINGUARD_BASE_REVISION")
    try:
        if args.ci and not base:
            raise CheckFailure("CHAINGUARD_BASE_REVISION is missing. A presubmit needs its base.")
        report = scan(base, args.head)
    except (CheckFailure, OSError, subprocess.TimeoutExpired) as exc:
        error = str(exc) if isinstance(exc, CheckFailure) else "Git unavailable or timed out."
        if args.json:
            print(json.dumps({"status": "error", "error": error}))
        else:
            print("RouteWitness analysis failed. " + error, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, default=asdict, indent=2, sort_keys=True))
    else:
        render(report)
    return int(bool(report["findings"]))


if __name__ == "__main__":
    sys.exit(main())
