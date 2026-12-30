"""Tests of scripts/watch.py, called like the agent's program calls it. Run: python3 -m unittest discover tests"""

import json
import os
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_watchdawg import ALONE, BEFORE, SCRIPT, Project  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
HOOK = SCRIPT.parent / "watch.py"
BAD = "def pay(order):\n    try:\n        return send(order)\n    except Exception:\n        return None\n"
GOOD = "def pay(order):\n    return send(order)\n"


class Session(Project):
    def setUp(self):
        super().setUp()
        self.temp = Path(self.tmp.name) / "temp"
        self.temp.mkdir()
        self.level = "on"

    def hook(self, name, **more):
        event = dict({"session_id": "s1", "cwd": str(self.root), "hook_event_name": name}, **more)
        env = dict(os.environ, **ALONE, TMPDIR=str(self.temp), TEMP=str(self.temp), TMP=str(self.temp), CLAUDE_PLUGIN_OPTION_WATCH=self.level, WATCHDAWG_DEBUG="1")
        done = subprocess.run([sys.executable, "-B", str(HOOK)], input=json.dumps(event).encode(), capture_output=True, env=env, cwd=str(self.root))
        self.assertEqual(done.returncode, 0, done.stderr.decode())
        return json.loads(done.stdout) if done.stdout.strip() else {}

    def ask(self, text):
        self.hook("UserPromptSubmit", prompt=text)

    def edit(self, name, text):
        """One edit, with the calls around it. Gives back what the agent is told."""
        given = {"file_path": str(self.root / name), "content": text}
        self.hook("PreToolUse", tool_name="Write", tool_input=given)
        self.write(name, text)
        return self.hook("PostToolUse", tool_name="Write", tool_input=given, tool_response={}).get("hookSpecificOutput", {}).get("additionalContext", "")

    def run_(self, command, printed="", good=True, act=lambda: None):
        given = {"command": command}
        self.hook("PreToolUse", tool_name="Bash", tool_input=given)
        act()
        self.hook("PostToolUse" if good else "PostToolUseFailure", tool_name="Bash", tool_input=given, tool_response={"stdout": printed, "stderr": ""})

    def stop(self, said="Done.", again=False):
        return self.hook("Stop", stop_hook_active=again, last_assistant_message=said)

    def held(self, *args, **more):
        answer = self.stop(*args, **more)
        self.assertEqual(answer.get("decision"), "block", answer)
        return answer["reason"]


