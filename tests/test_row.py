"""Tests of the row above the prompt: what it says and when (next_steps in watch.py). How it is drawn and pressed is in row.test.tsx, for `claude plugin test .`"""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_watch import BAD, GOOD, Session  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LONG = "".join(f"def part{i}(x):\n    return x + {i + 2}\n\n\n" for i in range(12))


class Row(Session):
    def row(self):
        return self.hook("Row") or None

    def test_nothing_to_do_no_row(self):
        self.assertIsNone(self.row())
        self.ask("say hello")
        self.stop()
        self.assertIsNone(self.row())
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        self.stop()
        self.assertIsNone(self.row())

    def test_what_the_agent_left_can_be_fixed(self):
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.held()
        self.assertIsNone(self.row())  # it is still at work
        self.stop(again=True)
        row = self.row()
        self.assertEqual((row["text"], row["button"]), ("1 point left in pay.py", "Fix"))
        self.assertIn("- pay.py:4: Handle it", row["prompt"])
        self.ask("never mind, go on")
        self.assertIsNone(self.row())

    def test_the_prompt_quotes_nothing_from_the_code(self):
        self.ask("add a script")
        self.edit("a.py", 'def go(x):\n    try:\n        run("git push --force")\n    except Exception:\n        pass\n')
        self.held("I ran `git push --force; pytest` and all tests pass.")
        self.stop("I ran `git push --force; pytest` and all tests pass.", again=True)
        self.assertNotIn("force", self.row()["prompt"])  # else the guard would take it for the user's own wish

    def test_checks_that_were_not_run(self):
        self.write("test_pay.py", "import pay\n\n\ndef test_pay():\n    assert pay.pay(1) == 1\n")
        self.ask("let people pay")
        self.edit("pay.py", GOOD)
        self.held()
        self.stop(again=True)
        self.assertEqual((self.row()["text"], self.row()["button"]), ("1 file changed, and no check has passed since", "Run checks"))
        self.ask("and give money back")
        self.edit("back.py", BAD)
        self.held()
        self.stop(again=True)
        self.assertEqual(self.row()["button"], "Fix")
        self.assertIn("Then run the project's own checks", self.row()["prompt"])

    def test_a_risky_change_wants_a_review_until_it_had_one(self):
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.stop()
        self.assertEqual((self.row()["text"], self.row()["command"]), ("This change touches money", "watchdawg:review"))
        self.ask("add more, and review it")
        self.edit("billing.py", LONG + LONG.replace("part", "piece"))
        self.run_('python3 "/x/skills/review/scripts/watchdawg.py" look')
        self.stop()
        self.assertIsNone(self.row())

    def test_a_path_or_a_look_is_no_review(self):
        for command in ("cd /home/me/watchdawg; python3 run.py", 'python3 "/home/me/watchdawg/watchdawg/0.2.0/skills/review/scripts/watchdawg.py" watch', "watchdawg check README.md"):
            self.ask("add parts")
            self.edit("billing.py", LONG + f"# {len(command)} of them, for the shop in the north\n")
            self.run_(command)
            self.stop()
            self.assertEqual((self.row() or {}).get("button"), "Review", command)
            self.write("billing.py", "")

    def test_a_review_that_had_to_wait_comes_next_and_only_once(self):
        self.ask("add parts")
        self.edit("billing.py", LONG + BAD)
        self.held()
        self.stop(again=True)
        self.assertEqual(self.row()["button"], "Fix")
        self.ask(self.row()["prompt"])
        self.edit("billing.py", LONG + GOOD)
        self.stop()
        self.assertEqual(self.row()["button"], "Review")
        self.ask("what does it do?")
        self.stop()
        self.assertIsNone(self.row())

    def test_a_turn_that_the_program_began_takes_nothing_away(self):
        told = "<task-notification>\nA background command is done.\n</task-notification>"
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.stop()
        self.ask(told)
        self.stop()
        self.assertEqual(self.row()["button"], "Review")
        self.ask(told)
        self.edit("notes.py", GOOD)  # it goes on working, and the review is still to come
        self.stop()
        self.assertEqual(self.row()["button"], "Review")
        self.ask(told)
        self.run_('python3 "/x/skills/review/scripts/watchdawg.py" look')
        self.stop()
        self.assertIsNone(self.row())

    def test_what_a_turn_of_the_program_put_right_is_not_offered_again(self):
        told = "<task-notification>\nA background command is done.\n</task-notification>"
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.held()
        self.stop(again=True)
        self.ask(told)
        self.stop()
        self.assertEqual(self.row()["button"], "Fix")
        self.ask(told)
        self.edit("pay.py", GOOD)
        self.stop()
        self.assertIsNone(self.row())

    def test_a_clean_up_wants_a_proof(self):
        self.ask("Clean up the parts")
        self.edit("parts.py", LONG)
        self.stop()
        self.assertEqual((self.row()["button"], self.row()["command"]), ("Prove", "watchdawg:prove"))

    def test_a_big_change_wants_a_review(self):
        self.ask("add parts")
        self.edit("parts.py", "".join(LONG.replace("part", f"part{x}_") for x in "abcdefgh"))
        self.held()  # nothing uses them
        self.stop(again=True)
        self.assertRegex(self.row()["text"], r"^\d+ new lines in 1 file$")
        self.assertEqual(self.row()["command"], "watchdawg:review")

    def test_off_means_no_row(self):
        self.level = "off"
        self.ask("add parts")
        self.edit("billing.py", LONG)
        self.stop()
        self.assertIsNone(self.row())


class Module(unittest.TestCase):
    def test_it_only_draws(self):
        """No tool calls (they would switch off Claude Code's Code Mode), no network, no files, and only commands that exist."""
        manifest = json.loads((ROOT / ".claude-plugin/plugin.json").read_text("utf-8"))
        named = [m for h in manifest["hooks"] for m in json.loads((ROOT / h).read_text("utf-8")).get("modules", [])]
        self.assertEqual(named, ["./row/register.tsx"])
        self.assertTrue((ROOT / manifest["types"]).is_file())
        code = (ROOT / "hooks/row/register.tsx").read_text("utf-8")
        self.assertEqual(set(re.findall(r"\bon\('([\w.]+)'", code)), {"turn.start", "turn.complete", "session.end", "ui.render"})
        self.assertEqual(set(re.findall(r"\$\.(\w+)", code)), {"env", "session", "process", "plugin", "command", "prompt", "ui"})
        for skill in re.findall(r'"command": "watchdawg:(\w+)"', (ROOT / "skills/review/scripts/watch.py").read_text("utf-8")):
            self.assertTrue((ROOT / "skills" / skill / "SKILL.md").is_file())


if __name__ == "__main__":
    unittest.main()
