<p align="center">
  <img src="assets/hero.png" width="880" alt="Watchdawg. Clean up the code. Keep what works.">
</p>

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
  <a href="#spot-the-difference">Spot the difference</a> ·
  <a href="#does-it-work">Does it work?</a> ·
  <a href="#install">Install</a> ·
  <a href="#what-changes">What changes</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#from-the-idea-to-done">From the idea to done</a> ·
  <a href="#stopping-slop-before-its-written">While you write</a> ·
  <a href="#easy-on-your-tokens">Tokens</a> ·
  <a href="#commands">Commands</a> ·
  <a href="#faq">FAQ</a>
</p>

---

Watchdawg is a plugin for your coding agent. It cleans up a codebase, reviews changes, takes a new feature from the
plan to the last repair, and stops slop while the code is being written. Its reports say what ran, what is different
now, and what nobody looked at.

## Spot the difference

<table>
<tr>
<td>

```python
def cart_total(amount):
    if amount >= 100:
        return round(amount * 0.95)
    return amount
```

</td>
<td>

```python
def invoice_total(amount):
    if amount > 100:
        return round(amount * 0.95)
    return amount
```

</td>
</tr>
</table>

Two functions, one job. Anybody tidying up would merge them.

But one says `>=` and the other says `>`. Keep the first, and an invoice of exactly 100 gets a discount it
never had. Keep the second, and a cart of exactly 100 loses the one it did have. Nothing crashes, and you
find out from a customer.

Watchdawg runs your old code and your new code side by side, and shows you every line that comes out
differently:

<p align="center">
  <img src="assets/session.svg" width="880" alt="A console with three runs of watchdawg prove same. Merged, and kept the greater-than sign: DIFFERENT, cart 99, 95, 96 became 99, 100, 96. Merged, and kept greater-or-equal: DIFFERENT, invoice 99, 100, 96 became 99, 95, 96. Shared the sum, and kept both rules: SAME. And it can tell: it noticed 12 of 12 faults that were put into the changed lines.">
</p>

That is its real output for these two functions, called with 99, 100 and 101. We left out the timings and
added the colours. Look at the last lines: before it says SAME, it breaks the changed code on purpose, to make
sure the comparison would have noticed.

Coding agents copy code all day. Somebody fixes a bug in one copy and misses the other. Watchdawg finds
those pairs, works out which difference is a bug and which is a rule, and asks you when nobody can tell.

## Does it work?

<p align="center">
  <img src="assets/results.svg" width="880" alt="Hidden errors brought to light, of 10: Watchdawg 10, Superpowers 0, Claude Code alone 0. Drifted copies repaired, of 12: Watchdawg 12, Superpowers 7, Claude Code alone 10. Real problems found in code reviews of eight real changes: Watchdawg 134, Superpowers 117, Claude Code alone 108.">
</p>

**Watchdawg brought every hidden error to light. Claude Code alone and Superpowers brought up none of them.** It
also repaired every drifted copy, found the most problems in reviews, and broke nothing.

- **AI slop:** we hid 40 pieces in two small projects, next to 16 bits of code that look like slop but are
  there for a reason. Watchdawg cleaned up 37 and left all 16 alone.
- **Docs against code:** in eight public projects it reported 74 files, scripts and packages that are named
  somewhere and don't exist. 72 of those were really missing.

