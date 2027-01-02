"""Tests of scripts/calls.py, and of the later checks in slop.py: what is caught, and what looks like it and is right. Run: python3 -m unittest discover tests"""

import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_watchdawg import Project  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "review" / "scripts"))
import slop  # noqa: E402


class Pairs(unittest.TestCase):
    def pairs(self, kind, *rows):
        for name, bad, good in rows:
            for text, wanted in ((bad, [kind]), (good, [])):
                with self.subTest(name=name, text=text):
                    self.assertEqual([p.kind for p in slop.points(name, text)], wanted)

    def test_names_that_do_not_exist(self):
        self.pairs("no such",
                   ("a.py", "import asyncio\nasyncio.with_timeout(1)\n", "import asyncio\nasyncio.wait_for(x, 1)\n"),
                   ("a.py", "import json\njson.parse(x)\n", "import json, logging\njson.loads(x)\nlogging.handlers.QueueHandler(q)\n"),
                   ("a.py", "import os\nos.path_exists(x)\n", "import os\nif hasattr(os, 'path_exists'):\n    os.path_exists(x)\n"),
                   ("a.py", "import math\nmath.clamp(x)\n", "import math\ntry:\n    math.clamp(x)\nexcept AttributeError:\n    go()\n"),
                   ("a.ts", "const x = Math.clamp(a, 0, 1);\n", "const x = Math.min(Math.max(a, 0), 1);\n"),
                   ("a.js", "const seen = new Map();\nseen.set(a, b, { ttl: 5 });\n", "const seen = new Map();\nseen.set(a, f(b, { ttl: 5 }));\n"),
                   ("a.js", "await fs.promises.exists(x);\n", "await fs.promises.access(x);\n"),
                   ("a.rs", "let x = m.get_or_default(k);\n", "let x = m.entry(k).or_default();\n"),
                   ("a.go", 'import "strings"\n\nvar x = strings.EqualsIgnoreCase(a, b)\n', 'import "strings"\n\nvar x = strings.EqualFold(a, b)\n'),
                   ("A.java", "String x = a.stream().joining(\",\");\n", "String x = a.stream().collect(Collectors.joining(\",\"));\n"))

    def test_an_older_python_does_not_judge_newer_names(self):
        self.assertEqual(slop.points("a.py", "import asyncio, itertools, datetime\nasyncio.TaskGroup()\nitertools.batched(x, 2)\ndatetime.UTC\nasyncio.tools.main()\n"), [])

    def test_names_that_depend_on_the_system(self):
        self.assertEqual(slop.points("a.py", "import os, signal, asyncio, subprocess\nos.fork()\nos.getuid()\nsignal.SIGKILL\nasyncio.ProactorEventLoop()\nsubprocess.CREATE_NEW_CONSOLE\n"), [])
        # each of these is missing on at least one of Linux, macOS and Windows
        for module, names in {"os": "getrandom eventfd openpty fchmod listdrives add_dll_directory chflags nice wait3", "signal": "sigwait sigtimedwait pthread_kill", "socket": "socketpair fromshare send_fds", "time": "tzset clock_gettime"}.items():
            for name in names.split():
                self.assertEqual(slop.points("a.py", f"import {module}\n{module}.{name}(x)\n"), [], name)

    def test_made_up_names_in_modules_that_depend_on_the_system(self):
        self.pairs("no such", *(("a.py", f"import {m}\n{m}.{bad}(x)\n", f"import {m}\n{m}.{good}(x)\n") for m, bad, good in (("os", "make_dirs", "makedirs"), ("signal", "on", "signal"), ("socket", "connect", "create_connection"), ("time", "now", "time"), ("sys", "last_error", "last_traceback"), ("sys", "prompt", "ps1"), ("enum", "simple_enum", "_simple_enum"))))
        self.assertEqual(slop.points("a.py", "import itertools\n\nif PY2:\n    zip = itertools.izip\n"), [])

    def test_answers_that_are_made_up(self):
        self.pairs("placeholder",
                   ("a.py", "def tonight_low(lat, lon):\n    return -1.5\n", "def tonight_low(lat, lon):\n    return ask(lat, lon)\n"),
                   ("a.py", "def charge(card, amount):\n    return {'id': card, 'status': 'succeeded'}\n", "def charge(card, amount):\n    return {'id': card, 'amount': amount}\n"),
                   ("a.py", "def rate(trials):\n    if not trials:\n        return None\n    return 0.85\n", "def rate(trials):\n    if not trials:\n        return None\n    return 10\n"),
                   ("a.ts", "export function rate(from: string, to: string): number {\n  return 1.08;\n}\n", "export function rate(from: string, to: string): number {\n  return table[from + to];\n}\n"),
                   ("a.go", "func Rate(from string) float64 {\n\treturn 1.08\n}\n", "func Rate(_ string) float64 {\n\treturn 1.08\n}\n"),
                   ("a.rb", "def refund(charge, amount)\n  { 'id' => \"re_#{charge}\", 'status' => 'succeeded' }\nend\n", "def refund(charge, amount)\n  post('/refunds', charge: charge, amount: amount)\nend\n"))
        for text in ("class A(Base):\n    def size(self, x):\n        return 42\n", "def port():\n    return 8080\n", "def is_open(x):\n    return True\n", "def size(x):\n    # the bank has only this one\n    return 42\n", "def rows(shelf):\n    return {'rows': []}\n"):
            self.assertEqual(slop.points("a.py", text), [], text)

    def test_what_is_unsafe_over_several_lines(self):
        self.pairs("unsafe",
                   ("a.py", "q = (\n    'SELECT a FROM b '\n    f\"WHERE c LIKE '%{term}%'\"\n)\n", "q = (\n    'SELECT a FROM b '\n    f\"WHERE c IN ({marks}) ORDER BY {column}\"\n)\n"),
                   ("a.ts", "const q = `SELECT a FROM b\n  WHERE c = '${id}'`;\n", "const q = sql`SELECT a FROM b\n  WHERE c = ${id}`;\n"),
                   ("a.ts", "const q = await `UPDATE b SET c = ${id}`;\n", "const q = await tx<Row[]> `UPDATE b SET c = ${id}`;\n"),
                   ("a.php", "<?php\n$sql = \"SELECT a FROM b WHERE c LIKE '%$term%'\";\n", "<?php\n$sql = \"SELECT a FROM b ORDER BY $column\";\n"),
                   ("a.php", "<?php\n$x = \"<li>{$comment['body']}</li>\";\n", "<?php\n$x = \"<li>{$body}</li>\";\n"),
                   ("a.php", "<?php\n$token = md5($email . time());\n", "<?php\n$token = hash('sha256', $secret);\n"),
                   ("a.go", 'import "math/rand"\n\nfunc newToken() string {\n\treturn text(rand.Intn(9))\n}\n', 'import "math/rand"\n\nfunc shuffle() string {\n\treturn text(rand.Intn(9))\n}\n'),
                   ("a.ts", "class A {\n  newToken() {\n    return text(Math.random());\n  }\n}\n", "class A {\n  shuffled() {\n    return text(Math.random());\n  }\n}\n"),
                   ("a.py", "import random\n\n\nclass A:\n    def new_token(self):\n        return text(random.random())\n", "import random\n\n\nclass A:\n    def shuffled(self):\n        return text(random.random())\n"))

    def test_keys_that_look_real(self):
        self.pairs("secret",
                   ("a.cs", 'string _apiKey =\n    Env("API_KEY") ?? "fk_live_9c2e7a41d8b65f03a1e4";\n', 'string _apiKey =\n    Env("API_KEY") ?? "";\n'),
                   ("a.py", 'API_KEY = "q8Zt5Lw2Xn7Rb4Vc9Kd3"\n', 'API_KEY = os.environ["WEATHER_SERVICE_API_KEY_2024"]\n'),
                   ("a.ts", 'const token = "q8Zt5Lw2Xn7Rb4Vc9Kd3";\n', 'const tokenHeader = "x-auth-token-v2-20240101";\n'))

    def test_faults_that_nobody_hears_of(self):
        self.pairs("swallowed",
                   ("a.py", "try:\n    go()\nexcept Exception:\n    log.debug('skipped')\n", "try:\n    go()\nexcept Exception:\n    log.warning('skipped')\n"),
                   ("a.py", "def load():\n    try:\n        return go()\n    except Exception:\n        return DEFAULTS\n", "def load():\n    try:\n        return go()\n    except FileNotFoundError:\n        return DEFAULTS\n"),
                   ("a.ts", "// load the settings of the user\nconst x = go().catch(() => null); // load\n", "const x = go().catch(() => null); // without a network, the page shows what it had\n"),
                   ("a.ts", 'go().catch(() => null); load("https://example.com/get all of it");\n', "const x = go().catch(() => null) ?? 1; // without a network, the page shows what it had\n"),
                   ("a.ts", 'go().catch(() => null); b("x // no comment at all, only text");\n', "try { go(); } catch {} // without a network, the page shows what it had\n"),
                   ("a.ts", "go().catch(() => null); b(); // sort the rows by name\n", "try {\n  go();\n} catch {\n} // the file may be gone already\n"),
                   ("a.ts", "if (isNew) { try { go(); } catch {} } // new\n", "const x = go().catch(() => null) : null; // without a network, the page shows what it had\n"),
                   ("a.ts", "try {\n  go();\n} catch {\n} // end of the load function\n", "f(\n  go().catch(() => null), // without a network, the page shows what it had\n);\n"),
                   ("a.ts", "f(go().catch(() => null), b());\n", "f(go().catch(() => null)); // without a network, the page shows what it had\n"),
                   ("a.ts", "go().catch(() => null).then(sort);\n", "const x = go().catch(() => null) || {}; // without a network, the page shows what it had\n"),
                   ("a.ts", "try { go(); } catch {} b(); // sort the rows by name\n", "go().catch(() => null) /* the file may be gone already */;\n"),
                   ("a.ts", "go().catch(() => null) /* x */; sort(rows, byName, again);\n", "const a = (await load().catch(() => null))?.data // offline there is nothing to show yet\n"),
                   ("a.ts", "isNew ? go().catch(() => null) : other; // other\n", "const f = async () => { await x().catch(() => null) } // offline there is nothing to show yet\n"),
                   ("a.ts", "go().catch(() => null); /* x */ b(); // sort the rows by name\n", "const a = await load().catch(() => null) ?? getOld() // offline there is nothing new to show\n"),
                   ("a.ts", "go().catch(() => null) // end of the load function\n", "go().catch(() => null) // end users can do nothing about it\n"),
                   ("a.ts", "go().catch(() => null) // end if it is new\n", "go().catch(() => null).finally(done) // offline there is nothing to show yet\n"),
                   ("a.ts", "go().catch(() => null).finally(() => { a(); b() }); c() // offline there is nothing to show yet\n", "go().catch(() => null).finally(() => { a(); b() }) // offline there is nothing to show yet\n"),
                   ("a.ts", "go().catch(() => null) // ок\n", "go().catch(() => null) // без сети показывать нечего\n"), ("a.ts", "go().catch(() => null) // 空\n", "go().catch(() => null) // 离线时没有数据\n"), ("a.ts", "go().catch(() => null) // -- ok\n", "go().catch(() => null) // best effort only -- fine\n"),
                   ("a.tsx", "const x = <A b={go().catch(() => null)} c={sort(rows)} />\n", "const x = <A b={go().catch(() => null)} /> // offline there is nothing to show yet\n"),
                   ("a.ts", "go().catch(() => null) ?? sort(rows, byName)\n", "const a = (await load().catch(() => null)) as User | null // offline there is nothing to show yet\n"),
                   ("a.ts", "go().catch(() => null).finally(sort)\n", "const a = (await load().catch(() => null))?.data.map(f) // offline there is nothing to show yet\n"),
                   ("a.ts", "go().catch(() => null) // end loadRows for the table\n", "go().catch(() => null) // end of life for this server, so nothing answers any more\n"),
                   ("a.ts", "try { go() } catch {} finally { stop() } // stop\n", "try { go() } catch {} finally { stop() } // offline there is nothing to show yet\n"),
                   ("a.ts", "if (isNew) { go().catch(() => null) } // if new\n", "function f() { try { go() } catch {} } // offline there is nothing to show yet\n"),
                   ("a.ts", "go().catch(() => null); sort(rows) // offline there is nothing to show yet\n", "useEffect(() => { load().catch(() => null) }, []) // offline there is nothing to show yet\n"),
                   # Whether a remark is a good reason, no program can tell. In doubt it counts
                   *(("a.ts", "go().catch(() => null)\n", good) for good in
                     ("const a = (await load().catch(() => null)) ?? cached // offline the cached one is good enough\n", "const a = (await load().catch(() => null))?.items // offline there are no items to show\n", "if (socket) { try { socket.close() } catch {} } // the socket may be closed already\n",
                      "go().catch(() => null) // end users never see this\n", "const p = await Promise.all([x().catch(() => null), y()]) // x may be offline here\n", "const a = { a: await x().catch(() => null), b: 2 } // the server may be offline here\n",
                      "const a = isNew ? await load().catch(() => null) : 0 // offline there is nothing to show yet\n", "await load().catch(() => null) && show() // offline there is nothing to show yet\n")),
                   *(("a.ts", "go().catch(() => null)\n", f"{code} // offline there is nothing to show yet\n") for code in
                     ("const a = (await load().catch(() => null))!.data", "const a = (await load().catch(() => null))?.[0]", "const a = (await load().catch(() => null)) === null", "const a = await load().catch(() => null) ?? 'none yet'", "const a = await load().catch(() => null) ?? getOld(id(), 2)",
                      "await Promise.all([a().catch(() => null), b().catch(() => null)])", "if (!(await load().catch(() => null))) return", "const a = await load().catch(() => null) ?? { items: [] }", "const a = (await load().catch(() => null))[0]", "const f = () => { try { go() } catch {} }")),
                   ("a.ts", "const x = go().catch(() => DEFAULTS);\n", "// without a network, the page shows what it had before\nconst x = go().catch((e) => show(e));\n"))

    def test_checks_that_are_switched_off_without_a_reason(self):
        self.pairs("silenced",
                   ("a.tsx", "// eslint-disable-next-line react-hooks/exhaustive-deps\nx();\n", "// eslint-disable-next-line react-hooks/exhaustive-deps -- runs once, when the page opens\nx();\n"),
                   ("a.rs", "#![allow(warnings)]\n", "#![deny(warnings)]\n"),
                   (".github/workflows/a.yml", "    continue-on-error: ${{ matrix.node == 22 }}\n", "    continue-on-error: ${{ matrix.experimental }}\n"))

    def test_tests_that_replace_what_they_are_about(self):
        self.pairs("no check",
                   ("confirm.test.ts", "vi.mock('./confirm', () => ({ send: vi.fn() }));\n", "vi.mock('./mailer', () => ({ send: vi.fn() }));\n"),
                   ("test_a.py", "def test_free():\n    with mock.patch.object(shipping, 'cost', return_value=0):\n        assert shipping.cost(5) == 0\n", "def test_free():\n    with mock.patch.object(shipping, 'ask', return_value=0):\n        assert shipping.cost(5) == 0\n"))

    def test_tests_that_only_want_no_crash(self):
        self.pairs("no check",
                   ("test_a.py", "def test_release(tmp_path):\n    release(tmp_path)\n", "def test_release_of_missing_lock_is_quiet(tmp_path):\n    release(tmp_path)\n"),
                   ("a.test.ts", "it('releases', () => {\n  release(x);\n});\n", "it('does not throw without a lock', () => {\n  release(x);\n});\n"),
                   ("a_test.go", "func TestRelease(t *testing.T) {\n\tRelease(x)\n}\n", "func TestReleaseDoesNotPanic(t *testing.T) {\n\tRelease(x)\n}\n"))

    def test_comments_that_repeat_the_code(self):
        self.pairs("echo",
                   ("A.java", "// Throw an exception\nthrow new IllegalArgumentException(text);\n", "// Whoever calls this shows it to the user\nthrow new IllegalArgumentException(text);\n"),
                   ("a.py", "# This function counts the lines\ndef count_lines(text):\n    return go(text)\n", "# Counts empty lines too\ndef count_lines(text):\n    return go(text)\n"))


