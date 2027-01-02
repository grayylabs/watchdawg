"""Things that have to agree with each other. Run: python3 -m unittest discover tests"""

import importlib.util
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEXTS = [x for x in ROOT.rglob("*.md") if ".watchdawg" not in x.parts]  # the books of a review quote whatever it reads


def front(path):
    return dict(re.findall(r"(?m)^([\w-]+): (.*)$", path.read_text("utf-8").split("---")[1]))


class Package(unittest.TestCase):
    def test_all_manifests_say_the_same(self):
        plugins = [json.loads((ROOT / p).read_text()) for p in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json", ".cursor-plugin/plugin.json")]
        for key in ("name", "version", "description", "license"):
            self.assertEqual(len({p[key] for p in plugins}), 1, key)
        self.assertIn(f"## {plugins[0]['version']}", (ROOT / "CHANGELOG.md").read_text())
        for market in (".claude-plugin/marketplace.json", ".agents/plugins/marketplace.json"):
            self.assertEqual([p["name"] for p in json.loads((ROOT / market).read_text())["plugins"]], [plugins[0]["name"]])

    def test_skills_keep_to_the_standard(self):
        skills = sorted((ROOT / "skills").glob("*/SKILL.md"))
        self.assertEqual([p.parent.name for p in skills], ["build", "check", "improve", "plan", "prove", "review", "watch"])
        for skill in skills:
            head = front(skill)
            self.assertEqual(head["name"], skill.parent.name)
            self.assertLessEqual(len(head["description"]), 1024)
            self.assertLess(len(skill.read_text("utf-8").split("\n")), 500)

    def test_agents_that_only_read_have_no_other_tools(self):
        self.assertEqual(front(ROOT / "agents/reader.md")["tools"], "Read, Grep, Glob")

    def test_every_file_a_text_points_to_exists(self):
        for text in TEXTS:
            for link in re.findall(r"\]\((?!https?://|#|mailto:)([^)#\s]+)", text.read_text("utf-8")):
                self.assertTrue((text.parent / link).exists(), f"{text.name} points to {link}")
        for skill in ("review", "check", "improve", "prove", "watch", "plan", "build"):
            body = (ROOT / "skills" / skill / "SKILL.md").read_text("utf-8")
            for path in re.findall(r"\$\{CLAUDE_SKILL_DIR\}(/[\w./-]+)", body):
                self.assertTrue((ROOT / "skills" / skill / path.lstrip("/")).resolve().exists(), path)

    def test_the_pictures_are_up_to_date_and_nothing_sticks_out(self):
        spec = importlib.util.spec_from_file_location("draw", ROOT / "assets/draw.py")
        draw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(draw)
        for name, look in draw.LOOKS.items():
            for picture, drawn in draw.PICTURES.items():
                self.assertEqual((ROOT / f"assets/{picture}-{name}.svg").read_text("utf-8"), drawn(look), "run python3 assets/draw.py")
        for card, drawn in draw.CARDS.items():
            self.assertEqual((ROOT / f"assets/{card}.svg").read_text("utf-8"), drawn(), "run python3 assets/draw.py")
        for _, words, _, checks in draw.STEPS:
            for line in words + checks:
                self.assertLessEqual(len(line), 27, line)

    def test_nothing_is_left_to_fill_in(self):
        for text in [*TEXTS, *ROOT.glob("*-plugin/*.json"), *ROOT.glob(".*-plugin/*.json"), ROOT / ".agents/plugins/marketplace.json"]:
            self.assertNotRegex(text.read_text("utf-8"), r"\{\{[A-Z]+\}\}|\bOWNER/", text.name)

    def test_the_script_knows_every_lens(self):
        script = (ROOT / "skills/review/scripts/watchdawg.py").read_text("utf-8")
        for lens in (ROOT / "skills/review/references").glob("*.md"):
            self.assertIn(f'"{lens.stem}"', script)


if __name__ == "__main__":
    unittest.main()
