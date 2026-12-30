"""Tests of install.py. Run: python3 -m unittest discover tests"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from install import install  # noqa: E402


class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name).resolve()

    def files(self):
        return {str(p.relative_to(self.project)): p.read_bytes() for p in self.project.rglob("*") if p.is_file()}

    def test_in_and_out_leaves_the_project_as_it_was(self):
        for rules in (b"# Rules\n\nBe kind.\n", b"# No line break at the end", b"# Three of them\n\n\n", b"# From\r\nWindows\r\n", b"\xef\xbb\xbf# Mixed\r\nends\n", b"", b"\n", None):
            for host in ("agents", "claude"):
                name = {"agents": "AGENTS.md", "claude": "CLAUDE.md"}[host]
                if rules is not None:
                    (self.project / name).write_bytes(rules)
                before = self.files()
                install(self.project, host)
                once = self.files()
                install(self.project, host)
                self.assertEqual(once, self.files(), "twice is the same as once")
                self.assertGreater(len(once), len(before))
                install(self.project, host, remove=True)
                self.assertEqual(before, self.files())
                if rules is not None:
                    (self.project / name).unlink()

    def test_a_review_in_the_project_leaves_nothing_of_its_own(self):
        """Without -B, as agents call it. A __pycache__ beside the scripts would be a change that nobody has read."""
        git = lambda *args: subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.org", *args], cwd=self.project, check=True, capture_output=True, text=True).stdout  # noqa: E731
        (self.project / "a.py").write_text("a = 1\n")
        install(self.project, "agents")
        git("init", "-q", ".")
        git("add", "-A")
        git("commit", "-q", "-m", "one")
        (self.project / "a.py").write_text("a = 2\n")
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")}
        for args in (["scope"], ["prove", "same", "--run", "echo"], ["check"], ["brief", "--readers", "1"]):
            r = subprocess.run([sys.executable, "-X", "pycache_prefix=", str(self.project / ".agents/skills/watchdawg-review/scripts/watchdawg.py"), *args], cwd=self.project, env=env, capture_output=True, text=True)
            self.assertNotIn("changed since", r.stdout + r.stderr)
        self.assertEqual(git("status", "--short").split(), ["M", "a.py"])

    def test_text_around_the_block_stays(self):
        install(self.project)
        rules = self.project / "AGENTS.md"
        around = "# Before\n\n" + rules.read_text() + "\n# After\n"
        rules.write_text(around)
        install(self.project)
        self.assertEqual(rules.read_text(), around)
        install(self.project, remove=True)
        self.assertEqual(rules.read_text(), "# Before\n\n# After\n")
        rules.write_text("# No line break at the end")
        install(self.project)
        rules.write_text(rules.read_text() + "# After\n")
        install(self.project, remove=True)
        self.assertEqual(rules.read_text(), "# No line break at the end\n# After\n")  # two lines stay two lines

    def test_names_and_paths_fit_together(self):
        install(self.project)
        for skill in ("review", "check"):
            folder = self.project / ".agents/skills" / f"watchdawg-{skill}"
            text = (folder / "SKILL.md").read_text()
            self.assertIn(f"\nname: watchdawg-{skill}\n", text)
            paths = re.findall(r"\$\{CLAUDE_SKILL_DIR\}/([\w./-]+)", text) + re.findall(r"`([\w./-]*scripts/watchdawg\.py)`", text)
            self.assertGreaterEqual(len(paths), 2, skill)
            for path in paths:
                self.assertTrue((folder / path).resolve().exists(), path)
        script = self.project / ".agents/skills/watchdawg-review/scripts/watchdawg.py"
        self.assertEqual(subprocess.run([sys.executable, "-B", str(script)], capture_output=True).returncode, 0)

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "here everything can be written")
    def test_changes_nothing_when_the_rules_cannot_be_written(self):
        install(self.project)
        (self.project / ".agents/skills/watchdawg-review/SKILL.md").write_text("mine")
        (self.project / "AGENTS.md").chmod(0o444)
        with self.assertRaises(ValueError):
            install(self.project, remove=True)
        self.assertEqual((self.project / ".agents/skills/watchdawg-review/SKILL.md").read_text(), "mine")
        install(self.project)  # nothing new for the rules, so the skills are brought up to date
        self.assertNotEqual((self.project / ".agents/skills/watchdawg-review/SKILL.md").read_text(), "mine")

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "here everything can be written")
    def test_is_all_there_or_not_at_all(self):
        (self.project / ".agents/skills").mkdir(parents=True)
        self.project.chmod(0o555)  # the skills could be written, the rules couldn't
        self.addCleanup(self.project.chmod, 0o755)
        with self.assertRaises(ValueError):
            install(self.project)
        self.assertEqual(self.files(), {})
        self.project.chmod(0o755)
        install(self.project)
        before = self.files()
        (self.project / ".agents/skills").chmod(0o555)  # and the other way round
        with self.assertRaises(ValueError):
            install(self.project, remove=True)
        self.assertEqual(self.files(), before)
        (self.project / ".agents/skills").chmod(0o755)
        install(self.project, remove=True)
        self.assertEqual(self.files(), {})
        self.project.chmod(0o555)
        install(self.project, remove=True)  # there is nothing to do

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "here everything can be written")
    def test_looks_at_every_folder_before_it_takes_anything_away(self):
        install(self.project)
        before = self.files()
        for folder in (self.project / ".agents/skills/watchdawg-review/scripts", self.project):  # AGENTS.md holds nothing but our block, so it would have to go
            folder.chmod(0o555)
            self.addCleanup(folder.chmod, 0o755)
            with self.assertRaises(ValueError):
                install(self.project, remove=True)
            folder.chmod(0o755)
            self.assertEqual(self.files(), before)

    def test_a_sentence_may_speak_of_the_markers(self):
        rules = "# Rules\nWhat stands between `<!-- watchdawg:start -->` and `<!-- watchdawg:end -->` is not yours.\n"
        (self.project / "AGENTS.md").write_text(rules)
        install(self.project)
        self.assertIn(rules, (self.project / "AGENTS.md").read_text())
        install(self.project)
        self.assertEqual((self.project / "AGENTS.md").read_text().count("read `.agents/skills/watchdawg-review/SKILL.md`"), 1)
        install(self.project, remove=True)
        self.assertEqual((self.project / "AGENTS.md").read_text(), rules)

    def test_refuses_links_and_damaged_markers(self):
        (self.project / "AGENTS.md").write_text("<!-- watchdawg:start -->\nhalf\n")
        with self.assertRaises(ValueError):
            install(self.project)
        (self.project / "AGENTS.md").unlink()
        elsewhere = self.project / "elsewhere"
        elsewhere.mkdir()
        (self.project / ".agents").symlink_to(elsewhere)
        with self.assertRaises(ValueError):
            install(self.project)
        self.assertEqual(list(elsewhere.iterdir()), [])
        (self.project / ".agents").unlink()
        install(self.project)
        before = self.files()
        shutil.rmtree(str(self.project / ".agents/skills/watchdawg-improve"))
        (self.project / ".agents/skills/watchdawg-improve").symlink_to(elsewhere)  # the second of two: nothing may have happened by then
        (self.project / ".agents/skills/watchdawg-review/SKILL.md").write_text("mine")
        with self.assertRaises(ValueError):
            install(self.project)
        self.assertEqual((self.project / ".agents/skills/watchdawg-review/SKILL.md").read_text(), "mine")
        self.assertEqual(before["AGENTS.md"], self.files()["AGENTS.md"])


if __name__ == "__main__":
    unittest.main()