class Watching(Session):
    def test_the_rules_come_at_the_start_and_to_helpers(self):
        for name in ("SessionStart", "SubagentStart"):
            text = self.hook(name)["hookSpecificOutput"]
            self.assertEqual(text["hookEventName"], name)
            self.assertIn("Read first", text["additionalContext"])
            self.assertNotIn("RULES.md", text["additionalContext"])
            self.assertLess(len(text["additionalContext"].split()), 420)  # it's read in every session

    def test_an_edit_is_answered_once(self):
        self.ask("let people pay")
        note = self.edit("pay.py", BAD)
        self.assertIn("pay.py:4 every error is caught here", note)
        self.assertEqual(self.edit("pay.py", BAD + "\n\nX = 1\n"), "")
        self.assertEqual(self.edit("other.py", GOOD), "")

    def test_what_was_there_before_is_left_alone(self):
        self.write("pay.py", BAD)
        self.ask("add a limit")
        self.assertEqual(self.edit("pay.py", BAD + "\n\nLIMIT = 5\n"), "")
        self.assertEqual(self.stop(), {})

    def test_done_is_held_up_once_and_then_the_user_hears(self):
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        reason = self.held()
        self.assertIn("pay.py:4", reason)
        said = self.stop(again=True)
        self.assertNotIn("decision", said)
        self.assertIn("pay.py:4", said["systemMessage"])
        self.assertEqual(self.stop(), {})

    def test_what_was_put_right_is_not_mentioned_again(self):
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.held()
        self.edit("pay.py", GOOD)
        self.assertEqual(self.stop(again=True), {})

    def test_code_written_by_a_command_is_seen_too(self):
        self.ask("let people pay")
        self.run_("cat > pay.py <<'EOF'\n...\nEOF", act=lambda: self.write("pay.py", BAD))
        self.assertIn("pay.py:4", self.held())

    def test_good_work_goes_through_in_silence(self):
        self.ask("let people pay")
        self.assertEqual(self.edit("pay.py", GOOD + "\n\npay(1)\n"), "")
        self.assertEqual(self.stop(), {})

    def test_a_talk_without_edits_costs_nothing(self):
        self.ask("what does this do?")
        self.assertEqual(self.stop("It adds up."), {})

    def test_the_next_request_begins_anew_and_an_interrupted_one_goes_on(self):
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.ask("go on")  # there was no end in between
        self.assertIn("pay.py:4", self.held())
        self.stop(again=True)
        self.ask("now something else")
        self.edit("other.py", "X = 1\n")
        self.assertEqual(self.stop(), {})

    def test_nothing_is_left_in_the_project_and_nothing_at_the_end(self):
        self.ask("let people pay")
        self.edit("pay.py", BAD)
        self.held()
        self.assertFalse((self.root / ".watchdawg").exists())
        self.assertEqual(self.git("status", "--porcelain").split(), ["??", "pay.py"])
        self.assertEqual(self.git("stash", "list"), "")
        self.stop(again=True)
        self.assertEqual([p for p in self.temp.glob("watchdawg-*/*/*") if p.is_dir() and p.parent.name != "python"], [])
        self.hook("SessionEnd")
        self.assertEqual([p.name for p in next(self.temp.glob("watchdawg-*")).iterdir() if p.name != "python"], [])

    @unittest.skipIf(os.name == "nt", "Windows has no such rights")
    def test_a_folder_of_somebody_else_is_not_used(self):
        place = self.temp / f"watchdawg-{os.getuid()}"
        place.mkdir(mode=0o777)
        place.chmod(0o777)
        done = subprocess.run([sys.executable, str(HOOK)], input=b'{"hook_event_name": "UserPromptSubmit", "prompt": "secret"}', capture_output=True, env=dict(os.environ, TMPDIR=str(self.temp)))
        self.assertEqual((done.returncode, done.stdout, list(place.iterdir())), (0, b"", []))

    def test_nonsense_stops_nobody(self):
        for given in (b"", b"{", b'{"hook_event_name": "Unknown"}', b'{"hook_event_name": "PostToolUse", "tool_name": "Edit", "tool_input": {}}', b'{"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "echo \'"}}'):
            done = subprocess.run([sys.executable, str(HOOK)], input=given, capture_output=True, env=dict(os.environ, TMPDIR=str(self.temp)), cwd=str(self.temp))
            self.assertEqual((done.returncode, done.stdout), (0, b""), given)

    def test_a_folder_without_git_gets_the_rules_only(self):
        outside = Path(self.tmp.name) / "no git"
        outside.mkdir()
        self.assertIn("Read first", str(self.hook("SessionStart", cwd=str(outside))))
        given = {"file_path": str(outside / "pay.py"), "content": BAD}
        self.hook("PreToolUse", cwd=str(outside), tool_name="Write", tool_input=given)
        (outside / "pay.py").write_text(BAD)
        self.assertEqual(self.hook("PostToolUse", cwd=str(outside), tool_name="Write", tool_input=given), {})
        self.assertEqual(self.hook("Stop", cwd=str(outside)), {})

    @unittest.skipIf(os.name == "nt", "Windows makes links only for some")
    def test_a_project_behind_a_link(self):
        link = Path(self.tmp.name) / "link"
        link.symlink_to(self.root)
        given = {"file_path": str(link / "pay.py"), "content": BAD}
        self.hook("PreToolUse", cwd=str(link), tool_name="Write", tool_input=given)
        self.write("pay.py", BAD)
        self.assertIn("pay.py:4", str(self.hook("PostToolUse", cwd=str(link), tool_name="Write", tool_input=given)))

    def test_a_session_above_several_projects(self):
        above = str(self.root.parent)
        given = {"file_path": str(self.root / "pay.py"), "content": BAD}
        self.hook("PreToolUse", cwd=above, tool_name="Write", tool_input=given)
        self.write("pay.py", BAD)
        self.assertIn("pay.py:4", str(self.hook("PostToolUse", cwd=above, tool_name="Write", tool_input=given)))
        self.hook("PreToolUse", cwd=above, tool_name="Bash", tool_input={"command": f"cd '{self.root}' && ls"})
        self.assertIn("pay.py:4", self.hook("Stop", cwd=above)["reason"])


