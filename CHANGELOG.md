# Changelog

## 0.1.0

First version.

- `improve` cleans up a codebase: copies that drifted apart, code nobody uses, migrations left halfway, errors nobody hears about, AI slop.
- `prove` runs the old and the new version of a change side by side. It can also break the change on purpose, to see whether your tests notice.
- `check` finds files, commands and packages that your docs or code mention and that don't exist.
- `review` reviews a change and gives the case for every problem. Ask for repairs and it does those too.
- Plugins for Claude Code and Codex, and `install.py` for agents that read `AGENTS.md`.
- Three small projects to try a clean-up on, with a script that checks the result.
