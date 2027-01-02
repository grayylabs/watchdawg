"""Tests of scripts/plan.py: the plan before the work, and the way from there to the last repair. Run: python3 -m unittest discover tests"""

import json
import os
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_watch import GOOD, Session  # noqa: E402
from test_watchdawg import BEFORE, NT, Project  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "review" / "scripts"))
import plan  # noqa: E402
import watchdawg  # noqa: E402

PLAN = """# People get part of their money back

Asked: let people take back a part of an order, never more than they paid

## Done when
1. A refund of 5 from an order of 20 gives 5. Check: `python3 -m unittest test_refund`
2. A refund of more than the order is refused. Check: the same

## Changes
- change `orders.py`: `total(items)` stays, and `refund(order, amount)` comes beside it
- create `test_refund.py`: both points
"""
REFUND = "\n\ndef refund(order, amount):\n    if not 0 < amount <= total(order['items']):\n        raise ValueError('amount')\n    return amount\n"
TEST = "import unittest\n\nfrom orders import refund\n\n\nclass T(unittest.TestCase):\n    def test_part(self):\n        self.assertEqual(refund({'items': [{'price': 20, 'count': 1}]}, 5), 5)\n"
HEAVY = "### {n} · should fix · {state} · orders.py:{n} · {title}\nCase: a reader asks and gets the wrong sum.\nCause: line {n}.\nShown: ran: it paid 7.\nRepair: compare.\n\n"
PYTHON = f'"{Path(sys.executable).as_posix()}"'  # Windows has no python3 everywhere, and a shell there loses backslashes


class Planned(Project):
    def setUp(self):
        super().setUp()
        self.write(".gitignore", "__pycache__/\n")  # else a test run changes the project, and counts for no version of it
        self.commit("What git leaves out")

    def plan(self, text=PLAN, code=0, *more):
        self.write(".watchdawg/run/plan.md", text)
        return self.watchdawg("plan", *more, code=code)

    def swap(self, old, new):
        self.assertIn(old, PLAN)
        return PLAN.replace(old, new)

    def books(self):
        return json.loads((self.root / ".watchdawg/run/plan.json").read_text("utf-8"))

    def build(self):
        self.write("orders.py", (self.root / "orders.py").read_text("utf-8") + REFUND)
        self.write("test_refund.py", TEST)