class Settings(Session):
    def test_off_means_off(self):
        self.level = "off"
        self.assertEqual(self.hook("SessionStart"), {})
        self.assertEqual(self.edit("pay.py", BAD), "")
        self.assertEqual(self.stop(), {})

    def test_the_project_can_switch_it_off(self):
        self.write(".watchdawg/RULES.md", "Watch: off\n")
        self.assertEqual(self.hook("SessionStart"), {})
        self.assertEqual(self.edit("pay.py", BAD), "")
        self.assertEqual(self.stop(), {})

    def test_nobody_loosens_it_on_the_way(self):
        self.edit("pay.py", GOOD)
        self.write(".watchdawg/RULES.md", "Watch: off\n")
        self.assertIn("pay.py:4", self.edit("pay.py", BAD))
        self.held()

    def test_strict_goes_back_to_the_request(self):
        self.write(".watchdawg/RULES.md", "Watch: strict\n")
        self.ask("add thirty names, but never use a dict")
        self.edit("names.py", "NAMES = [\n" + "".join(f"    'n{i}',\n" for i in range(40)) + "]\nprint(NAMES)\n")
        self.assertIn("> add thirty names, but never use a dict", self.held())
        self.assertEqual(self.stop(again=True), {})
        self.edit("names.py", "NAMES = []\nprint(NAMES)\n")
        self.assertEqual(self.stop(), {})  # a small change

    def test_rules_of_the_project(self):
        self.write(".watchdawg/RULES.md", "- never `print\\(` in `src/**/*.py`: use the logger\n- never `(` in `x`: broken\n")
        self.assertIn("use the logger", self.edit("src/deep/a.py", "print('x')\n"))
        self.assertEqual(self.edit("tools/a.py", "print('x')\n"), "")
        self.assertIn("src/deep/a.py:1", self.held())
        self.assertIn("a rule that can't be read", self.stop(again=True)["systemMessage"])

    def test_the_places_of_a_rule(self):
        sys.path.insert(0, str(SCRIPT.parent))
        import watch
        for glob, name, fits in (("src/**", "src/a/b.ts", 1), ("src/**", "lib/src.ts", 0), ("*.ts", "a/b.ts", 1), ("*.ts", "a/b.tsx", 0), ("src/*.ts", "src/a/b.ts", 0), ("src", "src/a.ts", 1), ("a/**/b.ts", "a/b.ts", 1)):
            self.assertEqual(bool(watch.ready([("x", glob, "")])[0][1].search(name)), bool(fits), (glob, name))


class Proof(Session):
    def setUp(self):
        super().setUp()
        self.write("test_orders.py", "def test_total():\n    assert True is not False\n")
        self.commit("Tests")

    def test_nothing_was_run(self):
        self.edit("pay.py", GOOD + "\n\npay(1)\n")
        self.assertIn("nothing was run since", self.held())

    def test_it_was_run(self):
        self.edit("pay.py", GOOD + "\n\npay(1)\n")
        self.run_("pytest -q", "1 passed")
        self.assertEqual(self.stop("All tests pass."), {})

    def test_it_was_run_and_then_changed(self):
        self.edit("pay.py", GOOD + "\n\npay(1)\n")
        self.run_("pytest -q", "1 passed")
        time.sleep(0.05)
        self.edit("pay.py", GOOD + "\n\npay(2)\n")
        self.assertIn("you say `All tests pass.`", self.held("All tests pass."))

    def test_it_failed(self):
        self.edit("pay.py", GOOD + "\n\npay(1)\n")
        self.run_("pytest -q | tail -3", "1 failed, 3 passed")
        self.assertIn("the last run after the change failed", self.held("All tests pass."))
        self.stop(again=True)
        self.edit("pay.py", GOOD + "\n\npay(3)\n")
        self.run_("pytest -q", good=False)
        self.assertEqual(self.stop("One test still fails, see above."), {})  # it says so itself

    def test_writing_a_file_about_tests_runs_none(self):
        self.edit("pay.py", GOOD + "\n\npay(1)\n")
        self.run_("cat > notes.txt <<EOF\npytest -q\nEOF\n")
        self.assertIn("nothing was run", self.held())


