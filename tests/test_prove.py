"""Tests of `watchdawg.py prove`: two small versions of a project, run for real. Run: python3 -m unittest discover tests"""

import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "skills" / "review" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import prove  # noqa: E402
import windows  # noqa: E402

PY, NT = f'"{sys.executable}"', os.name == "nt"
OLD = "def web(n):\n    if n > 100:\n        return n - 5\n    return n\n\n\ndef phone(n):\n    if n >= 100:\n        return n - 5\n    return n\n"
JOINED = "def web(n):\n    if n > 100:\n        return n - 5\n    return n\n\n\nphone = web\n"
RIGHT = "def web(n, least=101):\n    if n >= least:\n        return n - 5\n    return n\n\n\ndef phone(n):\n    return web(n, 100)\n"
PROBE = "import price\nfor f in (price.web, price.phone):\n    print([f(n) for n in (0, 99, 100, 101, 200)])\n"


class Prove(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "project"
        self.root.mkdir()
        self.git("init", "-q", ".")
        self.write("price.py", OLD)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "one")

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.org", "-c", "commit.gpgsign=false", *args], cwd=self.root, check=True, capture_output=True, text=True).stdout

    def write(self, name, text):
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        return file

    def prove(self, question, command, *more, at=".", **env):
        r = subprocess.run([sys.executable, "-B", str(SCRIPTS / "watchdawg.py"), "prove", question, "--run", command, *more], cwd=self.root / at, capture_output=True, text=True, env=dict(os.environ, **env))
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode, r.stdout + r.stderr

    def probe(self, text=PROBE):
        file = self.root.parent / "probe.py"
        file.write_text(text)
        return "--probe", str(file)

    def test_a_clean_up_that_changes_what_happens(self):
        self.write("price.py", JOINED)
        code, out = self.prove("same", f"{PY} probe.py", *self.probe())
        self.assertEqual(code, 1, out)
        self.assertIn("DIFFERENT", out)
        self.assertIn("-[0, 99, 95, 96, 195]", out)

    def test_a_clean_up_that_changes_nothing(self):
        self.write("price.py", RIGHT)
        code, out = self.prove("same", f"{PY} probe.py", *self.probe())
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"^SAME ")
        self.assertRegex(out, r"it noticed \d+ of \d+ faults")

    def test_a_command_that_sees_nothing_says_so(self):
        self.write("price.py", JOINED)
        code, out = self.prove("same", f"{PY} -c 'import price; print(price.web(1))'")
        self.assertEqual(code, 2, out)
        self.assertRegex(out, r"^BLIND ")

    def test_a_lost_rule_that_the_command_only_half_sees(self):
        self.write("price.py", JOINED)
        code, out = self.prove("same", f"{PY} -c 'import price; print(price.web(200), price.phone(200))'")
        self.assertEqual(code, 0, out)
        self.assertIn("price.py:8 (old version)  >= -> >", out)

    def test_chance_is_no_difference(self):
        self.write("price.py", RIGHT)
        code, out = self.prove("same", f"{PY} probe.py", *self.probe(PROBE + "import random, time\nprint('id', random.random())\nprint('took', time.time() % 1, 's')\n"))
        self.assertEqual(code, 0, out)
        self.assertIn("Set aside", out)

    def test_an_error_text_counts(self):
        self.write("price.py", RIGHT.replace("    return n\n", "    return n.real\n"))
        code, out = self.prove("same", f"{PY} probe.py", *self.probe("import price\ntry:\n    price.web('x')\nexcept Exception as e:\n    print(type(e).__name__, e)\ntry:\n    print(price.web(None and 1 or 3.0))\nexcept Exception as e:\n    print(e)\n"))
        self.assertEqual(code, 1, out)

    def test_a_written_file_counts(self):
        self.write("price.py", JOINED)
        code, out = self.prove("same", f"{PY} probe.py", *self.probe("import price\nopen('out.txt', 'w').write(str(price.phone(100)))\n"))
        self.assertEqual(code, 1, out)
        self.assertIn("(wrote out.txt) 95", out)

    def test_nothing_is_left_and_nothing_is_touched(self):
        self.write("price.py", RIGHT)
        before = self.git("status", "--porcelain"), (self.root / ".git" / "index").read_bytes(), self.git("stash", "list"), self.git("worktree", "list")
        with tempfile.TemporaryDirectory() as tmp:
            self.prove("same", f"{PY} probe.py", *self.probe("open('left.txt', 'w').write('x')\n" + PROBE), TMPDIR=tmp)
            self.assertEqual(os.listdir(tmp), [])
        self.assertEqual(before, (self.git("status", "--porcelain"), (self.root / ".git" / "index").read_bytes(), self.git("stash", "list"), self.git("worktree", "list")))
        self.assertFalse((self.root / "left.txt").exists())
        self.assertEqual((self.root / "price.py").read_text(), RIGHT)

    def test_no_secrets_reach_it(self):
        self.write("price.py", RIGHT)
        show = f"{PY} -c 'import os, price; print(price.phone(100), os.environ.get(\"DATABASE_URL\"), os.path.exists(\".env\"))' > seen.txt; exit 3"
        self.write(".env", "DATABASE_URL=live\n")
        self.write(".gitignore", ".env\n")
        code, out = self.prove("same", show + "$(cat seen.txt | grep -c live)", DATABASE_URL="live")
        self.assertIn("30", out.split("exit code")[1])
        _, out = self.prove("same", show + "$(cat seen.txt | grep -c live)", "--env", "DATABASE_URL", DATABASE_URL="live")
        self.assertIn("31", out.split("exit code")[1])

    def test_it_says_when_it_cant_tell(self):
        self.assertIn("nothing differs", self.prove("same", "true")[1])
        self.write("price.py", RIGHT)
        for command, more, word in (("no-such-program-here", (), "can't be started"), (f"{PY} -c 'import time; time.sleep(9)'", ("--wait", "1"), "wasn't done after 1 seconds"), ("true", ("--old", "nowhere"), "no version called nowhere")):
            code, out = self.prove("same", command, *more)
            self.assertEqual(code, 2, out)
            self.assertIn(word, out)

    def test_old_tests_against_the_new_code(self):
        self.write("test_it.py", "import price\nassert price.phone(100) == 95\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "two")
        self.write("price.py", JOINED)
        self.write("test_it.py", "import price\nassert price.phone(100) == 100\n")
        code, out = self.prove("same", f"{PY} test_it.py")
        self.assertEqual(code, 0, out)
        self.assertIn("--keep test_it.py", out)
        self.assertEqual(self.prove("same", f"{PY} test_it.py", "--keep", "test_it.py")[0], 1)

    def test_guards(self):
        self.write("price.py", OLD.replace("    return n\n\n\ndef phone", "    if n < 0:\n        raise ValueError(n)\n    return n\n\n\ndef phone"))
        weak = self.write("test_it.py", "import price\nassert price.web(200) == 195\n")
        code, out = self.prove("guards", f"{PY} test_it.py")
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"^NOT GUARDED")
        self.assertIn("as it was before", out)
        weak.write_text(weak.read_text() + "assert price.web(0) == 0\nfor n in (-1, -2):\n    try:\n        price.web(n)\n    except ValueError:\n        continue\n    raise SystemExit('no error')\n")
        code, out = self.prove("guards", f"{PY} test_it.py")
        self.assertEqual(code, 0, out)

    def test_side_by_side_gives_the_same(self):
        self.write("price.py", RIGHT)
        self.write("test_it.py", "import price\nassert price.phone(100) == 95\n")
        cut = lambda r: (r[0], re.sub(r"\(\d+\.\d s a run\)", "", r[1]))  # noqa: E731
        for question, more in (("same", self.probe()), ("guards", ())):
            command = f"{PY} probe.py" if question == "same" else f"{PY} test_it.py"
            one, many = (self.prove(question, command, "--at-once", n, *more) for n in ("1", "4"))
            self.assertRegex(one[1], r"noticed [1-9]")
            self.assertEqual(cut(one), cut(many))

    def test_guards_need_tests_that_pass(self):
        self.write("price.py", RIGHT)
        code, out = self.prove("guards", f"{PY} -c 'raise SystemExit(1)'")
        self.assertEqual(code, 2, out)
        self.assertIn("have to pass", out)

    def test_a_fault_of_your_own(self):
        self.write("price.py", RIGHT)
        self.write("test_it.py", "import price\nassert price.phone(100) == 95\n")
        patch = self.root.parent / "x.patch"
        patch.write_text("--- a/price.py\n+++ b/price.py\n@@ -8,2 +8,2 @@\n def phone(n):\n-    return web(n, 100)\n+    return web(n, 101)\n")
        code, out = self.prove("guards", f"{PY} test_it.py", "--break", str(patch))
        self.assertEqual(code, 0, out)
        patch.write_text(patch.read_text().replace("101", "99"))
        self.assertEqual(self.prove("guards", f"{PY} test_it.py", "--break", str(patch))[0], 1)
        patch.write_text("--- a/price.py\n+++ b/price.py\n@@ -1 +1 @@\n-nothing like it\n+x\n")
        self.assertEqual(self.prove("guards", f"{PY} test_it.py", "--break", str(patch))[0], 2)

    def test_packages_of_the_project_come_from_the_copy(self):
        self.write("package.json", "{}")
        self.write("packages/mine/index.js", "old")
        self.write(".gitignore", "node_modules\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "two")
        self.write("packages/mine/index.js", "new")
        self.write("node_modules/other/index.js", "other")
        (self.root / "node_modules" / "@me").mkdir()
        os.symlink(os.path.join("..", "..", "packages", "mine"), str(self.root / "node_modules" / "@me" / "mine"))
        code, out = self.prove("same", "cat node_modules/@me/mine/index.js node_modules/other/index.js")
        self.assertEqual(code, 1, out)
        self.assertIn("-oldother", out)
        self.assertIn("+newother", out)

    def test_nothing_outside_the_project_is_replaced(self):
        self.write("price.py", RIGHT)
        mine = self.write("mine/keep.txt", "mine")
        for path in ("..", "../..", str(self.root.parent), "nowhere"):
            code, out = self.prove("same", f"{PY} probe.py", "--keep", path, *self.probe())
            self.assertEqual(code, 2, out)
        self.prove("same", f"{PY} probe.py", "--keep", str(self.root / "mine"), *self.probe())
        self.assertEqual(mine.read_text(), "mine")

    def test_a_command_that_installs_is_refused(self):
        self.write("price.py", RIGHT)
        for command in ("npm ci && npm test", "uv sync; pytest", "pip install -e . && pytest", "yarn && yarn test"):
            self.assertIn("installs packages", self.prove("same", command)[1])

    def differs(self, old, new, exit_code, word, *more):
        self.write("a.py", old)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "two")
        self.write("a.py", new)
        code, out = self.prove("same", f"{PY} a.py", *more)
        self.assertEqual(code, exit_code, out)
        self.assertIn(word, out)
        return out

    def test_only_what_changes_by_itself_is_chance(self):
        self.differs("def f(n): return n + 1\nprint('expires in 30 minutes', f(1))\n", "def f(n): return 1 + n\nprint('expires in 90 minutes', f(1))\n", 1, "+expires in 90 minutes 2")
        self.differs("import time\nprint(time.time_ns(), 'charged', 3 * 100)\n", "import time\nprint(time.time_ns(), 'charged', 3 * 90)\n", 1, "charged 270")
        self.differs("import time\nprint(time.time_ns())\nfor x in 'abc': print(x)\n", "import time\nprint(time.time_ns())\nfor x in 'cba': print(x)\n", 1, "+c")
        self.differs("import random\nprint(''.join(random.choices('abcdefgh', k=8)), 3 + 1)\n", "import random\nprint(''.join(random.choices('abcdefgh', k=8)), 1 + 3)\n", 0, "SAME")

    def test_chance_that_only_the_new_version_has_is_a_difference(self):
        self.differs("def key(n): return n * 1000 + 7\nprint('order', key(4))\n", "import random\ndef key(n): return random.randint(1000, 9999)\nprint('order', key(4))\n", 1, "from run to run now")
        self.differs("print(sorted({'ann', 'bob', 'cat', 'dan', 'eve', 'fay'}))\n", "print(list({'ann', 'bob', 'cat', 'dan', 'eve', 'fay'}))\n", 1, "from run to run now")

    def test_an_unsteady_old_version_shows_nothing(self):
        self.differs("import random\nfor _ in range(random.randint(1, 99)): print(_ * 2)\n", "import random\nfor _ in range(random.randint(1, 99)): print(2 * _)\n", 2, "differs from itself")

    def test_a_deleted_file_and_blank_lines_count(self):
        self.write("data.txt", "x")
        self.differs("import os\nprint(1 + 1)\n", "import os\nos.remove('data.txt')\nprint(1 + 1)\n", 1, "(deleted data.txt)")
        self.differs("print('a')\n", "print('a\\n')\n", 1, "DIFFERENT")

    def test_each_run_begins_like_the_first(self):
        self.write("data.txt", "x")
        self.differs("def f(n): return n + 1\nprint(f(1))\n", "def f(n): return 1 + n\nprint(f(1))\n", 0, "noticed")
        link = "" if NT else "ln -s a.py link && "  # there the bash of git copies instead, and the copies differ like a.py does
        code, out = self.prove("same", f"mkdir made && {link}rm data.txt && echo y > new.txt && chmod 500 made && {PY} a.py")
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"noticed (\d) of \1 faults")

    def test_when_nothing_can_be_broken_it_says_so(self):
        self.write("a.json", "{}")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "two")
        self.write("a.json", '{"limit": 1}')
        code, out = self.prove("same", "true")
        self.assertEqual(code, 2, out)
        self.assertIn("a.json", out)

    def test_the_name_of_the_folder_is_no_difference(self):
        self.differs("import os\ndef f(n): return n + 1\nprint(os.path.basename(os.getcwd()), f(1))\n", "import os\ndef f(n): return 1 + n\nprint(os.path.basename(os.getcwd()), f(1))\n", 0, "SAME")

    def test_files_with_keys_stay_out(self):
        self.write("price.py", RIGHT)
        self.write(".env", "KEY=live")
        code, out = self.prove("same", f"cat .env; {PY} probe.py", *self.probe())
        self.assertNotIn("live", out)
        self.assertIn("keys may stand in there", out)

    def test_guards_says_what_it_didnt_try(self):
        self.write("many.py", "".join(f"def f{n}(a):\n    return a > {n}\n\n\n" for n in range(30)))
        self.write("test_it.py", "import many\nfor n in range(30):\n    f = getattr(many, f'f{n}')\n    assert f(n + 1) is True and f(n) is False\n")
        code, out = self.prove("guards", f"{PY} test_it.py", "--breaks", "4")
        self.assertEqual(code, 2, out)
        self.assertRegex(out, r"^PARTLY(?s:.*)In 26 more changed places")

    def test_a_patch_that_renames(self):
        self.write("b.py", "print(1)\n")
        self.write("test_it.py", "import price\n")
        patch = self.root.parent / "x.patch"
        patch.write_text("diff --git a/b.py b/c.py\nsimilarity index 100%\nrename from b.py\nrename to c.py\n")
        code, out = self.prove("guards", f"{PY} -c 'import price, b'", "--break", str(patch), "--break", str(patch))
        self.assertEqual(code, 0, out)

    def test_mark(self):
        self.assertIn("nothing is marked", self.prove("same", "true", "--old", "mark")[1])
        self.write("price.py", JOINED)
        self.assertEqual(self.prove("mark", "")[0], 0)
        self.write("price.py", JOINED.replace("return n\n", "return n + 0\n"))
        self.assertEqual(self.prove("same", f"{PY} probe.py", *self.probe())[0], 1)
        code, out = self.prove("same", f"{PY} probe.py", "--old", "mark", *self.probe())
        self.assertEqual(code, 0, out)
        self.assertEqual(self.prove("mark", "")[0], 0)
        self.assertRegex(" ".join(sorted(set(os.listdir(self.root / ".watchdawg" / "run")) - {"lock"})), r"^\.gitignore mark-\w{16} mark\.json receipts\.jsonl$")

    def test_a_branch_means_where_yours_left_it(self):
        main = self.git("symbolic-ref", "--short", "HEAD").strip()
        self.git("checkout", "-q", "-b", "mine")
        self.git("checkout", "-q", main)
        self.write("other.py", "print(1)\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "theirs")
        self.git("checkout", "-q", "mine")
        self.write("price.py", RIGHT)
        code, out = self.prove("same", f"{PY} probe.py; ls", "--old", main, *self.probe())
        self.assertEqual(code, 0, out)
        self.assertIn("where this branch left", out)

    def test_it_runs_where_it_is_called(self):
        self.write("app/a.py", "print(1 + 1)\n")
        code, out = self.prove("same", f"{PY} a.py", at="app")
        self.assertIn("(new version)" if code == 2 else "DIFFERENT", out)

    def test_ended_from_outside_it_leaves_nothing(self):
        self.write("price.py", RIGHT)
        with tempfile.TemporaryDirectory() as tmp:
            alone = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if NT else {}
            job = subprocess.Popen([sys.executable, "-B", str(SCRIPTS / "watchdawg.py"), "prove", "same", "--run", "sleep 7.123"], cwd=str(self.root), env=dict(os.environ, TMPDIR=tmp), stdout=subprocess.PIPE, **alone)
            for _ in range(200 if NT else 100):
                if any(Path(tmp).glob("watchdawg-*/old/out")):
                    break
                time.sleep(0.05)
            job.send_signal(signal.CTRL_BREAK_EVENT if NT else signal.SIGTERM)
            out = job.communicate(timeout=20 if NT else 5)[0].decode()
            self.assertEqual(job.returncode, 130, out)
            self.assertEqual(os.listdir(tmp), [])

    def test_chance_is_held_by_its_place(self):
        both = "def total(xs):\n    return {}\n\n\nimport os, time\nprint(os.urandom(4).hex())\nprint(time.time_ns())\n{}\n"
        self.differs(both.format("sum(xs)", "print(total([1, 2, 3]))"), both.format("sum(xs) + 40", "print(total([1, 2, 3]))"), 1, "+46")
        self.differs(both.format("sum(xs)", "print(f'took {time.time_ns()} ns, limit 5s')"), both.format("sum(xs)", "print(f'took {time.time_ns()} ns, limit 9000s')"), 1, "limit 9000s")
        workers = "import os\nprint(*(['worker a', 'worker b'][::-1 if os.urandom(1)[0] % 2 else 1]), sep='\\n')\nfor x in sorted([3, 1, 2]{}): print('row', x)\n"
        self.assertNotEqual(self.prove("same", f"{PY} a.py", "--old", "HEAD")[0], 0)
        self.write("a.py", workers.format(""))
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "two")
        self.write("a.py", workers.format(", reverse=True"))
        self.assertNotIn("SAME", self.prove("same", f"{PY} a.py")[1])

    def test_nothing_outside_is_written_through_a_hard_link(self):
        mine = self.root.parent / "mine.txt"
        mine.write_text("mine")
        self.write("data.txt", "x")
        link = f"import os\nos.remove('data.txt')\nos.link({str(mine)!r}, 'data.txt')\n"
        self.differs(link + "print(1 + 1)\n", link + "print(2)\n", 0, "")
        self.assertEqual(mine.read_text(), "mine")

    @unittest.skipIf(NT, "Windows has no such rights")
    def test_rights_and_closed_folders(self):
        self.write("data.txt", "x")
        self.differs("import os\nprint(1 + 1)\nos.chmod('data.txt', 0o600)\n", "import os\nprint(2)\nos.chmod('data.txt', 0o666)\n", 1, "rights of data.txt")
        self.write("deep/inner/x.txt", "x")
        shut = "import os\nos.makedirs('new/a')\nopen('new/a/b', 'w').close()\nos.chmod('new/a', 0o500)\nos.chmod('new', 0)\nos.chmod('data.txt', 0o400)\nos.chmod('deep/inner', 0)\n"
        self.differs(shut + "print(1 + 1)\n", shut + "print(2)\n", 0, "")

    def test_letters_that_are_not_utf8_count(self):
        """An old ä and an old ö look the same once both have become a question mark."""
        text = "import sys\nprint(1 + 1, flush=True)\nsys.stdout.buffer.write('{0}'.encode('latin-1'))\nopen('old.txt', 'wb').write('{0}'.encode('latin-1'))\n"
        out = self.differs(text.format("\\xe4"), text.format("\\xf6"), 1, "DIFFERENT")
        self.assertIn("+(wrote old.txt) \\xf6", out)

    def test_a_command_arrives_as_it_was_written(self):
        self.write("price.py", RIGHT)
        code, out = self.prove("same", f"""test "$(printf '%s' 'a\\\\b "c" $d' | wc -c | tr -d ' ')" = 11 && {PY} probe.py | grep -v 'x\\\\y'""", *self.probe())
        self.assertEqual(code, 0, out)
        self.assertNotIn("fails in both", out)

    def test_what_a_command_leaves_running_is_ended(self):
        self.write("price.py", RIGHT)
        with tempfile.TemporaryDirectory() as tmp:
            begun = time.time()
            code, out = self.prove("same", f"(sleep 97 &) ; {PY} probe.py", *self.probe(), TMPDIR=tmp)
            self.assertEqual(code, 0, out)
            self.assertLess(time.time() - begun, 60)
            self.assertEqual(os.listdir(tmp), [])

    def test_a_patch_with_the_line_ends_of_windows(self):
        self.write("price.py", RIGHT)
        self.write("test_it.py", "import price\nassert price.phone(100) == 95\n")
        patch = self.root.parent / "x.patch"
        patch.write_bytes(b"--- a/price.py\r\n+++ b/price.py\r\n@@ -8,2 +8,2 @@\r\n def phone(n):\r\n-    return web(n, 100)\r\n+    return web(n, 101)\r\n")
        code, out = self.prove("guards", f"{PY} test_it.py", "--break", str(patch))
        self.assertEqual(code, 0, out)

    def test_where_it_ran_is_no_difference(self):
        """However a program writes the place: the two copies lie in different ones."""
        self.differs("import json, os, pathlib\ndef f(n): return n + 1\nhere = pathlib.Path.cwd()\nprint(here, here.as_posix(), json.dumps(str(here)), repr(str(here / 'x')), f(1))\n",
                     "import json, os, pathlib\ndef f(n): return 1 + n\nhere = pathlib.Path.cwd()\nprint(here, here.as_posix(), json.dumps(str(here)), repr(str(here / 'x')), f(1))\n", 0, "SAME")
        self.assertEqual(self.prove("same", f"pwd; ls -d \"$PWD\"/a.py; {PY} a.py")[0], 0)

    def test_guards_names_what_no_fault_reached(self):
        self.write("test_price.py", "import unittest, more\nclass T(unittest.TestCase):\n    def test(self): self.assertEqual(more.up(1), 2)\n")
        self.write("more.py", "def up(n):\n    return n + 1\n\n\ndef keep(user):\n    user.name = 'x'\n\n\ndef drop(user):\n    user.delete()\n")
        code, out = self.prove("guards", f"{PY} -m unittest -q test_price")
        self.assertEqual(code, 1, out)
        self.assertIn("user.delete() -> pass", out)
        self.assertIn("def keep(user):", out)

    def test_tests_that_begin_to_fail_by_themselves(self):
        count = self.root.parent / "count"
        self.write("test_price.py", f"import unittest, price\nclass T(unittest.TestCase):\n    def test(self):\n        with open({str(count)!r}, 'a') as f: f.write('x')\n        self.assertLess(len(open({str(count)!r}).read()), 4)\n        self.assertEqual(price.web(200), 195)\n")
        self.write("price.py", RIGHT)
        code, out = self.prove("guards", f"{PY} -m unittest -q test_price")
        self.assertEqual(code, 2, out)
        self.assertIn("without any fault", out)

    def test_which_commands_install(self):
        for command in ("npm ci && npm test", "uv sync; pytest", ".venv/bin/pip3.11 install x", "python3 -m pip install -e . && pytest", "yarn --frozen-lockfile && yarn test", "npm --prefix web install", "bash -c 'npm install'", "CI=1 pnpm i"):
            self.assertTrue(prove.installs(command), command)
        for command in ("npm test", "node scripts/check-yarn", "pnpm update-snapshots", "echo 'pip install x' && pytest", "yarn build", "npm run install-check", "pytest -k 'pip install'", "it's"):
            self.assertFalse(prove.installs(command), command)

    def test_receipts(self):
        self.write("price.py", RIGHT)
        self.prove("same", f"{PY} probe.py", *self.probe())
        line = json.loads((self.root / ".watchdawg" / "run" / "receipts.jsonl").read_text())
        self.assertEqual((line["verdict"], line["exit"], line["asked"]), ("SAME", [0, 0], "same"))