class Before(Planned):
    def test_a_plan_that_fits_is_noted(self):
        out = self.plan()
        self.assertIn("the plan fits the project", out)
        self.assertIn("worth it, because it touches money", out)  # by the name of its function
        self.assertIn("not needed for a plan of this size", self.plan(self.swap("`refund(", "`part(")))
        self.assertIn("2 files, 2 points", out)
        self.assertEqual(self.books()["first"], ["A refund of 5 from an order of 20 gives 5.", "A refund of more than the order is refused."])

    def test_what_is_not_true_is_named(self):
        for old, new, said in (
                ("# People get part of their money back\n", "", "doesn't begin with"),
                ("Asked: let", "Let", "the user's own words are missing"),
                (" Check: the same", "", "2. says not how one would see it"),
                ("2. A refund of more", "- A refund of more", "without a number"),
                ("2. A refund of more", "1. A refund of more", "two points under `## Done when` have the number 1"),
                ("- change `orders.py`", "- change `order.py`", "order.py isn't there. There is orders.py"),
                ("- create `test_refund.py`", "- create `orders.py`", "orders.py is there already"),
                ("- create `test_refund.py`", "- create `../test_refund.py`", "lies outside of the project"),
                ("- create `test_refund.py`: both points", "- tests for both", "names no file"),
                ("## Changes", "## Uses\n- `orders.py:sum_up` for the sum\n\n## Changes", "there is no `sum_up` in orders.py"),
                ("## Changes", "## Uses\n- `money.py:cents` for the sum\n\n## Changes", "money.py isn't there")):
            with self.subTest(said):
                out = self.plan(self.swap(old, new), code=1)
                self.assertIn(said, out)
                self.assertIn("not yet", out)
        self.assertFalse((self.root / ".watchdawg/run/plan.json").exists())

    def test_what_a_plan_may_say_is_left_alone(self):
        fine = self.swap("## Changes", "## Uses\n- `orders.py:total` for the sum\n- `json.dumps` of the language\n- `lodash/fp` and `chart.js`\n\n## Changes")
        self.assertNotIn("WRONG", self.plan(fine))
        self.assertNotIn("LOOK", self.plan(fine))

    def test_lines_of_a_plan_are_read_to_their_end(self):
        self.write("b.py", "def part_of(order):\n    return order\n")
        self.write("src/c.py", "X = 1\n")
        self.commit("More")
        for two in ("- change `b.py`, `c.py`: both\n", "- delete `b.py`, `orders.py` does it now: gone\n", "- create `d.py`, `nowhere/Dockerfile`: new\n"):
            self.assertIn("names another file before its colon", self.plan(PLAN + two, code=1))
        self.assertIn("round_cnts", self.plan(PLAN + "\n## Uses\n- `orders.py`: `round_cnts(x)`\n", code=1))
        out = self.plan(PLAN + "- change `src`: all of it\n- create `d.py`: `part_of(order)` moves here\n- delete `b.py`: empty then\n\n## Uses\n- `orders.py:total` in `refund`\n")
        self.assertNotIn("WRONG", out)
        self.assertNotIn("there is a `part_of` already", out)

    def test_a_file_that_stands_further_in_is_one_too(self):
        out = self.plan(self.swap("- create `test_refund.py`", "  - `amount` is in cents\n  - remove `old.py` from the imports\n  - create `test_refund.py`") + " - create `log.py`: what was paid\n")
        self.assertIn("3 files", out)
        self.assertIn("create log.py", self.watchdawg("next", code=1))

    def test_what_git_ignores_and_what_a_package_holds_is_there(self):
        self.write(".gitignore", "node_modules/\nmade/\n")
        self.write("made/client.py", "class Order:\n    pass\n")
        self.write("node_modules/three/controls/Orbit.js", "export class Orbit {}\n")
        uses = "## Uses\n- `made/client.py:Order`\n- `three/controls/Orbit.js:Orbit`\n"
        self.assertNotIn("WRONG", self.plan(PLAN + uses))
        out = self.plan(PLAN + uses + "- `made/client.py:Nobody`\n- `three/controls/Fly.js`\n- `three/controls/Orbit.js:Fly`\n", code=1)
        self.assertEqual(out.count("WRONG  "), 3, out)

    def test_capitals_count_on_every_disk(self):
        """Some find `Orders.py` where `orders.py` lies, and elsewhere the same plan would be wrong."""
        out = self.plan(self.swap("- change `orders.py`", "- change `Orders.py`") + "## Uses\n- `Orders.py:total`\n", code=1)
        self.assertEqual(out.count("WRONG    Orders.py isn't there. There is orders.py"), 2, out)

    def test_a_file_too_large_to_be_read_may_hold_the_name(self):
        self.write(".gitignore", "made/\n")
        self.write("made/all.js", "function start() {}\n" + "x" * 1600000)
        self.assertNotIn("WRONG", self.plan(PLAN + "## Uses\n- `made/all.js:start`\n"))

    def test_a_mark_before_the_first_line_is_no_fault(self):
        self.plan("\ufeff" + PLAN)  # some editors on Windows write one
        self.watchdawg("brief", "plan")

    def test_a_file_that_was_never_committed(self):
        self.write("note.py", "X = 1\n")
        self.plan()
        self.assertNotIn("WRONG", self.plan(PLAN + "- change `note.py`: two\n"))

    def test_one_point_in_common_makes_no_same_plan(self):
        self.plan()
        self.build()
        self.commit("Refunds")
        other = "# Orders can be closed\nAsked: let me close orders\n\n## Done when\n1. A refund of 5 from an order of 20 gives 5. Check: a test\n2. A closed order stays closed. Check: a test\n3. Nobody closes twice. Check: a test\n\n## Changes\n- change `test_refund.py`: more cases\n"
        out = self.plan(other)
        self.assertIn("takes the place", out)
        self.assertNotIn("gone or reads otherwise", out)
        self.assertIn("change test_refund.py", self.watchdawg("next", code=1))

    def test_another_title_makes_no_other_plan(self):
        self.plan()
        self.build()
        self.assertNotIn("takes the place", self.plan(self.swap("# People get", "# Customers get")))

    def test_a_reader_gets_the_plan_that_was_checked(self):
        self.plan()
        self.write(".watchdawg/run/plan.md", PLAN + "- change `orders.py`: more\n")
        self.assertIn("has changed since it was checked", self.watchdawg("brief", "plan", code=1))
        self.assertIn("takes nothing but --may-run", self.watchdawg("brief", "plan", "--readers", "2", code=1))

    def test_what_exists_already_and_who_calls_it(self):
        self.write("money.py", "def part_of(order, amount):\n    return amount\n")
        self.write("shop.py", "from orders import total\n\nprint(total([]))\n")
        self.commit("More")
        out = self.plan(self.swap("`refund(order, amount)`", "`part_of(order, amount)`"))
        self.assertIn("there is a `part_of` already, at money.py:1", out)
        self.assertIn("`total` is also called at shop.py:3", out)
        self.assertNotIn("also called", self.plan(self.swap("- create", "- change `shop.py`: uses it\n- create")))

    def test_what_is_left_open(self):
        out = self.plan(PLAN + "- create `log.py`: what is needed\n\n## Open\n- May an admin refund more? I would say no.\n")
        self.assertIn("ASK      May an admin refund more?", out)
        self.assertIn("First the user has to answer", out)
        self.assertIn('leaves something open ("as needed")', self.plan(self.swap("gives 5.", "gives 5, rounded as needed.")))

    def test_a_reader_for_what_is_big_or_expensive(self):
        self.write("auth.py", "def login():\n    return 1\n")
        self.commit("Sign-in")
        out = self.plan(PLAN + "- change `auth.py`: asks twice\n")
        self.assertIn("worth it, because it touches", out)
        self.assertIn("brief-plan.md", self.watchdawg("brief", "plan"))
        task = (self.root / ".watchdawg/run/brief-plan.md").read_text("utf-8")
        self.assertIn("never more than they paid", task)
        self.assertIn("Only read, run nothing", task)
        self.assertIn("worth it, because it changes 4 files of code", self.plan(self.swap("`refund(", "`part(") + "".join(f"- create `part{i}.py`: one\n" for i in range(3))))

    def test_a_reader_needs_a_plan(self):
        self.assertIn("no plan was noted yet", self.watchdawg("brief", "plan", code=1))
        self.assertIn("there is no plan yet", self.watchdawg("plan", code=1))

    def test_what_falls_out_of_a_plan_is_said(self):
        self.plan()
        out = self.plan(re.sub(r"(?m)^2\. .*\n", "", PLAN))
        self.assertIn("This was to be done at first, and now it's gone or reads otherwise. If it's gone, tell the user: A refund of more than the order is refused.", out)

    def test_a_created_file_is_no_fault_later_on(self):
        self.plan()
        self.build()
        self.assertNotIn("WRONG", self.plan())
        self.commit("Done")
        self.assertNotIn("WRONG", self.plan())

    def test_another_plan_says_what_is_left_of_the_first(self):
        self.plan()
        self.assertIn('takes the place of the plan "People get part of their money back", of which this is left: change orders.py, create test_refund.py', self.plan(re.sub(r"A refund of", "Half for", self.swap("# People get part", "# People get half"))))

    def test_a_plan_that_a_branch_brings_along_counts_for_nothing(self):
        self.plan()
        file = self.root / ".watchdawg/run/plan.json"
        text = file.read_text("utf-8")
        os.remove(str(file))
        file.write_text(text, "utf-8")
        self.assertIn("no plan was noted yet", self.watchdawg("brief", "plan", code=1))


