"""Tests of scripts/slop.py: what stands out in new lines, and what has to be left alone. Run: python3 -m unittest discover tests"""

import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "review" / "scripts"))
import least  # noqa: E402
import slop  # noqa: E402

KEY = "AKIA" + "Q3EGRT5YHNBVCDSW"  # in two parts, so that nobody takes this file for a leak


def kinds(name, text, old="", rules=()):
    return [p.kind for p in slop.points(name, text, old, rules)]


class Lines(unittest.TestCase):
    def each(self, kind, cases):
        """Of each pair the first is slop, and the second looks like it and is right."""
        for name, bad, good in cases:
            with self.subTest(bad):
                self.assertEqual(kinds(name, bad), [kind])
            with self.subTest(good):
                self.assertEqual(kinds(name, good), [])

    def test_what_is_asked_once_for_each(self):
        each = "async function f(ids) {{\n  for (const {} of ids) {{\n    {}\n  }}\n}}\n".format
        self.each("one by one", [
            ("a.py", "def f(ids):\n    return [User.objects.get(pk=i) for i in ids]\n", "def f(ids):\n    return [cache.get(i) for i in User.objects.filter(pk__in=ids)]\n"),
            ("a.py", "def f(cur, ids):\n    for i in ids:\n        cur.execute('SELECT a FROM b WHERE id=%s', (i,))\n", "def f(cur, ids):\n    for i in ids:\n        cur.execute('UPDATE b SET a=1 WHERE id=%s', (i,))\n"),
            ("a.py", "def f(session, ids):\n    for i in ids:\n        session.scalar(select(User).where(User.id == i))\n", "def f(session, batches):\n    for batch in batches:\n        session.scalars(select(User).where(User.id.in_(batch)))\n"),
            ("a.py", "def f(session, ids):\n    for i in ids:\n        session.get(User, i)\n", "def f(session, urls):\n    for i in urls:\n        session.get(i)\n"),
            ("a.py", "def f(cur, ids):\n    for i in ids:\n        cur.execute('SELECT a FROM b WHERE id=%s', (i,))\n", "def f(cur, ids):\n    for i in ids:\n        # each has a database of its own\n        cur.execute('SELECT a FROM b WHERE id=%s', (i,))\n"),
            ("a.ts", each("id", "await prisma.user.findUnique({ where: { id } });"), each("id", "await send(id);")),
            ("a.ts", each("id", "await db.query(`SELECT a FROM b WHERE id = $1`, [id]);"), each("id", "seen.add(id);") + "await db.query(`SELECT a FROM b WHERE id = ANY($1)`, [ids]);\n"),
            ("a.ts", each("{ id }", "await supabase.from('b').select('a').eq('id', id);"), each("id", "await prisma.user.findUnique({ where: { name } });")),
            ("a.ts", "const f = (ids) => Promise.all(ids.map(async (id) => await prisma.user.findUnique({ where: { id } })));\n", "const f = (pages) => Promise.all(pages.map(async (page) => await prisma.user.findMany({ skip: page })));\n")])
        self.each("one by one", [
            ("a.py", "def f(entries):\n    for e in entries:\n        User.objects.get(pk=e)\n", "def f(tries):\n    for e in tries:\n        User.objects.get(pk=e)\n"),
            ("a.py", "def f(ids):\n    for i in ids:\n        User.objects.get(pk=i)\n", "def f(ids):\n    for i in ids:\n        User.objects.get(pk=i)  # five at most, and each is locked\n"),
            ("a.ts", each("id", "await supabase.from('b').select('a').eq('id', id)\n    done()"), each("id", "const all = await supabase.from('b').select('a')\n    show(id)")),
            ("a.ts", each("id", "await userModel.findById(id);"), each("text", "await this.chatModel.create({ text });"))])
        for head, one in (("for (const o of orders\n  .filter((x) => x.open)\n  .map((x) => x)) {", 1), ("for (const v of vegetables) {", 1), ("for (const t of userTables) {", 0), ("for (let p of maxTries) {", 0), ("for (const p of pages) {", 0)):
            name = head.split()[2]
            text = f"{head}\n  const a = await prisma.user.findMany({{ where: {{ id: {name}.id }} }});\n}}\n"
            self.assertEqual(len(list(least.asked_in_scripts(text, text))), one, head)
        text = "for (const id of ids) {\n  const { data } = await supabase.from('a').select('a').returns<Row[]>().eq('id', id);\n}\n"
        self.assertEqual(len(list(least.asked_in_scripts(text, text))), 1)
        text = "await inChunks(ids)\n  .map(async (some) => await prisma.user.findMany({ where: { id: { in: some } } }));\n"
        self.assertEqual(len(list(least.asked_in_scripts(text, text))), 0)
        text = "for (const id of ids) {\n  const a = await prisma.user.findMany({ take: 5 }).catch((e) => report(id, e));\n}\n"
        self.assertEqual(len(list(least.asked_in_scripts(text, text))), 0)
        packed, begun = "const x = [" + "a.b(c)." * 20000 + "d];\n", time.time()
        self.assertEqual(list(least.asked_in_scripts(packed, packed)), [])
        self.assertLess(time.time() - begun, 3)  # it takes a fraction of a second, and once took minutes
        self.assertEqual(kinds("migrations/a.py", "def f(ids):\n    return [User.objects.get(pk=i) for i in ids]\n"), [])

    def test_what_the_language_has_already(self):
        self.each("built in", [
            ("a.py", "def is_leap(y):\n    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)\n", "def is_leap(y):\n    return calendar.isleap(y)\n"),
            ("a.py", "def deep_copy(x):\n    if isinstance(x, dict):\n        return {k: deep_copy(v) for k, v in x.items()}\n    return x\n", "def deep_copy(folder):\n    if isinstance(folder, str):\n        return shutil.copytree(folder, folder + '.bak')\n    return None\n"),
            ("a.py", "def deep_copy(profile):\n    if isinstance(profile, dict):\n        return {k: deep_copy(v) for k, v in profile.items()}\n    return profile\n", "def median(xs):\n    xs = sorted(xs)\n    return xs[len(xs) // 2]\n"),
            ("a.ts", "const copy = JSON.parse(JSON.stringify(form));\n", "const useForm = defineStore('form', { actions: { copy() { return JSON.parse(JSON.stringify(this.form)); } } });\n"),
            ("a.ts", "const copy = JSON.parse(JSON.stringify(form));\n", "const copy = JSON.parse(JSON.stringify(form)); // the server sees it in just this form\n"),
            ("a.ts", "const copy = JSON.parse(JSON.stringify(form));\n", "const form = reactive({ a: 1 });\nconst copy = JSON.parse(JSON.stringify(form));\n"),
            ("a.ts", "export const unique = (xs) => xs.filter((x, i) => xs.indexOf(x) === i);\n", "export const unique = (prefix) => prefix + Date.now();\n"),
            ("a.ts", "export function deepClone(x) {\n  return JSON.parse(JSON.stringify(x));\n}\n", "export function read(x) {\n  return JSON.parse(x);\n}\n"),
            ("a.ts", "export function generateUUID() {\n  return 'xxxx'.replace(/x/g, () => (Math.random() * 16 | 0).toString(16));\n}\n", "export function uuid(params) {\n  return check(params, /^[0-9a-f-]+$/);\n}\n"),
            ("a.ts", "export function padLeft(x, n) {\n  while (x.length < n) x = '0' + x;\n  return x;\n}\n", "export function padLeft(x, n) {\n  return x.padStart(n, '0');\n}\n"),
            ("a.ts", "export const unique = (xs) => xs.filter((x, i) => xs.indexOf(x) === i);\n", "export const unique = (xs) => {\n  const seen = {};\n  return xs.filter((x) => !seen[x.id] && (seen[x.id] = true));\n};\n")])

    def test_errors_that_nobody_hears_of(self):
        self.each("swallowed", [
            ("a.py", "try:\n    go()\nexcept Exception:\n    pass\n", "try:\n    go()\nexcept KeyError:\n    pass\n"),
            ("a.py", "def load():\n    try:\n        return go()\n    except:\n        return []\n", "def load():\n    try:\n        return go()\n    except Exception:\n        log.exception('x')\n        return []\n"),
            ("a.py", "try:\n    go()\nexcept (ValueError, Exception):\n    pass\n", "try:\n    go()\nexcept Exception:\n    pass  # a missing icon stops nobody\n"),
            ("a.py", "def load():\n    try:\n        return go()\n    except Exception:\n        return False\n", "def is_open():\n    try:\n        return go()\n    except Exception:\n        return False\n"),
            ("a.ts", "try { go(); } catch (e) {}\n", "try { go(); } catch (e) { report(e); }\n"),
            ("a.ts", "try {\n  go();\n} catch {\n  return null;\n}\n", "try {\n  go();\n} catch {\n  // the file may be gone already\n}\n"),
            ("a.js", "save().catch(() => {});\n", "save().catch((e) => report(e));\n"),
            ("A.java", "try { go(); } catch (IOException e) { }\n", "try { go(); } catch (IOException e) { throw new X(e); }\n"),
            ("a.go", "func load() (int, error) {\n\tx, err := go_()\n\tif err != nil {\n\t\treturn 0, nil\n\t}\n\treturn x, nil\n}\n", "func load() (int, error) {\n\tx, err := go_()\n\tif err != nil {\n\t\treturn 0, err\n\t}\n\treturn x, nil\n}\n"),
            ("a.go", "func f() {\n\tif err := go_(); err != nil {\n\t}\n}\n", "func f() *T {\n\tif err := go_(); err != nil {\n\t\treturn nil\n\t}\n\treturn t\n}\n"),
            ("a.rs", "match go() {\n    Ok(x) => use_it(x),\n    Err(_) => {}\n}\n", "match go() {\n    Ok(x) => use_it(x),\n    Err(e) => return Err(e),\n}\n"),
            ("a.rb", "begin\n  go\nrescue => e\nend\n", "begin\n  go\nrescue KeyError\n  nil\nend\n"),
            ("a.rb", "x = go rescue nil\n", "x = go\n")])

    def test_checks_that_were_switched_off(self):
        self.each("silenced", [
            ("a.ts", "// @ts-ignore\ngo(1);\n", "// @ts-ignore: the types of this package are wrong, issue 12\ngo(1);\n"),
            ("a.js", "// eslint-disable-next-line no-eval\ngo();\n", "// eslint-disable-next-line no-eval -- the text is our own\ngo();\n"),
            ("a.py", "x = go()  # type: ignore\n", "import x  # noqa: E402\n"),
            ("a.ts", "const x = go() as any;\n", "const many = company as Company;\n"),
            (".github/workflows/a.yml", "      - run: npm test || true\n", "      - run: npm test\n")])

    def test_any_is_no_news_where_it_is_used_already(self):
        old = "const a = go() as any;\n"
        self.assertEqual(kinds("a.ts", old + "const b = go() as any;\n", old), [])

    def test_tests_that_check_nothing(self):
        self.each("no check", [
            ("test_a.py", "def test_total():\n    total([1])\n", "def test_total():\n    assert total([1]) == 1\n"),
            ("test_a.py", "def test_total():\n    total([1])\n    print('ok')\n", "def test_total():\n    with pytest.raises(ValueError):\n        total([1])\n"),
            ("test_a.py", "def test_total():\n    x = total([1])\n    assert True\n".replace("def test_total():\n    x = total([1])\n    ", ""), "assert total([1])\n"),
            ("a.test.ts", "it('adds', () => {\n  add(1, 2);\n});\n", "it('adds', () => {\n  expect(add(1, 2)).toBe(3);\n});\n"),
            ("a.test.ts", "it('adds', () => {\n  add(1, 2);\n  expect(true).toBe(true);\n});\n", "it.each([1])('adds', (n) => {\n  assert.equal(n, 1);\n});\n")])

    def test_a_check_in_a_helper_counts(self):
        self.assertEqual(kinds("test_a.py", "def same(a, b):\n    assert a == b\n\n\ndef test_total():\n    same(total([1]), 1)\n"), [])
        self.assertEqual(kinds("test_a.py", "class T(Base):\n    def test_total(self):\n        self.compare(total([1]), 1)\n"), [])

    def test_stand_ins(self):
        self.each("placeholder", [
            ("a.py", "def pay():\n    # TODO: implement the real call\n    return go()\n", "def pay():\n    # TODO(ana): faster with an index\n    return go()\n"),
            ("a.py", "def pay():\n    raise NotImplementedError\n", "class A:\n    def pay(self):\n        raise NotImplementedError\n"),
            ("a.ts", "// In a real app this would call the server\nconst x = go();\n", "// The server sends an empty list when nobody is there\nconst x = go();\n"),
            ("a.ts", "throw new Error('Not implemented');\n", "throw new Error('Not found');\n"),
            ("a.py", "KEY = 'your-api-key'\n", "KEY = os.environ['API_KEY']\n")])

    def test_code_that_was_left_out(self):
        self.each("left out", [
            ("a.ts", "function a() {\n  // ... rest of the code ...\n}\n", "function a(...rest) {\n  go(...rest);\n}\n"),
            ("a.py", "def a():\n    # ... existing code ...\n    go()\n", "def a():\n    # the remaining rows belong to the next page\n    go()\n")])

    def test_comments_that_say_nothing(self):
        self.each("echo", [
            ("a.py", "# Create the user\nuser = create_user(name)\n", "# Create the user first, the mail needs the id\nuser = create_user(name)\n"),
            ("a.ts", "// Return the result\nreturn result;\n", "// Rounded down: the bank does it too\nreturn result;\n")])
        self.each("diary", [
            ("a.py", "# Added retry logic as requested\ngo()\n", "# Added up per day, because the bank does it so\ngo()\n"),
            ("a.ts", "// NEW: validate input\ngo();\n", "// new-style classes only\ngo();\n")])

    def test_what_is_dangerous(self):
        self.each("unsafe", [
            ("a.py", "requests.get(url, verify=False)\n", "requests.get(url, verify=True)\n"),
            ("a.py", "db.execute(f\"SELECT * FROM users WHERE id = {user}\")\n", "db.execute(\"SELECT * FROM users WHERE id = %s\", (user,))\n"),
            ("a.ts", "db.query(`SELECT * FROM users WHERE id = ${id}`);\n", "db.query('SELECT * FROM users WHERE id = $1', [id]);\n"),
            ("a.py", "subprocess.run(f\"ls {folder}\", shell=True)\n", "subprocess.run(['ls', folder])\n"),
            ("a.ts", "const token = Math.random().toString(36);\n", "const delay = Math.random() * 100;\n"),
            ("a.py", "x = eval(text)\n", "model.eval()\n")])

    def test_a_key_is_named_and_not_repeated(self):
        found = slop.points("settings.yml", f"key: {KEY}\n")
        self.assertEqual([p.kind for p in found], ["secret"])
        self.assertNotIn(KEY, slop.shown(found))

    def test_leftovers(self):
        self.each("leftover", [
            ("a.ts", "debugger;\n", "const debugger_ = 1;\n"),
            ("a.test.ts", "it.only('adds', () => { expect(1).toBe(one()); });\n", "it('adds', () => { expect(1).toBe(one()); });\n"),
            ("a.py", "import pdb; pdb.set_trace()\n", "x = trace()\n")])

    def test_only_new_lines_count(self):
        old = "try:\n    go()\nexcept Exception:\n    pass\n"
        self.assertEqual(kinds("a.py", old + "x = 1\n", old), [])

    def test_words_in_a_text_are_no_code(self):
        self.assertEqual(kinds("a.ts", "const help = 'try { go(); } catch (e) {}';\n"), [])
        self.assertEqual(kinds("a.py", "HELP = 'it.only(1)', '# type: ignore', 'debugger;'\n"), [])
        self.assertEqual(kinds("a.py", "HELP = '''\ntry:\n    go()\nexcept Exception:\n    pass\n'''\n"), [])

    def test_code_that_cannot_be_read_stops_nothing(self):
        for text in ("def a(:\n", "it('x', () => {", "\0", "catch {" * 2000):
            for name in ("a.py", "a.test.ts"):
                self.assertLessEqual({p.name for p in slop.points(name, text)}, {name})

    def test_every_kind_says_what_to_do(self):
        text = "".join(Path(slop.__file__).with_name(x).read_text("utf-8") for x in ("slop.py", "cheat.py", "calls.py", "watch.py", "least.py"))
        for kind in slop.KINDS:
            self.assertGreaterEqual(text.count(f'"{kind}"'), 1 if kind in ("rule",) else 2 - (kind in ("claim", "copy", "drifted")), kind)

    def test_many_of_one_kind_are_one_point(self):
        text = slop.shown(slop.points("a.ts", "a().catch(() => {});\nb().catch(() => {});\n"))
        self.assertEqual(text.count("\n"), 0)
        self.assertIn("also line 2", text)


if __name__ == "__main__":
    unittest.main()
