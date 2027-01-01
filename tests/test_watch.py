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
        self.level, self.start = "on", str(self.root)

    def hook(self, name, **more):
        event = dict({"session_id": "s1", "cwd": str(self.root), "hook_event_name": name}, **more)
        env = dict(os.environ, **ALONE, TMPDIR=str(self.temp), TEMP=str(self.temp), TMP=str(self.temp), CLAUDE_PLUGIN_OPTION_WATCH=self.level, CLAUDE_PROJECT_DIR=self.start, WATCHDAWG_DEBUG="1")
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
        self.hook("SessionEnd")  # until then the row above the prompt compares with how the session began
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
        self.assertIn("no git isn't under git", self.hook("Stop", cwd=str(outside))["systemMessage"])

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


class NoGit(Session):
    def edit_in(self, folder, name):
        given = {"file_path": str(folder / name), "content": BAD}
        self.hook("PreToolUse", tool_name="Write", tool_input=given, cwd=str(self.plain))
        (folder / name).write_text(BAD)
        self.hook("PostToolUse", tool_name="Write", tool_input=given, tool_response={}, cwd=str(self.plain))

    def setUp(self):
        super().setUp()
        self.plain = Path(self.tmp.name) / "plain"
        self.plain.mkdir()

    def test_the_user_hears_once_that_nothing_is_checked(self):
        self.edit_in(self.plain, "pay.py")
        self.assertIn("plain isn't under git", self.stop()["systemMessage"])
        self.edit_in(self.plain, "back.py")
        self.assertEqual(self.stop(), {})

    def test_notes_elsewhere_and_texts_are_no_reason(self):
        self.edit_in(self.temp, "try.py")  # an agent tries things out in a temporary folder
        self.edit_in(self.plain, "notes.md")
        self.assertEqual(self.stop(), {})

    def test_off_is_silent(self):
        self.level = "off"
        self.edit_in(self.plain, "pay.py")
        self.assertEqual(self.stop(), {})

    def test_old_code_is_not_taken_for_new_when_the_beginning_was_missed(self):
        self.write_plain("old.py")
        self.hook("PostToolUse", tool_name="Bash", tool_input={"command": "ls"}, tool_response={"stdout": ""}, cwd=str(self.plain))
        self.assertEqual(self.stop(), {})

    def test_off_in_the_folder_is_silent_too(self):
        (self.plain / ".watchdawg").mkdir()
        (self.plain / ".watchdawg/RULES.md").write_text("Watch: off\n")
        self.edit_in(self.plain, "pay.py")
        self.assertEqual(self.stop(), {})

    def test_a_folder_that_got_its_git_on_the_way(self):
        self.edit_in(self.plain, "pay.py")
        subprocess.run(["git", "init", "-q"], cwd=self.plain, check=True)
        self.assertEqual(self.stop(), {})

    def command_in(self, folder, command, act):
        given = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(folder)}
        self.hook("PreToolUse", **given)
        act()
        self.hook("PostToolUse", tool_response={"stdout": ""}, **given)

    def test_code_that_a_command_wrote(self):
        self.write_plain("old.py")
        os.utime(self.plain / "old.py", (1, 1))
        self.command_in(self.plain, "ls old.py", lambda: None)
        self.command_in(self.plain, "echo hi > notes.txt", lambda: (self.plain / "notes.txt").write_text("hi"))
        self.assertEqual(self.stop(), {})
        (self.plain / "src").mkdir()
        self.command_in(self.plain, "cat >src/pay.py <<'EOF'\nit's\nEOF", lambda: self.write_plain("src/pay.py"))
        self.assertIn("plain isn't under git", self.stop()["systemMessage"])

    def write_plain(self, name):
        (self.plain / name).write_text(BAD)


