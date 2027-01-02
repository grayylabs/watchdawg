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

    def state(self, *runs, since=0, printed="", failed=False):
        """runs: (command, did it end well), one a second."""
        rows = []
        for n, (c, good) in enumerate(runs):
            found = self.found(c)
            rows.append({"checks": [dict(x, ok=checks.verdict(good, failed, printed, x, len(found) == 1)) for x in found], "when": n + 1})
        known = checks.state(rows, self.here, lambda run: run["when"] >= since)
        return dict({k: checks.labels(x) for k, x in known.items() if k != "failed"}, failed=[checks.labels(x) for x in known["failed"]])

    def test_what_is_a_check(self):
        Path(self.here, "tests/test_a.py").write_text("if __name__ == '__main__':\n    pass\n")
        for name in ("tests/all.sh", "tests/run_tests.py", "run-tests.sh"):
            Path(self.here, name).touch()
        for command, label in (("pytest -q", "pytest"), ("python3 -m pytest tests/test_a.py", "python3 -m pytest tests/test_a.py"), ("npx jest", "npx jest"), ("npm test", "npm test"), ("npm run test:unit", "npm run test:unit"), ("yarn lint", "yarn lint"),
                               ("uv run pytest", "uv run pytest"), ("timeout 60 cargo test", "timeout 60 cargo test"), ("timeout -s KILL 60 pytest", "timeout 60 pytest …"), ("./gradlew test", "gradlew test"), ("./gradlew :app:test", "gradlew :app:test"), ("go vet ./...", "go vet ./..."),
                               ("CI=1 TOKEN=geheim pytest", "pytest"), ("bash -lc 'cd x && pytest'", "pytest"), ("python3 /x/watchdawg.py run 'pytest -q'", "pytest"), ("watchdawg run 'npm test'", "npm test"), ("python3 tests/run_tests.py", "python3 tests/run_tests.py"),
                               ("python3 tests/test_a.py", "python3 tests/test_a.py"), ("sh tests/all.sh", "sh tests/all.sh"), ("./tests/all.sh", "all.sh"), ("./run-tests.sh", "run-tests.sh"), ("pnpm exec vitest run", "pnpm exec vitest …"), ("pytest 2>&1 | tail -5", "pytest"), ("bundle exec rspec", "bundle exec rspec"),
                               ("python3 manage.py test", "python3 manage.py test"), ("node --test", "node --test"), ("bin/rails test", "rails test"), ("php artisan test", "php artisan test"), ("coverage run --source x -m pytest", "coverage run -m pytest …"), ("uv run python -m pytest", "uv run python -m pytest"), ("yarn workspace app test", "yarn workspace app test"),
                               ("docker compose -f d.yml exec app pytest", "docker compose exec app pytest …"), ("docker compose exec -T web pytest", "docker compose exec web pytest …"), ("docker exec -it web pytest", "docker exec web pytest …"), ("docker compose run --rm web python -m pytest", "docker compose run web python -m pytest …"), ("docker run --rm -v a:b img:1 pytest", "docker run img:1 pytest …"), ("uv run --with x pytest", "uv run pytest …"), ("uvx ruff check .", "uvx ruff check ."), ("npx -p typescript tsc", "npx tsc …"), ("time -p pytest", None), ("cargo +nightly test", "cargo test …"), ("cargo nextest run", "cargo nextest …"),
                               ("for x in a b; do pytest; done", "pytest"), ("pytest --ignore=tests/slow", "pytest …"), ("pytest --token=geheim", "pytest …"), ("pytest --token geheim", "pytest …"), ("make test API_KEY=geheim", "make test …"), ("npm run e2e geheim", "npm run e2e …"), ("ls # don't\npytest", "pytest"), ("make -C ../shop test", "make test …"),
                               ("pnpm --filter web test", "pnpm test …"), ("deno task test", "deno task test"), ("mvn clean verify", "mvn verify …"), ("mvn clean install test", "mvn test …"), ("make install test", "make test …"), ("ctest -V", "ctest"), ("npm run run-tests", "npm run run-tests"), ("npm run unit-test", "npm run unit-test"), ("npm run test-unit", "npm run test-unit"), ("yarn test packages/go", "yarn test …"), ("python3 tests/run_tests.py -m slow", "python3 tests/run_tests.py …"), ("gradle clean test", "gradle test …")):
            self.assertEqual(self.labels(command), [label] if label else [], command)
        self.assertEqual(self.labels("ruff check . && mypy tests"), ["ruff check .", "mypy tests"])

    def test_what_is_none(self):
        Path(self.here, "tests/test_a.py").write_text("def test_a():\n    pass\n")  # started by itself it runs nothing
        for command in ("python3 scripts/make_test_data.py", "python3 test-data/gen.py", "cd tests && python3 gen.py", "cat > n.md <<EOF\nrun pytest\nEOF\npython3 gen.py", "python3 -c 'print(1)'", "npm ci", "npm install jest", "pip install pytest", "grep -rn pytest docs",
                        "echo pytest", "pytest --version", "pytest --collect-only", "git commit -m 'npm test'", "ruff format .", "python3 /x/watchdawg.py scope", "ls tests", "cat tests/test_a.py", "npm run dev", "pytest 'unclosed", "python3 scripts/make_tests.py", "git commit -m 'Fix pay\npytest\n'",
                        "python3 tests/test_a.py", "make -n test", "cargo test --no-run", "mvn verify -DskipTests", "jest --clearCache", "pytest --fixtures", "pnpm -w add -D lint-staged", "uv add pytest", "poetry add pytest", "yarn add jest", "go run test.go", "cargo run --bin test", "docker build -t pytest .", "npm create vite",
                        "npx jest -v", "tsc -v", "eslint -v", "tsc --init", "tsc --showConfig", "make -q test", "npm ls jest", "npm view vitest", "docker logs pytest", "uv run which pytest", "pnpm --filter e2e dev", "T=.venv/bin/pytest", "python3 -m", "python3 -m; ls", "npm run db:test:prepare-all --help",
                        "docker exec -it web ls", "docker run --rm --name pytest img ls", "docker run -it --entrypoint pytest img tests", "flake8 --exit-zero .", "npm run test --if-present"):
            self.assertEqual(self.labels(command), [], command)

    def test_what_tests(self):
        for command, tests in (("pytest", True), ("ruff check .", False), ("npm run lint", False), ("npm run test:unit", True), ("make lint test", True), ("npx turbo run build lint test", True), ("npm.cmd test", True), (".venv/Scripts/pytest.exe -q", True), ("./gradlew.bat test", True), ("npx.cmd eslint .", False), ("turbo run lint --filter test", False), ("make lint", False), ("./gradlew build -x test", False), ("./gradlew build test", True), ("bazel build //pay:pay_test", False), ("nx build test-utils", False), ("go vet", False), ("cargo check", False), ("npm run format:check", False), ("npm run types:check", False), ("composer validate", False), ("python3 manage.py check", False), ("npm run check", True), ("yarn test", True)):
            self.assertEqual([x["tests"] for x in self.found(command)], [tests], command)

    def test_where_it_ran(self):
        deep = os.path.join(self.here, *["a-long-name-of-a-folder"] * 12)
        os.makedirs(deep)
        for command, root in (("pytest", self.here), ("cd ../shop && pytest", self.shop), ("(cd ../shop && ls); pytest", self.here), ("pytest; cd /", self.here), ("pytest ../shop/tests", self.shop), ("make -C ../shop test", self.shop), ("npm --prefix ../shop test", self.shop),
                              ("npm --prefix=../shop test", self.shop), (f"cd '{deep}' && pytest", self.here), ("cd ../shop\npytest", self.shop), ("pytest tests", self.here), ("pushd ../shop; pytest", self.shop), ("pushd ../shop; popd; pytest", self.here), ("cd ../shop && ls && cd - && pytest", self.here)):
            self.assertEqual([x["root"] for x in self.found(command)], [root], command)

    def test_what_a_good_run_settles(self):
        for name in ("tests/test_a.py", "tests/test_b.py"):
            Path(self.here, name).touch()
        Path(self.here, "pay").mkdir()
        for bad, good in (("pytest", "pytest"), ("pytest", "pytest -q"), ("pytest -v", "python3 -m pytest ."), ("pytest tests/test_a.py", "pytest"), ("pytest tests/test_a.py::test_x", "pytest"), ("npx jest", "jest"), ("npm test", "npm run test"), ("npm t", "npm test"), ("uv run pytest", "pytest"), ("timeout 60 pytest", "pytest"),
                          ("pytest -k pay", "pytest -k pay"), ("ruff check . && pytest", "ruff check . && pytest"), ("ruff check . && pytest", "pytest && ruff check ."), ("go test ./pay", "go test ./..."), ("go test ./...", "go test -v ./..."), ("npx eslint tests", "npx eslint ."), ("cd tests && pytest", "cd tests && pytest"),
                          ("pytest 2>&1", "pytest > log"), ("make test KEY=a", "make test KEY=a"), ("docker compose exec web pytest tests", "docker compose exec web pytest"), ("go test ./internal/...", "go test ./..."), ("go test .", "go test"), ("npm test -- tests/test_a.py", "npm test"), ("pytest tests/test_*.py", "pytest"), ("pytest tests/test_gone.py", "pytest"),
                          ("pytest tests/test_a.py::test_x", "pytest tests/test_a.py"), ("pytest tests/test_a.py::A::test_x", "pytest tests/test_a.py::A"), ("pytest tests/test_a.py", "pytest tests/"), ("pytest tests/test_a.py tests/test_b.py", "pytest tests"), ("npx jest tests/test_a.py", "npx jest tests"),
                          ("python3 -m unittest tests.test_a.A.test_x -v", "python3 -m unittest tests.test_a"), ("python3 -m unittest test_a", "python3 -m unittest"), ("python3 -m unittest tests.test_a tests.test_b", "python3 -m unittest"),
                          ("pytest -x --tb=short tests/test_a.py", "pytest"), ("pytest", "pytest -xvs --no-header"), ("go test ./...", "go test -count=1 ./...")):
            self.assertEqual(self.state((bad, False), (good, True))["failed"], [], (bad, good))
        for bad, good in (("pytest", "pytest tests/test_b.py"), ("pytest tests/test_a.py", "pytest tests/test_b.py"), ("pytest", "pytest -k pay"), ("pytest", "pytest --lf"), ("pytest", "ruff check ."), ("npm test", "npx jest"), ("npm test", "npm run lint"), ("pytest", "npm test"), ("npm test", "npm run test:unit"), ("cd tests && npm test", "npm test"),
                          ("pytest", "pytest --ignore=x"), ("cargo test", "cargo test --lib"), ("cargo test --workspace", "cargo test"), ("go test ./...", "go test"), ("go test ./...", "go test -run=TestPay ./..."), ("go test ./pay", "go test ./pay -run TestX"), ("ruff check . && pytest", "ruff check ."), ("npm run lint && npm test", "npm run lint"),
                          ("yarn test", "yarn workspace web test"), ("yarn workspace api test", "yarn workspace web test"), ("docker compose exec api pytest", "docker compose exec web pytest"), ("pytest", "docker compose exec web pytest"), ("npx jest", "npx jest --config jest.unit.config.js"), ("flake8 .", "flake8 --exit-zero ."),
                          ("npm run typecheck:api", "npm run typecheck:web"), ("npm run test:unit", "npm run test:unit -- pay"), ("npm run lint", "npm run lint --if-present"), ("make test", "make verify"), ("pytest", "cd ../shop && pytest"), ("pytest", "CI=1 pytest"), ("tsc -p other", "tsc"), ("sh tests/all.sh", "sh tests/other.sh"), ("make lint tests", "make lint"), ("bun test", "bun run test"), ("nx test pay", "nx test"),
                          ("pytest tests/test_a.py", "pytest tests/test_a.py::test_x"), ("pytest tests/test_a.py pay", "pytest tests"), ("go test ./pay", "go test ."), ("go test ./pay/...", "go test ./pay"), ("pytest -x -k pay", "pytest"), ("python3 -m unittest -k pay", "python3 -m unittest"), ("python3 -m unittest discover -s other", "python3 -m unittest"), ("python3 -m unittest tests.test_a", "python3 -m unittest tests.test_b")):
            self.assertNotEqual(self.state((bad, False), (good, True))["failed"], [], (bad, good))

    def test_where_no_test_ran_nothing_passed(self):
        for command, printed, passed in (("python3 -m unittest", "\nRan 0 tests in 0.000s\n\nOK\n", 0), ("npx jest --passWithNoTests", "No tests found, exiting with code 0\n", 0), ("npx vitest run", "No test files found, exiting with code 0\n", 0),
                                         ("npm test --workspaces", "No tests found, exiting with code 0\nTests:       5 passed, 5 total\n", 1), ("python3 -m unittest", "Ran 10 tests in 0.1s\n\nOK\n", 1)):
            self.assertEqual(len(self.state((command, True), printed=printed)["passed"]), passed, printed)

    def test_what_ran_on_the_code_as_it_is_now_comes_last(self):
        """runs: (did it end well, was the code as it is now?). `git stash`, a check and `git stash pop` settle nothing."""
        for runs, failed, passed in ((((False, True), (True, False)), 1, 0), (((True, True), (False, False)), 0, 1), (((False, True), (True, None)), 1, 0), (((False, True), (True, True)), 0, 1), (((False, False), (True, False)), 0, 0), (((True, True), (False, True)), 1, 1)):
            known = checks.state([{"checks": [dict(self.found("pytest")[0], ok=good)], "now": now} for good, now in runs], self.here, lambda run: run["now"])
            self.assertEqual((len(known["failed"]), len(known["passed"])), (failed, passed), runs)

    def test_which_check_saw_the_last_version(self):
        for command, last in (("ruff check --fix . && pytest", [False, True]), ("pytest && ruff check --fix .", [False, True]), ("pytest && pytest", [False, True]), ("pytest; git checkout -- a.py", [False]), ("pytest && git status", [True]), ("mypy . && sed -i s/a/b/ a.py && pytest && ls", [False, True])):
            self.assertEqual([x["last"] for x in self.found(command)], last, command)

    def test_the_folder_is_named(self):
        Path(self.here, "tests/deep").mkdir()
        for command, name in (("cd tests/deep && pytest", "`pytest` in `tests/deep`"), ("pytest", "`pytest`"), ("cd ../shop/tests && pytest", "`pytest` in `tests`"), ("cd tests && make -C ../../shop test", "`make test …`"), ("cd gone && pytest", "`pytest`")):
            self.assertEqual(checks.named(self.found(command)), name, command)

    def test_one_line_with_several(self):
        self.assertEqual(self.state(("ruff check . && pytest", False))["failed"], [["ruff check .", "pytest"]])
        self.assertEqual(self.state(("ruff check . && pytest", False), ("pytest", True))["failed"], [["ruff check .", "pytest"]])  # that line failed. Nobody knows which of them it was
        self.assertEqual(self.state(("ruff check . && pytest", False), ("pytest", True), ("ruff check .", True))["failed"], [])

    def test_before_and_after_the_last_change(self):
        self.assertEqual(self.state(("pytest", True))["passed"], ["pytest"])
        self.assertEqual(self.state(("pytest", True), since=5), {"failed": [], "passed": [], "stale": ["pytest"], "unclear": []})
        self.assertEqual(self.state(("pytest", True), ("pytest", False))["failed"], [["pytest"]])
        self.assertEqual(self.state(("pytest", False), ("pytest", False), ("pytest", True))["failed"], [])
        self.assertEqual(self.state(), {"failed": [], "passed": [], "stale": [], "unclear": []})

    def test_a_result_that_nobody_can_see(self):
        for command, printed, passed in (("pytest | tail -5", "5 passed in 1s", True), ("pytest 2>&1 | tail -5\n", "5 passed in 1s", True), ("(cd tests && pytest) | tail -1", "5 passed", True), ("cd tests; pytest", "x", True), ("ls; pytest", "x", True), ("pytest && ls", "x", True), ("(cd tests && pytest)", "x", True), ("pytest\n", "x", True), ("pytest &&\nls", "x", True), ("pytest;", "x", True),
                                         ("pytest | head -4", "tests/test_a.py ..", False), ("pytest | tail -5", "", False), ("pytest || true", "..", False), ('pytest > log 2>&1; echo "exit $?"', "exit 1", False), ("npx tsc --noEmit | grep pay.ts", "", False), ("pytest; ls", "a.py", False), ("pytest && ls | wc", "x", False), ("pytest\nls", "x", False),
                                         ("pytest > log 2>&1 &", "", False), ("! pytest", "x", False), ("echo $(pytest)", "5 passed", False), ("ls || pytest", "x", False), ("for x in a b; do pytest; done", "x", False), ("set -e; ls && pytest; ls", "x", False), ("set -e; ls; pytest; ls", "x", True), ("set -e; set +e; pytest; ls", "x", False), ("ls || (echo a; pytest)", "x", False), ("ls ||(echo a; pytest)", "x", False), ("(ls || cd tests) && pytest", "x", True), ("if pytest; then ls; fi", "x", False), ("pytest | tail -1 | wc", "5 passed", False)):
            found = self.state((command, True), printed=printed)
            self.assertEqual((bool(found["passed"]), bool(found["unclear"])), (passed, not passed), command)
        for printed in ("5 passed\nERROR: coverage is too low", "sh: mypy: command not found", "Tests: 5 passed, 5 total\n", "  20 passed (15.1s)\n", "    [chromium] › a.spec.ts:3:1 › pays\n  2 skipped\n  20 passed (15.1s)\n"):  # the last two are Playwright's, and the lines above may say what failed
            self.assertEqual(self.state(("pytest | tail -5", True), printed=printed)["passed"], [], printed)
        for printed in ("  ✓  2 a.spec.ts:3:1 › pays (1s)\n\n  2 passed (1.3s)\n", "Running 2 tests using 1 worker\n\n  2 passed (1.3s)\n"):
            self.assertEqual(self.state(("npx playwright test | tail -5", True), printed=printed)["passed"], ["npx playwright test"], printed)
        found = self.state(("flake8 .; pytest", True), printed="5 passed")  # what is printed may be the other one's
        self.assertEqual((found["passed"], found["unclear"]), (["pytest"], ["flake8 ."]))
        found = self.state(("pytest | tail -3; npx tsc | tail -3", True), printed="5 passed")
        self.assertEqual((found["passed"], found["unclear"]), ([], ["pytest", "npx tsc"]))

    def test_a_failure_that_only_the_output_tells(self):
        self.assertEqual(self.state(("pytest | tail -5", True), printed="1 failed", failed=True)["failed"], [["pytest"]])
        self.assertEqual(self.state(("pytest || true", True), printed="1 failed", failed=True)["failed"], [["pytest"]])
        self.assertEqual(self.state(("pytest", True), printed="1 failed", failed=True), {"failed": [], "passed": [], "stale": [], "unclear": ["pytest"]})  # the two don't fit together
        self.assertEqual(self.state(("pytest; npm test", False))["failed"], [["npm test"]])
        for command, failed in (("pytest && git push", []), ("npm ci && npm test", []), ("cd tests && pytest", [["pytest"]]), ("set -e\npytest\nls", []), ("set -e; pytest", [["pytest"]]), ("ls; pytest", [["pytest"]]), ("for x in a; do ls; done; pytest", [["pytest"]]), ("echo $(date); pytest", [["pytest"]]),
                                ("watchdawg run 'pytest' && git commit -m x", []), ("bash -c 'ls; pytest' && git push", []), ("bash -c 'ls; pytest'", [["pytest"]])):
            self.assertEqual(self.state((command, False))["failed"], failed, command)

    def test_a_line_that_tells_how_it_ended(self):
        for command, printed, told in (('pytest; echo "exit: $?"', "1 passed\nexit: 0\n", ("pytest", True, "1 passed")), ("pytest\necho EXIT $?", "x\nEXIT 2", ("pytest", False, "x")), ("npx tsc --noEmit; echo $?", "1", ("npx tsc --noEmit", False, "")), ('pytest | tail -3; echo "$?"', "5 passed\n0", ("pytest | tail -3", True, "5 passed")),
                                       ("pytest; echo 'exit $?'", "exit $?", None), ('pytest; echo "exit $?" > log', "", None), ("pytest; echo $?; ls", "0\na.py", None), ("pytest; echo done", "done", None), ("bash -c 'pytest; echo $?'", "0", None), ("pytest; echo $?", "1 passed", None)):
            self.assertEqual(checks.told(command, True, printed), told or (command, True, printed), command)

    def test_a_program_that_is_not_there(self):
        for told in ("Exit code 4\nERROR: file or directory not found: tests/test_b.py\n\n\nno tests ran in 0.00s", "Exit code 5\n===== 2 deselected in 0.01s =====", "Exit code 1\nNo tests found, exiting with code 1\nRun with `--passWithNoTests` to exit with code 0", "Exit code 2\nmake: *** No rule to make target `test'.  Stop.",
                     "Exit code 254\nnpm error code ENOENT\nnpm error syscall open\nnpm error path /x/package.json", "Exit code 1\n ERR_PNPM_NO_SCRIPT  Missing script: tests\n\nCommand \"tests\" not found.", "zsh: command not found: mypy", "Exit code 127\n/bin/sh: mypy: command not found", "Exit code 1\n/usr/bin/python3: No module named pytest\n"):
            self.assertTrue(checks.missing(told), told)
        for told in ("make: *** No rule to make target `gone.o', needed by `test'.  Stop.", "== 1 failed, 2 deselected in 0.02s ==", "", "1 failed", "tests/all.sh: line 4: jq: command not found\n1 failed", "cat: a.json: No such file or directory\n1 failed, 3 passed"):
            self.assertFalse(checks.missing(told), told)

    def test_what_stands_behind_a_check(self):
        for command, changes in (("pytest", ""), ("pytest && git commit -m x", ""), ("ruff check --fix . && pytest", "maybe"), ("sed -i s/a/b/ pay.py && pytest | tail -3", ""), ("pytest 2>&1 | tail -3; echo done", ""), ("pytest && git -C x push", ""), ("pytest && git status && git diff", ""), ("git stash pop && pytest", ""),
                                 ("pytest && sed -i s/a/b/ pay.py", "maybe"), ("pytest; python3 gen.py", "maybe"), ("pytest && echo 1 >> pay.py", "maybe"), ("pytest && cat a > b", "maybe"), ("bash -lc 'pytest && sed -i s/a/b/ pay.py'", "maybe"), ("pytest && ruff check --fix .", "maybe"),
                                 ("git stash && pytest && git stash pop", "git"), ("pytest && git checkout -- pay.py", "git"), ("pytest; sed -i s/a/b/ a; git pull", "git")):
            self.assertEqual(checks.follows(command, self.here), changes, command)


if __name__ == "__main__":
    unittest.main()