**How we measured.** All of this ran on Claude Sonnet 5.6 in December 2026. The two clean-ups are of a project
with 21,375 lines that we built ourselves, with known faults in it. The reviews are of eight real changes
from [AACR-Bench](https://github.com/alibaba/aacr-bench), one review each. The judges didn't know whose review
they were reading, and checked every remark against the code.

The cases, the method and how to run them yourself are in **[How we measured](docs/EVALS.md)**. To see what
it writes, read **[a real report](docs/EXAMPLE.md)**.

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

Start a new session in your project and say:

> clean this up

No account, no server, no API key.

<details>
<summary>Any other agent</summary>
<br>

Clone this repository and run the installer. It adds the rules to your project's `AGENTS.md`:

```sh
python3 watchdawg/install.py path/to/your/project
```
</details>

> [!NOTE]
> To compare two versions, Watchdawg runs your project's code on your machine. Use it on code you trust.

## What changes

The worst bugs are the ones that report success. Three it fixed in one of our test projects, a command line
tool with 21,375 lines:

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

## From the idea to done

`/watchdawg:build add refunds` takes a change the whole way. You can also use each part alone.

| | What happens |
|---|---|
| **Before** | Your agent writes a short plan: what will be true, which files change, what is left out. A program holds it against your project: files and names that aren't there, functions you have already, callers nobody thought of. If the change is big or risky, a fresh reader looks for a smaller way and for what the plan gets wrong |
| **While it writes** | The least code that does the whole job: first what your project has, then the language, then an installed package. And no slop, see below |
| **After** | The project's own checks, then a review by a helper who didn't write it. Then repairs, round after round. Each repair is attacked by a helper who didn't make it |

What comes next isn't left to the agent's memory. `watchdawg next` works it out from the files, the runs and the report, and it says
"done" only when everything in the plan is there, each of the project's checks passed on this very code (or you hear which one was left out), and nothing that matters is open. After four rounds of
repairs, or if they bring as many new faults as they solve, it stops and asks you.

For a change in one or two files all this is too much, and the agent is told to just build it.

## Stopping slop before it's written

Cleaning up is the expensive way. In Claude Code, Watchdawg also stays beside your agent while it writes:

| When | What happens |
|---|---|
| The session starts | The agent gets seven short rules: read first, do all that was asked and only that, handle the edges, let faults be heard, and so on |
| After each edit | A program looks at the new lines and says what it sees, while the agent still has the code in mind |
| "Done" | It looks at the whole change, also at what a command wrote. If something is there, the agent is held up **once** |
| After that | If the agent leaves a fault as it is, you hear about it |
| Before a command that can't be taken back | You're asked, for instance before `git reset --hard` throws away work of yours that was never committed |
| The third failed attempt | The agent is told to stop guessing and to look for the cause |

This is what the agent reads after an edit:

> - shop/export.py:19 every error is caught here, and nobody hears of it. Handle it, let it go up, or write beside it why nobody has to know.
> - shop/export.py:7 there is a `format_price` already, at shop/money.py:4. If it does the same, use that one.

It also finds functions that your language or an installed package has already, a database that is asked once for each thing
in a loop, stand-ins and made-up answers, functions that don't exist, callers that were left behind, tests that
can't fail, linter and pipeline settings that were quietly loosened, code that acts differently under test, packages
nobody asked for, and "all tests pass" when nobody ran them. Only new lines count, and no edit is ever
blocked. The program uses no AI, runs none of your code, and leaves nothing in your project.

In Claude Code [a row above the prompt](docs/WATCH.md#the-row-above-the-prompt) says how far you can trust what was written
so far, with a button for the next step. So you don't have to remember the commands below:

<p align="center">
  <img src="assets/row.svg" width="880" alt="Watchdawg's row above the prompt in Claude Code, with its details open. Points: nothing that has to be put right. Checks: python3 -m unittest passed after the last change. Review: 0 of 80 changed lines read by a reviewer, unread lines touch money, with the button Review. Behaviour: cleaned up, but not compared with how it worked before, with the buttons Prove and Leave as is.">
</p>

That's what it says after an agent joined two totals in a small shop and added refunds. Until you press **More ▲** it's a single line.

You can add rules of your own in `.watchdawg/RULES.md`, and each new line is held against them:

```
- never `console\.log` in `src/**`: use the logger
```

It sees what a program can tell from the code. For what one has to understand, there is `/watchdawg:review`.

It can also look at your [pull requests](docs/WATCH.md#pull-requests), and there are hooks for
[Codex and Cursor](docs/WATCH.md#codex-and-cursor).

What it can see, what it can't, and how to turn it off: **[Watching](docs/WATCH.md)**.

## Easy on your tokens

Whatever can be looked up, a program looks up, and that uses no tokens. Your agent reads only what has to be understood:

- **Test logs stay short.** `watchdawg run` shows your agent what failed, the warnings and the end. The long log of
  our own 625 tests shrinks from about 11,000 tokens to about 400. Nothing is lost: all of it lies in `.watchdawg/run/output.txt`.
- **Helpers come only when they're worth it.** Up to 20 changed lines that touch nothing expensive, your agent reads
  itself. Helpers that only read don't get the rules for writing.
- **Nothing is read twice without a reason.** One helper reads the change, and your agent opens only the places that its list
  names. After a repair only the repair is read.
- **It knows when to stop.** After four rounds of repairs, or earlier if they don't help, it asks you.

What it doesn't save on: every changed line is read, the repairs are attacked by somebody who didn't make them, and faults are looked
for by the model you chose, not by a smaller one.

You can help too. Start a new session for each topic, because an agent goes through everything said before again with each step.

## Commands

| Command | What it does |
|---|---|
| `/watchdawg:build` | Takes a change from the plan to the last repair. Without a request it finishes the change that is there |
| `/watchdawg:plan` | Checks a plan against your project before any code is written |
| `/watchdawg:watch` | Turns the watching on, off or to strict, and adds rules of your own |
| `/watchdawg:improve` | Cleans up the codebase, or the folder you name |
| `/watchdawg:prove` | Compares old and new for any change. Also breaks your change on purpose, to see if a test notices |
| `/watchdawg:check` | Checks READMEs, `AGENTS.md` and reports against the code. Was "all tests pass" ever run on this version? |
| `/watchdawg:review` | Reviews a change. Every problem comes with the case in which it goes wrong |

You can also just ask: "is this safe to merge?", "does it still do the same?"

## FAQ

<details>
<summary><strong>Will it commit or push anything?</strong></summary>
<br>

No. It changes files when you ask for a clean-up, a repair or a build. While it watches it changes none. Committing is up to you.
</details>

<details>
<summary><strong>Which languages?</strong></summary>
<br>

Any. It compares what your code prints when it runs, so the language doesn't matter for that. `check`
also looks at imports, and there it knows Python, JavaScript and TypeScript.
</details>

<details>
<summary><strong>Does "SAME" mean nothing broke?</strong></summary>
<br>

It means nothing changed in what was compared. Watchdawg tells you which lines the comparison didn't
reach, so you know where to look.
</details>

<details>
<summary><strong>Is my code sent anywhere?</strong></summary>
<br>

Not by Watchdawg. Your agent sends what it reads to its model, as it always does.
</details>

<details>
<summary><strong>Where has it been tried?</strong></summary>
<br>

In Claude Code on a Mac, and its tests also pass on Linux and Windows. The watching was tried in Claude Code only.
The hooks for Codex and Cursor follow their documentation, and other agents can run `watchdawg watch` themselves. It only needs Python and git, so
Codex should work too. On Windows, use [Git for Windows](https://gitforwindows.org): your commands run
in the bash that comes with it. If something doesn't work, please
[open an issue](https://github.com/grayylabs/watchdawg/issues).
</details>

## Contributing

The most useful thing you can send is a time Watchdawg got it wrong: it missed a problem, claimed
something that wasn't true, or broke something while cleaning up.

**[Report a miss](https://github.com/grayylabs/watchdawg/issues/new/choose)** ·
[Read the contributing guide](CONTRIBUTING.md) ·
[Report a weakness in private](SECURITY.md)

## Who made it

Initial concept by [@OmTiwariPandey](https://github.com/OmTiwariPandey).

Watchdawg is made by [Grayy Labs](https://labs.grayy.io/?utm_source=github&utm_medium=opensource&utm_campaign=watchdawg),
the open source side of [Grayy](https://grayy.io/?utm_source=github&utm_medium=opensource&utm_campaign=watchdawg),
a reading platform for questions that aren't black and white.

<p align="center">
  <a href="https://grayy.io/?utm_source=github&utm_medium=opensource&utm_campaign=watchdawg"><img src="assets/grayy.png" width="880" alt="Grayy's home page in dark mode: Some questions deserve more than an answer. Around the headline float some of its sources, such as Four Thousand Weeks by Oliver Burkeman, Deep Work by Cal Newport and Boston's Big Dig."></a>
</p>

Grayy starts from what you already know. It's written with AI, from sources you can check.
**[Explore Grayy →](https://grayy.io/?utm_source=github&utm_medium=opensource&utm_campaign=watchdawg)**

| Also from Grayy Labs | |
|---|---|
| **[Prowl](https://github.com/grayylabs/prowl)** | A product manager for your coding agent |
| **[Pawse](https://github.com/grayylabs/pawse)** | A guard for AI chats, for when somebody may be in danger |

## Licence

[MIT](LICENSE) © 2026 Watchdawg contributors
