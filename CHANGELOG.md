# Changelog

## 0.2.2

- Readers get five more questions about the code around a change: what a stored value really means, what happens to data that was there before, what else a function does when it's called from a new place, whether merge, export and erase know a new kind of record, and who may use each new way in.
- `review` no longer reads the whole change a second time while the reader is at it, and has its repairs attacked once, by a helper who sees them for the first time.
- Copies in the system's temporary folder are left alone: no remarks about files that were only written to try something out, and no question before such a copy is deleted.
- `brief attack` stops and says what to do when it wasn't noted yet what the reader read.

## 0.2.1

- Long logs take up less room. `watchdawg run` shows an agent what failed, the warnings and the end of a long log, and keeps all of it in `.watchdawg/run/output.txt`.
- Small and harmless changes are read without a helper, and later rounds go on with the helper who knows the code already.
- Helpers that only read no longer get the rules for writing.

## 0.2.0

- `build` takes a change the whole way: a checked plan, the least code that does it, the project's own checks, a review, and repairs round after round until nothing that matters is open. `watchdawg next` names each step, and stops when repairs bring as many faults as they solve.
- `plan` holds a plan against the project before any code is written: files and names that aren't there, functions that exist already, callers nobody thought of. For big or risky changes a fresh reader looks at it too. Later the review has to answer each point of it.
- `watch` names functions that the language or an installed package has already, and a database that is asked once for each thing in a loop.
- `watch` keeps slop from being written in the first place. In Claude Code, the agent gets seven short rules, a look at the new lines after each edit, and one at the whole change before it's done. It blocks no edit, and holds "done" up once.
- It finds what only looks as if it had passed: compiler, linter, coverage or pipeline settings that ask for less, code that acts differently under test, tests that compare the code with itself or only meet their own mock.
- It finds calls that can't work: functions that the language doesn't have, and calls that a change left with too few values. And answers that are made up.
- You are asked before a command throws away work that was never committed, goes around the project's checks, overwrites `main`, or installs a package whose name is almost a known one.
- After three failed attempts the agent is told to look for the cause. When you correct it, it offers to keep that as a rule.
- In Claude Code, a row above the prompt says how much changed in this session and how far you can trust it: what is left to put right, whether the checks passed, how many lines were reviewed and what the review left open, how far the plan has come, and whether a clean-up was compared with before. Each has its button, the next step comes first, and the list can be copied for a pull request. `/watchdawg-row` hides it, and the setting `row` turns it off.
- Hooks for Codex and Cursor.
- A check for pull requests on GitHub, and one for pre-commit.
- `watchdawg watch` compares a branch with the point where it left `main`, so what others did there in the meantime no longer counts.
- Rules of your own in `.watchdawg/RULES.md`: a pattern, the files it holds for, and what to do instead. If that file asks for less than before the agent worked, the old rules hold until you accept it.
- `watchdawg watch` takes the same look by hand, for other agents and for your own checks.

## 0.1.0

First version.

- `improve` cleans up a codebase: copies that drifted apart, code nobody uses, migrations left halfway, errors nobody hears about, AI slop.
- `prove` runs the old and the new version of a change side by side. It can also break the change on purpose, to see whether your tests notice.
- `check` finds files, commands and packages that your docs or code mention and that don't exist.
- `review` reviews a change and gives the case for every problem. Ask for repairs and it does those too.
- Plugins for Claude Code and Codex, and `install.py` for agents that read `AGENTS.md`.
- Three small projects to try a clean-up on, with a script that checks the result.
