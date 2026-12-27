"""Black-box Git tests and focused tests of the routing model."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".chainguard/routewitness"))
sys.path.insert(0, str(ROOT / "tools"))
import check as rw
import replay

HEADER = """from fastapi import FastAPI
app = FastAPI()
"""
FALLBACK = '@app.get("/users/{id}")\ndef by_id(id: int): pass\n'
LITERAL = '@app.get("/users/me")\ndef me(): pass\n'


def diff(before, after):
    old, new = rw.model(before.encode()), rw.model(after.encode())
    hits = []
    for name, routes in new.routes.items():
        if name not in old.unknown | new.unknown:
            hits.extend(rw.compare("api.py", name, old.routes.get(name, []), routes))
    return hits


class Cases(unittest.TestCase):
    def test_masked_deletion(self):
        hit, = diff(HEADER + LITERAL + FALLBACK, HEADER + FALLBACK)
        self.assertEqual((hit.rule, hit.previous.name, hit.winner.name), ("RW001", "me", "by_id"))
        self.assertEqual((hit.path, hit.line), ("/users/me", 3))

    def test_new_unreachable_literal(self):
        hit, = diff(HEADER + FALLBACK, HEADER + FALLBACK + LITERAL)
        self.assertEqual((hit.rule, hit.line, hit.winner.line), ("RW002", 5, 3))
        self.assertIn("Register me before by_id", hit.message())

    def test_reordering_caught(self):
        hit, = diff(HEADER + LITERAL + FALLBACK, HEADER + FALLBACK + LITERAL)
        self.assertEqual(hit.rule, "RW002")

    def test_removed_without_replacement_is_outside_scope(self):
        self.assertFalse(diff(HEADER + LITERAL, HEADER))

    def test_preexisting_debt_and_line_shift(self):
        source = HEADER + FALLBACK + LITERAL
        self.assertFalse(diff(source, "\n\n" + source))

    def test_fixed_is_green(self):
        self.assertFalse(diff(HEADER + FALLBACK + LITERAL, HEADER + LITERAL + FALLBACK))

    def test_annotation_is_not_a_path_converter(self):
        hit, = diff("", HEADER + FALLBACK + LITERAL)
        self.assertEqual(hit.winner.name, "by_id")
        self.assertFalse(diff("", HEADER + FALLBACK.replace("{id}", "{id:int}") + LITERAL))

    def test_converters(self):
        for kind, accept, reject in [
            ("str", "abc", "abc/def"), ("int", "024", "-2"), ("float", "0.2", "1."),
            ("uuid", "f81d4fae-7dec-11d0-a765-00a0c91e6bf6", "not-a-uuid"),
            ("path", "a/b/c", None)
        ]:
            route = rw.Route(1, "file", "GET", "/files/{key:" + kind + "}")
            self.assertTrue(route.matches("GET", "/files/" + accept))
            if reject:
                self.assertFalse(route.matches("GET", "/files/" + reject))
            self.assertFalse(route.matches("GET", "/files"))

    def test_trailing_slash(self):
        self.assertFalse(diff("", HEADER + FALLBACK + LITERAL.replace("/me", "/me/")))

    def test_router_and_method_isolation(self):
        self.assertFalse(diff("", HEADER + FALLBACK + LITERAL.replace("app.get", "app.post")))
        self.assertFalse(diff("", HEADER + FALLBACK + "v2 = FastAPI()\n" + LITERAL.replace("app.", "v2.")))

    def test_framework_identity(self):
        self.assertFalse(diff("", "from flask import Flask\napp = Flask(__name__)\n" + FALLBACK + LITERAL))

    def test_decorators_inside_out(self):
        code = HEADER + '@app.get("/users/{id}")\n' + LITERAL
        self.assertFalse(diff("", code))
        self.assertEqual(len(diff("", HEADER + '@app.get("/users/me")\n' + FALLBACK)), 1)

    def test_router_prefix_and_constructor_alias(self):
        header = 'from fastapi import APIRouter as Maker\napp = Maker(prefix="/api/v1")\n'
        hit, = diff("", header + FALLBACK + LITERAL)
        self.assertEqual(hit.path, "/api/v1/users/me")

    def test_add_api_route_and_methods(self):
        api = 'import fastapi as fa\napp: fa.FastAPI = fa.FastAPI()\ndef by_id(): pass\n'
        api += 'app.add_api_route(path="/users/{id}", endpoint=by_id, methods=["POST"])\n'
        api += '@app.api_route("/users/me", methods=["GET", "POST"])\nasync def me(): pass\n'
        hit, = diff("", api)
        self.assertEqual(hit.method, "POST")

    def test_first_winner(self):
        catch = '@app.get("/{rest:path}")\ndef all_files(rest): pass\n'
        hit, = diff("", HEADER + catch + FALLBACK + LITERAL)
        self.assertEqual(hit.winner.name, "all_files")

    def test_unsupported_cases_announce_coverage(self):
        for fragment in ('app.include_router(external)\n', 'app.mount("/a", other)\n',
                         'if flag:\n    app.add_api_route("/x", another)\n',
                         '@app.get(PATH)\ndef dynamic(): pass\n',
                         '@app.get("/{name}.txt")\ndef partial(): pass\n',
                         '@app.get("/{item:custom}")\ndef custom(): pass\n',
                         'app = factory()\n'):
            code = HEADER + FALLBACK + LITERAL + fragment
            with self.subTest(fragment=fragment):
                self.assertTrue(rw.model(code.encode()).notes)
                self.assertFalse(diff("", code))

    def test_syntax_error_is_visible(self):
        self.assertTrue(rw.model(b"import fastapi\nbad syntax").notes)

    def test_literal_regex_punctuation(self):
        self.assertFalse(diff("", HEADER + FALLBACK.replace("users", "user.") + LITERAL))

    def test_output_budget_and_no_extra_annotation(self):
        hit, = diff("", HEADER + FALLBACK + LITERAL)
        out = io.StringIO()
        report = {"findings": [hit] * 60, "status": "failed", "files": 1,
                  "routers": 1, "base": None, "notes": []}
        with redirect_stdout(out):
            rw.render(report)
        self.assertEqual(out.getvalue().count("::error file="), 50)
        out = io.StringIO()
        with redirect_stdout(out):
            rw.annotate("warning", "weird,foo\n::error file=bad.py", 1, "Coverage", "info\n::error x")
        self.assertEqual(len(out.getvalue().splitlines()), 1)
        self.assertIn("%2C", out.getvalue())


class GitIntegration(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.env = replay.local_env()
        self.git("init", "-q")
        shutil.copytree(ROOT / ".chainguard", self.path / ".chainguard",
                        ignore=shutil.ignore_patterns("__pycache__"))

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.path, env=self.env, text=True).strip()

    def commit(self, **files):
        for name, content in files.items():
            (self.path / name).write_text(content, encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "--allow-empty", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def run_check(self, code, *args):
        cmd = [sys.executable, "-I", "-B", str(replay.CHECK), "--json", *args]
        run = subprocess.run(cmd, cwd=self.path, env=self.env, capture_output=True, text=True)
        self.assertEqual(run.returncode, code, run.stdout + run.stderr)
        return json.loads(run.stdout)

    def test_no_python_and_untracked(self):
        base = self.commit()
        self.commit(**{"README.md": "docs"})
        (self.path / "ignored.py").write_text(HEADER + FALLBACK + LITERAL)
        self.assertEqual(self.run_check(0, "--base", base)["status"], "skipped")

    def test_python_but_no_fastapi(self):
        self.commit(**{"calc.py": "x = 12"})
        self.assertEqual(self.run_check(0, "--snapshot")["status"], "skipped")

    def test_real_merge_git_objects_only_no_execution(self):
        filename = "a file.py"
        base = self.commit(**{filename: HEADER + LITERAL + FALLBACK})
        self.git("checkout", "-qb", "feature")
        self.commit(**{filename: HEADER + FALLBACK + '\nopen("executed", "w")\n'})
        self.git("checkout", "-qb", "testmerge", base)
        self.git("merge", "-q", "--no-ff", "-m", "test merge", "feature")
        self.env["CHAINGUARD_BASE_REVISION"] = self.git("rev-parse", "HEAD^1")
        (self.path / filename).write_text("irrelevant working tree")
        report = self.run_check(1, "--ci")
        self.assertEqual(report["findings"][0]["file"], filename)
        self.assertEqual(report["findings"][0]["rule"], "RW001")
        self.assertFalse((self.path / "executed").exists())

    def test_bad_ref_and_missing_base(self):
        self.commit()
        self.assertEqual(self.run_check(2, "--base", "not-a-ref")["status"], "error")
        self.assertEqual(self.run_check(2, "--ci")["status"], "error")

    @unittest.skipIf(os.name == "nt", "symlinks can require elevated rights")
    def test_symlinks_ignored(self):
        (self.path / "link.py").symlink_to("outside.py")
        self.commit()
        self.assertEqual(self.run_check(0, "--snapshot")["files"], 0)

    def test_oversized_source_is_partial(self):
        self.commit(**{"large.py": "a" * (rw.MAX_SOURCE + 10)})
        self.assertEqual(self.run_check(0, "--snapshot")["status"], "partial")

    def test_builtin_docs_not_attributed_to_dynamic_route(self):
        source = HEADER + '@app.get("/{slug}")\ndef item(slug): pass\n@app.get("/docs")\ndef docs(): pass\n'
        self.commit(**{"site.py": source})
        self.assertEqual(self.run_check(0, "--snapshot")["findings"], [])

    def test_second_repo_prefix_and_fix(self):
        header = 'from fastapi import APIRouter\ncatalog = APIRouter(prefix="/shop")\n'
        wildcard = '@catalog.get("/items/{sku}")\ndef item(sku): pass\n'
        exact = '@catalog.get("/items/sale")\ndef sale(): pass\n'
        base = self.commit(**{"store.py": header + wildcard})
        self.commit(**{"store.py": header + wildcard + exact})
        report = self.run_check(1, "--base", base)
        self.assertEqual(report["findings"][0]["path"], "/shop/items/sale")
        self.commit(**{"store.py": header + exact + wildcard})
        self.assertEqual(self.run_check(0, "--base", base)["status"], "passed")


if __name__ == "__main__":
    unittest.main()