class Whole(Session):
    """What only the whole change shows."""

    def test_a_function_that_exists_already(self):
        self.write("lib/money.py", "def format_price(cents):\n    return f'{cents / 100:.2f}'\n")
        self.commit("Money")
        self.assertIn("there is a `format_price` already, at lib/money.py:1", self.edit("shop/cart.py", "def format_price(c):\n    return str(c / 100)\n"))

    def test_a_function_that_an_installed_package_has(self):
        own = "export function debounce(f, ms) {\n  let t;\n  return () => {\n    clearTimeout(t);\n    t = setTimeout(f, ms);\n  };\n}\n"
        self.assertNotIn("comes with", self.edit("a.ts", own))
        self.write("package.json", '{"dependencies": {"lodash": "^4.17.21"}}')
        self.commit("Packages")
        os.remove(str(self.root / "a.ts"))
        self.assertIn("`debounce` comes with `lodash`, which this project has", self.edit("b.ts", own))
        self.write("site/package.json", '{"dependencies": {"react": "1"}}')
        self.assertNotIn("comes with", self.edit("site/b.ts", own))  # that folder has packages of its own
        self.assertNotIn("comes with", self.edit("c.ts", "import _ from 'lodash';\n\n" + own))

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
        self.assertIn("b.py:3 `send_mail` in a.py needs more values", self.held())
        self.stop(again=True)
        self.edit("a.py", "def send_mail(to, subject='hello'):\n    return to, subject\n")
        self.assertEqual(self.stop(), {})

    def test_a_test_that_was_made_to_fit(self):
        self.write("test_orders.py", "from orders import total\n\n\ndef test_total():\n    assert total([]) == 0\n")
        self.commit("Test")
        self.edit("orders.py", "def total(items):\n    return 1\n")
        self.edit("test_orders.py", "from orders import total\n\n\ndef test_total():\n    assert total([]) == 1\n")
        self.run_("pytest", "1 passed")
        self.assertIn("the same question has another answer now: `assert total([]) == 0` was here before", self.held())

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
        import hosts
        for name, root in (("claude", "CLAUDE"), ("codex", ""), ("cursor", "CURSOR")):
            hooks = json.loads((ROOT / f"hooks/{name}.json").read_text())["hooks"]
            self.assertEqual({hosts.EVENTS.get(x, x) for x in hooks}, set(watch.STEPS) - {"Row", "Hide"} - ({"PostToolUseFailure"} if name == "codex" else set()))
            for hook in (h for rows in hooks.values() for row in rows for h in row.get("hooks", [row])):
                self.assertTrue((ROOT / re.search(rf"\$\{{{root}_?PLUGIN_ROOT\}}/([\w./]+)", hook["command"])[1]).is_file())
            self.assertEqual(json.loads((ROOT / f".{name}-plugin/plugin.json").read_text())["hooks"], ["./hooks/claude.json", "./hooks/claude-row.json"] if name == "claude" else f"./hooks/{name}.json")
        self.assertFalse((ROOT / "hooks/hooks.json").exists(), "Codex and Cursor would load this one on top of their own")

    @unittest.skipIf(os.name == "nt", "it's a line for sh")
    def test_without_python_every_answer_is_a_yes(self):
        for name, wanted in (("preToolUse", {"permission": "allow"}), ("beforeSubmitPrompt", {"continue": True}), ("stop", None)):
            line = json.loads((ROOT / "hooks/cursor.json").read_text())["hooks"][name][0]["command"]
            done = subprocess.run(["/bin/sh", "-c", line], capture_output=True, env={"PATH": "/nowhere"})
            self.assertEqual((done.returncode, json.loads(done.stdout or b"null")), (0, wanted))


