# Watching while code is written

In Claude Code the plugin does this by itself, through the hooks in [`hooks/claude.json`](../hooks/claude.json).
You can turn it off, see below.

## What happens

1. **At the start** the agent gets the [seven rules](../skills/watch/SKILL.md). It gets them again after its history was shortened, and so does every helper it starts.
2. **Before the first step that can change something** Watchdawg notes how the project looks. Later only lines that are new count.
3. **After each edit** it looks at the new lines of that file. Each point is named once.
4. **When the agent says that it's done** it looks at everything that changed since your request, also at files that a command wrote. If something is there, the agent is held up once. It puts it right, or says why it stays.
5. **If a fault is still there after that,** you get a line about it.

No edit is ever blocked, and nobody is held up twice. If the program itself fails, the work goes on without it.
A step takes about a twentieth of a second, the look at the end a fifth of a second in a small project.

## What it sees, and what it can't

We went through a list of 36 ways in which code turns into slop. For some a program can tell. For the others there
is only a rule, and a rule can be forgotten.

| | A program looks | Only a rule |
|---|---|---|
| **Does the wrong thing** | A rule of yours that a pattern can express. An import that isn't there | Misreads the request, skips a part, misses an edge, treats the symptom. `strict` makes the agent go through the request again |
| **Adds what nobody asked for** | New packages and documents that the request doesn't mention, a second version of a file, a file where only the layout changed | Extra features and options, tests nobody wanted |
| **Ignores what exists** | A function whose name exists already, code that was copied, a change that reached only one of two copies | The same logic in other words, the style of the project, outdated calls, repeated values |
| **Bloats the code** | Imports and functions nobody uses, comments that repeat the code or tell what changed, stand-ins, functions that grow by 30 lines and more | A helper with one user, parameters nobody uses |
| **Hides problems** | Errors caught and dropped, checks switched off without a reason | |
| **Fakes proof** | Tests that check nothing, checks that were changed or taken out together with the code, "tests pass" without a run after the last change | |
| **Is risky** | Keys in a file, commands and queries put together from text, certificates that aren't checked, `eval`, guessable secrets, callers that a change left behind | Everything else about safety, speed and timing. `/watchdawg:review` reads for that |
| **Comes from how you work** | You're told when a change touches sign-in, money, a database or the like, so that you have it reviewed | Vague requests, long sessions, code that nobody understood |

It knows Python best. It also reads JavaScript and TypeScript, less so Java, C#, Kotlin, Swift, PHP and others with
braces. It needs a project with git. In one with more than about 4 MB of code it doesn't search for copies, of a change
it looks at the first 150 files, and where git needs more than 8 seconds only the rules hold.

## How often it's wrong

We ran the checks for single lines over most of Python's own library, npm with its packages, and two projects of ours,
700,000 lines in all, and took out what was wrong or a matter of taste. Then we ran all of them over the last 27
commits of our three projects: two points, and both were worth a look.

**We haven't measured yet whether an agent writes better code with it.** The whole way was tried in Claude Code with
a scripted agent. If it's wrong about your code, [tell us](https://github.com/grayylabs/watchdawg/issues/new/choose).

## Settings

For you, in all projects: the plugin's setting `watch`, in `/plugin`.
For one project: a line in `.watchdawg/RULES.md`, which you can commit.

| | |
|---|---|
| `Watch: on` | As described. This is how it begins |
| `Watch: strict` | After every bigger change (30 lines, or three files) the agent also has to hold it against your request |
| `Watch: off` | Neither rules nor looks. If one of the two places says `off`, it's off |

Rules of the project stand in the same file, one in a line:

```
- never `console\.log` in `src/**`: use the logger
- never `\bfloat\b` in `billing/**/*.py`: money is counted in cents
```

The pattern is a [Python regular expression](https://docs.python.org/3/library/re.html), the places are written like
in `.gitignore`, and what stands behind the colon is what the agent is told. The file is read when the work on a
request begins, so an agent can't loosen it on the way.

## Other agents

`install.py` puts the rules into your project, and `AGENTS.md` tells the agent when to read them. Codex gets the
skill with the plugin. There nobody looks at each edit, so the agent is asked to run this before it's done:

```sh
python3 path/to/watchdawg/skills/review/scripts/watchdawg.py watch            # what isn't committed yet
python3 path/to/watchdawg/skills/review/scripts/watchdawg.py watch --old main # the whole branch
```

It ends with 1 if something there hides a fault, so it also works in a pre-commit hook.
