# Watching while code is written

In Claude Code the plugin does this by itself, through the hooks in [`hooks/claude.json`](../hooks/claude.json).
There are hooks for [Codex and Cursor](#codex-and-cursor) too, and a check for [pull requests](#pull-requests).
You can turn it off, see below.

## What happens

1. **At the start** the agent gets the [seven rules](../skills/watch/SKILL.md). It gets them again after its history was shortened, and so does every helper it starts.
2. **Before the first step that can change something** Watchdawg notes how the project looks. Later only lines that are new count.
3. **After each edit** it looks at the new lines of that file. Each point is named once.
4. **When the agent says that it's done** it looks at everything that changed since your request, also at files that a command wrote. If something is there, the agent is held up once. It puts it right, or says why it stays.
5. **If a fault is still there after that,** or a new one came with the repair, you get a line about it.
6. **How things stand** you see in [a row above the prompt](#the-row-above-the-prompt), with a button for the next step.

Two more things happen on the way:

- **After three failed attempts** at the same check, each with a new change, the agent is told to stop guessing and to look for the cause. After six it's told to come to you.
- **When you correct it** ("no, we never do that here"), it's told to offer you a rule for it, so that you don't have to say it again. It writes one only if you say yes.

No edit is ever blocked, and nobody is held up twice. If the program itself fails, the work goes on without it, and
you hear about that once.
A look at an edit takes about a tenth of a second, the one at the end and the row about a fifth each, in a small project.

## The row above the prompt

The watching needs nobody to remember it. A review or a proof does. So Claude Code shows one line above the prompt: how much
changed since the session began, how far you can trust it, and a button for the next step.

```
⌐■-■ Watchdawg  +56 −2  ✗ 1 point  ○ not checked  ○ money: 0/58 reviewed  ○ not compared    [ Fix ]  More ▲
```

That's how a terminal shows it. The apps draw the logo in the place of the sunglasses. **More ▲** opens the whole list:

```
⌐■-■ Watchdawg  Since 08:39: +53 −2 in 1 file. It touches money                                Less ▼
✓ Points    Nothing that has to be put right
✓ Checks    `test_billing.py` passed after the last change
○ Review    0 of 55 changed lines read by a reviewer. Unread lines touch money             [ Review ]
○ Behaviour Cleaned up, but not compared with how it worked before             [ Prove ]  Leave as is
14 things pointed out to the agent, 1 put right
Look closely  off [ on ] strict                           [ Improve ]  Copy  Start fresh  Hide
```

| Line | ✓ | ✗ or ○ | Its button |
|---|---|---|---|
| **Points** | nothing is left that has to be put right | a fault is there that Watchdawg named | **Fix** asks the agent to put it right, or to say why it stays. It names the places, 30 at most. What it leaves with an answer is settled, until that line changes or goes |
| **Checks** | the project's own checks passed after the last change, a test among them if the project has any | ✗ one failed, and the same command hasn't passed since. ○ none ran, the code has changed since, or nobody could see how it ended (`pytest \| head`) or on which code (`git stash && pytest && git stash pop`) | **Run checks** |
| **Plan** (only if this session follows one) | something happened in every planned file | ○ some are still as they were | **Go on** |
| **Review** | a reader of `/watchdawg:review` saw every changed line, and nothing that it found is open | ✗ a blocker or a should-fix is open | **Repair** goes on round after round, until nothing is open or you have to decide |
| | | ○ 20 or more unread lines, new or taken out, touch sign-in, money, private data, a database or the like, or there are 300 unread ones or ten files | **Review** |
| **Behaviour** | `/watchdawg:prove` compared old and new, and they work the same | ○ you asked for a clean-up of 20 lines or more, and nobody has compared it | **Prove** |
| | | ○ it was compared, and it works differently | None: say whether that was meant |
| **Rules** (only then) | | ○ `.watchdawg/RULES.md` asks for less than before the agent worked | **Accept** |

A line with a dot needs no step now. **Leave as is** settles a line yourself: a fault that may stay, a finding of the review that you can live with, a check that failed
for another reason, a difference that was meant, a clean-up that needs no proof. The row suggests the first step that is
open, and you can take any other under **More ▲**.

A failed check is settled only by the same command, or by the same one without the names of files: `pytest` settles
`pytest tests/test_a.py`, but `pytest -k pay` doesn't settle `pytest`, and `npx jest` doesn't settle `npm test`. Watchdawg doesn't
guess what the options of all these tools mean. So now and then a line stays red that you know is fine, and **Leave as is**
is there for that. The row shows a command without its options (`pytest …`), because one of them could be a secret.

It works all of this out anew after each turn, from how the project was when the session began and how it is now. So a line
is counted once, what was undone is gone, and a fault stays until it's put right or settled. Commits that others wrote, or
that are older than your session, aren't counted, whether they come by `git pull`, a merge, a rebase, a cherry-pick or another branch.
What comes as mere text is: `git stash pop`, `git checkout theirs -- file`, a merge that you squash yourself. If somebody
committed on top of your work, Review and Prove begin before yours, and so they show their commits too.
A check that runs in the background shows no result here.

- **Look closely** changes how closely Watchdawg looks, in this session only, and at once.
- **Copy** takes the list of the project you're looking at along, for your pull request.
- **Start fresh** counts from now on in that project, for instance after you merged.
- **Hide** puts the row away for this session. `/watchdawg-row` brings it back.
- If you work in several projects at once, each has its own list, and a button says which project it means.

While the agent works, the row says so and has no button that starts anything. Nothing starts before you press.

What a button sends is not taken for words of yours: it allows no command that you would be asked about.

It's there in Claude Code only. We tried it in the terminal, with version 2.1.353. In the desktop app nobody has looked at it yet.
To turn it off for good, use the plugin's setting `row`.

## Before a command that can't be taken back

Then you are asked first:

| The command | You're asked when |
|---|---|
| `git reset --hard`, `checkout`, `restore`, `clean`, `stash drop` | it would throw away changes that were there before your request and were never committed. What the agent wrote itself may go |
| `git commit --no-verify`, `HUSKY=0` and the like | the project really has checks at that moment |
| `git push --force` | it goes to `main`, `master`, `trunk`, `develop` or `production`. `--force-with-lease` passes |
| `rm -r` | it hits your home folder, the root of the disk, or `.git` |
| `npm install`, `pip install` and others | the name is almost that of a well-known package, like `lodahs` |

If you asked for that very thing, nobody asks again. A command that hides in a script isn't seen: this saves from
accidents, it's no lock. `Ask: off` in `.watchdawg/RULES.md` ends the questions.

## What it sees, and what it can't

We went through a list of 36 ways in which code turns into slop. For some a program can tell. For the others there
is only a rule, and a rule can be forgotten.

| | A program looks | Only a rule |
|---|---|---|
| **Does the wrong thing** | A rule of yours that a pattern can express. An import that isn't there, a function that Python, JavaScript or Go doesn't have. A call that a change left with too few values | Misreads the request, skips a part, misses an edge, treats the symptom. `strict` makes the agent go through the request again |
| **Adds what nobody asked for** | Files that the plan doesn't name, and planned ones that were forgotten, if there was a [plan](../skills/plan/SKILL.md). New packages in eight languages, documents and Docker files that the request doesn't mention, a second version of a file, a file where only the layout changed | Extra features and options, tests nobody wanted |
| **Ignores what exists** | A function whose name exists already, or one that sounds the same (`make_slug`, `slugify`), one that an installed package has (`debounce` beside lodash) or the language itself (`deepClone`, `is_leap_year`), code that was copied, a change that reached only one of two copies | The same logic in other words, the style of the project, outdated calls, repeated values |
| **Bloats the code** | Imports, functions and private methods nobody uses, comments that repeat the code or tell what changed, stand-ins, functions that give everybody the same made-up answer, functions that grow by 30 lines and more | A helper with one user, parameters nobody uses |
| **Hides problems** | Errors caught and dropped, checks switched off without a reason. Compiler, linter, coverage and pipeline asked for less than before | An error that is caught and told to the wrong person |
| **Fakes proof** | Tests that check nothing, compare the code with itself, only meet their own mock or repeat the formula. Checks that got weaker. Code that acts differently under test, or knows the answer to one. "Tests pass" without a run after the last change | A test that is right and beside the point |
| **Is slow** | The database asked once for each thing in a loop, in Python, JavaScript and TypeScript. Not in tests, scripts and migrations, and not where the loop goes through pages or batches | Every other way to be slow |
| **Is risky** | Keys in a file, commands, queries and pages put together from text, passwords with a fast hash, package names that are almost a known one, certificates that aren't checked, `eval`, guessable secrets, callers that a change left behind | Everything else about safety, speed and timing. `/watchdawg:review` reads for that |
| **Comes from how you work** | You see when a change touches sign-in, money, a database or the like, so that you have it reviewed | Vague requests, long sessions, code that nobody understood |

It knows Python best, then JavaScript and TypeScript, then Go, Rust, Java, C#, PHP and Ruby, and a little of Kotlin and
Swift. It needs a project with git. Elsewhere only the rules hold, and you're told so once. In a project with more than
about 4 MB of code it doesn't search for copies, of a change it looks at the first 150 files, and where git needs more
than 8 seconds only the rules hold.

## How often it's right

**It finds about half.** We had another agent (Claude Sonnet 5.6) write small projects before and after a change, half
of them with one fault and half of them good changes that look suspicious. It didn't see our checks. We ran each set
once, wrote the numbers down, and only then looked at what went wrong and repaired it:

| | Faults found | Good changes left alone |
|---|---|---|
| First set, never seen before | 12 of 40 | 36 of 40 |
| Second set, never seen before | 8 of 20 | 20 of 20 |
| Third set, never seen before | **10 of 20** | **18 of 20** |

Today it finds 70 of these 80 faults and leaves all 80 good changes alone. That says little, because by now we have
seen them. The third row is what to expect. What it misses is mostly what one has to understand: a check that accepts
everything, values in the wrong order, a feature that nobody asked for. For that there is `/watchdawg:review`.

The cases are in [`evals/watch/cases`](../evals/watch/cases), and `python3 evals/watch/run.py` runs them.

**On real code it's quiet.** We ran it over 50 commits of three projects of ours: one point, and it was worth a look.
Over all of Python's own library, what it says about functions that don't exist was wrong only for names that exist on
Windows alone, and those it leaves out now.

**The two newest checks** (what the language has already, and the database in a loop) we ran over 1,481 files of Python's library and our own
projects: one point, for Python's own `isleap`. Over 30,000 files of installed packages, 3.9 million lines, they named 9 functions, all of them
written by hand, and 50 places that copy something by way of JSON, which is often meant. No loop was named there, so how many of those they miss we don't know.

**We haven't measured yet whether an agent writes better code with it,** nor compared it with similar tools on the
same cases. The whole way was tried in Claude Code with a scripted agent. If it's wrong about your code,
[tell us](https://github.com/grayylabs/watchdawg/issues/new/choose).

## Settings

For you, in all projects: the plugin's settings `watch` and `row`, in `/plugin`.
For one session: the buttons behind **Look closely**, in the row's details.
For one project: a line in `.watchdawg/RULES.md`, which you can commit.

| | |
|---|---|
| `Watch: on` | As described. This is how it begins |
| `Watch: strict` | After every bigger change (30 lines, or three files) the agent also has to hold it against your request |
| `Watch: off` | Neither rules nor looks. If one of the two places says `off`, it's off, unless you pressed another button in the row |
| `Ask: off` | No question before a command that can't be taken back. Only in the project's file |

Rules of the project stand in the same file, one in a line:

```
- never `console\.log` in `src/**`: use the logger
- never `\bfloat\b` in `billing/**/*.py`: money is counted in cents
```

The pattern is a [Python regular expression](https://docs.python.org/3/library/re.html), the places are written like
in `.gitignore`, and what stands behind the colon is what the agent is told.

The file is read when the work on a request begins. If it asks for less at the end than at the beginning, the old rules go
on, and you hear about it. Who changed it nobody can tell from here: it may have been the agent, you, or `git pull`. Press
**Accept** under **More ▲** in the row if you want it so. Without the row: `/watchdawg:watch accept`, or a new session. What you
name in that command yourself (`/watchdawg:watch off`) needs no second yes. What you change between two requests holds at once,
unless you stopped the agent before it was done.

## Codex and Cursor

The same program works behind their hooks: [`hooks/codex.json`](../hooks/codex.json) comes with the Codex plugin,
[`hooks/cursor.json`](../hooks/cursor.json) with the plugin for Cursor. Codex asks you once whether you trust them.
Neither can ask you about a single command. So a command that you'd be asked about is refused, the agent asks you,
and after your answer it goes through.

**We wrote these after their documentation and tested them with made-up events, not in Codex or Cursor themselves.**
If something doesn't work there, [tell us](https://github.com/grayylabs/watchdawg/issues/new/choose).

For any other agent, `install.py` puts the rules into your project, and `AGENTS.md` tells the agent when to read them.
There nobody looks at each edit, so the agent is asked to run this before it's done:

```sh
python3 path/to/watchdawg/skills/review/scripts/watchdawg.py watch            # what isn't committed yet
python3 path/to/watchdawg/skills/review/scripts/watchdawg.py watch --old main # the whole branch
```

It ends with 1 if something there hides a fault. `--json` prints the points for a program, `--request "…"` also finds
what the request doesn't mention.

## Pull requests

On GitHub, notes appear beside the lines:

```yaml
on: pull_request
permissions: { contents: read }
jobs:
  watchdawg:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: grayylabs/watchdawg@main
        with: { strict: "false" } # only notes. Without this line, a hidden fault fails the check
```

It takes a few seconds, needs no key and runs none of your code. With [pre-commit](https://pre-commit.com), it looks
before each commit:

```yaml
repos:
  - repo: https://github.com/grayylabs/watchdawg
    rev: main # better: the commit that you looked at
    hooks:
      - id: watchdawg
```