class Outputs(Session):
    def look(self, *args):
        done = subprocess.run([sys.executable, "-B", str(SCRIPT), "watch", *args], capture_output=True, cwd=str(self.root), text=True, encoding="utf-8")
        return done.returncode, done.stdout

    def test_notes_for_github(self):
        self.write("pay.py", BAD)
        code, said = self.look("--github")
        self.assertEqual(code, 1)
        self.assertIn("::error file=pay.py,line=4,title=Watchdawg%3A swallowed::", said)

    def test_json(self):
        self.write("pay.py", BAD)
        code, said = self.look("--json")
        self.assertEqual((code, json.loads(said)[0]["name"], json.loads(said)[0]["heavy"]), (1, "pay.py", True))
        self.assertEqual(self.look("--json", "--old", "HEAD")[0], 1)

    def test_what_others_did_on_the_main_branch_is_not_ours(self):
        git = lambda *a: subprocess.run(["git", "-C", str(self.root), "-c", "user.name=x", "-c", "user.email=x@example.com", *a], check=True, capture_output=True)  # noqa: E731
        git("branch", "-M", "main")
        git("checkout", "-q", "-b", "mine")
        self.write("fine.py", "x = 1\n")
        self.commit("Mine")
        git("checkout", "-q", "main")
        self.write("orders.py", BAD)
        self.commit("Theirs")
        git("checkout", "-q", "mine")
        self.assertEqual(self.look("--old", "main"), (0, self.look("--old", "main")[1]))
        self.assertIn("1 changed file", self.look("--old", "main")[1])

    def test_the_request_says_what_was_wanted(self):
        self.write("NOTES.md", "a\n")
        self.assertIn("doesn't mention", self.look("--request", "add a filter")[1])
        self.assertNotIn("doesn't mention", self.look("--request", "write notes")[1])

    @unittest.skipIf(os.name == "nt", "GitHub runs it in bash")
    def test_the_action(self):
        rows = (ROOT / "action.yml").read_text("utf-8").split("run: |\n")[1]
        script = "\n".join(x[8:] for x in rows.split("\n"))
        git = lambda *a, at=self.root: subprocess.run(["git", "-C", str(at), "-c", "user.name=x", "-c", "user.email=x@example.com", *a], check=True, capture_output=True)  # noqa: E731
        git("branch", "-M", "main")
        away = Path(self.tmp.name) / "clone"
        git("clone", "-q", str(self.root), str(away))
        git("checkout", "-q", "-b", "mine", at=away)
        (away / "pay.py").write_text(BAD, "utf-8")
        git("add", "-A", at=away)
        git("commit", "-q", "-m", "Pay", at=away)
        run = lambda **env: subprocess.run(["bash", "-e", "-o", "pipefail", "-c", script], cwd=str(away), capture_output=True, text=True, env=dict(os.environ, HERE=str(ROOT), **env))  # noqa: E731
        self.assertEqual(run(BASE="main", STRICT="true").returncode, 1)
        soft = run(BASE="main", STRICT="false")
        self.assertEqual((soft.returncode, "::error file=pay.py,line=4" in soft.stdout), (0, True))
        self.assertEqual(run(BASE="", STRICT="true").returncode, 0)


