"""Tests of scripts/plan.py: the plan before the work, and the way from there to the last repair. Run: python3 -m unittest discover tests"""

import json
import os
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_watch import GOOD, Session  # noqa: E402
from test_watchdawg import BEFORE, Project  # noqa: E402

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
        for none in ("none", "No open questions.", "n/a", "None, all decided", "nothing"):
            self.plan(PLAN + f"\n## Open\n- {none}\n")
            self.next("BUILD")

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
