"""Tests of scripts/checks.py: which commands are checks, where they ran, and what a good one settles."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills/review/scripts"))
import checks  # noqa: E402


class Checks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.here, self.shop = (os.path.join(os.path.realpath(self.tmp.name), x) for x in ("here", "shop"))
        for x in (self.here, self.shop):
            os.makedirs(os.path.join(x, "tests"))

    def root(self, path):
        path = os.path.realpath(path)
        return next((x for x in (self.here, self.shop) if path == x or path.startswith(x + os.sep)), "")

    def found(self, command):
        return checks.found(command, self.here, self.root)

    def labels(self, command):
        return [x["label"] for x in self.found(command)]

    def state(self, *runs, since=0, printed=""):
        """runs: (command, good), one a second."""
        rows = [{"checks": [dict(x, good=good and checks.verdict(good, printed, c, x)) for x in self.found(c)], "good": good, "when": n + 1} for n, (c, good) in enumerate(runs)]
        return {k: checks.labels(x) for k, x in checks.state(rows, self.here, lambda run: run["when"] >= since).items()}

    def test_what_is_a_check(self):
        for command, labels in (("pytest -q", ["pytest"]), ("python3 -m pytest tests/test_a.py", ["pytest tests/test_a.py"]), ("npx jest", ["jest"]), ("npm test", ["npm test"]), ("npm run test:unit", ["npm run test:unit"]), ("yarn lint", ["yarn lint"]),
                                ("uv run pytest", ["pytest"]), ("timeout 60 cargo test", ["cargo test"]), ("make lint test", ["make lint", "make test"]), ("ruff check . && mypy src", ["ruff check", "mypy src"]), ("./gradlew test", ["gradlew test"]),
                                ("go vet ./...", ["go vet"]), ("CI=1 TOKEN=geheim pytest", ["pytest"]), ("bash -lc 'cd x && pytest'", ["pytest"]), ("python3 /x/watchdawg.py run 'pytest -q'", ["pytest"]), ("watchdawg run 'npm test'", ["npm test"]),
                                ("python3 tests/run_tests.py", ["run_tests.py"]), ("python3 tests/test_a.py", ["test_a.py"]), ("sh tests/all.sh", ["all.sh"]), ("./tests/all.sh", ["all.sh"]), ("./run-tests.sh", ["run-tests.sh"]), ("pnpm exec vitest run", ["vitest"]), ("pytest 2>&1 | tail -5", ["pytest"]), ("bundle exec rspec", ["rspec"]),
                                ("python3 manage.py test", ["manage.py test"]), ("node --test", ["node --test"]), ("bin/rails test", ["rails test"]), ("php artisan test", ["artisan test"]), ("coverage run -m pytest", ["pytest"]), ("yarn workspace app test", ["yarn test"]), ("npm t", ["npm test"]),
                                ("docker compose exec app pytest", ["pytest"]), ("uv run --with x pytest", ["pytest"]), ("for x in a b; do pytest; done", ["pytest"]), ("npx vitest run", ["vitest"]), ("pytest --ignore=tests/slow", ["pytest --ignore"]), ("pytest --token=geheim", ["pytest --token"]), ("ls # don't\npytest", ["pytest"])):
            self.assertEqual(self.labels(command), labels, command)

    def test_what_is_none(self):
        for command in ("python3 scripts/make_test_data.py", "python3 test-data/gen.py", "cd tests && python3 gen.py", "cat > n.md <<EOF\nrun pytest\nEOF\npython3 gen.py", "python3 -c 'print(1)'", "npm ci", "npm install jest", "pip install pytest", "grep -rn pytest docs",
                        "echo pytest", "pytest --version", "pytest --collect-only", "git commit -m 'npm test'", "ruff format .", "python3 /x/watchdawg.py scope", "ls tests", "cat tests/test_a.py", "npm run dev", "pytest 'unclosed", "python3 scripts/make_tests.py", "git commit -m 'Fix pay\npytest\n'"):
            self.assertEqual(self.labels(command), [], command)

    def test_where_it_ran(self):
        deep = os.path.join(self.here, *["a-long-name-of-a-folder"] * 12)
        os.makedirs(deep)
        for command, root in (("pytest", self.here), ("cd ../shop && pytest", self.shop), ("(cd ../shop && ls); pytest", self.here), ("pytest; cd /", self.here), ("pytest ../shop/tests", self.shop), ("make -C ../shop test", self.shop), ("npm --prefix ../shop test", self.shop),
                              ("npm --prefix=../shop test", self.shop), (f"cd '{deep}' && pytest", self.here), ("cd ../shop\npytest", self.shop), ("pytest tests", self.here), ("pushd ../shop; pytest", self.shop), ("pushd ../shop; popd; pytest", self.here), ("cd ../shop && ls && cd - && pytest", self.here)):
            self.assertEqual([x["root"] for x in self.found(command)], [root], command)

    def test_what_a_good_run_settles(self):
        for bad, good, settled in (("pytest", "pytest -q", True), ("pytest", "pytest tests/test_other.py", False), ("pytest tests/test_a.py", "pytest", True), ("pytest tests/test_a.py::test_x", "pytest tests/test_a.py", True), ("pytest tests/test_a.py", "pytest tests/test_a.py::test_x", False),
                                   ("pytest tests/test_a.py", "pytest tests", True), ("pytest tests/test_a.py", "pytest tests/test_b.py", False), ("pytest", "pytest -k pay", False), ("pytest", "pytest --lf", False), ("pytest", "pytest -n 4", True), ("pytest", "python3 -c 'print(1)'", False),
                                   ("npm test", "npx jest", True), ("npm test", "npx jest pay", False), ("npm test", "npm run lint", False), ("pytest", "npm test", False), ("cd tests && pytest", "cd tests && ruff check .", False), ("npm run test:unit", "npm test", True), ("npm test", "npm run test:unit", False),
                                   ("python3 -m unittest tests.test_a", "python3 -m unittest", True), ("cd tests && npm test", "npm test", False), ("npm test", "cd tests && npm test", False), ("cd tests && pytest", "pytest", True), ("pytest", "pytest --ignore=test_pay.py", False), ("pytest", "pytest --deselect=x", False),
                                   ("npm test", "npm test -w other", False), ("npm test", "npm test --workspace=other", False), ("cargo test", "cargo test --lib", False), ("cargo test", "cargo test -p other", False), ("go test ./...", "go test -short ./...", False), ("pytest tests/test_a.py", "pytest --ignore tests", False),
                                   ("npm test", "npm run e2e", False), ("npm test", "npm run check", False), ("npm run e2e", "npm test", False), ("make test", "make verify", False), ("python3 tests/test_a.py", "pytest", True), ("sh tests/all.sh", "./tests/all.sh", True), ("cd tests && pytest test_a.py", "pytest tests/test_a.py", True),
                                   ("pytest", "pytest -p no:cacheprovider --junitxml out.xml", True), ("npx jest", "npx jest --config jest.config.js", True), ("npx vitest", "npx vitest run", True), ("pytest -k pay", "pytest -k pay", True), ("ruff check . && pytest", "pytest", True), ("npx tsc", "npm run typecheck", True), ("npx eslint src", "npm run lint", True), ("ruff check . && pytest", "pytest && ruff check .", True), ("pytest", "cd ../shop && pytest", False)):
            self.assertEqual(not self.state((bad, False), (good, True))["failed"], settled, (bad, good))

    def test_before_and_after_the_last_change(self):
        self.assertEqual(self.state(("pytest", True))["passed"], ["pytest"])
        self.assertEqual(self.state(("pytest", True), since=5), {"failed": [], "passed": [], "stale": ["pytest"], "unclear": []})
        self.assertEqual(self.state(("pytest", True), ("pytest", False))["failed"], ["pytest"])
        self.assertEqual(self.state(("pytest", False), ("pytest", False), ("pytest", True))["failed"], [])
        self.assertEqual(self.state(), {"failed": [], "passed": [], "stale": [], "unclear": []})

    def test_a_result_that_nobody_can_see(self):
        for command, printed, passed in (("pytest | tail -5", "5 passed in 1s", True), ("pytest | head -4", "tests/test_a.py ..F", False), ("pytest || true", "..F", False), ('pytest > log 2>&1; echo "exit $?"', "exit 1", False), ("npx tsc --noEmit | head -5", "", True), ("pytest; ls", "a.py", False),
                                         ("set -o pipefail; pytest | tail -1", "x", True), ("set -e; pytest; ls", "x", True), ("cd tests; pytest", "x", True), ("ls; pytest", "x", True), ("pytest && ls", "x", True), ("pytest && ls | wc", "x", False), ("(cd tests && pytest) | tail -1", "x", False), ("(cd tests && pytest)", "x", True), ("pytest\n", "x", True), ("pytest\nls", "x", False)):
            found = self.state((command, True), printed=printed)
            self.assertEqual((bool(found["passed"]), bool(found["unclear"])), (passed, not passed), command)


if __name__ == "__main__":
    unittest.main()