class Commands(Session):
    def before(self, command, **more):
        return self.hook("PreToolUse", tool_name="Bash", tool_input={"command": command}, **more).get("hookSpecificOutput", {}).get("permissionDecisionReason", "")

    def test_work_of_the_user_is_not_thrown_away_unasked(self):
        self.write("orders.py", "mine = 1\n")
        self.write("notes.txt", "mine\n")
        self.ask("tidy up")
        for command in ("git reset --hard", "git checkout -- .", "git checkout orders.py", "cd . && git restore orders.py", "git clean -fd", "git stash; git reset --hard HEAD"):
            self.assertIn("never committed", self.before(command), command)
        for command in ("git reset --soft HEAD", "git checkout -b new", "git clean -nd", "git restore --staged orders.py", "echo 'git reset --hard'", "git status"):
            self.assertEqual(self.before(command), "", command)

    def test_what_the_agent_wrote_itself_may_go(self):
        self.ask("try something")
        self.edit("orders.py", "x = 1\n")
        self.edit("new.py", "x = 1\n")
        self.assertEqual(self.before("git checkout -- . && git clean -fd"), "")

    def test_going_around_the_hooks_of_the_project(self):
        self.ask("commit this")
        self.assertEqual(self.before("git commit --no-verify -m x"), "")  # there are none
        self.write(".pre-commit-config.yaml", "repos: []\n")
        for command in ("git commit --no-verify -m x", "git commit -nm x", "HUSKY=0 git commit -m x", "git -c core.hooksPath=/dev/null commit -m x", "git push --no-verify"):
            self.assertIn("goes around the checks", self.before(command), command)
        for command in ("git commit -m 'never use --no-verify'", "git commit -m n", "cat <<EOF\ngit commit --no-verify\nEOF"):
            self.assertEqual(self.before(command), "", command)

    def test_whoever_asked_for_it_is_not_asked(self):
        self.write(".pre-commit-config.yaml", "repos: []\n")
        self.ask("commit it with --no-verify please")
        self.assertEqual(self.before("git commit --no-verify -m x"), "")

    def test_commands_that_nobody_can_take_back(self):
        self.ask("clean up")
        for command in ("rm -rf ~", "rm -rf /", "sudo rm -fr $HOME/", "rm -r -f ~/*", "rm -rf .git", "git push --force origin main", "git push -f origin HEAD:main", "git push origin +main",
                        "echo hi # note \\\ngit push --force origin main", "if true; then git push --force origin main; fi", "{ git push --force origin main; }", "for x in a; do rm -rf ~; done", "cat > a <<EOF && git push --force origin main\nx\nEOF",
                        "cat > a <<EOF\n" + "x\n" * 15000 + "EOF\ngit push --force origin main", "cat <<A <<B\n1\nA\n2\nB\ngit push --force origin main", "git push \\\n --force origin main"):
            self.assertTrue(self.before(command), command)
        for command in ("rm -rf node_modules", "rm -rf ~/project/dist", "rm notes.txt", "git push origin main", "git push --force-with-lease origin main", "git push --force origin my-branch",
                        "cat > a.md <<\\EOF\ngit push --force origin main\nEOF", "cat <<A <<B\n1\nA\ngit push --force origin main\nB\nls", "echo hi # git push --force origin main", "cat <<x\n" * 9000):
            self.assertEqual(self.before(command), "", command)

    def test_a_package_with_almost_the_right_name(self):
        self.ask("add a helper")
        for command in ("npm install lodahs", "npm i -D expresss@4", "pip install reqeusts", "python3 x.py; pip install 'beautifulsoup==4'", "uv add djnago"):
            self.assertIn("is almost", self.before(command), command)
        for command in ("npm install lodash", "npm ci", "pip install -r requirements.txt", "pip install -e .", "npm i @types/node", "pip install Pillow python_dateutil", "npm install preact"):
            self.assertEqual(self.before(command), "", command)

    def test_the_questions_can_be_turned_off(self):
        self.write(".watchdawg/RULES.md", "Ask: off\n")
        self.ask("clean up")
        self.assertEqual(self.before("rm -rf .git"), "")

    def test_the_third_failure_in_a_row(self):
        self.ask("repair it")
        said = []
        for i in range(4):
            self.edit("orders.py", f"x = {i}\n")
            said.append(self.hook("PostToolUse", tool_name="Bash", tool_input={"command": "pytest -q"}, tool_response={"stdout": "1 failed"}))
        self.assertEqual([bool(x) for x in said], [False, False, True, False])
        self.assertIn("failed 3 times", str(said[2]))

    def test_running_it_again_without_an_edit_is_no_attempt(self):
        self.ask("repair it")
        self.edit("orders.py", "x = 1\n")
        for _ in range(4):
            self.assertEqual(self.hook("PostToolUse", tool_name="Bash", tool_input={"command": "pytest -q"}, tool_response={"stdout": "1 failed"}), {})

    def test_a_correction_may_become_a_rule(self):
        self.hook("SessionStart")
        self.assertEqual(self.hook("UserPromptSubmit", prompt="add a filter"), {})
        self.assertIn("RULES.md", str(self.hook("UserPromptSubmit", prompt="No, we never use floats here")))
        self.assertEqual(self.hook("UserPromptSubmit", prompt="No, I told you so"), {})

    def test_when_it_breaks_the_user_hears_of_it_once(self):
        env = dict(os.environ, **ALONE, TMPDIR=str(self.temp), TEMP=str(self.temp), TMP=str(self.temp))
        env.pop("WATCHDAWG_DEBUG", None)
        said = [subprocess.run([sys.executable, "-B", str(HOOK)], input=json.dumps({"session_id": "s", "hook_event_name": "UserPromptSubmit", "prompt": ["no", "text"]}).encode(), capture_output=True, env=env) for _ in range(2)]
        self.assertIn("stumbled", json.loads(said[0].stdout)["systemMessage"])
        self.assertEqual([(x.returncode, bool(x.stdout)) for x in said], [(0, True), (0, False)])