class Afterwards(Planned):
    def next(self, word, code=1, *more):
        out = self.watchdawg("next", *more, code=code)
        self.assertEqual(out.split()[0], word, out)
        return out

    def reviewed(self, *findings, done="- 1 · done · the test ran\n- 2 · done · line 6 of orders.py\n"):
        """A report on the version that was fixed last. findings: (title, state)"""
        body = "".join(HEAVY.format(n=n + 1, state=state, title=title) for n, (title, state) in enumerate(findings)) or "Nothing found.\n\n"
        self.report(text=f"# Review\nVersion {self.version()}\n\n{body}## Plan\n{done}\n## Not covered\n- nothing\n")

    def attacked(self):
        self.watchdawg("scope", "--again")
        self.watchdawg("brief", "attack")
        self.watchdawg("cover", self.code("attack"))

    def repaired(self, n):
        self.write("orders.py", (self.root / "orders.py").read_text("utf-8") + f"\n\ndef repair{n}():\n    return {n}\n")

    def test_the_whole_way(self):
        self.write("Makefile", f"test:\n\t{PYTHON} -B -m unittest\n")  # -B: test_refund.py is changed below to the same length, maybe within a second, and Python would take its cache for current
        self.commit("Checks")
        self.git("switch", "-q", "-c", "refunds")
        self.next("PLAN")
        self.plan()
        self.assertIn("create test_refund.py", self.next("BUILD"))
        self.write("orders.py", (self.root / "orders.py").read_text("utf-8") + REFUND)
        out = self.next("BUILD")
        self.assertIn("1 of 2", out)
        self.assertNotIn("change orders.py", out)
        self.write("test_refund.py", TEST.replace(", 5), 5", ", 5), 6"))
        self.assertIn("watchdawg run 'make test'", self.next("CHECK"))
        self.watchdawg("run", "make test", code=2)
        self.assertIn("make test", self.next("REPAIR"))
        self.write("test_refund.py", TEST)
        self.next("CHECK")
        self.watchdawg("run", "make test")
        self.next("REVIEW")
        self.assertIn("2 points to be done", self.watchdawg("scope"))
        self.read()
        self.assertIn("never more than they paid", self.task())
        self.next("REPORT")
        self.reviewed(("Anybody pays", "open"))
        self.assertIn("Anybody pays", self.next("REPAIR"))
        self.repaired(1)
        self.next("CHECK")
        self.watchdawg("run", "make test")
        self.assertIn("orders.py changed after the review", self.next("ATTACK"))
        self.attacked()
        self.next("REPORT")
        self.reviewed(("Anybody pays", "fixed"))
        self.next("DONE", code=0)
        self.assertTrue(self.books()["over"])
        self.next("DONE", code=0)
        self.repaired(2)
        self.watchdawg("run", "make test")
        self.assertIn("changed after the last review was finished", self.next("REVIEW"))

    def begun(self):
        self.git("switch", "-q", "-c", "refunds")
        self.write("orders.py", (self.root / "orders.py").read_text("utf-8") + REFUND)
        self.watchdawg("scope")
        self.read()

    def round(self, n, *findings):
        self.reviewed(*findings)
        self.last = self.next("REPAIR")
        self.repaired(n)
        self.attacked()

    def test_it_ends_after_so_many_rounds(self):
        self.begun()
        for n in range(1, 3):
            self.round(n, ("Anybody pays", "open"))
        self.assertIn("round 2 of 4", self.last)
        self.reviewed(("Anybody pays", "open"))
        self.assertIn("2 rounds of repairs", self.next("STOP", 2, "--rounds", "2"))
        self.next("REPAIR")

    def test_it_ends_when_repairs_bring_as_much_as_they_solve(self):
        self.begun()
        found = []
        for n in range(1, 4):
            found = [(title, "fixed") for title, _ in found] + [(f"Fault {n}", "open")]
            self.round(n, *found)
        self.reviewed(*[(title, "fixed") for title, _ in found], ("Fault 4", "open"))
        self.assertIn("the last two each found something new in orders.py", self.last)
        self.assertIn("found 1, 1 and 1 new faults", self.next("STOP", 2))

    def test_fewer_faults_each_time_are_no_reason_to_end(self):
        tired = lambda rounds, most=None: plan.tired(plan.brought({n: [["a.py", x] for x in some] for n, some in rounds.items()}), most)
        self.assertEqual(tired({"1": "abc", "2": "de", "3": "f"}), "")
        self.assertEqual(tired({"1": "a", "2": "abc", "3": "d", "4": "e"}), "")
        self.assertEqual(tired({}), "")
        self.assertIn("bring as many", tired({"1": "a", "2": "b", "3": "c", "4": "d"}))
        self.assertEqual(tired({"1": "a", "2": "b", "3": "c", "4": "d"}, 8), "")  # the user's own limit counts alone
        self.assertIn("8 rounds", tired({str(n): "a" for n in range(9)}, 8))

    def test_a_question_is_no_state(self):
        self.assertEqual(watchdawg.marks("1 · should fix · fixed? · orders.py:5 · Open orders get lost"), ("should fix", ""))
        self.assertEqual(watchdawg.marks("1 · should fix · fixed · orders.py:5 · Is it lost?"), ("should fix", "fixed"))
        self.assertEqual(watchdawg.kept_points("## Plan\n- 1 · done? · nobody tried it\n- 2 · done · tried it, why not?\n"), {2: True})

    def test_what_is_done_in_part_is_not_done(self):
        for state, counts in {"fixed": 1, "**Fixed**": 1, "fixed in 1a2b3c": 1, "fixed in round 2": 1, "fixed (round 2)": 1, "fixed in part": 0, "fixed (not tested)": 0, "fixed, but for the export": 0, "fixed in 2 of 3 places": 0, "not fixed": 0, "won't fix": 0}.items():
            head = f"1 · blocker · {state} · orders.py:5 · Open orders get lost"
            self.assertEqual(watchdawg.marks(head)[1], "fixed" if counts else "", state)
            self.assertEqual(watchdawg.still_open(f"### {head}\n"), [] if counts else [head], state)
        for state, counts in {"done ·": 1, "**done** ·": 1, "done ✅ ·": 1, "done:": 1, "done —": 1, "done. I ran it,": 1, "done in part ·": 0, "done (not tested) ·": 0, "done, but for the export ·": 0, "partly done ·": 0}.items():
            self.assertEqual(watchdawg.kept_points(f"## Plan\n- 1 · {state} line 6 of orders.py\n"), {1: True} if counts else {}, state)
        self.begun()
        self.reviewed(("Anybody pays", "fixed in part"))
        self.assertIn("what is fixed only in part is open", self.next("REPORT"))

    def test_a_finding_stays_the_same_however_its_state_is_written(self):
        first = [["orders.py", "open orders get lost"]]
        for head in ("1 · blocker · open · orders.py:5 · Open orders get lost", "**2** | Blocker (money) | fixed in round 2 | `orders.py:9` | Open orders get lost", "should fix · accepted until May · orders.py · Open orders get lost"):
            self.assertEqual(watchdawg.heavy(f"### {head}\n"), first, head)
        self.assertEqual(watchdawg.heavy("### 1 · minor · open · orders.py:5 · Small\n"), [])

    def test_a_report_answers_the_plan(self):
        self.git("switch", "-q", "-c", "refunds")
        self.plan()
        self.build()
        self.watchdawg("scope")
        self.read()
        self.reviewed(done="- 1 · done · the test ran\n")
        self.assertIn("what became of the plan's point 2", self.watchdawg("gate", code=1))
        self.reviewed(done="- 1 · done · the test ran\n- 2 · not done · it pays anything\n")
        self.watchdawg("run", f"{PYTHON} -m unittest test_refund")
        self.assertIn("the plan's point 2 isn't done", self.next("REPAIR"))

    def test_a_plan_goes_along_to_the_branch_that_is_begun_for_it(self):
        self.plan()
        self.git("switch", "-q", "-c", "refunds")
        self.write("orders.py", (self.root / "orders.py").read_text("utf-8") + REFUND)
        out = self.next("BUILD")
        self.assertIn("create test_refund.py", out)
        self.assertIn("`watchdawg plan --drop` ends it", out)
        self.write("test_refund.py", TEST)
        self.assertNotIn("WRONG", self.plan())
        self.assertIn("2 points to be done", self.watchdawg("scope"))
        self.commit("Refunds")
        self.git("switch", "-q", "main")
        self.git("switch", "-q", "-c", "other")
        out = self.next("NOTE")  # by now it belongs to the other branch
        self.assertIn("belongs to refunds", out)
        self.assertIn("\nPLAN ", out)

    def test_a_folder_and_a_file_in_it(self):
        self.write("src/old.py", "X = 1\n")
        self.commit("Source")
        self.plan(PLAN + "- change `src`: all of it\n- create `src/new.py`: more\n")
        self.build()
        self.write("src/old.py", "X = 2\n")
        out = self.next("BUILD")
        self.assertIn("create src/new.py", out)
        self.assertNotIn("change src", out)

    @unittest.skipIf(NT, "Windows has no such mode")
    def test_another_mode_is_a_change(self):
        self.write("run.sh", "echo hi\n")
        self.commit("Script")
        self.plan(PLAN + "- change `run.sh`: one can start it\n")
        self.build()
        (self.root / "run.sh").chmod(0o755)
        self.next("CHECK")

    def test_what_stands_in_commits_already_is_read_too(self):
        self.plan(PLAN + "- create `log.py`: what was paid\n")
        self.build()
        self.commit("Refunds")
        self.write("log.py", "def log(x):\n    print(x)\n")
        self.next("CHECK")
        self.watchdawg("scope")  # on the main branch, and without the name of the commit
        self.assertEqual({f["path"] for f in self.data()["files"]}, {"orders.py", "test_refund.py", "log.py"})

    def test_a_main_branch_of_another_name(self):
        self.git("branch", "-M", "trunk")
        self.git("update-ref", "refs/remotes/origin/trunk", "HEAD")
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
        self.plan(PLAN + "- create `log.py`: what was paid\n")
        self.build()
        self.commit("Refunds")
        self.git("update-ref", "refs/remotes/origin/trunk", "HEAD")  # as `git push` does
        self.write("log.py", "def log(x):\n    print(x)\n")
        self.assertIn("commits of others", self.watchdawg("scope"))  # they may be among them, and then the user has to hear how to leave them out
        self.assertEqual({f["path"] for f in self.data()["files"]}, {"orders.py", "test_refund.py", "log.py"})

    def test_a_plan_from_a_history_that_is_gone(self):
        self.plan()
        self.git("switch", "-q", "--orphan", "fresh")
        self.write("orders.py", BEFORE)
        self.commit("All of it anew")
        self.git("branch", "-M", "main")
        self.build()
        self.ran("python3 -m unittest")
        self.assertIn("orders.py", self.watchdawg(*re.search(r"`watchdawg (scope[^`]*)`", self.next("REVIEW"))[1].split()))

    def test_a_second_change_is_read_from_where_the_first_one_ended(self):
        self.write("orders.py", (self.root / "orders.py").read_text("utf-8") + REFUND)
        self.watchdawg("scope")
        self.read()
        self.reviewed()
        self.next("DONE", code=0)
        self.commit("Refunds")
        self.next("DONE", code=0)
        begun = self.data()["head"][:10]
        self.repaired(1)
        self.commit("More")
        self.repaired(2)
        self.assertIn(f"`watchdawg scope {begun}`", self.next("REVIEW"))

    def test_a_project_without_a_commit(self):
        self.git("switch", "-q", "--orphan", "fresh")
        self.write("orders.py", BEFORE)
        self.git("add", "-A")
        command = re.search(r"`git (commit [^`]*) -m 'Begin'`", self.next("ASK", 2))[1]
        self.git(*command.split(), "-q", "-m", "Begin")
        self.assertEqual(self.git("ls-tree", "-r", "--name-only", "HEAD"), "")  # also if something was added already
        self.next("REVIEW")
        self.assertIn("orders.py", self.watchdawg("scope"))

    def test_a_plan_that_grows_before_the_first_commit(self):
        self.git("switch", "-q", "--orphan", "fresh")
        text = self.swap("- change `orders.py`", "- create `orders.py`")
        self.plan(text)
        self.write("orders.py", BEFORE)
        self.write("log.py", "X = 1\n")
        self.assertNotIn("WRONG", self.plan(text + "- create `log.py`: what was paid\n"))

    def test_what_no_reader_gets_needs_none(self):
        self.write("package-lock.json", "{}\n")
        self.next("REVIEW")
        self.watchdawg("scope")
        self.assertIn("there is no report", self.next("REPORT"))
        self.report(text=f"# Review\nVersion {self.version()}\n\nNothing found.\n\n## Not covered\n- package-lock.json: no reader got it\n")
        self.next("DONE", code=0)

    def test_a_finished_review_leaves_no_rounds_behind(self):
        self.begun()
        for n in range(1, 6):
            self.reviewed()
            self.next("DONE", code=0)
            self.repaired(n)
            self.watchdawg("scope")
            self.watchdawg("brief", "parts")
            self.watchdawg("cover", self.code("part-1"))
        self.reviewed(("Anybody pays", "open"))
        self.assertIn("round 1 of 4", self.next("REPAIR"))

    def test_without_a_plan_on_the_main_branch(self):
        self.write("orders.py", (self.root / "orders.py").read_text("utf-8") + REFUND)
        self.watchdawg("scope")
        self.commit("Refunds")
        self.assertIn("nobody has read this change yet", self.next("REVIEW"))

    def checks(self):
        self.write("Makefile", f"test:\n\t{PYTHON} -m unittest\nlint:\n\ttrue\n")
        self.commit("Checks")
        self.begun()

    def test_every_check_of_the_project_has_to_pass(self):
        self.checks()
        self.watchdawg("run", "make lint")
        out = self.next("CHECK")
        self.assertIn("make test", out)
        self.assertNotIn("make lint", out)

    def test_a_check_counts_only_if_one_sees_how_it_ended(self):
        self.write("Makefile", "test:\n\tfalse\n")
        self.commit("Checks")
        self.begun()
        for line in ("make test || true", "make test; echo done", "if make test; then echo well; fi"):
            self.watchdawg("run", line)
            self.assertIn("watchdawg run 'make test'", self.next("CHECK"))

    def test_checks_that_failed_together_may_pass_one_by_one(self):
        self.checks()
        self.ran("make lint && make test", 2)
        self.ran("make test")
        self.assertIn("make lint && make test", self.next("REPAIR"))
        self.ran("make lint")
        self.next("REPORT")

    def test_one_of_two_that_failed_together_is_left_out(self):
        self.checks()
        self.ran("make lint && make test", 2)
        self.assertIn("make lint && make test", self.next("REPAIR", 1, "--without", "make lint"))  # nobody knows about the other one yet
        self.ran("make test")
        self.next("REPORT", 1, "--without", "make lint")

    def test_what_ran_in_a_subfolder_is_left_out_there(self):
        self.write("sub/a.py", "X = 1\n")
        self.commit("Folder")
        self.begun()
        for line in ("make lint", "./weird"):
            self.watchdawg("run", line + " 2>/dev/null; exit 1", code=1, cwd=self.root / "sub")
            kept = self.root / ".watchdawg/run/receipts.jsonl"
            kept.write_text(kept.read_text("utf-8").replace(" 2>/dev/null; exit 1", ""), "utf-8")
            self.assertIn("REPORT", self.watchdawg("next", "--without", "make lint", "--without", "./weird", code=1, cwd=self.root / "sub"))

    def test_a_tool_that_nobody_knows_may_test_too(self):
        self.write("test_old.py", TEST)
        self.commit("Tests")
        self.begun()
        self.ran("black --check tests")
        self.assertIn("isn't known here as a test", self.next("CHECK"))
        self.ran("hatch test")
        self.next("REPORT")
        self.repaired(1)
        self.ran("busted")
        self.next("CHECK")
        self.next("ATTACK", 1, "--without", "busted")

    def test_a_linter_that_is_left_out_excuses_no_test(self):
        self.write("test_old.py", TEST)
        self.checks()
        (self.root / "Makefile").write_text("lint:\n\tfalse\n", "utf-8")
        self.assertIn("the command for the tests", self.next("CHECK", 1, "--without", "make lint"))

    def test_a_linter_alone_is_no_test(self):
        self.write("Makefile", "lint:\n\ttrue\n")
        self.write("test_old.py", TEST)
        self.commit("Checks")
        self.begun()
        self.watchdawg("run", "make lint")
        self.assertIn("the command for the tests", self.next("CHECK"))

    def test_from_a_subfolder_it_says_where_to_run_it(self):
        self.write("sub/a.py", "X = 1\n")
        self.checks()
        self.assertIn("from the top folder", self.watchdawg("next", code=1, cwd=self.root / "sub"))
        self.assertNotIn("from the top folder", self.next("CHECK"))
        (self.root / "Makefile").unlink()
        self.assertNotIn("from the top folder", self.watchdawg("next", code=1, cwd=self.root / "sub"))  # only who works here knows that command, and where it runs

    def test_what_was_left_out_did_not_pass(self):
        self.write("Makefile", "test:\n\tfalse\n")
        self.commit("Checks")
        self.begun()
        self.reviewed()
        self.assertIn("no check passed", self.next("DONE", 0, "--without", "make test"))

    def test_a_run_sees_the_code_as_it_is_now(self):
        """Python takes what it compiled before, if time and size of a file are the same. An edit in the same second often leaves both."""
        for price in ("6", "5"):
            self.write("test_refund.py", "import price\nassert price.PRICE == 5, price.PRICE\n")
            self.write("price.py", f"PRICE = {price}\n")
            os.utime(str(self.root / "price.py"), (1700000000, 1700000000))
            self.watchdawg("run", f"{PYTHON} test_refund.py", code=int(price == "6"))

    def test_a_run_names_the_files_that_it_changed(self):
        self.assertIn("(last.txt)", self.watchdawg("run", "echo x >> last.txt"))

    def test_a_review_that_begins_while_a_check_runs(self):
        self.assertIn("noted for the code as it is now", self.watchdawg("run", "rm -rf .watchdawg/run/objects*"))  # as `scope` does, when it begins anew

    def test_a_run_that_cleans_up_all_that_git_ignores(self):
        self.assertIn("noted for the code as it is now", self.watchdawg("run", "rm -rf .watchdawg"))  # as `git clean -fdx` does
        self.assertEqual(self.git("status", "--short"), "")

    def test_a_command_that_was_wrong_is_no_failure_of_the_code(self):
        self.checks()
        self.write("test_refund.py", TEST)
        self.watchdawg("run", "make lint")
        self.watchdawg("run", "pythn3 -m unittest", code=127)
        self.assertIn("make test", self.next("CHECK"))
        self.watchdawg("run", "make test")
        self.next("ATTACK")

    def test_a_check_that_cannot_pass_is_left_out_aloud(self):
        self.checks()
        self.write("test_old.py", "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_old(self):\n        self.fail('since last year')\n")
        self.watchdawg("run", "make lint")
        self.watchdawg("run", "make test", code=2)
        self.assertIn("--without", self.next("REPAIR"))
        self.next("ATTACK", 1, "--without", "make test")
        self.attacked()
        self.reviewed()
        self.assertIn("left out, so tell the user: `make test`", self.next("DONE", 0, "--without", "make test"))

    def test_a_part_of_a_check_is_not_the_check(self):
        self.write("package.json", '{"scripts": {"test": "jest"}}')
        self.commit("Checks")
        self.begun()
        self.ran("npm run test -- a.test.js")
        self.assertIn("npm run test", self.next("CHECK"))
        self.ran("npm test 2>&1 | tail -3")  # the same in other words
        self.next("REPORT")

    def ran(self, line, code=0):
        """As if this command had been run and had ended so."""
        self.watchdawg("run", f"exit {code}", code=code)
        kept = self.root / ".watchdawg/run/receipts.jsonl"
        *old, last = kept.read_text("utf-8").splitlines()
        kept.write_text("\n".join([*old, json.dumps(dict(json.loads(last), run=line))]) + "\n", "utf-8")

    def test_where_a_check_ran_counts(self):
        self.write("sub/Makefile", "test:\n\ttrue\n")
        self.checks()
        self.watchdawg("run", "make lint")
        self.watchdawg("run", "make test", cwd=self.root / "sub")
        self.assertIn("make test", self.next("CHECK"))

    def test_any_command_is_no_check(self):
        self.write("test_old.py", TEST)
        self.commit("Tests")
        self.begun()
        self.watchdawg("run", "ls")
        self.next("CHECK")
        self.watchdawg("run", "./ci", code=127)
        self.next("CHECK")
        self.watchdawg("run", "false", code=1)
        self.assertIn("false", self.next("REPAIR"))

    def test_a_check_of_the_project_that_cannot_start_is_said(self):
        self.write("package.json", '{"scripts": {"test": "jest"}}')
        self.commit("Checks")
        self.begun()
        self.ran("npm test", 127)
        self.assertIn("couldn't start", self.next("REPAIR"))
        self.next("REPORT", 1, "--without", "npm run test")

    def test_the_gate_ends_no_plan_that_is_half_built(self):
        self.plan()
        self.git("switch", "-q", "-c", "refunds")
        self.write("orders.py", (self.root / "orders.py").read_text("utf-8") + REFUND)
        self.watchdawg("scope")
        self.read()
        self.reviewed()
        self.watchdawg("gate")
        self.assertIn("create test_refund.py", self.next("BUILD"))

    def test_notes_before_a_review_are_no_change(self):
        self.write("Makefile", "test:\n\ttrue\n")
        self.commit("Checks")
        self.git("switch", "-q", "-c", "refunds")
        self.write("orders.py", (self.root / "orders.py").read_text("utf-8") + REFUND)
        self.watchdawg("run", "make test")
        self.write(".watchdawg/PROJECT.md", "# Notes\n")
        self.next("REVIEW")

    def test_no_repairs_at_all(self):
        self.begun()
        self.reviewed(("Anybody pays", "open"))
        self.next("STOP", 2, "--rounds", "0")

    def test_what_prove_ran_is_no_check(self):
        self.checks()
        self.watchdawg("run", "make lint")
        self.ran("make test")
        kept = self.root / ".watchdawg/run/receipts.jsonl"
        kept.write_text(kept.read_text("utf-8").replace('"asked": "run"', '"asked": "same"'), "utf-8")
        self.assertIn("make test", self.next("CHECK"))

    def test_done_goes_by_the_report_of_this_version(self):
        self.begun()
        self.reviewed()
        reports = self.root / ".watchdawg/reviews"
        old = (reports / "one.md").read_text("utf-8")
        self.repaired(1)
        self.attacked()
        self.reviewed()
        report = reports / "one.md"
        report.write_text(report.read_text("utf-8") + "\n## Minor\n- a.py:1: small. (ran)\n", "utf-8")
        (reports / "old.md").write_text(old, "utf-8")
        self.assertIn("1 minor", self.next("DONE", code=0))

    def test_no_question_in_other_words(self):
        for none in ("none", "No open questions.", "n/a", "None, all decided", "nothing", "None. The request says all of it.", "No open questions left.", "No questions for the user", "Nothing open right now"):
            self.plan(PLAN + f"\n## Open\n- {none}\n")
            self.next("BUILD")
        for some in ("No refund after 30 days is what I took. Only the user knows", "Nothing stops two at once: I would add a lock", "None of the prices are decided yet", "Nothing says who may delete an order"):
            self.plan(PLAN + f"\n## Open\n- {some}\n")
            self.next("ASK", 2)

    def test_our_own_notes_are_no_change(self):
        self.checks()
        self.write("test_refund.py", TEST)
        self.watchdawg("scope", "--again")
        for x in ("make lint", "make test"):
            self.watchdawg("run", x)
        self.write(".watchdawg/PROJECT.md", "# Notes\n")
        self.next("ATTACK")

    def test_a_question_waits_for_the_user(self):
        self.plan(PLAN + "\n## Open\n- May an admin refund more?\n")
        self.assertIn("May an admin refund more?", self.next("ASK", 2))
        self.plan(PLAN + "\n## Open\n- none\n")
        self.next("BUILD")

    def test_done_names_what_stays(self):
        self.begun()
        self.reviewed()
        report = self.root / ".watchdawg/reviews/one.md"
        report.write_text(report.read_text("utf-8").replace("## Not covered", "## Minor\n- a.py:1: small. (ran)\n- b.py:2: fixed. small too. (ran)\n\n## Open questions\n- Who may?\n\n## Not covered"), "utf-8")
        self.assertIn("1 minor, 1 open questions", self.next("DONE", code=0))
        report.write_text(report.read_text("utf-8").replace("## Minor", HEAVY.format(n=1, state="open", title="Small").replace("should fix", "minor") + "## Minor"), "utf-8")
        self.assertIn("2 minor, 1 open questions", self.next("DONE", code=0))

    def test_an_attacker_hears_what_is_known(self):
        self.begun()
        self.reviewed(("Anybody pays", "fixed"))
        report = self.root / ".watchdawg/reviews/one.md"
        report.write_text(report.read_text("utf-8") + "\n## Minor\n- a.py:1: a hard link gets lost. (ran)\n\n## Dropped\n- two at once: there is a lock\n", "utf-8")
        self.repaired(1)
        self.watchdawg("scope", "--again")
        self.watchdawg("brief", "attack")
        known = self.task("attack").partition("# Already reported")[2]
        self.assertIn("a hard link gets lost", known)
        self.assertIn("two at once", known)
        self.assertNotIn("Anybody pays", known)

    def test_the_review_goes_by_the_plan_as_it_is_now(self):
        self.git("switch", "-q", "-c", "refunds")
        self.plan()
        self.build()
        self.watchdawg("scope")
        self.read()
        self.watchdawg("run", f"{PYTHON} -m unittest test_refund")
        self.reviewed(done="- 1 · done · the test ran\n- 2 · not done · it pays anything\n")
        self.next("REPAIR")
        self.plan(re.sub(r"(?m)^2\. .*\n", "", PLAN))
        self.reviewed(done="- 1 · done · the test ran\n")
        self.next("DONE", code=0)

    def test_the_user_can_settle_a_point(self):
        self.git("switch", "-q", "-c", "refunds")
        self.plan()
        self.build()
        self.watchdawg("scope")
        self.read()
        self.reviewed(done="- 1 · done · the test ran\n- 2 · accepted · the user wants it later\n")
        self.watchdawg("gate")

    def test_a_plan_can_be_given_up(self):
        self.plan()
        self.assertIn("isn't followed any more", self.watchdawg("plan", "--drop"))
        self.next("PLAN")


