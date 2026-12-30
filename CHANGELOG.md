# Changelog

## 0.2.0

- `watch` keeps slop from being written in the first place. In Claude Code, the agent gets seven short rules, a look at the new lines after each edit, and one at the whole change before it's done. It blocks no edit, and holds "done" up once.
- It finds what only looks as if it had passed: compiler, linter, coverage or pipeline settings that ask for less, code that acts differently under test, tests that compare the code with itself or only meet their own mock.
- It finds calls that can't work: functions that the language doesn't have, and calls that a change left with too few values. And answers that are made up.
- You are asked before a command throws away work that was never committed, goes around the project's checks, overwrites `main`, or installs a package whose name is almost a known one.
- After three failed attempts the agent is told to look for the cause. When you correct it, it offers to keep that as a rule.
- In Claude Code, a row above the prompt offers the next step worth taking, with a button: put right what was left, run the checks, review, or prove. No row if there is none, and the setting `row` turns it off.
- Hooks for Codex and Cursor. They follow the documentation and haven't been tried there yet.
- A check for pull requests on GitHub, and one for pre-commit.
- `watchdawg watch` compares a branch with the point where it left `main`, so what others did there in the meantime no longer counts.
- Rules of your own in `.watchdawg/RULES.md`: a pattern, the files it holds for, and what to do instead.
- `watchdawg watch` takes the same look by hand, for other agents and for your own checks.

## 0.1.0

First version.

- `improve` cleans up a codebase: copies that drifted apart, code nobody uses, migrations left halfway, errors nobody hears about, AI slop.
- `prove` runs the old and the new version of a change side by side. It can also break the change on purpose, to see whether your tests notice.
- `check` finds files, commands and packages that your docs or code mention and that don't exist.
- `review` reviews a change and gives the case for every problem. Ask for repairs and it does those too.
- Plugins for Claude Code and Codex, and `install.py` for agents that read `AGENTS.md`.
- Three small projects to try a clean-up on, with a script that checks the result.
