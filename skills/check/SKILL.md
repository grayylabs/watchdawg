---
name: check
description: Holds what is written about a codebase against the codebase. Finds files, lines, quotes, names, scripts and packages that aren't there, in AGENTS.md, a README, an answer or a report, and shows whether "all tests pass" was ever run on the code as it is now. Use when asked whether documents are up to date, or whether a report or an answer can be trusted.
argument-hint: "[file, or nothing for the project's own documents and changes]"
license: MIT
---

# Watchdawg: is that so?

Text about code goes stale, and an agent that hasn't looked writes as smoothly as one that has. A program finds the part that can be looked up. It uses no model, and `check` runs nothing of the project.

`watchdawg` stands for `python3 "${CLAUDE_SKILL_DIR}/../review/scripts/watchdawg.py"`, called from inside the project. (If that isn't filled in: it is `../review/scripts/watchdawg.py`, seen from the folder of this file. If `python3` doesn't start, as on many Windows computers, take `python`.)

## Documents, and what changed code brings in

`watchdawg check` without anything else looks at the instruction files and READMEs of the project, and at the imports in the changed files: files that don't exist, names that a file doesn't have, packages that nobody declared. (`--all` for the imports of every file.) An `AGENTS.md` that is out of date tells every agent something false, each time.

Look at each point yourself, then correct the document, or the code if the document is right. Then read the sentences around it: the program sees a wrong path, not a wrong explanation.

## An answer or a report

Write it to a file, each statement about the code with `file:line` and a few words from that line in backticks, like `src/pay.ts:41` `if (tries > 2)`. Then `watchdawg check --report <file>`:

- `WRONG`: that file, line, script or link isn't there, or the quote stands somewhere else. Look again: the statement may be wrong, and not only its line.
- `UNKNOWN`: nothing here shows it: a name or a quote that stands nowhere. Find it, or say that you didn't.
- `SAID` and `RAN`: each "it passes", beside what was really run on the code as it is now. For that, run your checks with `watchdawg run '<command>'`: it runs as always, and Watchdawg notes how it ended and for which version. If the code changed since, run it again. What wasn't run is called "not run".

It finds what isn't there. Whether a line means what you say, only reading shows.
