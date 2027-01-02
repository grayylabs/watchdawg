# Security

Please report a weakness in private, through "Report a vulnerability" in this repository's Security
tab. Do not open a public issue for it. We aim to answer within five working days.

Reports we especially want:

- any command other than `prove` and `run` that ends up running the project's code;
- anything written outside `.watchdawg/run/` and the computer's temporary folder, or a change to your branches,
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

**While it watches, your requests lie in a temporary folder.** In Claude Code the hooks keep your last requests (up to 40,
and 3000 characters of each), and which faults were named or settled. Of a command
that ran a check or a program they keep its name and the files in it, no options and no values. Of one that you were asked about they keep only a fingerprint. They also keep a copy of your files as they were
when the session began, uncommitted ones too, and of those that changed since. All of that lies in a folder that only your user
can open (`watchdawg-<user id>` in the temporary folder). It goes when the session ends, and after seven days at the latest once you start another one.
The hooks run nothing of the project. `Watch: off` ends the looks, the copies and the notes about commands. Your last requests are still noted.

**The row above the prompt speaks for you only when you press.** A button starts a command of Watchdawg, or sends the
agent a request in our words, with the names and lines of the files it's about. Nothing out of your code is quoted in it.
**Copy** puts the state of things into your clipboard. The row listens to no tool call and sends nothing over the network.

**The questions before a command are no lock.** They catch accidents that are plain to see, also behind a `cd` or
inside of `bash -c`. A command in a script, or one that is written in an unusual way, goes through. What your agent may do is up to its own settings.

**A project can bring rules of its own.** `.watchdawg/RULES.md` can make the watching looser, stricter, or put
a sentence in front of your agent, just as an `AGENTS.md` can. Look at it before you work on a stranger's code.

**Your last review stays on disk.** `.watchdawg/run/` holds a copy of your working folder until the next
review starts. Git ignores it. If there was a secret in one of your files, delete that folder.

Only the latest version gets fixes.