class Whole(Session):
    """What only the whole change shows."""

    def test_a_function_that_exists_already(self):
        self.write("lib/money.py", "def format_price(cents):\n    return f'{cents / 100:.2f}'\n")
        self.commit("Money")
        self.assertIn("there is a `format_price` already, at lib/money.py:1", self.edit("shop/cart.py", "def format_price(c):\n    return str(c / 100)\n"))

    def test_code_that_was_copied(self):
        body = "".join(f"    if order['kind'] == '{k}':\n        total = total + order['{k}'] * rate - order['less']\n        seen.append(total)\n" for k in "abcdef")
        self.write("one.py", f"def add_orders(order, rate, total, seen):\n{body}    return total\n")
        self.commit("One")
        self.edit("two.py", f"def sum_invoices(order, rate, total, seen):\n{body}    return total\n\n\nsum_invoices({{}}, 1, 2, [])\n")
        self.assertRegex(self.held(), r"two.py:1 to line \d+: it is new and \d+% the same as one.py")

    def test_something_gone_that_is_still_used(self):
        self.write("a.py", "def old_total(x):\n    return x\n\n\ndef keep(x):\n    return x\n")
        self.write("b.py", "from a import old_total\n\nprint(old_total(1))\n")
        self.commit("Both")
        self.edit("a.py", "def new_total(x):\n    return x\n\n\ndef keep(x):\n    return x\n\n\nnew_total(1)\n")
        self.assertIn("`old_total` is gone from a.py, and it's still used here", self.held())

    def test_a_caller_that_was_left_behind(self):
        self.write("a.py", "def send_mail(to):\n    return to\n")
        self.write("b.py", "from a import send_mail\n\nsend_mail('x')\n")
        self.commit("Both")
        self.edit("a.py", "def send_mail(to, subject):\n    return to, subject\n")
        self.assertIn("leaves its caller b.py:3", self.held())
        self.stop(again=True)
        self.edit("a.py", "def send_mail(to, subject='hello'):\n    return to, subject\n")
        self.assertEqual(self.stop(), {})

    def test_a_test_that_was_made_to_fit(self):
        self.write("test_orders.py", "from orders import total\n\n\ndef test_total():\n    assert total([]) == 0\n")
        self.commit("Test")
        self.edit("orders.py", "def total(items):\n    return 1\n")
        self.edit("test_orders.py", "from orders import total\n\n\ndef test_total():\n    assert total([]) == 1\n")
        self.run_("pytest", "1 passed")
        self.assertIn("1 check that was here before is changed or gone, like `assert total([]) == 0`", self.held())

    def test_a_test_that_only_follows_a_new_name(self):
        self.write("test_orders.py", "from orders import total\n\n\ndef test_total():\n    assert total([]) == 0\n")
        self.commit("Test")
        self.edit("orders.py", BEFORE.replace("total", "sum_up"))
        self.edit("test_orders.py", "from orders import sum_up\n\n\ndef test_total():\n    assert sum_up([]) == 0\n")
        self.run_("pytest", "1 passed")
        self.assertEqual(self.stop(), {})

    def test_files_and_packages_nobody_asked_for(self):
        self.write("package.json", '{"dependencies": {"react": "1"}}\n')
        self.write("cart.js", "export const a = 1;\n")
        self.commit("App")
        self.ask("make the button red")
        self.edit("package.json", '{"dependencies": {"react": "1", "lodash": "4"}}\n')
        self.edit("SUMMARY.md", "# What I did\n")
        self.edit("cart_new.js", "export const a = 2;\n")
        reason = self.held()
        for part in ("`lodash` is new, and the request doesn't name it. Nothing uses it either", "SUMMARY.md:1 a new document", "a second version beside cart.js"):
            self.assertIn(part, reason)

    def test_files_and_packages_somebody_asked_for(self):
        self.write("package.json", '{"dependencies": {"react": "1"}}\n')
        self.commit("App")
        self.ask("add lodash and write a guide for it")
        self.edit("package.json", '{"dependencies": {"react": "1", "lodash": "4"}}\n')
        self.edit("GUIDE.md", "# Guide\n")
        self.assertEqual(self.stop(), {})

    def test_what_nobody_uses(self):
        self.ask("speed it up")
        self.edit("fast.py", "import json\nimport os\n\n\ndef _warm_cache():\n    return os.getcwd()\n")
        reason = self.held()
        self.assertIn("`json` is brought in and not used", reason)
        self.assertIn("nothing uses `_warm_cache`", reason)
        self.assertNotIn("`os`", reason)

    def test_an_import_that_does_not_exist(self):
        self.edit("shop.py", "from orders import grand_total\n\nprint(grand_total([]))\n")
        self.assertIn("`grand_total`: orders.py has nothing of that name", self.held())

    def test_a_function_that_grows_and_grows(self):
        head, row = "def run_all(x):\n", "    x += {}\n"
        self.write("big.py", head + "".join(row.format(i) for i in range(60)) + "    return x\n")
        self.commit("Big")
        self.edit("big.py", head + "".join(row.format(i) for i in range(120)) + "    return x\n")
        self.assertIn("`run_all` grew from 62 to 122 lines", self.held())

    def test_the_user_hears_when_it_gets_dangerous(self):
        self.edit("billing/charge.py", "".join(f"PRICE_{i} = {i}\n" for i in range(30)))
        self.assertIn("this change touches money", self.stop()["systemMessage"])
        self.edit("billing/charge.py", "".join(f"PRICE_{i} = {i + 1}\n" for i in range(30)))
        self.assertEqual(self.stop(), {})


