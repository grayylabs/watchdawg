"""Tests of the row above the prompt: what it says, and when (scripts/row.py). How it is drawn and pressed is in row.test.tsx, for `claude plugin test .`"""

import json
import os
import re
import sys
import time
import unittest
from pathlib import Path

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
        return (self.row(**more)["projects"] or [None])[0]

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

    def edit_at(self, file, text):
        given = {"tool_name": "Write", "tool_input": {"file_path": str(file), "content": text}}
        self.hook("PreToolUse", **given)
        file.write_text(text)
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
        self.assertEqual((one["text"], one["name"], one["step"]), ("+2 −0 in 1 file", "", None))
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
                         [("Points", "bad", "1 point", "Fix"), ("Checks", "open", "not checked", "Run checks"), ("Review", "open", f"money: 0 of {lines} lines read", "Review"), ("Behaviour", "open", "not compared", "Prove")])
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
        self.assertLess(many, 8 * max(few, 0.2))  # looking at the file anew for each point would take 64 times as long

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
        self.assertIn("`pytest` failed, and nothing that covers it has passed since", self.held("All tests pass."))

    # ---------------------------------------------------------------- review

    def test_a_risky_change_wants_a_review_until_it_had_one(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.done()
        gate = self.gate("Review")
        self.assertEqual((self.button(), gate["command"], gate["brief"], gate["args"]), ("Review", "watchdawg:review", "money: 0 of 48 lines read", ""))
        self.ask("/watchdawg:review")
        self.review()
        self.done()
        self.assertEqual((self.gate("Review")["state"], self.gate("Review")["text"]), ("good", "All 48 changed lines were read"))

    def test_only_what_somebody_read_is_read(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.watchdawg("scope")
        self.watchdawg("brief", "--about", "x")  # the task is written, and nobody has answered
        self.done()
        self.assertEqual(self.gate("Review")["brief"], "money: 0 of 48 lines read")
        self.read()
        self.assertEqual(self.gate("Review")["state"], "good")
        self.later(lambda: self.edit("billing.py", LONG + MORE))
        for _ in range(2):
            self.assertEqual((self.gate("Review")["state"], self.gate("Review")["brief"]), ("open", "money: 48 of 96 lines read"))
            self.watchdawg("scope")  # it lists the new lines, and nobody has read them
        self.later(lambda: self.edit("billing.py", LONG + "X = 1\n"))
        self.assertEqual((self.gate("Review")["state"], self.gate("Review")["brief"]), ("idle", "48 of 49 lines read"))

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
        self.assertEqual(self.gate("Review")["brief"], "48 of 96 lines read")  # and what goes after it is new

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
        self.assertEqual(self.gate("Review")["brief"], "money: 48 of 96 lines read")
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
        self.assertEqual(self.gate("Review")["brief"], "money: 0 of 48 lines read")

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
        self.assertEqual(self.gate("Review")["brief"], "money: 0 of 48 lines read")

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
        self.assertEqual(self.one()["text"], "+48 −0 in 1 file")

    def test_a_new_start(self):
        self.ask("Refactor the billing")
        self.edit("billing.py", LONG + BAD)
        self.done()
        self.assertEqual(self.fresh()["projects"], [])
        self.ask("go on")
        self.edit("notes.py", GOOD)
        self.done()
        self.assertEqual((self.one()["text"], self.one()["step"]), ("+2 −0 in 1 file", None))

    def test_a_stopped_turn_counts_too(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.assertEqual(self.row(ended="aborted")["projects"][0]["text"], "+48 −0 in 1 file")  # no Stop hook runs then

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
        self.assertEqual(self.one()["text"], "+2 −0 in 1 file")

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
            self.assertIn("RULES.md was changed", self.stop().get("systemMessage", "") + self.stop(again=True).get("systemMessage", ""), said)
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
        self.assertIn("RULES.md was changed", str(self.stop()) + str(self.stop(again=True)))
        self.assertEqual(self.button(), "Fix")
        self.ask("go on")
        self.assertIn("every error", self.edit("back.py", BAD.replace("pay(", "back(")))
        self.done()
        self.ask("/watchdawg:watch off")
        self.run_("true")
        self.assertEqual(self.stop(), {})
        self.assertEqual(self.row()["projects"], [])

    def test_its_own_command_is_a_wish(self):
        self.write(".watchdawg/RULES.md", "- never `foo`: no\n")
        self.commit("Rules")
        for said, text in (("/watchdawg:watch strict", "Watch: strict\n"), ("/watchdawg:watch never console.log in src", "- never `console\\.log` in `src`: no\n"), ("/watchdawg:watch off", "Watch: off\n")):
            self.ask(said)
            self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "true"})
            self.write(".watchdawg/RULES.md", text)
            self.assertNotIn("RULES.md", str(self.stop()) + str(self.stop(again=True)), said)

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
        self.assertEqual(self.row(do="show")["projects"][0]["text"], "+48 −0 in 1 file")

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

    def test_a_review_of_the_last_part_reads_only_that(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.run_("git commit", act=lambda: self.commit("Parts"))
        self.edit("billing.py", LONG + "X = 1\n")
        self.watchdawg("scope", "HEAD")
        self.read()
        self.done()
        self.assertEqual(self.gate("Review")["brief"], "money: 1 of 49 lines read")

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
        self.assertEqual(self.gate("Review")["brief"], "46 of 48 lines read")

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
        self.assertIn("`npm run lint:typo` too", self.gate("Checks")["prompt"])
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
        self.assertEqual(self.one()["text"], "+48 −0 in 1 file")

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
        self.assertEqual(self.one()["text"], "+48 −0 in 1 file")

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
        import shutil
        other = self.shop("wt")
        self.ask("try it in a copy")
        self.edit_at(other / "billing.py", LONG)
        shutil.rmtree(str(other))
        self.assertNotIn("too long", str(self.done()))
        self.assertEqual(self.row()["text"], "Watching. Nothing has changed yet")

    def test_words_about_the_code_loosen_nothing(self):
        for said, loosens in (("Turn on strict mode in tsconfig", False), ("add a rule that prices are never negative", False), ("run it in watch mode", False), ("turn off watchdawg", True), ("stop watching here", True), ("drop that rule again", True)):
            self.write(".watchdawg/RULES.md", "- never `foo`: no\n")
            self.ask(said)
            self.run_("true", act=lambda: self.write(".watchdawg/RULES.md", "Watch: off\n"))
            heard = str(self.stop()) + str(self.stop(again=True))
            self.assertEqual("RULES.md was changed" in heard, not loosens, said)
            self.assertEqual(self.row()["level"], "off" if loosens else "on", said)
            self.ask("watchdawg: as the file says")
            self.write(".watchdawg/RULES.md", "- never `foo`: no\n")
            self.stop()

    def test_the_agent_can_not_end_the_questions(self):
        self.git("branch", "-M", "main")
        self.ask("work on it")
        self.run_("true", act=lambda: self.write(".watchdawg/RULES.md", "Ask: off\n"))
        self.assertIn("RULES.md was changed", str(self.stop()) + str(self.stop(again=True)))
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
        self.assertEqual(self.row(ended="aborted")["projects"][0]["gates"][0]["brief"], "1 point")

    def test_the_work_of_others_is_not_counted(self):
        self.git("branch", "-M", "main")
        self.git("checkout", "-qb", "theirs")
        self.write("billing.py", LONG + BAD)
        os.environ["GIT_COMMITTER_DATE"] = "2020-01-01T00:00:00Z"
        try:
            self.commit("Theirs")
        finally:
            del os.environ["GIT_COMMITTER_DATE"]
        self.git("checkout", "-q", "main")
        self.ask("get what is new, and add a note")
        self.run_("git merge theirs", act=lambda: self.git("merge", "-q", "theirs"))
        self.assertEqual(self.stop(), {})
        self.assertEqual(self.row()["projects"], [])
        self.ask("go on")
        self.edit("notes.py", GOOD)
        self.done()
        self.assertEqual(self.one()["text"], "+2 −0 in 1 file")
        self.assertEqual(self.gate("Review")["args"], "")

    def test_own_work_that_comes_back_by_a_merge_is_counted(self):
        self.git("branch", "-M", "main")
        self.ask("do it on a branch")
        self.run_("git checkout -b own", act=lambda: self.git("checkout", "-qb", "own"))
        self.edit("billing.py", LONG)
        self.run_("git commit", act=lambda: self.commit("Own"))
        self.run_("git checkout main", act=lambda: self.git("checkout", "-q", "main"))
        self.run_("git merge own", act=lambda: self.git("merge", "-q", "own"))
        self.done()
        self.assertEqual(self.one()["text"], "+48 −0 in 1 file")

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
