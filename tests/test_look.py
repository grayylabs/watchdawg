"""Tests of scripts/look.py, what a change should have looked at. Run: python3 -m unittest discover tests"""

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skills" / "review" / "scripts"))
import look  # noqa: E402

COPY = """def {name}(order, user, now):
    if order['owner'] != user:
        raise PermissionError('not yours')
    if order['total'] {sign} 100:
        order['total'] = order['total'] * 0.9
    age = now - order['paid_at']
    if age > 30 * 86400:
        return None
    left = sum(line['price'] * line['count'] for line in order['lines'])
    return {{'cents': min(order['total'], left), 'age': age, 'owner': user}}
"""

TS = """export async function {name}(db, orderId, user) {{
  const row = await db.fetch("SELECT * FROM orders WHERE id = ?", orderId);
  if (!row) {{
    throw new Error("no such row " + orderId);
  }}
  if (row.owner !== user.id && !user.admin) {{
    throw new Error("not allowed");
  }}
  for (let i = 0; i < row.items.length; i++) {{
    await db.run("UPDATE orders SET n = ? WHERE id = ?", i, row.items[i].id);
  }}
  return {{ ok: true, id: row.id, total: row.price + row.tax }};
}}
"""


class Project(unittest.TestCase):
    when = 1700000000

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.git("init", "-q", ".")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.org", "-c", "commit.gpgsign=false", *args], cwd=self.root, check=True, capture_output=True, env=dict(os.environ, GIT_COMMITTER_DATE=f"{self.when} +0000"))

    def commit(self, message, **files):
        for name, text in files.items():
            file = self.root / name.replace("__", "/").replace("_dot_", ".")
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text)
        self.git("add", "-A")
        self.when += 86400
        self.git("commit", "-q", "-m", message)