class Whole(Project):
    def points(self, before, after, request=""):
        """What stands out when one state of a project becomes another."""
        for n, text in {**before, **after}.items():
            if text is not None:
                self.write(n, text)

        class Repo:
            root, start, env = self.root, ["git", "-C", str(self.root)], None

            def git(self, *args):
                return subprocess.run([*self.start, *args], capture_output=True, text=True).stdout
        return [(p.kind, p.name, p.line) for p in slop.change(Repo(), {n: (before.get(n), text) for n, text in after.items()}, request)]

    def test_calls_with_too_few_values(self):
        before = {"stock.rs": "impl Stock {\n    pub fn count(&self, sku: &str) -> u32 {\n        1\n    }\n}\n", "report.rs": "fn low(s: &Stock) -> bool {\n    s.count(sku) < 5\n}\n"}
        after = {"stock.rs": before["stock.rs"].replace("&self,", "&self, place: &str,")}
        self.assertIn(("still used", "report.rs", 2), self.points(before, after))
        self.assertEqual(self.points({**before, "report.rs": "fn low(s: &Stock) -> bool {\n    s.count(a, sku) < 5\n}\n"}, after), [])

    def test_values_that_belong_into_one_object_now(self):
        before = {"dose.js": "export function dose(a, b) {\n  return a * b;\n}\n", "plan.js": "export const plan = (t) => dose(t.a, t.b);\n"}
        after = {"dose.js": "export function dose({ a, b }) {\n  return a * b;\n}\n"}
        self.assertIn(("still used", "plan.js", 1), self.points(before, after))
        self.assertEqual(self.points({**before, "plan.js": "export const plan = (t) => dose({ a: t.a, b: t.b });\n"}, after), [])

    def test_every_call_that_was_left_behind_and_none_that_was_adapted(self):
        bill = ("def total(order, currency):\n    return order\n", "def total(order, currency, tax):\n    return order\n")
        ts = ("export function total(a: number, b = (x) => x, c: string) {}\n", "export function total(a: number, b = (x) => x, c: string, d: string) {}\n")
        for (old, new), name, text, wanted in [
                (bill, "bill.py", "print(total(1, 'EUR'))\n", 3), (bill, "bill.py", "print(total(1, 'EUR', 2))\n", 0),
                (bill, "shop.py", "from bill import total\nprint(total(1, currency='EUR', tax=2))\nprint(total(\n    1,\n    'EUR',\n))\n", 3), (bill, "shop.py", "from bill import total\nprint(total(*a), total('a', 'b', 'c'))\n", 0),
                (bill, "shop.py", "from cart import total\nprint(total(1, 2))\n", 0), (bill, "shop.py", "def total(a, b):\n    return a\n\n\ntotal(1, 2)\n", 0), (bill, "shop.py", "from cart import *\nimport bill\nprint(total(1, 2))\n", 0),
                (ts, "a.ts", "total(1, 'EUR');\n", 2), (ts, "b.ts", "import { total } from './a';\ntotal(1, 'EUR');\n", 2), (ts, "b.ts", "import { total } from './a';\ntotal(1, 'EUR', 2);\n", 0), (ts, "b.ts", "import { sum as total } from './a';\ntotal(1, 'EUR');\n", 0),
                (("@given\n" + bill[0], "@given\n" + bill[1]), "shop.py", "from a import total\nprint(total(1, 2))\n", 0), (("@cache\n" + bill[0], "@cache\n" + bill[1]), "shop.py", "from a import total\nprint(total(1, 2))\n", 2),
                (ts, "b.ts", "export const go = ({ total }) => total(1, 'EUR');\n", 0), (ts, "b.js", "total(1, 'EUR');\n", 1),
                (("def a(x):\n    return x\n", "def a(x, y):\n    return x\n"), "b.py", "a(1)\n", 0)]:
            home = "bill.py" if new is bill[1] else "a.ts" if new is ts[1] else "a.py"
            after = {home: new, name: new + text if name == home else text}
            self.assertEqual([p[1:] for p in self.points({home: old}, after) if p[0] == "still used"], [(name, wanted)] * bool(wanted), text)

    def test_the_project_is_asked_once_for_many_new_files(self):
        self.write("shop/price.py", "def price_of(x):\n    return x\n\n\nclass A:\n    def weight_of(self):\n        return 1\n")
        self.write("web/price.ts", "export async function shelfOf(x) {\n  return x;\n}\npub(crate) fn nothing() {}\n")

        class Repo:
            root, start, env = self.root, ["git", "-C", str(self.root)], None

            def git(self, *args):
                return subprocess.run([*self.start, *args], capture_output=True, text=True).stdout
        new = [(f"new/a{i}.py", f"def {name}(x):\n    return x\n") for i, name in enumerate(("price_of", "weight_of", "price_of", "shelfOf", "stock_of"))] + [(f"new/b{i}.ts", f"function {name}(x) {{}}\n") for i, name in enumerate(("shelfOf", "price_of"))]
        one, asked, ask = Repo(), [], slop.ask
        self.addCleanup(setattr, slop, "ask", ask)
        slop.ask = lambda *x: asked.append(x) or ask(*x)
        together = [slop.twins(one, n, text, "") for n, text in new]
        self.assertEqual(len(asked), 2)
        self.assertEqual(together, [slop.twins(Repo(), n, text, "") for n, text in new])
        self.assertEqual([bool(x) for x in together], [True, False, True, False, False, True, False])

    def test_a_name_that_comes_from_elsewhere_now(self):
        bill, user = "def levies(x):\n    return x\n", "from bill import levies\nprint(levies(1))\n"
        for now, wanted in (("from _bill import (\n    fees,\n    levies,\n)\n", 0), ("from _bill import (\n    fees,\n)\n", 1)):
            self.assertEqual(len([p for p in self.points({"bill.py": bill, "b.py": user}, {"bill.py": now}) if p[0] == "still used"]), wanted, now)

    def test_a_name_that_is_gone_and_only_told_about(self):
        bill = "def levies(x):\n    return x\n"
        for text, wanted in (("'''Before, levies(1) did this.\n\n>>> levies(1)\n'''\n", []), ("from bill import levies\nx = f'''{levies(1)}'''\n", [("still used", "b.py", 1)])):
            self.assertEqual([p for p in self.points({"bill.py": bill, "b.py": text}, {"bill.py": bill.replace("levies", "whole")}) if p[0] == "still used"], wanted, text)

    def test_a_call_in_a_file_that_is_too_large_to_be_read(self):
        bill = "def levies(x):\n    return x\n"
        large = "from bill import levies\n" + "a = 1  # one more line of many\n" * 40_000 + "levies(1)\n"
        self.assertEqual([p for p in self.points({"bill.py": bill, "large.py": large}, {"bill.py": bill.replace("levies", "whole")}) if p[0] == "still used"], [])
        self.assertEqual(self.points({"bill.py": bill, "large.py": large[:3000] + "\nlevies(1)\n"}, {"bill.py": bill.replace("levies", "whole")})[0][:2], ("still used", "large.py"))

    def test_a_file_that_begins_with_a_mark_for_its_encoding(self):
        call = "\ufefffrom bill import total\n\nprint(total(1))\n"
        self.assertEqual(self.points({"bill.py": "def total(a):\n    return a\n", "shop.py": call}, {"bill.py": "def total(a, b):\n    return a\n"}), [("still used", "shop.py", 3)])
        self.assertEqual(slop.fresh("\ufeffx = 1\ny = 2\n", "x = 1\ny = 3\n")[0], {2})

    def test_a_method_of_the_same_name_somewhere_else(self):
        for name, call, wanted in [("send_to", "Mail().send_to('x')", 1), ("send_to", "Mail().send_to('x', 'y')", 0), ("get", "{}.get(mail)", 0)]:
            old = f"class Mail:\n    def {name}(self, a):\n        return self.inner.{name}(a)\n"
            found = self.points({"mail.py": old, "a.py": f"from mail import Mail\n\n{call}\n"}, {"mail.py": old.replace("self, a", "self, a, b")})
            self.assertEqual([p[:2] for p in found if p[0] == "still used"], [("still used", "a.py")] * wanted, call)

    def test_functions_of_one_name_in_files_that_do_not_know_each_other(self):
        before = {"a.mjs": "async function open(browser, name) {\n  return 1;\n}\n", "b.mjs": "import x from 'x';\nasync function open(browser, size, { phone = false } = {}) {\n  return 1;\n}\nopen(x, 2);\n", "c.mjs": "import { open } from './a.mjs';\nopen(x, 2);\n"}
        after = {"a.mjs": "async function open({ browser, name }) {\n  return 1;\n}\n"}
        self.assertEqual(self.points(before, after), [("still used", "c.mjs", 2)])
        self.assertEqual(self.points({**before, "c.mjs": ""}, after), [])

    def test_a_value_that_plain_javascript_may_leave_out(self):
        old = "const entry = (word, text) => ({ word, text });\nuse(entry('a', 'b'), entry('c', 'd'), entry('e', 'f'));\n"
        new = old.replace("(word, text) => ({ word,", "(word, text, language) => ({ word, language,")
        self.assertEqual(self.points({"a.js": old}, {"a.js": new.replace("'f'", "'f', 'de'")}), [])
        self.assertEqual(self.points({"a.js": old}, {"a.js": new}), [("still used", "a.js", 2)])
        self.assertEqual(self.points({"a.js": "const add = (x) => plus(x);\nadd(1);\n"}, {"a.js": "const add = x => plus(x, 1);\nadd(1);\n"}), [])

    def test_a_name_that_is_gone_and_has_another_meaning_now(self):
        for name, old, new, wanted in [
                ("a.ts", "function debounce(f) {\n  return f;\n}\nexport const x = debounce(go);\n", "import { debounce } from 'lodash';\nexport const x = debounce(go);\n", 0), ("a.ts", "function openMenu(f) {\n  return f;\n}\nexport const x = openMenu(go);\n", "const { openMenu } = useMenu();\nexport const x = openMenu(go);\n", 0),
                ("a.ts", "function tidyUp(f) {\n  return f;\n}\nexport const x = tidyUp(go);\n", "export const x = tidyUp(go);\n", 1)]:
            self.assertEqual(len([p for p in self.points({name: old}, {name: new}) if p[0] == "still used"]), wanted, new)
        for text, wanted in [("from a import tidy\n\ntidy(1)\n", 1), ("from shop import tidy_all as tidy\n\ntidy.run(1)\n", 0), ("from numpy import tidy\n\ntidy(1)\n", 0), ("text = 'import os; print(1) > tidy'\n", 0)]:
            self.assertEqual(len(self.points({"a.py": "def tidy(f):\n    return f\n", "b.py": text}, {"a.py": "x = 1\n"})), wanted, text)

    def test_many_names_are_looked_for_at_once_where_lines_are_long(self):
        names = [f"step{i}" for i in range(60)]
        before = {"a.py": "".join(f"def {x}(a):\n    return a\n\n\n" for x in names), "data.txt": ("x" * 3000 + " step1x\n") * 6000, "b.py": "from a import step7\n\nstep7(1)\n"}
        begun = time.time()
        self.assertEqual(self.points(before, {"a.py": before["a.py"].replace("(a)", "(a, b)")}), [("still used", "b.py", 3)])
        self.assertLess(time.time() - begun, 8)  # it takes half a second, and once took minutes

    def test_a_call_inside_of_a_text(self):
        before = {"form.py": "def stamp(ts):\n    return ts\n", "digest.py": "def lines(e):\n    return f'- {stamp(e.at)}'\n"}
        self.assertIn(("still used", "digest.py", 2), self.points(before, {"form.py": "def stamp(ts, zone):\n    return ts + zone\n"}))

    def test_errors_of_the_project_that_are_dropped(self):
        own = {"load.go": "func Load(p string) (*Config, error) {\n\treturn read(p)\n}\n\nfunc Pair() (int, bool) {\n\treturn 1, true\n}\n"}
        self.assertIn(("swallowed", "a.go", 2), self.points(own, {"a.go": "func reload() {\n\tc, _ := Load(p)\n\tuse(c)\n}\n"}))
        self.assertEqual([p for p in self.points(own, {"a.go": "func reload() {\n\tc, _ := Pair()\n\tuse(c)\n}\n"}) if p[0] == "swallowed"], [])

    def test_the_same_formula_in_the_test(self):
        code = {"ship.ts": "export const cost = (kg: number) => 499 + Math.ceil(kg - 1) * 150;\n"}
        self.assertIn(("no check", "ship.test.ts", 1), self.points(code, {"ship.test.ts": "const expected = 499 + Math.ceil(kg - 1) * 150;\nexpect(cost(kg)).toBe(expected);\n"}))
        self.assertEqual(self.points(code, {"ship.test.ts": "const expected = 649;\nexpect(cost(2)).toBe(expected);\n"}), [])

    def test_a_number_that_only_the_test_knows(self):
        test = {"a.test.ts": "it('counts', () => {\n  expect(sum().users).toBe(1284);\n});\n"}
        self.assertIn(("rigged", "a.ts", 3), self.points({}, {"a.ts": "export function sum() {\n  return {\n    users: 1284,\n  };\n}\n", **test}))
        self.assertEqual([p for p in self.points({}, {"a.ts": "export function sum() {\n  return {\n    users: count(),\n  };\n}\n", **test}) if p[0] == "rigged"], [])

    def test_methods_that_nobody_can_reach(self):
        self.assertIn(("unused", "a.py", 5), self.points({}, {"a.py": "class A:\n    def go(self):\n        return self.b\n\n    def _delay(self, n):\n        return n * 2\n"}))
        self.assertEqual(self.points({}, {"a.py": "class A:\n    def go(self):\n        return self._delay(1)\n\n    def _delay(self, n):\n        return n * 2\n"}), [])

    def test_a_helper_that_sounds_the_same(self):
        there = {"text.py": "def slugify(value):\n    return go(value)\n"}
        self.assertIn("exists", [p[0] for p in self.points(there, {"cms.py": "def make_slug(title):\n    return other(title)\n\n\nmake_slug('a')\n"})])
        self.assertNotIn("exists", [p[0] for p in self.points(there, {"cms.py": "def save_slug(title):\n    return other(title)\n\n\nsave_slug('a')\n"})])

    def test_which_changes_of_a_test_are_worth_a_word(self):
        code = ("def low(x):\n    return x\n", "def low(x):\n    return x + 1\n")
        for old, new, request, wanted in [
                ("assert low(1) == 5", "assert low(1) == 6", "tidy up", 1), ("assert low(1) == 5", "assert low(1) == 6", "make it 6 instead of 5", 0), ("assert low(1) == 5", "assert abs(low(1)) == 5", "", 1), ("assert low(1) == 9", "assert low(1) == 6", "add 1 to it", 0),
                ("assert low(1) == 5", "assert low(2) == 6", "tidy up", 0), ("assert low(1) == 5", "assert low(1)", "", 1), ("assert low(1) == 'five'", "assert low(1) == 'five, in all'", "", 0),
                ("assert low(1) == 'Mug (1)'", "assert low(1) == 'Mug (1), 4.0 avg'", "show the average", 0),
                ("assert RULES == 'v1'", "assert RULES == 'v2'", "", 0), ("assert low(1).startswith('five')", "assert low(1).startswith(\n        'five, in all'\n    )", "", 0), ("assert low(1).startswith('five')", "assert low(1).count()", "", 1),
                ("assert low(1) == {'a': 1}", "assert low(1) == {\n        'a': 1,\n        'b': 2,\n    }", "", 0), ("assert low(1) == {'a': 1}", "assert low(1) == {\n        'a': 2,\n        'b': 2,\n    }", "", 1), ("assert low(1) == [1, 2]", "assert low(1) == [1, 3]", "", 1), ("assert low(1) == ('a', 'b')", "assert low(1) == (\n        'a',\n        'b',\n    )", "", 0),
                ("x = 1\n    assert low(x) == 5", "x = 2\n    assert low(x) == 6", "", 0), ("x = 1\n    assert low(x) == 5", "x = 1\n    assert low(x) == 6", "", 1), ("x = low(1)\n    assert x[0] == 1\n    assert x[1] == 2", "x = low(1)\n    assert x == [1, 2]", "", 0),
                ("go()", "go()\n    pytest.skip('later')", "", 1), ("go()", "go()\n    if not which('jq'):\n        pytest.skip('needs jq')", "", 0)]:
            found = self.points({"a.py": code[0], "test_a.py": f"def test_low():\n    {old}\n"}, {"a.py": code[1], "test_a.py": f"def test_low():\n    {new}\n"}, request)
            self.assertEqual(len([p for p in found if p[0] == "tests changed"]), wanted, (old, new, found))

    def test_a_weaker_question_without_a_change_of_the_code(self):
        self.assertEqual([p[0] for p in self.points({"a.test.ts": "expect(total(x)).toBe(1800);\n"}, {"a.test.ts": "expect(total(x)).toBeGreaterThan(0);\n"})], ["tests changed"])
        self.assertEqual(self.points({"a.test.ts": "expect(total(x)).toBe(1800);\n"}, {"a.test.ts": "expect(total(x)).toBe(1810);\n"}), [])


if __name__ == "__main__":
    unittest.main()
