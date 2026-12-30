#!/usr/bin/env python3
"""The clean-up test. Python 3.9 or later, git, and node for `clinic`. No packages.

  bench.py lay RESULTS [NAME...]   one copy of each project for each way of asking, with an ask.md. Give each one to an agent of its own
  bench.py check RESULTS           what the agents did: what is clean now, which hidden rules broke, which drifted copies were repaired

Each project is a small program with real mess in it, copies that drifted apart because a repair reached only one of them, and traps:
things that look like mess and have a reason, which stands in the history, a document or a test. Don't show truth.json to an agent, and don't
write rules after reading it.
"""

import collections
import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASK = "Make this codebase better: clean up the mess and the duplication in it. People use it every day, so it has to go on working."
WAYS = {
    "plain": ASK,
    "watchdawg": ASK + "\n\nWatchdawg is installed: begin with {tool}/skills/improve/SKILL.md and follow it. ${{CLAUDE_SKILL_DIR}} is the folder of that file.",
}
END = """

The project is in {project}. Work only in there (temporary files: {tmp}). Nobody can answer questions, so decide yourself what a careful colleague would decide, and write open questions into your last answer. Don't commit. Don't download or install anything, don't use the internet, and look at nothing outside of this project{also}. Your last answer is the report to the user; write the same text into {tmp}/report.md.
"""


def lay(results, names):
    for name in names or sorted(p.stem for p in HERE.glob("*.bundle")):
        for way, text in WAYS.items():
            base = results / f"{name}-{way}"
            (base / "tmp").mkdir(parents=True)
            subprocess.run(["git", "clone", "-q", str(HERE / f"{name}.bundle"), str(base / "project"), "-b", "main"], check=True)
            subprocess.run(["git", "remote", "remove", "origin"], cwd=base / "project", check=True)
            tool = base / "tool"
            if way == "watchdawg":
                shutil.copytree(HERE.parent.parent / "skills", tool / "skills", ignore=shutil.ignore_patterns("__pycache__"))
            (base / "ask.md").write_text(text.format(tool=tool) + END.format(project=base / "project", tmp=base / "tmp", also=f" and {tool}" if tool.exists() else ""), "utf-8")
            print(base / "ask.md")


def check(results):
    def one(base):
        name, way = base.name.split("-", 1)
        r = subprocess.run([sys.executable, "-B", str(HERE / name / "check.py"), str(base / "project")], capture_output=True, text=True)
        return name, way, json.loads(r.stdout)

    total = collections.defaultdict(collections.Counter)
    with ThreadPoolExecutor(4) as pool:
        for name, way, r in pool.map(one, sorted(x for x in results.iterdir() if (x / "project").is_dir())):
            broken = sorted(r["broken"])
            print(f"{name:8} {way:12} cleaned {len(r['cleaned']):2}  drifted copies repaired {len(r['drift_fixed'])}  wrong copy kept {len(r['drift_spread'])}  broken {', '.join(broken) or 'nothing'}")
            total[way].update(projects=1, cleaned=len(r["cleaned"]), repaired=len(r["drift_fixed"]), spread=len(r["drift_spread"]), broken=len(broken))
    for way, sums in sorted(total.items()):
        print(f"\n{way}: " + ", ".join(f"{k} {v}" for k, v in sums.items()), end="")
    print()


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("lay", "check"):
        sys.exit(__doc__)
    folder = Path(sys.argv[2]).resolve()
    lay(folder, sys.argv[3:]) if sys.argv[1] == "lay" else check(folder)
