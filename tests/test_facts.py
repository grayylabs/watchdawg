"""Tests of `watchdawg.py check` and `run`: what a text says about a project, held against it. Run: python3 -m unittest discover tests"""

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "skills" / "review" / "scripts"
PYTHON = f'"{Path(sys.executable).as_posix()}"'  # Windows has no python3 everywhere, and a shell there loses backslashes
sys.path.insert(0, str(SCRIPTS))
import facts  # noqa: E402
FILES = {
    "src/pay/charge.ts": "import { round } from '../money';\n\nexport function chargeCard(user, cents) {\n  if (!user.active) return null;\n  return round(cents);\n}\n",
    "src/money.ts": "export const round = (n) => Math.round(n);\n",
    "package.json": json.dumps({"name": "shop", "scripts": {"test": "x", "db:seed": "y"}, "dependencies": {"zod": "1"}}),
    "app/__init__.py": "", "app/tax.py": "RATE = 19\n\n\ndef add_tax(n):\n    return n * RATE\n",
    "requirements.txt": "requests\n", "Makefile": "build: src\n\ttrue\n",
}


class Facts(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "project"
        self.root.mkdir()
        self.git("init", "-q", ".")
        for name, text in FILES.items():
            self.write(name, text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "one")

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.org", "-c", "commit.gpgsign=false", *args], cwd=self.root, check=True, capture_output=True, text=True).stdout

    def write(self, name, text):
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)

    def tool(self, *args, given=""):
        r = subprocess.run([sys.executable, "-B", str(SCRIPTS / "watchdawg.py"), *args], cwd=self.root, capture_output=True, text=True, input=given)
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode, r.stdout + r.stderr

    def say(self, text):
        """What is wrong or unknown in an agent's text."""
        code, out = self.tool("check", "-", given=text)
        found = re.findall(r"(?:WRONG|UNKNOWN) +line \d+: (.*)", out)
        self.assertEqual(code, int("WRONG " in out), out)
        return found

    def test_what_is_right_is_quiet(self):
        self.assertEqual(self.say("The card is charged in `src/pay/charge.ts:3` (`chargeCard(user, cents)`), rounded by `round` in money.ts.\n"
                                  "See [tax](app/tax.py) and `add_tax()`; try `npm run db:seed` or `make build`. Node.js, e.g. v1.2.py, https://x.org/a/b.ts\n"), [])

    def test_what_isnt_there(self):
        for text, word in (("It is in `src/pay/refund.ts`.", "no such file"), ("See src/pay/charge.ts:90.", "only 7 lines"), ("`src/pay/charge.ts:4` has `return round(cents);`", None),
                           ("`src/money.ts:1` has `Math.floor(n)`", None), ("app/tax.py:3 sets `RATE = 19`", None), ("Run `npm run seed`.", "no such script"), ("Run `make deploy`.", "no such target"),
                           ("[the guide](docs/guide.md)", "no such file"), ("`refundCard()` does it.", "stands nowhere"), ("It reads `MAX_RETRY_COUNT`.", "stands nowhere")):
            found = self.say(text)
            self.assertEqual(bool(found), bool(word), (text, found))
            if word:
                self.assertIn(word, found[0])

    def test_a_quote_from_another_line(self):
        self.write("long.py", "\n".join(f"value_{n} = {n}" for n in range(50)))
        self.assertIn("stands in long.py:41", self.say("`long.py:5` says `value_40 = 40`")[0])

    def test_what_was_there_once(self):
        self.git("mv", "app/tax.py", "app/vat.py")
        self.git("commit", "-q", "-m", "two")
        self.assertRegex(self.say("See `app/tax.py`.")[0], r"Commit \w+ of [\d-]+ took it away")

    def test_a_plan_or_a_denial_is_no_claim(self):
        self.assertEqual(self.say("There is no `refundCard()` here. You could add `src/pay/refund.ts`.\nCreate `docs/new.md` for example."), [])

    def test_imports(self):
        self.write("src/a.ts", "import { round, floor } from './money';\nimport x from './nowhere';\nimport z from 'zod';\nimport left from 'left-pad-pro';\nimport fs from 'fs';\nimport {\n  chargeCard,\n} from './pay/charge.js';\n")
        self.write("app/b.py", "import os\nimport requests\nimport invented_client\nfrom .tax import add_tax, sub_tax\nfrom app.vat import x\nfrom app import tax\ntry:\n    import maybe\nexcept ImportError:\n    maybe = None\n")
        code, out = self.tool("check")
        self.assertEqual(code, 1)
        self.assertEqual(sorted(re.findall(r"line \d+: [`']([^`']+)", out)), ["./nowhere", "app.vat", "floor", "invented_client", "left-pad-pro", "sub_tax"], out)

    def test_what_was_run(self):
        report = "Done. All 12 tests pass.\n"
        self.assertIn("nothing was run on the code as it is now", self.tool("check", "-", given=report)[1])
        self.assertEqual(self.tool("run", "exit 3")[0], 3)
        self.assertIn("`exit 3`, exit code 3", self.tool("check", "-", given=report)[1])
        self.write("app/tax.py", "RATE = 7\n")
        self.assertIn("The last was `exit 3`, before the code changed again", self.tool("check", "-", given=report)[1])
        self.assertNotIn("SAID", self.tool("check", "-", given="The tests should pass once you run them.\n")[1])

    def test_of_a_long_run_only_what_matters_is_shown(self):
        self.write("many.py", "import sys\nfor n in range(400):\n    print(f'test_{n} (tests.test_a.A.test_{n}) ... ' + ('FAIL' if n == 7 and sys.argv[1:] else 'ok'))\nprint('DeprecationWarning: old')\n"
                   "for n in range(40):\n    print('detail', n)\nprint('Ran 400 tests')\nsys.exit(len(sys.argv) - 1)\n")
        code, out = self.tool("run", f"{PYTHON} many.py")
        self.assertEqual(code, 0)
        self.assertLess(len(out), 1000, out)
        self.assertNotIn("test_9 ", out)
        for text in ("DeprecationWarning: old", "Ran 400 tests", "lines aren't shown"):
            self.assertIn(text, out)
        self.assertIn("test_9 ", (self.root / ".watchdawg/run/output.txt").read_text("utf-8"))
        self.assertEqual(self.git("status", "--short", "--", ".watchdawg"), "")
        code, out = self.tool("run", f"{PYTHON} many.py fail")
        self.assertEqual(code, 1)
        for text in ("test_7 (tests.test_a.A.test_7) ... FAIL", "detail 0\n", "detail 39", "Ran 400 tests"):
            self.assertIn(text, out)
        self.assertNotIn("test_9 ", out)
        self.assertEqual(self.tool("run", "echo a; echo b >&2")[1].split("watchdawg:")[0].split(), ["a", "b"])

    def test_what_says_only_that_something_passed(self):
        for line in ("test_a (x.X.test_a) ... ok", "test tests::a ... ok", "tests/a.py::test_b PASSED                 [ 12%]", "tests/a.py ......   [ 50%]", "  ✓ adds two (3 ms)", "PASS src/a.test.ts", "ok 12 - does it", "--- PASS: TestX (0.00s)", "...."):
            self.assertTrue(facts.PASSED.search(line), line)
        for line in ("OK", "625 passed in 3s", "FAILED tests/a.py::test_b", "not ok 3 - x", "test_a ... ERROR", "  ✕ adds", "--- FAIL: TestX", "tests/a.py ..F.. [ 50%]", "PASSWORD is wrong", "Tests: 3 passed, 3 total"):
            self.assertFalse(facts.PASSED.search(line), line)
        said, left = facts.short("\n".join(["x" * 50] * 300 + ["FAIL here"] + ["y" * 50] * 300), False)
        self.assertIn("FAIL here", said)
        self.assertLess(len(said), facts.FAILED + 1200)
        self.assertEqual(facts.short("  10%\r  50%\r 100% done\n" * 300, True)[0].split("\n")[1], " 100% done")

    def test_true_sentences_that_look_wrong(self):
        self.write("long.py", "\n".join(f"value_{n} = compute({n})" for n in range(50)))
        for text in ("`long.py:5` has `value_4 = compute(4)` and `long.py:41` has `value_40 = compute(40)`.", "`long.py:5,41` `value_40 = compute(40)`", "src/pay/charge.ts:4:120 - error TS2339",
                     "Moved from `src/legacy/money.ts` to `src/money.ts`.", "`src/pay/refund.ts` has been dropped.", "There is no file src/pay/refund.ts:12.", "There is no `npm run build`.", "`npm run build --if-present`",
                     "[`docs/other.md`](https://example.org/docs/other.md)", "`yarn run src/money.ts`", "Vue.js"):
            self.assertEqual(self.say(text), [], text)

    def test_false_ones_beside_everyday_words(self):
        for text in ("The new `refundCard()` handles it.", "`refundCard()` creates the entry.", "`src/pay/refund.ts` creates the refund.", "`src/money.ts:1` has `return Math.floor(n * 100)`.", "`npm run-script nope`"):
            self.assertEqual(len(self.say(text)), 1, text)

    def test_a_document_gets_only_what_is_surely_wrong(self):
        self.write("README.md", "Call `refundCard()`. The other repository has `backend/api/x.py`. See `src/gone.ts`.\n")
        out = self.tool("check")[1]
        self.assertIn("src/gone.ts", out)
        self.assertNotIn("refundCard", out)
        self.assertNotIn("backend", out)
        self.assertIn("refundCard", self.tool("check", "README.md")[1])

    def test_imports_that_work(self):
        self.write("tsconfig.json", '{"compilerOptions": {"baseUrl": "src"}}')
        self.write("vite.config.ts", "export default {resolve: {alias: {'@comp': '/src/pay'}}}\n")
        self.write("src/ui/Card.ios.tsx", "export const Card = 1;\nexport default Card;\n")
        self.write("src/pay/x.ts", "import { round } from 'money';\nimport { Card, default as D } from '../ui/Card';\nimport a from '@comp/charge';\nconst t = `\nimport foo from './nowhere';\n`;\nlet o; try { o = require('../nothing'); } catch {}\nf(); // import('./c')\n")
        for name, text in {"utils/__init__.py": "", "web/__init__.py": "", "web/utils/__init__.py": "", "web/utils/fmt.py": "def money(): pass\n", "web/deep/math.py": "", "web/run.py": "from utils.fmt import money\nfrom math import prod\nfrom . import __name__\nimport tomllib\n"}.items():
            self.write(name, text)
        code, out = self.tool("check")
        self.assertEqual(code, 0, out)

    def test_names_that_something_else_answers(self):
        self.write("src/a.ts", "import 'server-only';\n")
        self.write("src/b.test.ts", "const cases = ['import x from \"chapter-one\"; const a = require(\"chapter-two\");'];\n")
        self.assertRegex(self.tool("check")[1], r"(?s)'server-only'.* 1 wrong")
        self.write("package.json", json.dumps({"name": "shop", "dependencies": {"zod": "1", "next": "16"}}))
        self.write("requirements.txt", "requests\nacme\n")
        for name, text in {"app/banks/__init__.py": "", "app/banks/acme.py": "RATE = 1\n", "app/shop.py": "from acme import Refused\n", "tools/fmt.py": "A = 1\n", "app/x.py": "from fmt import B\n"}.items():
            self.write(name, text)
        code, out = self.tool("check")
        self.assertEqual(re.findall(r"WRONG +(.*)", out), ["line 1: `B`: tools/fmt.py has nothing of that name"], out)

    def test_odd_input_is_no_crash(self):
        self.write("package.json", '{"name": {}, "scripts": [{}], "dependencies": 3}')
        self.write("src/a.ts", "import './a**b';\nimport z from '" + "y" * 300 + "';\n")
        self.write("app/deep.py", "x = " + "(" * 3000 + ")" * 3000 + "\n")
        self.tool("check")
        self.say("See `" + "a" * 300 + "/b.py`.")
        r = subprocess.run([sys.executable, "-B", str(SCRIPTS / "watchdawg.py"), "check", "-"], cwd=self.root, capture_output=True, input=b"caf\xe9 \xff\n")
        self.assertEqual((r.returncode, r.stderr), (0, b""))

    def test_what_counts_as_run(self):
        self.write("test_m.py", "assert 1 + 1 == 2\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "two")
        self.write("app/tax.py", FILES["app/tax.py"].replace("n * RATE", "RATE * n"))
        self.tool("prove", "same", "--keep", "test_m.py", "--run", f'"{sys.executable}" -c "import app.tax; print(app.tax.add_tax(3))"')
        self.assertIn("nothing was run", self.tool("check", "-", given="All tests pass.")[1])
        self.assertIn("counts for no version", self.tool("run", "echo x >> app/tax.py")[1])
        self.assertIn("nothing was run", self.tool("check", "-", given="All tests pass.")[1])
        self.assertEqual(self.tool("run", "(exit 4) | tail -5")[0], 4)
        self.assertIn("FAILED", self.tool("check", "-", given="All tests pass.")[1])
        for text in ("214 passed, 0 failed.", "The whole suite is green.", "`npm test` passes.", "All 214 tests pass, also when the card has expired.", "CI is green"):
            self.assertIn("SAID", self.tool("check", "-", given=text)[1], text)

    def test_a_hostile_text_is_quick(self):
        begun = time.time()
        self.say("a/" * 60000 + "\n" + "`" * 60000 + "\n" + "[" * 60000 + "\n" + "import " * 30000)
        self.write("src/a.ts", "import " * 30000 + "\n" + "/*" * 50000 + "\n\n" * 50000 + "export " * 9000)
        self.tool("check")
        self.assertLess(time.time() - begun, 20)

    def test_nothing_is_read_through_a_link(self):
        (self.root.parent / "secret.ts").write_text("import x from './nowhere';\n")
        os.symlink("../secret.ts", str(self.root / "s.ts"))
        (self.root.parent / "outside.md").write_text("See `src/private.ts`.\n")
        os.symlink("../outside.md", str(self.root / "README.md"))
        out = self.tool("check")[1]
        self.assertNotIn("nowhere", out)
        self.assertNotIn("private", out)


if __name__ == "__main__":
    unittest.main()