class Others(Session):
    """The same work as Codex and Cursor report it."""

    def test_codex(self):
        self.hook("UserPromptSubmit", turn_id="t", prompt="let people pay")
        patch = {"command": "*** Begin Patch\n*** Add File: pay.py\n+...\n*** Add File: other.py\n+x\n*** End Patch"}
        self.hook("PreToolUse", turn_id="t", tool_name="apply_patch", tool_input=patch)
        self.write("pay.py", BAD)
        self.write("other.py", BAD.replace("pay", "refund"))
        said = str(self.hook("PostToolUse", turn_id="t", tool_name="apply_patch", tool_input=patch, tool_response="Done"))
        self.assertIn("pay.py:4", said)
        self.assertIn("other.py:4", said)
        self.assertEqual(self.hook("Stop", turn_id="t", stop_hook_active=False, last_assistant_message="Done.")["decision"], "block")
        self.assertIn("systemMessage", self.hook("Stop", turn_id="t", stop_hook_active=True, last_assistant_message="Done."))

    def test_codex_can_not_ask_so_the_second_time_after_an_answer_it_goes_through(self):
        self.hook("UserPromptSubmit", turn_id="t", prompt="clean up")
        ask = lambda: self.hook("PreToolUse", turn_id="t", tool_name="Bash", tool_input={"command": "rm -rf .git"}).get("hookSpecificOutput", {})  # noqa: E731
        self.assertEqual(ask()["permissionDecision"], "deny")
        self.assertEqual(ask()["permissionDecision"], "deny")
        self.hook("UserPromptSubmit", turn_id="u", prompt="yes, go ahead")
        self.assertEqual(ask(), {})

    def cursor(self, name, **more):
        env = dict(os.environ, **ALONE, TMPDIR=str(self.temp), TEMP=str(self.temp), TMP=str(self.temp), WATCHDAWG_DEBUG="1")
        event = dict({"conversation_id": "c", "hook_event_name": name, "cursor_version": "3", "workspace_roots": [str(self.root)]}, **more)
        done = subprocess.run([sys.executable, "-B", str(HOOK)], input=json.dumps(event).encode(), capture_output=True, env=env, cwd=str(ROOT))
        self.assertEqual(done.returncode, 0, done.stderr.decode())
        return json.loads(done.stdout) if done.stdout.strip() else {}

    def test_cursor(self):
        self.assertIn("Read first", self.cursor("sessionStart")["additional_context"])
        self.assertEqual(self.cursor("beforeSubmitPrompt", prompt="let people pay"), {"continue": True})
        given = {"file_path": str(self.root / "pay.py"), "content": BAD}
        self.assertEqual(self.cursor("preToolUse", tool_name="Write", tool_input=given), {"permission": "allow"})
        self.write("pay.py", BAD)
        self.assertIn("pay.py:4", self.cursor("postToolUse", tool_name="Write", tool_input=given, tool_output="{}")["additional_context"])
        self.assertEqual(self.cursor("preToolUse", tool_name="Shell", tool_input={"command": "rm -rf .git", "working_directory": str(self.root)})["permission"], "deny")
        self.assertEqual(self.cursor("stop", status="aborted", loop_count=0), {})
        said = self.cursor("stop", status="completed", loop_count=3)["followup_message"]  # it counts over the whole conversation
        self.assertIn("pay.py:4", said)
        self.assertEqual(self.cursor("beforeSubmitPrompt", prompt=said), {"continue": True})
        self.assertEqual(self.cursor("stop", status="completed", loop_count=4), {})

    def test_a_failed_command_in_cursor(self):
        self.cursor("beforeSubmitPrompt", prompt="repair it")
        for i in range(3):
            given = {"file_path": str(self.root / "orders.py"), "content": ""}
            self.cursor("preToolUse", tool_name="Write", tool_input=given)
            self.write("orders.py", f"x = {i}\n")
            self.cursor("postToolUse", tool_name="Write", tool_input=given, tool_output="{}")
            said = self.cursor("postToolUse", tool_name="Shell", tool_input={"command": "npm test"}, tool_output=json.dumps({"exitCode": 1, "stdout": "no"}))
        self.assertIn("failed 3 times", said["additional_context"])


if __name__ == "__main__":
    unittest.main()
