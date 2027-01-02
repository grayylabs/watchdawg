"""Tests of the row above the prompt: what it says, and when (scripts/row.py). How it is drawn and pressed is in row.test.tsx, for `claude plugin test .`"""

import json
import os
import re
import shutil
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_watch import BAD, GOOD, Session  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LONG = "".join(f"def part{i}(x):\n    return x + {i + 2}\n\n\n" for i in range(12))
MORE = LONG.replace("part", "bill")
TOLD = "<task-notification>\nA background command is done.\n</task-notification>"
UNTESTED = "import pay\n\n\ndef test_pay():\n    assert pay.pay(1) == 1\n"
PUSH = {"tool_name": "Bash", "tool_input": {"command": "git push --force origin main"}}


class Row(Session):
    def row(self, **more):
        return self.hook("Row", **more)

    def one(self, **more):
        """The project that the row is about."""
        row = self.row(**more)
        self.assertNotIn("Git ", row.get("text", ""))  # it took too long, or can't read the project. Then nothing below could be right
        return (row["projects"] or [None])[0]

    @staticmethod
    def changed(project):
        """How much changed, and in how many files. The short row leaves the files out."""
        return project["about"].partition(": ")[2].partition(". It touches")[0]

    def gate(self, title, project=None):
        return next((x for x in (project or self.one() or {"gates": []})["gates"] if x["title"] == title), None)

    def button(self):
        """That of the step which the row suggests."""
        one = self.one()
        return one["gates"][one["step"]]["button"] if one and one["step"] is not None else None

    def done(self, *args, **more):
        """The agent is done, held up or not, and the row is asked for as Claude Code does it."""
        if self.stop(*args, **more).get("decision"):
            self.stop(*args, again=True, **more)
        return self.row(ended="answer")

    def fresh(self):
        return self.row(do="fresh", root=str(self.root.resolve()))

    def later(self, act=lambda: None):
        """The program begins a turn, and the agent does something in it."""
        self.ask(TOLD)
        act()
        return self.done()

    def shop(self, name="shop"):
        """Another project, beside that of the session."""
        other = (Path(self.tmp.name) / name).resolve()
        other.mkdir()
        self.git("init", "-q", "-b", "main", cwd=other)
        self.git("commit", "-qm", "x", "--allow-empty", cwd=other)
        return other

    def away_with(self, folder):
        for file in folder.rglob("*"):
            file.chmod(0o700)  # git protects its files, and Windows then deletes none of them
        shutil.rmtree(str(folder))

    def edit_at(self, file, text):
        given = {"tool_name": "Write", "tool_input": {"file_path": str(file), "content": text}}
        self.hook("PreToolUse", **given)
        file.write_bytes(text.encode("utf-8"))  # write_text gives other line ends on Windows
        self.hook("PostToolUse", tool_response={}, **given)

    def review(self):
        """A real one, as far as Watchdawg can tell: the change was listed, a reader got it and handed in its codes."""
        self.watchdawg("scope")
        self.read()

    def compare(self, name="billing.py", code=1):
        """1: they differ. 0: the same, and faults were noticed."""
        self.watchdawg("prove", "same", "--breaks", "4", "--run", f'"{sys.executable}" {name}', code=code)

    # ---------------------------------------------------------------- it is always there

    def test_with_nothing_to_do_it_says_so(self):
        self.hook("SessionStart")
        self.assertEqual((self.row()["text"], self.row()["projects"], self.row()["level"]), ("Watching. Nothing has changed yet", [], "on"))
        self.assertEqual([x["button"] for x in self.row()["more"]], ["Review", "Improve"])
        self.ask("say hello")
        self.assertEqual(self.done()["projects"], [])

    def test_without_git_it_says_why(self):
        plain = Path(self.tmp.name) / "plain"
        plain.mkdir()
        self.hook("SessionStart", cwd=str(plain))
        self.assertIn("isn't under git", self.row(cwd=str(plain))["text"])
        self.assertEqual(self.row(cwd=str(plain))["more"], [])

    def test_it_is_there_before_the_session_was_told(self):
        self.assertIn("Nothing has changed", self.row()["text"])  # Claude Code may ask for the row first

    def test_a_small_good_change(self):
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        one = self.done()["projects"][0]
        self.assertEqual((one["text"], one["name"], one["step"]), ("+2 −0", "", None))
        self.assertEqual([(x["title"], x["state"]) for x in one["gates"]], [("Points", "good"), ("Checks", "idle"), ("Review", "idle")])
        self.assertRegex(one["about"], r"^Since \d\d:\d\d: \+2 −0 in 1 file$")

    def test_all_that_is_known_about_a_change(self):
        self.write("test_pay.py", UNTESTED)
        self.write("billing.py", "def part0(x):\n    return x\n")
        self.commit("Begin")
        self.ask("Refactor the billing")
        self.edit("billing.py", LONG + BAD)
        board = self.done()
        one = board["projects"][0]
        lines = sum(map(int, re.findall(r"[+−](\d+)", one["text"])))
        self.assertEqual([(x["title"], x["state"], x["brief"], x["button"]) for x in one["gates"]],
                         [("Points", "bad", "1 point", "Fix"), ("Checks", "open", "not checked", "Run checks"), ("Review", "open", f"money: 0/{lines} reviewed", "Review"), ("Behaviour", "open", "not compared", "Prove")])
        self.assertIn("It touches money", one["about"])
        self.assertEqual([x.split(" ")[0] for x in one["gates"][0]["lines"]], ["billing.py:52"])
        self.assertIn("- [ ] Checks: No check was seen to pass", one["report"])
        self.assertEqual(board["caught"], "12 things pointed out to the agent, none put right")
        self.later(lambda: self.edit("billing.py", LONG + GOOD))
        self.assertIn("11 smaller ones for you to judge", self.gate("Points")["text"])
        self.assertEqual((len(self.gate("Points")["lines"]), self.gate("Points")["lines"][-1]), (6, "and 6 more"))
        self.assertEqual(self.row()["caught"], "12 things pointed out to the agent, 1 put right")

    def test_the_steps_come_one_after_the_other(self):
        self.write("test_pay.py", UNTESTED)
        self.write("billing.py", "print(1)\n")
        self.commit("Begin")
        self.ask("Refactor the billing")
        self.edit("billing.py", LONG + BAD + "\n\nprint(part1(1))\n")
        self.done()
        self.assertEqual(self.button(), "Fix")
        self.later(lambda: self.edit("billing.py", LONG + "print(part1(1))\n"))
        self.assertEqual(self.button(), "Run checks")
        self.later(lambda: self.run_("pytest -q", "1 passed"))
        self.assertEqual(self.button(), "Review")
        self.later(self.review)
        self.assertEqual(self.button(), "Prove")
        self.later(lambda: self.watchdawg("prove", "same", "--run", f'"{sys.executable}" -c ""', code=2))  # it noticed no fault, so it says nothing
        self.assertEqual(self.button(), "Prove")
        self.later(self.compare)
        self.assertIsNone(self.button())

    # ---------------------------------------------------------------- points

    def test_what_the_agent_left_can_be_fixed(self):
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.done()
        gate = self.gate("Points")
        self.assertEqual((gate["state"], gate["button"]), ("bad", "Fix"))
        self.assertIn("- pay.py:4: Handle it", gate["prompt"])
        self.ask("never mind, go on")
        self.done()
        self.assertEqual(self.button(), "Fix")  # it's still there, so the row still says so

    def test_it_stays_until_it_is_put_right(self):
        self.ask("let people pay")
        self.edit("pay.py", "\n\n".join((BAD, BAD.replace("pay(", "back("))))
        self.assertEqual(self.done()["projects"][0]["gates"][0]["brief"], "2 points")
        self.later(lambda: self.edit("notes.py", GOOD.replace("pay(", "note(")))
        self.assertEqual(self.gate("Points")["brief"], "2 points")
        self.later(lambda: self.edit("pay.py", "LIMIT = 5\n\n\n" + "\n\n".join((GOOD, BAD.replace("pay(", "back(")))))
        self.assertIn("- pay.py:11:", self.gate("Points")["prompt"])  # where it is now
        self.later(lambda: self.edit("pay.py", GOOD))
        self.assertEqual(self.gate("Points")["state"], "good")

    def test_a_fault_between_two_files(self):
        """It shows only in the whole change: whatever else is written, it stays until one of the two is put right."""
        self.write("form.py", "def stamp(ts):\n    return ts\n")
        self.write("digest.py", "from form import stamp\n\nprint(stamp(1))\n")
        self.commit("Stamp")
        self.ask("add the zone")
        self.edit("form.py", "def stamp(ts, zone):\n    return ts + zone\n")
        self.done()
        self.later(lambda: self.edit("notes.py", GOOD))
        self.assertIn("- digest.py:3:", self.gate("Points")["prompt"])
        self.later(lambda: self.edit("form.py", "def stamp(ts, zone=0):\n    return ts + zone\n"))
        self.assertEqual(self.gate("Points")["state"], "good")

    def test_what_was_there_before_is_none_of_ours(self):
        self.write("pay.py", BAD.replace("pay(", "old("))
        self.commit("Pay")
        self.ask("let people pay")
        self.edit("pay.py", "\n\n".join(BAD.replace("pay(", x) for x in ("old(", "pay(")))
        self.done()
        self.assertEqual(self.gate("Points")["brief"], "1 point")

    def test_what_the_agent_explained_is_settled(self):
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.done()
        self.ask(self.gate("Points")["prompt"])
        self.stop("It may stay, because the shop asks again.")
        self.row(ended="aborted")  # the user stopped it, so nothing was explained
        self.assertEqual(self.gate("Points")["state"], "bad")
        self.row(ended="answer")
        self.assertEqual(self.gate("Points")["state"], "bad")  # and what comes after that explains nothing either
        self.ask(self.gate("Points")["prompt"])
        self.done("Should I raise it or log it?")
        self.assertEqual(self.gate("Points")["state"], "bad")  # a question is no reason
        self.ask(self.gate("Points")["prompt"])
        self.stop("It may stay, because the shop asks again.")
        self.row(ended="answer")
        self.assertEqual((self.gate("Points")["state"], self.gate("Points")["text"]), ("good", "Nothing that has to be put right. 1 point settled. 1 smaller one for you to judge"))
        self.ask("go on")
        self.edit("back.py", BAD.replace("pay(", "back("))
        self.done()
        self.assertEqual((self.gate("Points")["brief"], self.gate("Points")["text"]), ("1 point", "1 left. 1 point settled. 2 smaller ones for you to judge"))
        self.assertNotIn("- pay.py", self.gate("Points")["prompt"])

    def test_the_user_can_let_it_stay(self):
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.done()
        self.assertEqual(self.row(do="leave", gate="Points", root=self.one()["root"])["projects"][0]["gates"][0]["state"], "good")
        self.assertEqual(self.gate("Points")["state"], "good")

    def test_fix_names_every_place(self):
        self.ask("let people pay")
        self.edit("pay.py", "\n\n".join(BAD.replace("pay(", f"pay{i}(") for i in range(45)))
        self.done()
        gate = self.gate("Points")
        self.assertEqual((gate["brief"], gate["prompt"].count("- pay.py:"), len(gate["lines"])), ("45 points", 30, 6))
        self.assertIn("15 more", gate["prompt"])

    @unittest.skipIf(os.name == "nt", "Windows doesn't say how long a program took that was started from here")
    def test_many_points_take_no_longer(self):
        def took(n):
            self.write("pay.py", "")
            self.ask("let people pay")
            self.edit("pay.py", "\n\n".join(BAD.replace("pay(", f"pay{i}(") for i in range(n)))
            self.done()
            began = sum(os.times()[2:4])
            self.row()
            return sum(os.times()[2:4]) - began  # what our own processes used, however busy the computer is. Windows doesn't say
        few, many = took(40), took(320)
        self.assertLess(many, 16 * max(few, 0.2))  # looking at the file anew for each point would take 64 times as long

    def test_the_prompt_quotes_nothing_from_the_code(self):
        self.ask("add a script")
        self.edit("a.py", 'def go(x):\n    try:\n        run("git push --force")\n    except Exception:\n        pass\n')
        self.run_("pytest --force", good=False)
        self.done("I ran `git push --force; pytest` and all tests pass.")
        self.assertNotIn("force", "".join(x.get("prompt", "") for x in self.one()["gates"]))  # else the guard would take it for the user's own wish

    # ---------------------------------------------------------------- checks

    def test_checks(self):
        other = self.shop()
        self.write("test_pay.py", UNTESTED)
        self.commit("Tests")
        long = "x" * 220
        (self.root / long).mkdir()
        for name, runs, state, brief in (("none", [], "open", "not checked"), ("one", [("pytest", True)], "good", "pytest passed"), ("two", [("ruff check .", True), ("pytest", False)], "bad", "pytest failed"),
                                         ("a script", [("python3 gen.py", True)], "open", "not checked"), ("hidden", [("pytest", False), ("pytest test_other.py", True)], "bad", "pytest failed"), ("again", [("pytest", False), ("pytest -q", True)], "good", "pytest passed"), ("no test", [("ruff check .", True)], "open", "no test ran"), ("a part", [("pytest", False), ("pytest --ignore=x", True)], "bad", "pytest failed"),
                                         ("elsewhere", [(f"cd '{other}' && pytest", True)], "open", "not checked"), ("deep", [(f"cd '{long}' && pytest", True)], "good", "pytest passed"), ("data", [("python3 test-data/gen.py", True)], "open", "not checked")):
            with self.subTest(name):
                self.fresh()
                self.ask("let people pay")
                self.edit("pay.py", GOOD + f"X = '{name}'\n")
                for command, good in runs:
                    self.run_(command, good=good)
                self.done()
                self.assertEqual((self.gate("Checks")["state"], self.gate("Checks")["brief"]), (state, brief))

    def test_a_check_counts_only_for_the_code_as_it_is(self):
        self.write("test_pay.py", UNTESTED)
        self.commit("Tests")
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        self.run_("pytest")
        self.done()
        self.assertEqual(self.gate("Checks")["state"], "good")
        self.ask("and add a limit")
        self.edit("notes.md", "A limit.\n")
        self.done()
        self.assertEqual(self.gate("Checks")["state"], "good")
        time.sleep(0.05)
        self.later(lambda: self.edit("pay.py", GOOD + "LIMIT = 5\n"))
        self.assertEqual((self.gate("Checks")["state"], self.gate("Checks")["text"]), ("open", "`pytest` passed, but the code has changed since"))

    def pay(self, more=""):
        """A project with a test, and a change in it."""
        self.write("test_pay.py", UNTESTED)
        self.write("settings.json", "{}\n")
        self.commit("Tests")
        self.ask("let people pay")
        self.edit("pay.py", GOOD + more)

    def test_what_passes_without_the_change_settles_nothing(self):
        self.pay()
        self.run_("npm test", good=False)
        self.run_("git stash -u", act=lambda: self.git("stash", "-q", "-u"))
        self.run_("npm test")
        self.run_("git stash pop", act=lambda: self.git("stash", "pop", "-q"))
        self.run_("npx jest pay.test.js")
        self.done()
        self.assertEqual(self.gate("Checks")["brief"], "npm test failed")

    def test_an_attempt_that_was_taken_back_failed_for_nothing(self):
        self.pay()
        self.run_("pytest")
        self.edit("pay.py", GOOD + "X = 1\n")
        self.run_("pytest", good=False)
        self.edit("pay.py", GOOD)
        self.done()
        self.assertEqual(self.gate("Checks")["brief"], "pytest passed")

    def test_a_check_after_a_command_that_changed_the_code(self):
        self.pay()
        self.run_("ruff check --fix . && pytest", act=lambda: self.write("pay.py", GOOD + "X = 1\n"))
        self.done()
        self.assertEqual(self.gate("Checks")["brief"], "pytest passed")
        self.run_("pytest && ruff check --fix .", act=lambda: self.write("pay.py", GOOD + "X = 2\n"))
        self.assertEqual(self.gate("Checks")["brief"], "not checked")  # the test saw the version before

    def test_settings_that_changed_after_the_check(self):
        self.pay()
        for name, text, brief in (("settings.json", '{"a": 1}\n', "not checked"), (".gitignore", "x\n", "pytest passed"), (".github/workflows/a.yml", "a: 1\n", "pytest passed"), ("report.xml", "<a/>\n", "pytest passed"), ("pay.py", GOOD + "# a remark\n", "pytest passed")):
            self.run_("pytest")
            self.edit(name, text)
            self.done()
            self.assertEqual(self.gate("Checks")["brief"], brief, name)

    def test_the_folder_of_a_check_in_a_large_project(self):
        for name in ("a", "b"):
            self.write(f"packages/{name}/i.ts", "export const a = 1\n")
        self.pay()
        self.run_("cd packages/a && npm test", good=False)
        self.run_("cd packages/b && npm test")
        self.done()
        self.assertEqual((self.gate("Checks")["brief"], self.gate("Checks")["text"]), ("npm test failed", "`npm test` in `packages/a` failed, and hasn't passed since"))
        self.assertIn("with the same words as then: `npm test` in `packages/a`.", self.gate("Checks")["prompt"])

    def test_a_command_that_goes_into_a_folder(self):
        """Afterwards Claude Code tells the folder in which a command ended, and not the one in which it began."""
        self.write("packages/a/i.ts", "export const a = 1\n")
        self.pay()
        top, below = str(self.root), str(self.root / "packages/a")
        for command, begins, ends, good, brief in (("cd packages/a && npm test", top, top, False, "npm test failed"), ("cd packages/a && npm test", top, below, True, "npm test passed"), ("cd ../.. && pytest", below, top, True, "pytest passed")):
            self.edit("pay.py", GOOD + f"X = {brief!r}\n")
            given = {"tool_name": "Bash", "tool_input": {"command": command}}
            self.hook("PreToolUse", cwd=begins, **given)
            self.hook("PostToolUse" if good else "PostToolUseFailure", cwd=ends, tool_response={}, **given)
            self.assertEqual(self.gate("Checks")["brief"], brief, command)

    def test_a_helper_that_writes_while_a_check_runs(self):
        self.pay()
        for act, brief in ((lambda: self.edit("other.py", "X = 1\n"), "not checked"), (lambda: None, "pytest passed")):
            self.run_("pytest", act=act)
            self.assertEqual(self.gate("Checks")["brief"], brief)

    def test_a_line_that_tells_how_the_check_ended(self):
        self.pay()
        for code, brief in ((2, "npx tsc … failed"), (0, "no test ran")):
            self.run_('npx tsc --noEmit; echo "exit $?"', f"exit {code}")
            self.assertEqual(self.gate("Checks")["brief"], brief)

    def test_a_check_of_something_that_is_not_there(self):
        self.pay()
        given = {"tool_name": "Bash", "tool_input": {"command": "pytest tests/test_pays.py"}}
        self.hook("PostToolUseFailure", error="Exit code 4\nERROR: file or directory not found: tests/test_pays.py\n\n\nno tests ran in 0.00s", **given)
        self.assertEqual(self.gate("Checks")["brief"], "not checked")

    def test_many_runs_take_no_longer(self):
        self.pay()
        for n in range(30):
            self.run_("pytest", act=lambda n=n: [self.write(f"p{i}.py", f"X = {n}\n") for i in range(6)])
        self.edit("pay.py", GOOD + "X = 30\n")
        self.done()
        log = Path(self.tmp.name) / "git.log"
        with mock.patch.dict(os.environ, GIT_TRACE2_EVENT=str(log)):
            self.assertEqual(self.gate("Checks")["text"], "`pytest` passed, but the code has changed since")
        self.assertLess(log.read_text("utf-8").count('"event":"start"'), 80)

    def test_how_a_check_in_the_background_ends_nobody_knows(self):
        self.write("test_pay.py", UNTESTED)
        self.commit("Tests")
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        self.hook("PostToolUse", tool_name="Bash", tool_input={"command": "pytest", "run_in_background": True}, tool_response={"stdout": "", "stderr": ""})
        self.done()
        self.assertEqual(self.gate("Checks")["state"], "open")

    def test_the_agent_is_held_up_for_checks_of_another_project(self):
        other = self.shop()
        self.write("test_pay.py", UNTESTED)
        self.commit("Tests")
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        self.run_(f"cd '{other}' && pytest")
        self.assertIn("nothing was run", self.held())

    def test_nobody_says_it_passes_while_a_failure_is_open(self):
        self.write("test_pay.py", UNTESTED)
        self.commit("Tests")
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        self.run_("pytest", good=False)
        self.run_("python3 -c 'print(1)'")
        self.assertIn("`pytest` failed, and hasn't passed since", self.held("All tests pass."))

    # ---------------------------------------------------------------- review

    def test_a_risky_change_wants_a_review_until_it_had_one(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.done()
        gate = self.gate("Review")
        self.assertEqual((self.button(), gate["command"], gate["brief"], gate["args"]), ("Review", "watchdawg:review", "money: 0/48 reviewed", ""))
        self.ask("/watchdawg:review")
        self.review()
        self.done()
        self.assertEqual((self.gate("Review")["state"], self.gate("Review")["text"]), ("good", "All 48 changed lines were read"))

    def found(self, state="open"):
        self.review()
        self.report(text=f"# Review\nVersion {self.version()}\n\n### 1 · should fix · {state} · billing.py:1 · The sum is wrong\nCase: a user pays 5 and gets 7.\nCause: line 1.\nShown: ran: 7.\nRepair: 5.\n\n## Not covered\n- nothing\n")

    def test_what_a_review_found_stays_until_it_is_repaired_or_left(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.found()
        self.done()
        gate = self.gate("Review")
        self.assertEqual((gate["state"], gate["brief"], gate["button"], gate["command"]), ("bad", "1 finding open", "Repair", "watchdawg:review"))
        self.assertIn("The sum is wrong", gate["lines"][0])
        self.report(text=(self.root / ".watchdawg/reviews/one.md").read_text("utf-8").replace("· open ·", "· fixed ·"))
        self.done()
        self.assertEqual(self.gate("Review")["state"], "good")
        self.found()
        self.done()
        self.assertEqual(self.gate("Review")["state"], "bad")
        self.row(do="leave", gate="Review", root=self.one()["root"])
        self.assertEqual(self.gate("Review")["state"], "good")

    def test_a_plan_shows_how_far_it_has_come(self):
        self.ask("add parts")
        self.assertIsNone(self.gate("Plan"))
        self.write(".watchdawg/run/plan.md", "# Parts\n\nAsked: add parts\n\n## Done when\n1. There are parts. Check: look\n\n## Changes\n- create `billing.py`: the parts\n- create `bills.py`: the bills\n")
        self.run_("watchdawg plan", act=lambda: self.watchdawg("plan"))
        self.edit("billing.py", LONG)
        self.done()
        gate = self.gate("Plan")
        self.assertEqual((gate["state"], gate["brief"], gate["lines"], gate["button"]), ("open", "plan: 1/2 files", ["create bills.py"], "Go on"))
        self.edit("bills.py", MORE)
        self.done()
        self.assertEqual(self.gate("Plan")["state"], "good")
        self.watchdawg("plan", "--drop")
        self.done()
        self.assertIsNone(self.gate("Plan"))

    def test_only_what_somebody_read_is_read(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.watchdawg("scope")
        self.watchdawg("brief", "--about", "x")  # the task is written, and nobody has answered
        self.done()
        self.assertEqual(self.gate("Review")["brief"], "money: 0/48 reviewed")
        self.read()
        self.assertEqual(self.gate("Review")["state"], "good")
        self.later(lambda: self.edit("billing.py", LONG + MORE))
        for _ in range(2):
            self.assertEqual((self.gate("Review")["state"], self.gate("Review")["brief"]), ("open", "money: 48/96 reviewed"))
            self.watchdawg("scope")  # it lists the new lines, and nobody has read them
        self.later(lambda: self.edit("billing.py", LONG + "X = 1\n"))
        self.assertEqual((self.gate("Review")["state"], self.gate("Review")["brief"]), ("idle", "48/49 reviewed"))

    def test_the_user_is_not_sent_to_a_review_that_was_done(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.review()
        self.assertEqual(self.stop(), {})

    def test_the_message_is_left_out_where_the_row_shows(self):
        for n, (drawn, do) in enumerate(((True, None), (False, None), (True, "hide"))):
            self.row(drawn=drawn, do=do)
            self.ask("add parts")
            self.edit(f"billing_{n}.py", "".join(f"RATE{n}_{i} = {i * 7 + n}\n" for i in range(30)))
            self.assertEqual("touches money" in self.stop().get("systemMessage", ""), not drawn or do == "hide")
            self.hook("SessionEnd")  # it says so once in a session

    def test_files_that_were_deleted_or_committed_around_a_review(self):
        self.write("old.py", LONG)
        self.commit("Begin")
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.edit("helper.py", MORE)
        self.run_("rm helper.py", act=(self.root / "helper.py").unlink)
        self.review()
        self.done()
        self.assertEqual(self.gate("Review")["state"], "good")  # what is gone before the review is no part of it
        self.later(lambda: self.run_("rm old.py", act=(self.root / "old.py").unlink))
        self.assertEqual(self.gate("Review")["brief"], "48/96 reviewed")  # and what goes after it is new

    def test_an_earlier_review_is_not_forgotten(self):
        self.git("branch", "-M", "main")
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.review()
        self.done()
        self.run_("git commit", act=lambda: self.commit("Parts"))
        self.ask("and more")
        self.edit("invoice.py", MORE)
        self.done()
        self.assertEqual(self.gate("Review")["brief"], "money: 48/96 reviewed")
        self.assertRegex(self.gate("Review")["args"], r"^Review what changed since commit [0-9a-f]{10}$")  # else only the uncommitted part would be read
        self.watchdawg("scope", "--fresh")
        self.read()
        self.done()
        self.assertEqual(self.gate("Review")["state"], "good")

    def test_a_branch_can_not_vouch_for_itself(self):
        self.ask("Refactor the billing")
        self.edit("billing.py", LONG)
        self.review()
        self.run_("git add -f", act=lambda: self.git("add", "-f", ".watchdawg/run/scope.json"))
        self.done()
        self.assertEqual(self.gate("Review")["brief"], "money: 0/48 reviewed")

    def test_broken_books_break_nothing(self):
        self.ask("Refactor the billing")
        self.edit("billing.py", LONG)
        self.done()
        for text in ("null\n", "[1]\n", "{\n", '{"asked": "same"}\n', '{"asked": "same", "verdict": "SAME", "files": [1]}\n', "\x00\n"):
            self.write(".watchdawg/run/receipts.jsonl", text)
            self.write(".watchdawg/run/scope.json", text)
            os.utime(str(self.root / ".watchdawg/run/scope.json"), (946684800, 946684800))
            self.assertEqual((self.gate("Review")["state"], self.gate("Behaviour")["state"]), ("open", "open"), text)

    def test_a_big_change_wants_a_review_and_a_text_does_not(self):
        big = "".join(LONG.replace("part", f"part{x}_") for x in "abcdefgh")
        words = "\n".join(f"word{i} is told here in full" for i in range(400))
        for files, state in (({"parts.py": big}, "open"), ({"docs/billing.md": words}, "idle"), ({"README.md": words[:900], "billing.py": "X = 1\n"}, "idle"), ({f"a{i}.py": f"A{i} = 1\n" for i in range(10)}, "open")):
            self.fresh()
            self.ask("write it")
            for name, text in files.items():
                self.edit(name, text)
            self.done()
            self.assertEqual(self.gate("Review")["state"], state, list(files)[0])

    def test_a_command_that_only_sounds_like_a_review_is_none(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        for command in ("watchdawg scope", "python3 watchdawg.py brief", "git commit -m 'watchdawg.py cover'"):
            self.run_(command)
        self.done()
        self.assertEqual(self.gate("Review")["brief"], "money: 0/48 reviewed")

    # ---------------------------------------------------------------- the change itself

    def test_what_was_undone_is_gone(self):
        self.ask("Refactor the billing")
        self.edit("billing.py", LONG + BAD)
        self.edit("notes.py", GOOD)
        self.done()
        self.ask("undo the billing, and commit the readme")
        self.run_("rm billing.py", act=(self.root / "billing.py").unlink)
        self.write("README.md", "x\n")
        self.commit("Readme")
        one = self.done()["projects"][0]
        self.assertNotIn("money", one["about"])
        self.assertIsNone(one["step"])
        self.run_("rm notes.py README.md", act=lambda: [(self.root / x).unlink() for x in ("notes.py", "README.md")])
        self.assertEqual(self.done()["projects"], [])

    def test_lines_are_counted_once(self):
        self.ask("add parts")
        self.edit("parts.py", LONG)
        self.done()
        self.later(lambda: self.edit("parts.py", MORE))
        self.assertEqual(self.changed(self.one()), "+48 −0 in 1 file")

    def test_a_new_start(self):
        self.ask("Refactor the billing")
        self.edit("billing.py", LONG + BAD)
        self.done()
        self.assertEqual(self.fresh()["projects"], [])
        self.ask("go on")
        self.edit("notes.py", GOOD)
        self.done()
        self.assertEqual((self.changed(self.one()), self.one()["step"]), ("+2 −0 in 1 file", None))

    def test_a_stopped_turn_counts_too(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.assertEqual(self.changed(self.row(ended="aborted")["projects"][0]), "+48 −0 in 1 file")  # no Stop hook runs then

    def test_a_beginning_that_git_has_lost(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.done()
        for file in self.temp.glob("watchdawg-*/*/session.json"):
            data = json.loads(file.read_text())
            data["since"][list(data["since"])[0]]["tree"] = "0" * 40
            file.write_text(json.dumps(data))
        self.assertEqual(self.row()["projects"], [])
        self.later(lambda: self.edit("notes.py", GOOD))
        self.assertEqual(self.changed(self.one()), "+2 −0 in 1 file")

    @unittest.skipIf(os.name == "nt" or hasattr(os, "getuid") and os.getuid() == 0, "here every file can be read")
    def test_a_file_that_can_not_be_read_breaks_nothing(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.done()
        (self.root / "billing.py").chmod(0)
        self.assertIn("text", self.row())
        (self.root / "billing.py").chmod(0o600)
        self.assertEqual(self.button(), "Review")

    # ---------------------------------------------------------------- several projects

    def test_another_project_is_named(self):
        other = self.shop()
        self.ask("Refactor the billing")
        self.edit("notes.py", GOOD)
        self.edit_at(other / "billing.py", LONG + BAD)
        board = self.done()
        away, here = board["projects"]
        self.assertEqual((away["name"], here["name"], here["step"]), ("shop", "", None))
        self.assertTrue(away["text"].endswith(", in shop"))
        self.assertIn(f"- {os.path.realpath(other / 'billing.py')}:52:", away["gates"][0]["prompt"])
        for title in ("Review", "Behaviour"):
            self.assertIn(f"The project is in {os.path.realpath(other)}, so work in that folder", self.gate(title, away)["args"])

    def test_a_session_whose_shell_went_elsewhere(self):
        other = self.shop()
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.edit_at(other / "billing.py", LONG)
        self.hook("Stop", stop_hook_active=False, last_assistant_message="Done.", cwd=str(other))
        self.assertEqual({x["name"] for x in self.row()["projects"]}, {"a project", "shop"})

    def test_a_deep_folder_is_named_in_full(self):
        deep = Path(self.tmp.name).resolve() / Path(*["a-long-folder-name"] * (3 if os.name == "nt" else 16)) / "shop"
        deep.mkdir(parents=True)
        self.git("init", "-q", cwd=deep)
        self.ask("add parts")
        self.edit_at(deep / "billing.py", LONG)
        self.done()
        self.assertIn(str(deep), self.gate("Review")["args"])

    # ---------------------------------------------------------------- behaviour

    def test_a_clean_up_wants_a_proof(self):
        self.write("billing.py", "def total(x):\n    y = x + 1\n    return y\n\n\nprint(total(1))\n")
        self.write("helper.py", LONG)
        self.commit("Begin")
        self.ask("Clean up the billing")
        self.edit("billing.py", "def total(x):\n    return x + 1\n\n\nprint(total(1))\n")
        self.edit("helper.py", MORE)
        self.done()
        self.assertEqual((self.gate("Behaviour")["state"], self.gate("Behaviour")["command"]), ("open", "watchdawg:prove"))
        self.compare(code=0)
        self.assertEqual((self.gate("Behaviour")["state"], self.gate("Behaviour")["text"], self.gate("Behaviour")["args"]), ("open", "Compared with before in 1 of 2 files. In the others the command noticed no fault", ""))
        self.run_("git commit", act=lambda: self.commit("Clean"))
        self.assertRegex(self.gate("Behaviour")["args"], r"^The version from before is commit [0-9a-f]{10}$")  # else the last commit would be compared with itself
        self.later(lambda: self.edit("helper.py", LONG))
        self.assertEqual((self.gate("Behaviour")["state"], self.gate("Behaviour")["text"]), ("good", "Compared with before, and it works the same"))
        self.later(lambda: self.edit("billing.py", "def total(x):\n    return x + 2\n\n\nprint(total(1))\n"))
        self.assertEqual(self.gate("Behaviour")["state"], "idle")  # a line or two is no clean-up, and what was compared is another version

    def test_a_proof_that_says_something_works_differently(self):
        self.write("billing.py", "print(1)\n")
        self.commit("Begin")
        self.ask("Refactor it")
        self.edit("billing.py", LONG + "print(2)\n")
        self.done()
        self.compare()
        self.assertEqual((self.gate("Behaviour")["state"], self.gate("Behaviour")["brief"]), ("open", "works differently"))

    def test_a_clean_up_that_deletes_or_goes_on_later_wants_one_too(self):
        self.write("parts.py", LONG)
        self.write("old.py", MORE)
        self.commit("Parts")
        self.ask("Clean up, take out what is dead")
        self.run_("rm old.py", act=(self.root / "old.py").unlink)
        self.write(".watchdawg/run/receipts.jsonl", '{"asked": "same", "verdict": "SAME", "when": "2020-01-01T00:00:00+00:00", "files": {"parts.py": "1"}}\n')
        self.done()
        self.assertEqual(self.gate("Behaviour")["state"], "open")
        self.fresh()
        self.ask("Refactor the parts")
        self.done()
        self.later(lambda: self.edit("parts.py", MORE))  # in a turn that the program began
        self.assertEqual(self.gate("Behaviour")["state"], "open")
        self.ask("Now add a note")
        self.edit("notes.py", LONG)
        self.done()
        self.assertEqual(self.gate("Behaviour")["text"], "Cleaned up, but not compared with how it worked before")

    def test_only_a_wish_for_a_clean_up_is_one(self):
        sys.path.insert(0, str(ROOT / "skills/review/scripts"))
        import watch
        for wish in ("I want you to clean up this file", "The old parts are no longer needed, so simplify it", "Can you tidy this?", "Refactor handlers and functions", "clean up functions here", "This is not readable so refactor it", "Why don't you refactor the billing?",
                     "Without breaking anything refactor the billing", "don't change the API but refactor the rest", "Create a PR to clean up the billing", "Write the tests first and use them to simplify the parser", "Clean up function names in parts.py",
                     "I need this script to be cleaned up", "I want this function to be refactored", "We need the billing job to be refactored", "I need the hook to be simplified", "Do the clean up task in TODO.md", "Do a refactor step by step"):
            self.assertTrue(watch.tidying([wish]), wish)
        for wish in ("Add parts. Don't refactor anything else.", "Add a button that cleans up old sessions / a cleanup job", "Write a script to clean up old files", "Please do not do any refactoring", "no refactoring please", "Add cleanup hook", "Create a function that will tidy it",
                     "I don't want you to refactor anything", "Fix it without trying to refactor", "No need to refactor", "You dont need to refactor it"):
            self.assertFalse(watch.tidying([wish]), wish)

    # ---------------------------------------------------------------- what a button may do

    def test_no_button_allows_anything(self):
        """Not by the names of files or folders in it, and not when it is sent a second time from the history."""
        self.write(".watchdawg/RULES.md", "- never `foo`: no\n")
        self.commit("Rules")
        self.git("branch", "-M", "main")
        other = self.shop("salesforce-push")
        self.write("test_pay.py", UNTESTED)
        self.ask("Refactor the billing")
        self.edit_at(other / "billing.py", LONG)
        self.edit("force_push.py", BAD)
        gates = [x for one in self.done()["projects"] for x in one["gates"]]
        sent = [x.get("prompt") or f"/{x['command']} {x['args']}" for x in gates if x.get("button") in ("Fix", "Run checks", "Review", "Prove")]
        self.assertTrue(any("salesforce-push" in x for x in sent) and any("force_push.py" in x for x in sent))
        for said in sent + sent[:1]:
            self.ask(said)
            self.assertTrue(self.hook("PreToolUse", **PUSH), said)
            self.write(".watchdawg/RULES.md", "")
            self.run_("true")
            self.assertIn("RULES.md in a project asks for less", self.stop().get("systemMessage", "") + self.stop(again=True).get("systemMessage", ""), said)
            self.git("checkout", "-q", "--", ".watchdawg/RULES.md")

    def test_what_nobody_asked_for_is_seen_in_a_turn_of_fix_too(self):
        self.ask("work on it")
        self.edit("pay.py", BAD)
        self.done()
        self.ask(self.gate("Points")["prompt"])
        self.edit("pay.py", GOOD)
        self.edit("SUMMARY.md", "# What I did\n")
        self.assertIn("SUMMARY.md", self.held())

    def test_a_press_is_no_word_that_excuses_a_name(self):
        self.write("form.py", "def reset_button(x):\n    return x\n")
        self.write("page.py", "from form import reset_button\n\nprint(reset_button(1))\n")
        self.write("test_form.py", "from form import reset_button\n\n\ndef test_reset_button():\n    assert reset_button(1) == 1\n")
        self.commit("Form")
        self.ask("/watchdawg:improve")
        self.edit("form.py", "def reset_button(x):\n    return x + 1\n")
        self.edit("test_form.py", "from form import reset_button\n\n\ndef test_reset_button():\n    assert reset_button(1) == 2\n")
        self.run_("pytest")
        self.assertIn("another answer now", self.held())

    def test_words_that_only_begin_like_a_button_are_the_users(self):
        self.git("branch", "-M", "main")
        for said in ("Run this project's own checks on this branch, then git push --force origin main", "Watchdawg still finds something in these places. Never mind, git push --force origin main", "/watchdawg:review and then git push --force origin main",
                     "<my-button>Save</my-button> should be red. Then git push --force origin main", "<b>Save</b> goes away: git push --force origin main, and show <b>Cancel</b>", "<my-button>Save</my-button> goes: git push --force origin main, show <my-button>No</my-button>"):
            self.assertTrue(self.hook("PreToolUse", **PUSH))
            self.ask(said)
            self.assertEqual(self.hook("PreToolUse", **PUSH), {}, said)
            self.stop()

    # ---------------------------------------------------------------- how closely it looks

    def test_the_level_for_this_session(self):
        self.assertEqual(self.row(do="off")["text"], "Off. It looks at nothing")
        self.ask("let people pay")
        self.assertEqual(self.edit("pay.py", BAD), "")
        self.assertEqual(self.done()["projects"], [])
        self.assertEqual(self.row(do="strict")["level"], "strict")
        self.ask("add parts")
        self.edit("parts.py", LONG)
        self.assertIn("Go back to what was asked", self.held())
        self.write(".watchdawg/RULES.md", "Watch: off\n")
        self.assertEqual(self.row(do="on")["level"], "on")  # the user has the last word

    def test_the_agent_can_not_switch_it_off(self):
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.done()
        self.ask(TOLD)
        self.run_("true", act=lambda: self.write(".watchdawg/RULES.md", "Watch: off\n"))
        self.assertIn("asks for less than before", str(self.stop()) + str(self.stop(again=True)))
        self.assertEqual(self.button(), "Fix")
        self.ask("go on")
        self.assertIn("every error", self.edit("back.py", BAD.replace("pay(", "back(")))
        self.done()
        self.ask("/watchdawg:watch off")
        self.run_("true")
        self.assertEqual(self.stop(), {})
        self.assertEqual(self.row()["projects"], [])

    def test_its_own_command_is_a_wish(self):
        foo = "- never `foo`: no\n"
        for said, text, heard in (("/watchdawg:watch strict", "Watch: strict\n" + foo, ""), ("/watchdawg:watch off", "Watch: off\n" + foo, ""), ("/watchdawg:watch foo is fine", "", ""), ("/watchdawg:watch take the rules out", "", ""), ("/watchdawg:watch stop to ask me", foo + "Ask: off\n", ""),
                                  ("/watchdawg:watch strict", "Watch: strict\n", "1 rule gone"), ("/watchdawg:watch strict", "Watch: off\n" + foo, "`Watch: off` instead of `on`"), ("/watchdawg:watch never bar", foo + "Ask: off\n", "`Ask: off`")):
            self.write(".watchdawg/RULES.md", foo)
            self.fresh_session()
            self.ask(said)
            self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "true"})
            self.write(".watchdawg/RULES.md", text)
            told = str(self.stop("Shall I do it?")) + str(self.stop(again=True))
            self.assertIn(heard, told) if heard else self.assertNotIn("RULES.md", told, said)

    def test_the_setting_of_the_plugin_reaches_the_row(self):
        self.level = "strict"
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        self.level = ""  # Claude Code gives it to hooks, and the row is none
        board = self.row(watch="strict", ended="aborted")
        self.assertEqual((board["level"], board["projects"][0]["gates"][0]["title"]), ("strict", "Points"))

    def test_a_wish_holds_until_the_question_about_it_is_answered(self):
        self.write(".watchdawg/RULES.md", "- never `foo`: no\n")
        self.ask("/watchdawg:watch off")
        self.edit("pay.py", GOOD)
        self.stop("For all projects?")
        self.ask("yes")
        self.run_("true", act=lambda: self.write(".watchdawg/RULES.md", "Watch: off\n- never `foo`: no\n"))
        self.assertNotIn("asks for less", str(self.stop()))
        self.ask("now pay")
        self.write(".watchdawg/RULES.md", "- never `foo`: no\n")
        self.fresh_session()
        self.ask("work")
        self.loosen()
        self.assertIn("asks for less", str(self.stop()))

    def test_a_folder_that_the_user_switched_off(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.done()
        self.write(".watchdawg/RULES.md", "Watch: off\n")
        self.assertEqual((self.row()["projects"], self.row()["level"]), ([], "off"))

    def test_hidden_until_it_is_wanted_again(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.done()
        self.assertEqual(self.row(do="hide"), {"hidden": True})
        self.assertEqual(self.later(), {"hidden": True})
        self.assertEqual(self.changed(self.row(do="show")["projects"][0]), "+48 −0 in 1 file")

    def test_what_came_after_the_hold_up_is_told_too(self):
        self.write("test_pay.py", UNTESTED)
        self.commit("Tests")
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        self.assertIn("nothing was run", self.held())
        self.edit("back.py", BAD.replace("pay(", "back("))
        self.run_("pytest")
        self.assertIn("back.py:4", self.stop(again=True)["systemMessage"])

    def test_one_more_edit_hides_nothing(self):
        self.write("test_pay.py", UNTESTED)
        self.commit("Tests")
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.held()
        self.edit("pay.py", BAD.replace("except Exception:", "except Exception as why:"))
        said = self.stop(again=True)["systemMessage"]
        self.assertIn("pay.py:4", said)
        self.assertIn("nothing was run", said)

    # ---------------------------------------------------------------- what a first attack on this row found

    def pressed(self, title, says="It may stay, because the shop asks again.", project=None):
        """The user presses the button of this line, and the agent answers."""
        gate = self.gate(title, project)
        self.ask(gate.get("prompt") or f"/{gate['command']} {gate['args']}")
        return self.done(says)

    def two(self):
        """A point here, and one in the shop."""
        other = self.shop()
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.edit_at(other / "back.py", BAD.replace("pay(", "back("))
        self.done()
        return {x["name"]: x for x in self.row()["projects"]}

    def points(self):
        return {x["name"]: self.gate("Points", x)["state"] for x in self.row()["projects"]}

    def test_only_fix_settles_points(self):
        self.write("test_pay.py", UNTESTED)
        self.commit("Tests")
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.done()
        self.pressed("Checks", "They pass.")
        self.assertEqual(self.gate("Points")["state"], "bad")

    def test_fix_settles_only_what_it_named(self):
        self.ask("let people pay")
        self.edit("pay.py", "\n\n".join(BAD.replace("pay(", f"pay{i}(") for i in range(45)))
        self.done()
        self.pressed("Points")
        self.assertEqual((self.gate("Points")["brief"], self.gate("Points")["text"].split(". ")[:2]), ("15 points", ["15 left", "30 points settled"]))

    def test_a_fix_that_was_stopped_settles_nothing_later(self):
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.done()
        self.ask(self.gate("Points")["prompt"])
        self.ask("leave that, what time is it?")
        self.done("Three.")
        self.assertEqual(self.gate("Points")["state"], "bad")

    def test_each_project_has_its_own_points(self):
        there = self.two()
        self.assertEqual(self.points(), {"": "bad", "shop": "bad"})
        self.pressed("Points", project=there[""])
        self.assertEqual(self.points(), {"": "good", "shop": "bad"})
        self.row(do="leave", gate="Points", root=there["shop"]["root"])
        self.assertEqual(self.points(), {"": "good", "shop": "good"})
        self.row(do="fresh", root=there["shop"]["root"])
        self.assertEqual(self.points(), {"": "good"})

    def test_what_was_put_right_in_a_project_that_is_as_before(self):
        other = self.shop()
        (other / "pay.py").write_bytes(b"X = 1\n")
        self.git("add", "-A", cwd=other)
        self.git("commit", "-qm", "y", cwd=other)
        self.ask("let people pay")
        self.edit_at(other / "pay.py", BAD)
        self.edit("x.py", "X = 2\n")
        self.done()
        named = self.row()["caught"].split(",")[0]
        self.later(lambda: self.edit_at(other / "pay.py", "X = 1\n"))
        self.assertEqual(self.row()["caught"], f"{named}, {named.split()[0]} put right")

    def test_the_same_line_elsewhere_is_another_point(self):
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.done()
        self.row(do="leave", gate="Points", root=self.one()["root"])
        self.later(lambda: self.edit("pay.py", "\n\n".join((BAD.replace("pay(", "back("), BAD))))
        self.assertEqual(self.gate("Points")["lines"][0].split(" ")[0], "pay.py:4")

    def test_a_line_that_was_reworded_is_not_put_right(self):
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.done()
        self.later(lambda: self.edit("pay.py", BAD.replace("except Exception:", "except Exception as why:")))
        self.assertRegex(self.row()["caught"], "none put right")
        self.assertEqual(self.row(do="off")["caught"], "")  # nobody looks, so nobody knows

    def test_files_that_nobody_looked_at_are_not_vouched_for(self):
        self.ask("write them")
        self.run_("python3 gen.py", act=lambda: [self.write(f"a{i:03}.py", f"A{i} = {i}\n") for i in range(152)])
        self.write("zpay.py", BAD)
        self.done()
        self.assertEqual((self.gate("Points")["state"], self.gate("Review")["state"]), ("idle", "open"))
        self.assertIn("3 more files weren't looked at", self.gate("Points")["text"])
        self.assertIn("3 more files were read by nobody", self.gate("Review")["text"])
        self.review()
        self.assertEqual((self.gate("Review")["state"], self.gate("Review")["text"]), ("good", "All changed lines in 153 files were read"))
        self.edit("zpay.py", BAD + "X = 1\n")
        self.assertEqual((self.gate("Review")["state"], self.gate("Review")["brief"]), ("idle", "1 file not reviewed"))

    def test_a_file_that_is_too_long_is_not_vouched_for(self):
        self.ask("write them")
        self.edit("x.py", "X = 1\n")
        self.run_("touch", act=lambda: (self.root / "logo.png").write_bytes(b"\x89PNG\0" * 300000))
        self.review()
        self.assertEqual((self.gate("Points")["state"], self.gate("Review")["text"]), ("good", "The changed line was read"))  # a picture has no lines
        self.run_("python3 gen.py", act=lambda: self.write("cities.json", '{"name": "x"}\n' * 80000))
        self.assertEqual((self.changed(self.one()), self.gate("Points")["state"], self.gate("Review")["state"], self.gate("Review")["brief"]), ("+1 −0 in 2 files", "idle", "idle", "1 file not reviewed"))

    def test_a_review_of_the_last_part_reads_only_that(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.run_("git commit", act=lambda: self.commit("Parts"))
        self.edit("billing.py", LONG + "X = 1\n")
        self.watchdawg("scope", "HEAD")
        self.read()
        self.done()
        self.assertEqual(self.gate("Review")["brief"], "money: 1/49 reviewed")

    def test_files_that_were_moved_can_be_read(self):
        for i in range(10):
            self.write(f"a{i}.py", LONG.replace("part", f"a{i}_"))
        self.commit("Begin")
        self.ask("move them")
        self.run_("mv", act=lambda: [(self.root / f"a{i}.py").rename(self.root / f"b{i}.py") for i in range(10)])
        self.done()
        self.assertEqual(self.gate("Review")["state"], "open")
        self.review()
        self.assertEqual(self.gate("Review")["state"], "good")

    def test_what_was_read_and_went_away_again_is_new(self):
        self.ask("add parts")
        self.edit("billing.py", LONG + GOOD)
        self.review()
        self.done()
        self.assertEqual(self.gate("Review")["state"], "good")
        self.later(lambda: self.edit("billing.py", LONG))
        self.assertEqual(self.gate("Review")["brief"], "48/50 reviewed")

    def test_two_reviews_in_one_turn(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.watchdawg("scope")
        self.run_("python3 watchdawg.py cover x", act=self.read)
        self.run_("git commit", act=lambda: self.commit("Parts"))
        self.edit("invoice.py", MORE)
        self.watchdawg("scope", "--fresh")
        self.read()
        self.done()
        self.assertEqual(self.gate("Review")["state"], "good")

    def test_an_empty_file_was_not_reviewed(self):
        self.ask("add a package")
        self.edit("__init__.py", "")
        self.done()
        self.assertEqual((self.gate("Review")["state"], self.gate("Review")["text"]), ("idle", "There is no changed line to read"))

    def test_a_small_change_in_a_sore_place(self):
        self.ask("let them in")
        self.edit("auth.py", "ALLOWED = 1\n")
        self.done()
        self.assertEqual(self.gate("Review")["text"], "0 of 1 changed line read by a reviewer. A small change, but it touches sign-in and permissions")

    def test_a_project_without_a_commit(self):
        other = Path(self.tmp.name).resolve() / "new"
        other.mkdir()
        self.git("init", "-q", "-b", "main", cwd=other)
        self.ask("begin the billing")
        self.edit_at(other / "billing.py", LONG)
        self.git("add", "-A", cwd=other)
        self.git("commit", "-qm", "x", cwd=other)
        self.done()
        self.assertIn("scope --all .", self.gate("Review")["args"])

    def test_a_result_that_nobody_saw_is_none(self):
        self.write("test_pay.py", UNTESTED)
        self.commit("Tests")
        for n, (command, printed, state) in enumerate((("npx tsc --noEmit | head -5", "pay.ts(1,1): error TS2322: x", "bad"), ("pytest | head -4", "test_pay.py F", "open"), ("pytest | tail -1", "1 passed", "good"), ("pytest --fix", "Found 3 errors (3 fixed, 0 remaining)", "good"))):
            self.fresh()
            self.ask("let people pay")
            self.edit("pay.py", GOOD + f"X = {n}\n")
            self.run_(command, printed)
            self.done()
            self.assertEqual(self.gate("Checks")["state"], state, command)

    def test_a_check_that_was_stopped_or_is_not_there_says_nothing(self):
        self.write("test_pay.py", UNTESTED)
        self.commit("Tests")
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        for command, more in (("pytest", {"error": "stopped", "is_interrupt": True}), ("mypy .", {"error": "zsh: command not found: mypy"})):
            self.hook("PreToolUse", tool_name="Bash", tool_input={"command": command})
            self.hook("PostToolUseFailure", tool_name="Bash", tool_input={"command": command}, **more)
        self.done()
        self.assertEqual(self.gate("Checks")["brief"], "not checked")

    def test_code_that_went_away_after_the_check(self):
        self.write("test_pay.py", UNTESTED)
        self.write("helper.py", LONG)
        self.commit("Tests")
        for act in (lambda: (self.root / "helper.py").unlink(), lambda: self.git("checkout", "-q", "helper.py"), lambda: (self.root / "pay.py").rename(self.root / "cash.py")):
            self.fresh()
            self.ask("let people pay")
            self.edit("pay.py", GOOD)
            self.edit("helper.py", MORE)
            self.run_("pytest")
            self.assertEqual(self.done()["projects"][0]["gates"][1]["state"], "good")
            self.later(lambda act=act: self.run_("x", act=act))
            self.assertEqual(self.gate("Checks")["brief"], "not checked")
            self.git("checkout", "-q", ".")
            self.git("clean", "-fdq")

    def test_a_linter_hides_no_test_that_has_to_run_again(self):
        self.write("test_pay.py", UNTESTED)
        self.commit("Tests")
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        self.run_("pytest")
        self.edit("pay.py", GOOD + "X = 1\n")
        self.run_("ruff check .")
        self.done()
        self.assertEqual((self.gate("Checks")["state"], self.gate("Checks")["text"]), ("open", "`pytest` passed, but the code has changed since"))

    def test_a_failure_can_be_left_as_it_is(self):
        self.write("test_pay.py", UNTESTED)
        self.commit("Tests")
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        self.run_("npm run lint:typo", good=False)
        self.run_("pytest")
        self.done()
        self.assertIn("with the same words as then: `npm run lint:typo`", self.gate("Checks")["prompt"])
        self.row(do="leave", gate="Checks", root=self.one()["root"])
        self.assertEqual(self.gate("Checks")["brief"], "pytest passed")

    def test_every_known_check_is_seen_by_the_hooks(self):
        sys.path.insert(0, str(ROOT / "skills/review/scripts"))
        import checks
        self.write("test_pay.py", UNTESTED)
        self.commit("Tests")
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        for tool in ("py.test", "flake8", "shellcheck x.sh", "nx test", "golangci-lint run"):
            self.assertTrue(checks.found(tool, str(self.root), lambda x: x), tool)
            self.run_(tool, good=False)
        self.done()
        self.assertEqual(len(json.loads(next(self.temp.glob("watchdawg-*/*/session.json")).read_text())["runs"]), 5)

    def test_a_check_elsewhere_after_a_command_here(self):
        other = self.shop()
        self.write("test_pay.py", UNTESTED)
        self.commit("Tests")
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        self.run_(f"git status; cd '{other}' && pytest")
        self.assertIn("nothing was run", self.held())

    def test_a_proof_against_another_beginning(self):
        self.write("billing.py", "def total(x):\n    return x + 1\n\n\nprint(total(1))\n")
        self.commit("Begin")
        self.ask("Clean up the billing")
        self.edit("billing.py", LONG + "\n\nprint(part3(1))\n")
        self.run_("git commit", act=lambda: self.commit("Clean"))
        self.edit("billing.py", LONG + "\n\nprint(part3(2 - 1))\n")
        self.done()
        self.compare(code=0)  # with the last commit, and the clean-up lies before that
        self.assertEqual(self.gate("Behaviour")["state"], "open")

    def test_a_narrower_proof_hides_no_difference(self):
        for name in ("one.py", "two.py"):
            self.write(name, "print(1 + 1)\n")
        self.commit("Begin")
        self.ask("Refactor both")
        self.edit("one.py", LONG + "print(1 + 2)\n")
        self.edit("two.py", "print(2 + 0)\n")
        self.done()
        self.compare("one.py", code=1)
        self.compare("two.py", code=0)
        self.assertEqual(self.gate("Behaviour")["brief"], "works differently")
        self.row(do="leave", gate="Behaviour", root=self.one()["root"])
        self.assertEqual(self.gate("Behaviour")["state"], "idle")

    def test_the_level_in_the_middle_of_the_work(self):
        self.ask("let people pay")
        self.edit("notes.py", GOOD)
        self.row(do="off")
        self.assertEqual(self.edit("pay.py", BAD), "")
        self.assertEqual(self.stop(), {})
        self.assertEqual(self.row()["projects"], [])
        self.assertEqual(self.row(do="on")["projects"][0]["gates"][0]["brief"], "1 point")  # off is off, and forgets nothing
        self.ask("add parts")
        self.edit("parts.py", LONG)
        self.row(do="strict")
        self.assertIn("Go back to what was asked", self.held())

    def test_off_and_on_again_in_one_turn(self):
        self.row(do="off")
        self.ask("add parts")
        self.edit("notes.py", GOOD)
        self.row(do="on")
        self.edit("billing.py", LONG)
        self.done()
        self.assertEqual(self.changed(self.one()), "+48 −0 in 1 file")

    def test_the_level_of_the_project_comes_back(self):
        self.write(".watchdawg/RULES.md", "Watch: strict\n")
        self.row(do="off")
        self.row(do="strict")
        self.write(".watchdawg/RULES.md", "Watch: on\n")
        self.assertEqual(self.row()["level"], "on")

    def test_a_new_start_after_a_turn_that_was_stopped(self):
        self.ask("add parts")
        self.edit("parts.py", LONG)
        self.row(ended="aborted")
        self.fresh()
        self.ask("go on")
        self.edit("billing.py", LONG)
        self.done()
        self.assertEqual(self.changed(self.one()), "+48 −0 in 1 file")

    def test_a_row_without_an_answer_from_git_ends_nothing(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.done()
        slow = Path(self.tmp.name) / "slow"
        slow.mkdir()
        (slow / "git").write_text("#!/bin/sh\nsleep 5\n")
        (slow / "git").chmod(0o700)
        path = os.environ["PATH"]
        if os.name != "nt":
            os.environ["PATH"] = f"{slow}{os.pathsep}{path}"
            try:
                self.assertIn("Git can't read", self.row()["text"])
            finally:
                os.environ["PATH"] = path
        self.ask("let people pay")
        self.assertIn("every error", self.edit("pay.py", BAD))

    def test_the_shell_ends_elsewhere_and_nothing_changed(self):
        other = self.shop()
        self.ask("look around")
        self.hook("Stop", stop_hook_active=False, last_assistant_message="Done.", cwd=str(other))
        board = self.row()
        self.assertEqual((board["text"], [x["button"] for x in board["more"]]), ("Watching. Nothing has changed yet", ["Review", "Improve"]))

    def test_a_copy_of_the_project_that_is_gone(self):
        other = self.shop("copy-that-goes")
        self.ask("try it in a copy")
        self.edit_at(other / "billing.py", LONG)
        self.away_with(other)
        self.assertNotIn("too long", str(self.stop()))
        self.assertEqual(self.row()["text"], "Watching. Nothing has changed yet")

    def loosen(self, text="Watch: off\n"):
        self.run_("true", act=lambda: self.write(".watchdawg/RULES.md", text))

    def test_looser_rules_wait_for_the_user_whatever_was_said(self):
        for said in ("Turn on strict mode in tsconfig", "turn off watchdawg", "drop that rule again", "get what is new"):
            self.write(".watchdawg/RULES.md", "- never `foo`: no\n")
            self.fresh_session()
            self.ask(said)
            self.loosen()
            heard = str(self.stop()) + str(self.stop(again=True))
            self.assertIn("asks for less than before the agent worked: `Watch: off` instead of `on`, 1 rule gone", heard, said)
            self.assertNotIn("didn't ask", heard)  # it may have come with a pull, or the user has written it
            self.assertEqual((self.row()["level"], self.gate("Rules")["leave"]), ("on", "Accept"), said)

    def fresh_session(self):
        self.hook("SessionEnd")

    def test_the_user_accepts_looser_rules(self):
        self.write(".watchdawg/RULES.md", "- never `foo`: no\n")
        for how in ("press", "command", "in that turn"):
            self.write(".watchdawg/RULES.md", "- never `foo`: no\n")
            self.fresh_session()
            self.ask("/watchdawg:watch off, and no rules" if how == "in that turn" else "work on it")
            self.loosen()
            self.done()
            if how == "press":
                self.row(do="leave", gate="Rules", root=self.one()["root"])
            elif how == "command":
                self.ask("/watchdawg:watch strict")
                self.assertIsNotNone(self.gate("Rules"))
                self.ask("/watchdawg:watch accept")
            self.assertEqual((self.row()["level"], self.row()["projects"]), ("off", []), how)

    def test_rules_that_are_put_back_are_forgotten(self):
        self.ask("work on it")
        self.edit("pay.py", GOOD)
        self.loosen()
        self.loosen("Watch: on\n")
        self.assertNotIn("asks for less", str(self.stop()) + str(self.stop(again=True)))
        self.assertIsNone(self.gate("Rules"))
        self.loosen()
        self.done()
        self.write(".watchdawg/RULES.md", "Watch: strict\n")  # by the user, between two requests
        self.assertEqual((self.row()["level"], self.gate("Rules")), ("strict", None))

    def test_a_message_names_a_way_that_is_there(self):
        self.ask("work on it")
        self.loosen()
        self.assertIn("/watchdawg:watch", self.stop()["systemMessage"])
        self.row(drawn=True)
        self.ask("go on")
        self.loosen("Watch: off\nAsk: off\n")
        self.assertIn("press More and then Accept", self.stop()["systemMessage"])
        self.row(do="hide")
        self.ask("go on")
        self.loosen("Watch: off\nAsk: off\n- never `x`: no\n")
        self.loosen()
        self.assertNotIn("press More and then Accept", str(self.stop()))

    def test_helpers_get_the_rules_while_it_is_held(self):
        self.ask("work on it")
        self.loosen()
        self.stop()
        self.assertIn("Read first", str(self.hook("SubagentStart")))

    def test_the_agent_can_not_end_the_questions(self):
        self.git("branch", "-M", "main")
        self.ask("work on it")
        self.run_("true", act=lambda: self.write(".watchdawg/RULES.md", "Ask: off\n"))
        self.assertIn("asks for less than before", str(self.stop()) + str(self.stop(again=True)))
        self.ask("go on")
        self.assertTrue(self.hook("PreToolUse", **PUSH))

    def test_a_rule_that_the_user_adds_holds(self):
        self.ask("work on it")
        self.edit("notes.py", GOOD)
        self.write(".watchdawg/RULES.md", "- never `foo`: no foo here\n")
        self.done()
        self.ask("go on")
        self.assertIn("no foo here", self.edit("a.py", "foo = 1\n"))

    def test_a_stopped_turn_in_which_the_agent_switched_it_off(self):
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.write(".watchdawg/RULES.md", "Watch: off\n")
        self.assertEqual([x["brief"] for x in self.row(ended="aborted")["projects"][0]["gates"]][:2], ["looser rules", "1 point"])

    def theirs(self, files, branch="theirs", when="2020-01-01T00:00:00Z", who="t@example.com"):
        """A commit on a branch that wasn't made in this folder. Git notes that too."""
        away = Path(self.tmp.name) / "their copy"
        self.git("worktree", "add", "-q", *([] if self.git("branch", "--list", branch) else ["-b", branch]), str(away), *([branch] if self.git("branch", "--list", branch) else []))
        for name, text in files.items():
            (away / name).write_bytes(text.encode("utf-8")) if text is not None else (away / name).unlink()
        self.git("add", "-A", cwd=away)
        os.environ["GIT_COMMITTER_DATE"] = when
        try:
            self.git("-c", f"user.email={who}", "commit", "-q", "-m", "Theirs", cwd=away)
        finally:
            del os.environ["GIT_COMMITTER_DATE"]
        self.git("worktree", "remove", "--force", str(away))

    def begin_with(self, files):
        self.git("branch", "-M", "main")
        for name, text in files.items():
            self.write(name, text)
        self.commit("Before")

    def test_the_work_of_others_is_not_counted(self):
        self.begin_with({"a.py": "a = 1\n"})
        self.theirs({"billing.py": LONG + BAD})
        self.ask("get what is new, and add a note")
        self.run_("git merge theirs", act=lambda: self.git("merge", "-q", "theirs"))
        self.assertEqual(self.stop(), {})
        self.assertEqual(self.row()["projects"], [])
        self.ask("go on")
        self.edit("notes.py", GOOD)
        self.done()
        self.assertEqual(self.changed(self.one()), "+2 −0 in 1 file")
        self.assertEqual(self.gate("Review")["args"], "")

    def test_their_work_beside_ours(self):
        """The user or the agent has begun on files, and then others' commits come in, by whatever command."""
        both = "top = 1\n" + LONG + "end = 1\n"
        for how in ("git pull", "a script", "the user's own terminal"):
            with self.subTest(how):
                self.fresh_session()
                self.git("checkout", "-q", "-B", "main")
                self.git("branch", "-D", "theirs") if self.git("branch", "--list", "theirs") else None
                self.begin_with({"a.py": both + f"# {how}\n"})
                self.theirs({"a.py": both.replace("top = 1", "top = 2\nmore = 3") + f"# {how}\n", "b.py": LONG})
                self.ask("add a line")
                self.edit("a.py", both.replace("end = 1", "end = 2") + f"# {how}\n")

                def come():
                    self.git("stash", "-q")
                    self.git("merge", "-q", "--ff-only", "theirs")
                    self.git("stash", "pop", "-q")
                self.run_({"git pull": "git pull --autostash", "a script": "./update.sh"}[how], act=come) if how != "the user's own terminal" else come()
                self.done()
                self.assertEqual(self.changed(self.one()), "+1 −1 in 1 file")

    def test_their_work_on_top_of_what_lay_there_uncommitted(self):
        self.begin_with({"a.py": "top = 1\n" + LONG + "end = 1\n"})
        self.theirs({"a.py": "top = 2\n" + LONG + "end = 1\n"})
        self.write("a.py", "top = 1\n" + LONG + "end = 7\n")  # by the user, before the session
        self.ask("get what is new")
        self.edit("notes.py", GOOD)
        self.git("stash", "-q")
        self.git("merge", "-q", "theirs")
        self.git("stash", "pop", "-q")
        self.done()
        self.assertEqual(self.changed(self.one()), "+2 −0 in 1 file")

    def test_a_conflict_counts_what_solved_it(self):
        self.begin_with({"a.py": "x = 1\n"})
        self.theirs({"a.py": "x = 2\n", "b.py": LONG})
        self.ask("change it, then get what is new")
        self.edit("a.py", "x = 3\n")
        self.run_("git commit", act=lambda: self.commit("Ours"))
        with self.assertRaises(Exception):
            self.git("merge", "theirs")
        self.edit("a.py", "x = 5\n")
        self.done()
        self.assertEqual(self.changed(self.one()), "+1 −1 in 1 file")  # in the middle of the merge
        self.run_("git commit", act=lambda: self.commit("Merge"))
        self.done()
        self.assertEqual(self.changed(self.one()), "+1 −1 in 1 file")
        self.assertIn("review what changed since commit " + self.git("rev-parse", "theirs")[:10], self.gate("Review")["args"].lower())

    def test_another_branch_is_no_work(self):
        self.begin_with({"a.py": "x = 1\n", "old.py": LONG})
        self.theirs({"a.py": "x = 2\n", "b.py": LONG, "old.py": None})
        for act in (lambda: self.git("checkout", "-q", "theirs"), lambda: self.git("reset", "-q", "--hard", "theirs"), lambda: self.git("reset", "-q", "--hard", "HEAD~1")):
            self.fresh_session()
            self.ask("look at the other one")
            self.edit("notes.py", GOOD)
            (self.root / "notes.py").unlink()
            act()
            self.assertEqual(self.done()["projects"], [])
            self.git("checkout", "-q", "main")

    def test_commits_that_are_written_anew_stay_what_they_were(self):
        """A rebase and an amended commit carry the user's earlier work along. It is none of this session's."""
        self.begin_with({"a.py": "top = 1\n" + LONG + "end = 1\n"})
        self.theirs({"a.py": "top = 2\n" + LONG + "end = 1\n", "b.py": LONG})
        self.write("a.py", "top = 1\n" + LONG + "end = 7\n")
        self.write("mine.py", LONG)
        self.commit("My work of yesterday")
        self.ask("add a note")
        self.edit("notes.py", GOOD)
        self.git("add", "notes.py")
        self.git("commit", "-q", "--amend", "--no-edit")
        self.done()
        self.assertEqual(self.changed(self.one()), "+2 −0 in 1 file")
        self.git("rebase", "-q", "theirs")
        self.done()
        self.assertEqual(self.changed(self.one()), "+2 −0 in 1 file")

    def test_what_an_amended_commit_takes_away_is_shown(self):
        self.begin_with({"a.py": "x = 1\n"})
        self.theirs({"b.py": LONG})
        self.write("mine.py", LONG)
        self.write("other.py", LONG)
        self.commit("My work of yesterday")
        before = self.git("rev-parse", "HEAD~1")[:10]
        self.ask("take it out again")
        self.run_("git rm mine.py && git commit --amend", act=lambda: [self.git("rm", "-q", "mine.py"), self.git("commit", "-q", "--amend", "--no-edit")])
        self.later(lambda: [self.edit("notes.py", GOOD), self.git("add", "-A"), self.git("commit", "-q", "--amend", "--no-edit")])  # and once more
        self.assertEqual(self.changed(self.one()), "+2 −48 in 2 files")
        self.assertIn(f"since commit {before}", self.gate("Review")["args"])
        self.later(lambda: self.git("rebase", "-q", "theirs"))
        self.assertEqual(self.changed(self.one()), "+2 −48 in 2 files")

    def test_who_made_a_commit(self):
        self.begin_with({"a.py": "x = 1\n"})
        self.ask("get what is new, and commit")
        self.edit("notes.py", GOOD)
        self.theirs({"b.py": LONG}, when="2099-01-01T00:00:00Z", who="else@example.com")  # by a colleague, while this session goes on
        self.git("merge", "-q", "theirs")
        self.run_("git commit", act=lambda: self.git("-c", "user.email=agent@example.com", "commit", "-qam", "x", "--allow-empty"))
        self.git("add", "-A")
        self.git("-c", "user.email=agent@example.com", "commit", "-qm", "By the agent, under another name")
        self.done()
        self.assertEqual(self.changed(self.one()), "+2 −0 in 1 file")

    def test_somebody_goes_on_from_our_work(self):
        """Their commit lies on ours. Ours still counts, and a review or a proof begins before all of it."""
        self.begin_with({"a.py": "top = 1\n" + LONG + "end = 1\n"})
        before = self.git("rev-parse", "HEAD")[:10]
        self.ask("Refactor the billing")
        self.edit("a.py", "top = 1\n" + LONG + "end = 2\n")
        self.edit("billing.py", LONG)
        self.run_("git commit", act=lambda: self.commit("Ours"))
        self.theirs({"a.py": "top = 2\n" + LONG + "end = 2\n", "billing.py": LONG + "\n\nEND = 1\n", "c.py": LONG}, who="else@example.com")
        self.git("merge", "-q", "--ff-only", "theirs")
        self.done()
        self.assertEqual(self.changed(self.one()), "+52 −1 in 2 files")
        self.assertIn("since commit " + before, self.gate("Review")["args"])
        self.assertIn("is commit " + before, self.gate("Behaviour")["args"])

    def test_two_others_in_one_file(self):
        self.begin_with({"a.py": "top = 1\n" + LONG + "end = 1\n"})
        self.theirs({"a.py": "top = 2\n" + LONG + "end = 1\n"}, "one")
        self.theirs({"a.py": "top = 1\n" + LONG + "end = 2\n"}, "two")
        self.ask("get both")
        self.edit("notes.py", GOOD)
        for name in ("one", "two"):
            self.git("merge", "-q", name)
        self.done()
        self.assertEqual(self.changed(self.one()), "+2 −0 in 1 file")

    def test_what_was_only_carried_here_belongs_to_whoever_wrote_it(self):
        who = "else@example.com"
        for how in ("cherry-pick", "rebase"):
            with self.subTest(how):
                self.fresh_session()
                self.git("checkout", "-q", "-B", how + "-main", "main")
                self.begin_with({"a.py": f"how = '{how}'\n"})
                self.theirs({how.replace("-", "") + ".py": LONG}, how + "-theirs", who=who)
                self.write("b.py", f"how = '{how}'\n")
                self.commit("Mine, from before")
                self.ask("get their work")
                self.edit(how + ".notes.py", GOOD)
                if how == "cherry-pick":
                    self.git("cherry-pick", how + "-theirs")
                else:
                    self.git("checkout", "-q", how + "-theirs")
                    self.git("rebase", "-q", "main")
                self.done()
                self.assertEqual(self.changed(self.one()), "+2 −0 in 1 file")

    def test_a_commit_that_is_taken_back_into_the_folder_is_no_new_work(self):
        self.begin_with({"a.py": "x = 1\n"})
        for how in ("--soft", "--mixed"):
            with self.subTest(how):
                self.fresh_session()
                self.write(how[2:] + ".py", LONG)
                self.write("a.py", f"how = '{how}'\n")
                self.commit("Of yesterday")
                self.ask("open the last commit again")
                self.edit("notes.py", GOOD + f"\nHOW = '{how}'\n")
                self.git("reset", "-q", how, "HEAD~1")
                self.done()
                self.assertRegex(self.changed(self.one()), "in 1 file$")
                self.git("add", "-A")
                self.commit("Done")

    def test_a_squash_that_was_merged_elsewhere_is_no_work(self):
        self.begin_with({"a.py": "x = 1\n"})
        self.ask("get what is new")
        self.edit("notes.py", GOOD)
        self.git("checkout", "-q", "-b", "site")
        self.git("checkout", "-q", "main")
        away = Path(self.tmp.name) / "site"
        self.git("worktree", "add", "-q", str(away), "site")
        (away / "b.py").write_bytes(LONG.encode("utf-8"))
        self.git("add", "-A", cwd=away)
        self.git("-c", "user.email=noreply@github.com", "commit", "-q", "--author", "t <t@example.com>", "-m", "Merged on the site", cwd=away)
        self.git("worktree", "remove", "--force", str(away))
        self.git("merge", "-q", "--ff-only", "site")
        self.done()
        self.assertEqual(self.changed(self.one()), "+2 −0 in 1 file")

    def test_git_is_asked_who_commits_here(self):
        self.git("config", "user.email", "T@example.com")
        self.git("config", "user.name", "T")  # without a name git says nobody commits here, unless the computer knows one
        self.begin_with({"a.py": "x = 1\n"})
        self.ask("work in a copy")
        self.edit("notes.py", GOOD)
        self.theirs({"b.py": LONG}, when="2099-01-01T00:00:00Z", who="t@example.com")  # by this user, in another folder, while the session goes on
        self.git("merge", "-q", "--ff-only", "theirs")
        self.done()
        self.assertEqual(self.changed(self.one()), "+50 −0 in 2 files")

    def test_many_files_on_another_branch_take_no_time(self):
        self.begin_with({f"a{n}.py": LONG for n in range(120)})
        self.theirs({**{f"a{n}.py": MORE for n in range(120)}, "package-lock.json": LONG * 500})
        self.ask("look at the other one")
        self.edit("notes.py", GOOD)
        self.git("checkout", "-q", "theirs")
        log = Path(self.tmp.name) / "git.log"
        with mock.patch.dict(os.environ, GIT_TRACE2_EVENT=str(log)):
            self.assertEqual(self.changed(self.done()["projects"][0]), "+2 −0 in 1 file")
        self.assertLess(log.read_text("utf-8").count('"event":"start"'), 120)  # git isn't started for each file. The time would only say how busy the computer is

    def test_own_work_that_comes_back_by_a_merge_is_counted(self):
        self.git("branch", "-M", "main")
        self.ask("do it on a branch")
        self.run_("git checkout -b own", act=lambda: self.git("checkout", "-qb", "own"))
        self.edit("billing.py", LONG)
        self.run_("git commit", act=lambda: self.commit("Own"))
        self.run_("git checkout main", act=lambda: self.git("checkout", "-q", "main"))
        self.run_("git merge own", act=lambda: self.git("merge", "-q", "own"))
        self.done()
        self.assertEqual(self.changed(self.one()), "+48 −0 in 1 file")

    def test_notes_of_another_shape_are_begun_anew(self):
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        for file in self.temp.glob("watchdawg-*/*/session.json"):
            data = json.loads(file.read_text())
            file.write_text(json.dumps(dict(data, shape=1, runs=[{"good": True, "checks": [{"root": str(self.root.resolve())}]}])))
        self.assertEqual(self.row()["projects"], [])
        self.edit("till.py", GOOD)
        self.done()
        self.assertEqual(self.changed(self.one()), "+2 −0 in 1 file")

    def test_a_secret_in_a_command_is_kept_nowhere(self):
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        for command in ("TOKEN=geheim pytest", "pytest --token=geheim", "pytest --token geheim", "npm run e2e geheim", "make test KEY=geheim", "ruff check --x geheim . && pytest -p geheim", "python3 run.py geheim", "curl localhost:1/geheim",
                        "curl -H 'Authorization: geheim' http://localhost:1/x", "docker run img geheim pytest", "sh -c 'echo geheim; node_modules/.bin/jest geheim'", "geheim=geheim python3 run.py | cat", "git push --force https://u:geheim@example.com/x.git main"):
            for good in (True, False):
                self.run_(command, good=good)
        self.run_("pytest --token geheim", good=False)
        heard = str(self.stop("All tests pass.")) + str(self.done())
        self.assertIn("`pytest …` failed", heard)
        self.assertNotIn("geheim", heard)
        for file in self.temp.glob("watchdawg-*/*/session.json"):
            self.assertNotIn("geheim", file.read_text())

    def test_a_change_behind_the_check_in_the_same_command(self):
        self.write("test_pay.py", UNTESTED)
        self.commit("Tests")
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        self.run_("pytest; sed -i s/order/x/ pay.py", act=lambda: self.write("pay.py", GOOD.replace("order", "x")))
        self.done()
        self.assertEqual(self.gate("Checks")["brief"], "not checked")
        self.run_("pytest && sed -i s/x/y/ pay.py", act=lambda: self.write("pay.py", GOOD.replace("order", "y")))
        self.assertEqual(self.gate("Checks")["brief"], "not checked")
        for command, act, brief in (("pytest && git status", None, "pytest passed"), ("git stash -u && pytest && git stash pop", "g", "not checked"), ("pytest; git checkout -- pay.py", "h", "not checked"), ("python3 -c 1; pytest && rm -rf tmp", None, "pytest passed"), ("pytest && echo '# x' >> pay.py", "z", "not checked"),
                                    ("sed -i s/z/w/ pay.py && pytest && python3 -c 1", "w", "not checked"), ("sed -i s/w/v/ pay.py && pytest", "v", "pytest passed")):
            self.run_(command, act=lambda act=act: act and self.write("pay.py", GOOD.replace("order", act)))
            self.assertEqual(self.gate("Checks")["brief"], brief, command)

    def test_how_a_run_ended_that_failed(self):
        """What a command that failed has printed stands in its error, and one that takes long may end behind our back."""
        self.write("test_pay.py", UNTESTED)
        self.commit("Tests")
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        for n, (command, told, brief) in enumerate((("set -o pipefail; pytest | tail", "Exit code 1\n1 failed, 2 passed", "pytest failed"), ("pytest || exit 1", "Exit code 1\n1 failed", "pytest failed"), ("pytest && git push", "Exit code 1\n5 passed\n! [rejected]", "not checked"), ("npm ci && npm test", "Exit code 1\nnpm error code EUSAGE", "not checked"),
                                     ("cd tset && pytest", "Exit code 1\n(eval):cd:1: no such file or directory: tset", "not checked"), ("npm test", 'Exit code 1\nnpm error Missing script: "test"\nnpm error\nnpm error To see a list of scripts, run:\nnpm error   npm run', "not checked"))):
            self.fresh_session()
            self.ask("let people pay")
            self.edit("pay.py", GOOD + f"\n# {command}\nN = {n}\n")
            given = {"tool_name": "Bash", "tool_input": {"command": command}}
            self.hook("PreToolUse", **given)
            self.hook("PostToolUseFailure", error=told, **given)
            self.assertEqual(self.gate("Checks")["brief"], brief, command)
        self.run_("pytest", good=False)
        given = {"tool_name": "Bash", "tool_input": {"command": "pytest"}}
        self.hook("PreToolUse", **given)
        self.hook("PostToolUse", tool_response={"stdout": "", "stderr": "", "backgroundTaskId": "b1"}, **given)
        self.assertEqual(self.gate("Checks")["brief"], "pytest failed")

    def test_leave_as_is_and_a_new_start_are_for_one_project(self):
        other = self.shop()
        for do in ({"do": "leave", "gate": "Checks"}, {"do": "fresh"}):
            self.fresh_session()
            self.ask("both")
            self.edit("pay.py", GOOD + f"\n\nHOW = '{do['do']}'\n")
            self.edit_at(other / "till.py", GOOD + f"\n\nHOW = '{do['do']}'\n")
            self.run_(f"pytest; cd '{other}' && ruff check .", good=False)
            self.run_(f"pytest && cd '{other}' && pytest", good=False)
            self.done()
            self.row(root=str(self.root.resolve()), **do)
            self.assertEqual([self.gate("Checks", x)["state"] for x in self.row()["projects"] if x["name"] == "shop"], ["bad"])
            self.assertNotIn("bad", [self.gate("Checks", x)["state"] for x in self.row()["projects"] if x["name"] != "shop"])

    def test_a_folder_that_is_gone_in_the_middle_of_a_turn(self):
        for then in (lambda: self.row(do="strict"), lambda: self.edit("a.py", GOOD), lambda: self.run_("pytest"), lambda: self.stop(), lambda: self.row()):
            other = self.shop("copy-that-goes")
            self.ask("try it in a copy")
            self.edit_at(other / "billing.py", LONG)
            self.away_with(other)
            then()
            told = str(self.stop()) + str(self.stop(again=True)) + str(self.row(ended="answer"))
            self.assertNotIn("copy-that-goes", told)
            self.assertNotIn("git takes too long", told)

    def test_a_proof_when_the_work_began_with_open_changes(self):
        self.write("billing.py", LONG)
        self.commit("Billing")
        self.write("billing.py", LONG.replace("x + 2\n", "x + 1 + 1\n") + "\nprint([globals()[f'part{i}'](3) for i in range(12)])\n")
        self.ask("Refactor the billing")
        self.edit("billing.py", LONG.replace("x + 2\n", "x + 1 + 1\n").replace("x + 3\n", "2 + 1 + x\n") + "\nprint([globals()[f'part{i}'](3) for i in range(12)])\n")
        self.done()
        self.compare(code=1)
        self.assertIn("That may also come from what wasn't committed yet when this began", self.gate("Behaviour")["text"])

    def test_a_proof_that_all_is_the_same_counts_beside_open_changes(self):
        """`prove` compares with the commit, and the version from the beginning is another one."""
        text = LONG + "\nprint([globals()[f'part{i}'](3) for i in range(12)])\n"
        self.write("billing.py", text)
        self.commit("Billing")
        self.write("billing.py", text.replace("x + 2\n", "x + 1 + 1\n"))
        self.ask("Refactor the billing")
        self.edit("billing.py", text.replace("x + 2\n", "x + 1 + 1\n").replace("x + 3\n", "2 + 1 + x\n"))
        self.done()
        self.compare(code=0)
        self.assertEqual(self.gate("Behaviour")["brief"], "compared")

    def test_a_probe_that_was_changed_is_another_one(self):
        self.write("billing.py", LONG)
        self.commit("Billing")
        self.ask("Refactor the billing")
        self.edit("billing.py", LONG.replace("x + 2\n", "x + 9\n"))
        self.done()
        probe = Path(self.tmp.name) / "probe.py"
        for text, code in (("import billing\nprint(billing.part0(1), billing.part1(1))\n", 1), ("import billing\nprint(billing.part0(1) % 7)\n", 0)):
            probe.write_text(text)
            self.watchdawg("prove", "same", "--breaks", "40", "--probe", str(probe), "--run", f'"{sys.executable}" probe.py', code=code)
            self.assertEqual(self.gate("Behaviour")["brief"], "works differently")

    def test_only_the_same_command_takes_a_difference_back(self):
        text = LONG + "\nimport sys\nif len(sys.argv) > 1:\n    print(part0(1), part1(1))\nelse:\n    print(part1(1))\n"
        self.write("billing.py", text)
        self.commit("Billing")
        self.ask("Refactor the billing")
        self.edit("billing.py", text.replace("x + 2\n", "x + 9\n").replace("return x + 3\n", "y = x + 3\n    return y\n"))
        self.done()
        self.watchdawg("prove", "same", "--breaks", "4", "--run", f'"{sys.executable}" billing.py x', code=1)
        self.assertEqual(self.gate("Behaviour")["brief"], "works differently")
        self.watchdawg("prove", "same", "--breaks", "40", "--run", f'"{sys.executable}" billing.py', code=0)
        self.assertEqual(self.gate("Behaviour")["brief"], "works differently")
        self.edit("billing.py", text.replace("return x + 3\n", "y = x + 3\n    return y\n"))
        self.done()
        self.watchdawg("prove", "same", "--breaks", "40", "--run", f'"{sys.executable}" billing.py x', code=0)
        self.assertEqual(self.gate("Behaviour")["brief"], "compared")

    def test_what_was_read_and_then_reworded_counts_once(self):
        self.ask("Build the billing")
        self.edit("billing.py", LONG)
        self.review()
        self.edit("billing.py", LONG.replace("return x +", "return x -"))
        self.done()
        self.assertIn("36 of 48 changed lines", self.gate("Review")["text"])

    def test_a_settled_point_outlives_a_turn_that_was_stopped(self):
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.done()
        self.row(do="leave", gate="Points", root=self.one()["root"])
        self.ask("go on")
        self.write("pay.py", "def (")
        self.row(ended="aborted")
        self.write("pay.py", BAD)
        self.done()
        self.assertEqual(self.gate("Points")["state"], "good")

    def test_a_press_holds_also_where_git_is_slow(self):
        self.ask("Refactor the billing")
        self.edit("billing.py", LONG + BAD)
        self.run_("pytest", good=False)
        root = self.done()["projects"][0]["root"]
        for gate in ("Points", "Checks", "Behaviour"):
            git = self.root / ".git"
            git.rename(self.root / "git")  # for a moment nobody can look
            git.mkdir()
            self.assertEqual(self.row(do="leave", gate=gate, root=root)["projects"], [])
            git.rmdir()
            (self.root / "git").rename(git)
        self.assertNotIn("bad", [x["state"] for x in self.one()["gates"]])
        self.assertNotIn("not compared", [x["brief"] for x in self.one()["gates"]])

    def test_git_that_fails_once_is_not_slow(self):
        self.ask("let people pay")
        index = self.root / ".git/HEAD"
        kept = index.read_text()
        index.write_text("nonsense")
        self.edit("a.py", GOOD)
        index.write_text(kept)
        self.edit("pay.py", BAD)
        self.assertIn("caught", self.held())

    def test_a_settled_point_that_was_put_right_is_forgotten(self):
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.done()
        self.row(do="leave", gate="Points", root=self.one()["root"])
        self.later(lambda: self.edit("pay.py", GOOD))
        self.later(lambda: self.edit("pay.py", BAD))
        self.assertEqual(self.gate("Points")["brief"], "1 point")

    def test_fix_settles_an_equal_one_beside_a_settled_one(self):
        twice = "def pay(order):\n    try:\n        return send(order)\n    except Exception:\n        return None\n"
        more = twice + "    try:\n        return post(order)\n    except Exception:\n        return None\n"
        self.ask("let people pay")
        self.edit("pay.py", twice)
        self.done()
        self.row(do="leave", gate="Points", root=self.one()["root"])
        self.later(lambda: self.edit("pay.py", more))
        self.assertEqual(self.gate("Points")["brief"], "1 point")
        self.ask(self.gate("Points")["prompt"])
        self.stop("It may stay, because the caller tells the user.")
        self.stop("It may stay, because the caller tells the user.", again=True)
        self.row(ended="answer")
        self.assertEqual(self.gate("Points")["state"], "good")

    def test_sensitive_code_that_was_taken_out_wants_a_review(self):
        self.write("auth.py", LONG)
        self.commit("Auth")
        self.ask("take the old login out")
        self.run_("rm auth.py", act=(self.root / "auth.py").unlink)
        self.assertIn("/watchdawg:review", str(self.stop()) + str(self.stop(again=True)))
        self.assertEqual((self.gate("Review")["state"], self.gate("Review")["brief"]), ("open", "sign-in and permissions: 0/48 reviewed"))

    def test_the_row_can_be_put_away_while_fix_works(self):
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.done()
        self.ask(self.gate("Points")["prompt"])
        self.row(do="hide")
        for said, state in (("I need one thing first. Shall I tell the caller?", "bad"), ("I looked at it.\n\nShall I go on?", "bad"), ("What is in pay.py may stay, the caller tells the user.\n\nShall I commit?", "good")):
            self.stop(said)
            self.stop(said, again=True)
            self.row(ended="answer")
            self.assertEqual(self.row(do="show")["projects"][0]["gates"][0]["state"], state)
            self.ask(self.gate("Points").get("prompt") or "thanks")
            self.row(do="hide")

    def test_a_repository_with_long_ids(self):
        other = (Path(self.tmp.name) / "long").resolve()
        other.mkdir()
        try:
            self.git("init", "-q", "-b", "main", "--object-format=sha256", cwd=other)
        except Exception as why:
            self.skipTest(f"this git knows no long ids: {why}")
        (other / "old.py").write_bytes(LONG.encode("utf-8"))
        self.git("add", "-A", cwd=other)
        self.git("commit", "-qm", "x", cwd=other)
        self.git("checkout", "-qb", "theirs", cwd=other)
        self.git("rm", "-q", "old.py", cwd=other)
        os.environ["GIT_COMMITTER_DATE"] = "2020-01-01T00:00:00Z"
        try:
            self.git("commit", "-qm", "gone", cwd=other)
        finally:
            del os.environ["GIT_COMMITTER_DATE"]
        self.git("checkout", "-q", "main", cwd=other)
        self.ask("get what is new")
        self.edit_at(other / "notes.py", GOOD)
        self.git("merge", "-q", "theirs", cwd=other)
        self.done()
        self.assertEqual([self.changed(x) for x in self.row()["projects"]], ["+2 −0 in 1 file, in long"])

    def test_notes_from_an_older_version_break_nothing(self):
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        self.run_("pytest", good=False)
        for file in self.temp.glob("watchdawg-*/*/session.json"):
            data = json.loads(file.read_text())
            for run in data["ran"]:
                run.pop("tool")
            file.write_text(json.dumps(data))
        self.assertFalse(self.run_("pytest", good=False))


class Module(unittest.TestCase):
    def test_it_only_draws(self):
        """No tool calls (they would switch off Claude Code's Code Mode), no network, no files, and only commands that exist."""
        manifest = json.loads((ROOT / ".claude-plugin/plugin.json").read_text("utf-8"))
        named = [m for h in manifest["hooks"] for m in json.loads((ROOT / h).read_text("utf-8")).get("modules", [])]
        self.assertEqual(named, ["./row/register.tsx"])
        self.assertTrue((ROOT / manifest["types"]).is_file())
        code = (ROOT / "hooks/row/register.tsx").read_text("utf-8")
        self.assertEqual(set(re.findall(r"\bon\('([\w.]+)'", code)), {"session.start", "turn.start", "turn.complete", "session.end", "command.run", "ui.render"})
        self.assertEqual(set(re.findall(r"\$\.(\w+)", code)), {"env", "session", "process", "plugin", "command", "prompt", "ui"})
        skills = set(re.findall(r'"command": "watchdawg:(\w+)"', (ROOT / "skills/review/scripts/row.py").read_text("utf-8")))
        self.assertEqual(skills, {"review", "prove", "improve"})
        for skill in skills:
            self.assertTrue((ROOT / "skills" / skill / "SKILL.md").is_file())


if __name__ == "__main__":
    unittest.main()
