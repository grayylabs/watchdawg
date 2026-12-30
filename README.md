<p align="center"><img src=".claude-plugin/icon.png" width="96" alt=""></p>

<h1 align="center">Watchdawg</h1>

<p align="center">
  <strong>Cleans up your codebase and shows you that nothing broke.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/works%20with-Claude%20Code%20%C2%B7%20Codex-3a3a3a?style=flat-square" alt="Works with Claude Code and Codex">
  <img src="https://img.shields.io/badge/needs-Python%203.9%2B%20and%20git-3a3a3a?style=flat-square" alt="Needs Python 3.9 or later and git">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-3a3a3a?style=flat-square" alt="MIT licence"></a>
  <a href="https://labs.grayy.io/?utm_source=github&utm_medium=opensource&utm_campaign=watchdawg"><img src="https://img.shields.io/badge/built%20by-Grayy%20Labs-3a3a3a?style=flat-square" alt="Built by Grayy Labs"></a>
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#what-changes">What changes</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#does-it-work">Does it work?</a> ·
  <a href="#commands">Commands</a> ·
  <a href="#faq">FAQ</a>
</p>

---

Coding agents copy code. Somebody later fixes a bug in one copy and misses the other. When an agent
then cleans up, it merges two functions that look the same, and a rule that only one of them had is
gone.

Watchdawg cleans up too, but it runs your old code and your new code side by side and shows you every
line that comes out differently:

```
$ watchdawg prove same --run "python3 probe.py" --probe .watchdawg/run/probe.py
DIFFERENT  python3 probe.py  (0.1 s a run)
  -[0, 99, 95, 96, 195]
  +[0, 99, 100, 96, 195]
```

Here an order of exactly 100 has lost its discount.

## Install

**Claude Code**

```
/plugin marketplace add grayylabs/watchdawg
/plugin install watchdawg@watchdawg
```

**Codex**

```sh
codex plugin marketplace add grayylabs/watchdawg
```

Then install Watchdawg from the plugin list.

Open your project and say "clean this up". No account, no server, no API key.

<details>
<summary>Any other agent</summary>
<br>

Clone this repository and run the installer. It adds the rules to your project's `AGENTS.md`:

```sh
python3 watchdawg/install.py path/to/your/project
```
</details>

## What changes

Three things it fixed in one of our test projects, a command line tool with 21,375 lines:

| Command | Before | After |
|---|---|---|
| `hash --verify`, with none of the files there | Said "All files match." | Says which files are missing, and fails |
| `cache prune --max-size 500M` | Read it as 500 bytes and emptied the cache | Refuses a unit it doesn't know |
| `bundle create`, with a file missing | Left it out and reported success | Stops and names the file |

It also removes code nobody uses, finishes migrations somebody left halfway, and clears out AI slop:
comments that repeat the line below them, made-up placeholder values, tests that can't fail.

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/how-dark.svg">
    <img src="assets/how-light.svg" width="880" alt="How a clean-up works: read, decide, change it, check that the comparison could tell, report. Below each step stands what the program does for it.">
  </picture>
</p>

Your agent reads the code and decides what to change. A small program does the parts that shouldn't
depend on anyone's word: it runs both versions, compares them, and looks up whether the files and
commands your docs mention exist. The program uses no AI and sends nothing anywhere.

When two copies differ, Watchdawg first finds out why. If one of them got a bug fix, the other gets it
too. If it's a rule of its own, it stays. If nobody can tell, you get asked, and your answer is kept in
`.watchdawg/DECISIONS.md` so it doesn't come up again.

## Does it work?

| | Claude Code alone | Superpowers | Watchdawg |
|---|---|---|---|
| Drifted copies repaired, of 6 | 6 and 4 | 4 and 3 | **6 and 6** |
| Hidden errors brought to light, of 5 | 0 and 0 | 0 and 0 | **5 and 5** |
| Confirmed problems found in code reviews, of 98 | 33 | 37 | **38** |

We also hid 40 pieces of AI slop in two small projects, next to 16 bits of code that look like slop but
are there for a reason. Watchdawg cleaned up 37 and left all 16 alone. In eight public projects it
reported 74 files, scripts and packages that are named somewhere and don't exist. 72 of those were real.

All of this ran on Claude Sonnet 5.6 in December 2026. The first two rows come from a project we built
with known faults, two runs each. The reviews are of eight real changes from
[AACR-Bench](https://github.com/alibaba/aacr-bench). [How we measured](docs/EVALS.md).

## Commands

| | |
|---|---|
| `/watchdawg:improve` | Cleans up the codebase, or the folder you name |
| `/watchdawg:prove` | Compares old and new for any change. Also breaks your change on purpose, to see if a test notices |
| `/watchdawg:check` | Checks READMEs, `AGENTS.md` and reports against the code. Was "all tests pass" ever run on this version? |
| `/watchdawg:review` | Reviews a change. Every problem comes with the case in which it goes wrong |

You can also just ask: "is this safe to merge?", "does it still do the same?"

## FAQ

**Will it commit or push anything?**
No. It changes files when you ask for a clean-up. Committing is up to you.

**Which languages?**
Any. It compares what your code prints when it runs, so the language doesn't matter for that. `check`
also looks at imports, and there it knows Python, JavaScript and TypeScript.

**Does "SAME" mean nothing broke?**
It means nothing changed in what was compared. Watchdawg tells you which lines the comparison didn't
reach, so you know where to look.

**Is my code sent anywhere?**
Not by Watchdawg. Your agent sends what it reads to its model, as it always does.

**Where has it been tried?**
In Claude Code on a Mac, and its tests also pass on Linux and Windows. It only needs Python and git, so
Codex should work too. On Windows, use [Git for Windows](https://gitforwindows.org): your commands run
in the bash that comes with it. If something doesn't work, please
[open an issue](https://github.com/grayylabs/watchdawg/issues).

## Contributing

Did it miss something, or claim something that wasn't true? That's the most useful thing you can send us.
See [CONTRIBUTING.md](CONTRIBUTING.md). For security problems, see [SECURITY.md](SECURITY.md).

MIT licence. Made by [Grayy Labs](https://github.com/grayylabs).