class ByHand(Project):
    def watch(self, *args):
        done = subprocess.run([sys.executable, str(SCRIPT), "watch", *args], capture_output=True, cwd=str(self.root), env=dict(os.environ, **ALONE))
        return done.returncode, done.stdout.decode()

    def test_the_same_look_without_hooks(self):
        self.assertEqual(self.watch(), (0, "Nothing has changed\n"))
        self.write("pay.py", BAD)
        code, said = self.watch()
        self.assertEqual(code, 1)
        self.assertIn("pay.py:4", said)
        self.commit("Pay")
        self.assertEqual(self.watch()[0], 0)
        self.assertEqual(self.watch("--old", "HEAD~1")[0], 1)
        self.assertEqual(self.watch("--old", "nowhere")[0], 2)


class Hooks(unittest.TestCase):
    def test_every_hook_is_known_and_its_program_is_there(self):
        sys.path.insert(0, str(SCRIPT.parent))
        import watch
        hooks = json.loads((ROOT / "hooks/claude.json").read_text())["hooks"]
        self.assertEqual(set(hooks), set(watch.STEPS))
        for rows in hooks.values():
            for hook in (h for row in rows for h in row["hooks"]):
                self.assertTrue((ROOT / re.search(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./]+)", hook["command"])[1]).is_file())
        self.assertEqual(json.loads((ROOT / ".claude-plugin/plugin.json").read_text())["hooks"], "./hooks/claude.json")
        self.assertFalse((ROOT / "hooks/hooks.json").exists(), "Codex would load this one, and nobody has tried it there")


if __name__ == "__main__":
    unittest.main()
