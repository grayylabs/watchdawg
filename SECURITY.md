# Security

Please report a weakness in private, through "Report a vulnerability" in this repository's Security
tab. Do not open a public issue for it. We aim to answer within five working days.

Reports we especially want:

- any command other than `prove` and `run` that ends up running the project's code;
- anything written outside `.watchdawg/run/` and a temporary folder, or a change to your branches,
  your history or what you have staged;
- anything sent over the network by Watchdawg itself;
- a change that talks the review into calling it safe.

## Before you use it

**`prove` and `run` run your code.** They do it on your computer, with your permissions, and there is
no sandbox. `prove` works on copies in a temporary folder and passes on only a few plain environment
variables, no `.env` file. Your home folder is still the real one, and installed packages
(`node_modules`, `.venv`) are linked, not copied. Only use them on code you would run yourself.

**Be careful with a stranger's pull request.** Say that it comes from a stranger, and Watchdawg will
only read it. Check it out in a separate clone, and don't start your agent inside that clone: a project
can bring its own settings and hooks, and those take effect as soon as the agent starts.

**The rules are instructions to a model.** Somebody can hide text in a change that tries to talk the
model round. Watchdawg points such lines out, but it can't rule this out. What your agent is really
allowed to do is decided by your agent's own settings.

**Your last review stays on disk.** `.watchdawg/run/` holds a copy of your working folder until the next
review starts. Git ignores it. If there was a secret in one of your files, delete that folder.

Only the latest version gets fixes.
