#!/usr/bin/env python3
"""Put Watchdawg into one project, for agents that have no plugins. Python 3.9 or later, no packages, no network.

  install.py PROJECT                 skills into .agents/skills/, and nine lines into AGENTS.md
  install.py PROJECT --for claude    skills into .claude/skills/, and nine lines into CLAUDE.md
  install.py PROJECT --remove        take exactly that out again

Doing it again brings these folders to the version you have here. Whatever you changed inside of them is gone then.
Claude Code and Codex users: the plugin is the easier way, see README.md.
"""

import argparse
import os
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILLS = ("review", "improve", "prove", "check", "watch", "plan", "build")
PLACES = {"agents": (".agents/skills", "AGENTS.md"), "claude": (".claude/skills", "CLAUDE.md")}
START, END = "<!-- watchdawg:start -->", "<!-- watchdawg:end -->"
OURS = rf"^{re.escape(START)}[ \t]*\r?\n.*?^{re.escape(END)}(?=[ \t]*\r?$)"  # each on a line of its own: a sentence may speak of them
BLOCK = """{start}
Before you write or change code: read `{place}/watchdawg-watch/SKILL.md` and follow it.
Before you build something bigger, or when you are asked for a plan: read `{place}/watchdawg-plan/SKILL.md` and follow it.
When you are asked to build something from start to finish, or to repair until it's clean: read `{place}/watchdawg-build/SKILL.md` and follow it.
When you are asked to review a change, or whether something is safe to merge: read `{place}/watchdawg-review/SKILL.md` and follow it.
When you are asked to clean up, simplify or refactor code, or to make the codebase better: read `{place}/watchdawg-improve/SKILL.md` and follow it.
When it has to be shown that something still works as before, or that the tests would notice a fault: read `{place}/watchdawg-prove/SKILL.md` and follow it.
When you are asked whether documents or a report are still true: read `{place}/watchdawg-check/SKILL.md` and follow it.
{end}"""


def with_block(text, block, there):
    """The block goes to the end, or stays where it is. One line break before it (if the file was there) and one behind it belong to it, so that it can be taken out without a trace."""
    line = "\r\n" if "\r\n" in text else "\n"
    if block:
        block = block.replace("\n", line)
        if re.search(OURS, text, re.S | re.M):
            return re.sub(OURS, lambda _: block, text, flags=re.S | re.M)
        return text + (line if there else "") + block + line
    before, _, after = re.sub(rf"(\r?\n)?{OURS}[ \t]*(\r?\n)?", "\0", text, flags=re.S | re.M).partition("\0")
    return before + (line if before and after and not before.endswith("\n") else "") + after  # what somebody wrote behind it keeps its own line


def install(project, host="agents", remove=False):
    project = Path(project).resolve()
    place, name = PLACES[host]
    rules = project / name
    targets = {skill: project / place / f"watchdawg-{skill}" for skill in SKILLS}
    # first look at everything, then write
    if not project.is_dir():
        raise ValueError(f"there is no folder {project}")
    for path in (rules, project / Path(place).parts[0], project / place, *targets.values()):
        if path.is_symlink():
            raise ValueError(f"{path} is a link to another place. Nothing was changed")
        if path != rules and path.exists() and not path.is_dir():
            raise ValueError(f"{path} is not a folder. Nothing was changed")
    before = rules.read_bytes().decode("utf-8") if rules.exists() else ""
    marks = [x.strip() for x in before.split("\n") if x.strip() in (START, END)]
    if marks not in ([], [START, END]):
        raise ValueError(f"the Watchdawg markers in {name} are damaged. Nothing was changed; repair or remove them by hand")
    after = with_block(before, "" if remove else BLOCK.format(start=START, end=END, place=place), rules.exists())
    gone = not after and before.startswith(START)  # there is nothing in it but our block, so it goes. A file that was there before stays, be it empty
    touched = [rules] * rules.exists() + [project] * (gone or not rules.exists()) if after != before else []
    if not remove or any(target.exists() for target in targets.values()):
        touched += [p for p in (project / place, *targets.values(), *(x for t in targets.values() for x in t.rglob("*") if x.is_dir())) if p.exists()] or [p for p in ((project / place).parent, project) if p.exists()][:1]
    for path in touched:
        if not os.access(str(path), os.W_OK):
            raise ValueError(f"{path} can't be written. Nothing was changed")
    for skill, target in targets.items():
        if target.exists():
            shutil.rmtree(str(target))
        if not remove:
            shutil.copytree(str(HERE / "skills" / skill), str(target), ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
            file = target / "SKILL.md"
            text = file.read_text("utf-8").replace(f"\nname: {skill}\n", f"\nname: watchdawg-{skill}\n", 1).replace("../review/", "../watchdawg-review/")
            file.write_text(text, "utf-8")
    if after != before:
        if gone:
            rules.unlink()
        else:
            rules.write_bytes(after.encode("utf-8"))
    for folder in (project / place, (project / place).parent):
        if remove and folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    return place, name


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project")
    parser.add_argument("--for", dest="host", choices=PLACES, default="agents")
    parser.add_argument("--remove", action="store_true")
    args = parser.parse_args()
    try:
        place, name = install(args.project, args.host, args.remove)
    except (ValueError, OSError) as problem:
        sys.exit(f"install.py: {problem}")
    print(f"Watchdawg is out of {place}/ and {name}." if args.remove else f"Watchdawg is in {place}/, and {name} says when to use it. Ask your agent: \"Make this codebase better.\"")


if __name__ == "__main__":
    main()