@unittest.skipUnless(NT, "only Windows forbids links")
class WithoutLinks(unittest.TestCase):
    """On Windows only administrators and developers may make links. These tests act as if this were nobody of the two."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        (self.root / "mine").mkdir()
        (self.root / "mine/a.txt").write_text("mine")
        (self.root / "copy").mkdir()
        forbidden = mock.patch("os.symlink", side_effect=OSError(1314, "A required privilege is not held by the client"))
        forbidden.start()
        self.addCleanup(forbidden.stop)

    def test_a_folder_gets_a_junction_and_nothing_behind_it_is_touched(self):
        self.assertFalse(windows.link(self.root / "mine", self.root / "copy/there"))
        self.assertEqual((self.root / "copy/there/a.txt").read_text(), "mine")
        self.assertTrue(windows.is_link(self.root / "copy/there"))
        known = prove.state(self.root / "copy")
        self.assertEqual([(n, x[0]) for n, x in known.items()], [("there", "link")])
        prove.remove(self.root / "copy/there")  # a run may take it away, and then it is put back
        self.assertFalse(windows.link(known["there"][1], self.root / "copy/there"))
        self.assertEqual((self.root / "copy/there/a.txt").read_text(), "mine")
        self.assertEqual(prove.state(self.root / "copy"), known)
        prove.remove(self.root / "copy")
        self.assertFalse((self.root / "copy").exists())
        self.assertEqual((self.root / "mine/a.txt").read_text(), "mine")

    def test_a_file_is_copied_and_a_link_of_git_becomes_text(self):
        self.assertTrue(windows.link(self.root / "mine/a.txt", self.root / "copy/a.txt"))
        self.assertEqual((self.root / "copy/a.txt").read_text(), "mine")
        self.assertTrue(windows.link("../mine/a.txt", self.root / "copy/link", as_git=True))
        self.assertEqual((self.root / "copy/link").read_text(), "../mine/a.txt")

    def test_a_whole_run_goes_well_and_leaves_the_packages_alone(self):
        project = self.root / "project"
        git = lambda *args: subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.org", *args], cwd=project, check=True, capture_output=True)  # noqa: E731
        for name, text in (("package.json", "{}"), (".gitignore", "node_modules\nvenv\n"), ("packages/mine/index.js", "old"), ("node_modules/other/index.js", "other"), ("node_modules/.bin/tool", "tool"), ("venv/lib.txt", "lib")):
            (project / name).parent.mkdir(parents=True, exist_ok=True)
            (project / name).write_text(text)
        (project / "node_modules/@me").mkdir()
        windows.link(project / "packages/mine", project / "node_modules/@me/mine")  # a junction, as npm makes them there
        git("init", "-q", ".")
        git("add", "-A")
        git("commit", "-q", "-m", "one")
        (project / "packages/mine/index.js").write_text("new")
        forbid = "import os, runpy, sys\ndef no(*_, **__): raise OSError(1314, 'A required privilege is not held by the client')\nos.symlink = no\nsys.argv = sys.argv[1:]\nsys.path.insert(0, os.path.dirname(sys.argv[0]))\nrunpy.run_path(sys.argv[0], run_name='__main__')"
        r = subprocess.run([sys.executable, "-B", "-c", forbid, str(SCRIPTS / "watchdawg.py"), "prove", "same", "--run", "cat node_modules/@me/mine/index.js node_modules/other/index.js node_modules/.bin/tool venv/lib.txt; echo x > node_modules/.bin/tool"],
                           cwd=project, capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("-oldothertoollib", r.stdout)
        self.assertIn("+newothertoollib", r.stdout)
        self.assertEqual([(project / x).read_text() for x in ("packages/mine/index.js", "node_modules/other/index.js", "node_modules/.bin/tool", "venv/lib.txt")], ["new", "other", "tool", "lib"])

    def test_what_is_read_only_goes_too(self):
        (self.root / "copy/deep").mkdir()
        for name in ("a.txt", "deep/b.txt"):
            (self.root / "copy" / name).write_text("x")
            (self.root / "copy" / name).chmod(0o444)
        prove.remove(self.root / "copy/a.txt")
        prove.remove(self.root / "copy")
        self.assertFalse((self.root / "copy").exists())


class Breaks(unittest.TestCase):
    def made(self, name, text):
        return [f"{b.was}>{b.now}" for b in prove.breaks("new", name, text, set(range(1, 99)), prove.valid)]

    def test_only_code_is_broken(self):
        self.assertEqual(self.made("a.py", "x = 'a == 1'  # 2 < 3\n"), [])
        self.assertEqual(self.made("a.py", '"""\n1 == 2\n"""\n'), [])
        self.assertEqual(self.made("a.ts", "const a: Map<string, number> = new Map();\nimport x from 'y';\n"), [])

    def test_the_telling_ones_first(self):
        self.assertEqual(self.made("a.py", "if a == 1 and b:\n    pass\n"), ["==>!=", "and>or"])
        self.assertEqual(self.made("a.js", "return total;\n"), ["total>null"])

    def test_none_that_wouldnt_compile(self):
        for b in prove.breaks("new", "a.py", "def f(a, *b):\n    return a if a else b\n", {1, 2}, prove.valid):
            compile(b.text, "a.py", "exec")


if __name__ == "__main__":
    unittest.main()