class Reading(Project):
    """How the project's files are read, whoever asks."""

    def test_nothing_is_fetched(self):
        repo = look.Repo(self.root)
        self.git("config", "protocol.ext.allow", "always")
        repo.git("fetch", f"ext::touch {self.root}/ran")
        self.assertFalse((self.root / "ran").exists())
        self.assertEqual(repo.env["GIT_NO_LAZY_FETCH"], "1")

    def test_a_folder_that_became_a_link(self):
        with tempfile.TemporaryDirectory() as other:
            self.commit("one", **{"d/a.py": "x = 1\n"})
            Path(other, "a.py").write_text("def secret_inside(): pass\n")
            (self.root / "d" / "a.py").unlink()
            (self.root / "d").rmdir()
            (self.root / "d").symlink_to(other)
            self.assertEqual(look.Repo(self.root).raw("d/a.py"), "")

    def test_hostile_text_takes_no_time(self):
        begun, many = time.process_time(), 200_000
        for name, text in (("a.js", 'x = "' + '\\"' * (many // 2)), ("a.js", "x = 1 " + "/* " * (many // 3)), ("a.js", "`\\" * (many // 2)), ("a.js", "catch{/*\n" * (many // 9)), ("a.py", '"""\n' + "\'\'\'\n" * (many // 4)),
                           ("a.py", "from x import (\n" * (many // 16)), ("a.go", "func (\n" * (many // 7)), ("config.json", "{\n" + "\n" * many), ("a.ts", "import {\n" * (many // 9))):
            (self.root / "a").mkdir(exist_ok=True)
            (self.root / name).write_text(text)
            look.beside(self.root, {name: set(range(1, text.count("\n") + 2))}, gone={name: list(enumerate(text.split("\n"), 1))})
            (self.root / name).unlink()
        self.assertLess(time.process_time() - begun, 40)  # of our own, however busy the computer is


class Beside(Project):
    def test_new_code_that_exists_already(self):
        self.commit("one", web_dot_py=COPY.format(name="web", sign=">"), phone_dot_py=COPY.format(name="phone", sign=">"))
        new, lonely = look.beside(self.root, {"phone.py": set(range(1, 30))})
        self.assertEqual(len(new), 1)
        self.assertRegex(new[0], r"^phone.py:1-\d+ is new and \d+% the same as web.py")
        self.assertEqual(lonely, [])

    def test_only_one_copy_was_changed(self):
        self.commit("one", web_dot_py=COPY.format(name="web", sign=">="), phone_dot_py=COPY.format(name="phone", sign=">"))
        new, lonely = look.beside(self.root, {"web.py": {4}})
        self.assertEqual(new, [])
        self.assertIn("(line 4: `if order['total'] >= 100:`), its look-alike phone.py", lonely[0])

    def test_a_change_that_makes_them_the_same_is_none(self):
        self.commit("one", web_dot_py=COPY.format(name="web", sign=">"), phone_dot_py=COPY.format(name="phone", sign=">"))
        self.assertEqual(look.beside(self.root, {"web.py": {4}}), ([], []))

    def test_a_change_that_is_no_number(self):
        both = {"a.ts": TS.format(name="keep"), "b.ts": TS.format(name="drop")}
        for old, new, sign in (("row.owner !== user.id", "row.team !== user.team", "line 6"), ("n = ? WHERE", "n = 0 WHERE", "line 10"), ("  if (!row) {\n", "  if (!row) {\n    log(1);\n", "line 4")):
            with self.subTest(new):
                self.commit("one", **both)
                self.commit("two", **{"b.ts": both["b.ts"].replace(old, new)})
                new, lonely = self.scope()
                self.assertEqual((new, len(lonely)), ([], 1))
                self.assertRegex(lonely[0], rf"^b.ts:1-1\d was changed \({sign}: .*\), its look-alike a.ts:1-13 wasn't$")

    def test_a_line_that_went_away_in_one_copy(self):
        self.commit("one", a_dot_ts=TS.format(name="keep"), b_dot_ts=TS.format(name="drop"))
        self.commit("two", b_dot_ts=TS.format(name="drop").replace('    throw new Error("not allowed");\n', ""))
        self.assertEqual(self.scope(), ([], ['b.ts:1-12 was changed (it lost `throw new Error("not allowed");`), its look-alike a.ts:1-13 wasn\'t']))

    def test_code_that_only_moved_is_not_new(self):
        self.commit("one", a_dot_ts=TS.format(name="keep"), b_dot_ts=TS.format(name="drop"))
        self.commit("two", b_dot_ts=TS.format(name="drop").replace("  ", "\t"))
        self.assertEqual(self.scope(), ([], []))
        self.commit("three", b_dot_ts="export const z = 1;\n", c_dot_ts=TS.format(name="drop"))
        self.assertEqual(self.scope(), ([], []))

    def test_the_beginning_of_the_next_function_is_no_part_of_a_copy(self):
        after = "\nexport async function {}(a, b, c) {{\n  const x = {};\n}}\n"
        self.commit("one", a_dot_ts=TS.format(name="keep") + after.format("one", "1"), b_dot_ts=TS.format(name="keep") + after.format("two", "[2]"))
        self.commit("two", b_dot_ts=TS.format(name="keep") + after.format("three", "[2]"))
        self.assertEqual(self.scope()[1], [])

    def scope(self):
        """What the last commit changed, as `scope` hands it over."""
        added, gone = {}, {}
        for part in subprocess.run(["git", "diff", "-U0", "--no-renames", "HEAD~1", "HEAD"], cwd=self.root, capture_output=True, text=True).stdout.split("diff --git a/")[1:]:
            name, n = part.split(" ", 1)[0], 0
            for line in part.split("\n"):
                if line.startswith("@@ "):
                    n = max(1, int(line.split("+")[1].split(" ")[0].split(",")[0]))
                    n += line.split("+")[1].split(" ")[0].endswith(",0")
                elif line[:1] == "+" and line[:3] != "+++":
                    added.setdefault(name, set()).add(n)
                    n += 1
                elif line[:1] == "-" and line[:3] != "---":
                    gone.setdefault(name, []).append((n, line[1:]))
        return look.beside(self.root, added, gone=gone)


class Units(unittest.TestCase):
    def test_where_functions_end(self):
        self.assertEqual(look.units("def a(\n    x,\n):\n    return x\n\n\ndef b():\n    pass\n"), [("a", 1, 4), ("b", 7, 8)])
        self.assertEqual(look.units("export async function load(a) {\n  return a;\n}\nconst go = (x) => {\n  return x;\n};\n"), [("load", 1, 3), ("go", 4, 6)])


if __name__ == "__main__":
    unittest.main()