class Beside(Session, Planned):
    """What the hooks say about the plan at the end of a turn."""

    def test_what_was_planned_and_not_done_and_the_other_way_round(self):
        self.ask("let people take back a part")
        self.run_("watchdawg plan", act=self.plan)
        self.edit("orders.py", "def total(items):\n    return sum(i['price'] * i['count'] for i in items)\n" + REFUND)
        self.edit("pay.py", GOOD)
        reason = self.held()
        self.assertIn("the plan says create, and nothing has happened there", reason)
        self.assertIn("the plan doesn't name this file", reason)
        self.assertNotIn("orders.py:1 the plan", reason)

    def test_a_plan_from_before_is_no_measure(self):
        self.plan()
        kept = self.root / ".watchdawg/run/plan.json"
        kept.write_text(json.dumps(dict(self.books(), when=1)), "utf-8")
        os.utime(str(kept), (watchdawg.OURS, watchdawg.OURS))
        self.ask("something else")
        self.edit("orders.py", BEFORE + REFUND)
        self.edit("pay.py", GOOD + "\n\npay(1)\n")
        self.assertNotIn("the plan", json.dumps(self.stop()))

    def test_a_plan_that_is_taken_up_again_counts(self):
        self.plan()
        self.ask("go on with it")
        self.run_("watchdawg next", act=lambda: self.watchdawg("next", code=1))
        self.edit("orders.py", BEFORE + REFUND)
        self.assertIn("the plan says create", self.held())

    def test_a_planned_folder_names_its_files(self):
        self.write("src/old.py", "X = 1\n")
        self.commit("Source")
        self.ask("let people take back a part")
        self.run_("watchdawg plan", act=lambda: self.plan(PLAN + "- change `src`: all of it\n"))
        self.edit("src/new.py", GOOD + "\n\npay(1)\n")
        reason = self.held()
        self.assertIn("the plan says create", reason)
        self.assertNotIn("the plan doesn't name", reason)

    def test_a_plan_judges_only_its_own_work(self):
        self.ask("let people take back a part")
        self.run_("watchdawg plan", act=self.plan)
        self.ask("and something small beside it")
        self.edit("pay.py", GOOD + "\n\npay(1)\n")
        self.assertNotIn("the plan", json.dumps(self.stop()))
        self.edit("orders.py", BEFORE + REFUND + "\n\nrefund({}, 1)\n")
        self.edit("test_refund.py", TEST)
        self.stop()
        self.stop(again=True)
        self.ask("now this")
        self.run_("watchdawg plan", act=self.plan)  # noted once more, it's as finished as before
        self.edit("orders.py", BEFORE + REFUND + "\n\nrefund({}, 2)\n")
        self.edit("more.py", GOOD + "\n\npay(2)\n")
        self.assertNotIn("the plan", json.dumps(self.stop()))

    def test_a_question_in_the_middle_is_not_held_up(self):
        self.ask("let people take back a part")
        self.run_("watchdawg plan", act=self.plan)
        self.edit("orders.py", "def total(items):\n    return sum(i['price'] * i['count'] for i in items)\n" + REFUND)
        self.assertNotIn("the plan says", json.dumps(self.stop("Shall an admin be able to take back more?")))


if __name__ == "__main__":
    unittest.main()
