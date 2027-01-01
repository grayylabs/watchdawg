# Contributing

The most useful thing you can send is a mistake: a problem Watchdawg missed, a false alarm, or a clean-up
that broke something. Open an issue with the "Missed or false" form. Please use a small made-up example and
never your private code.

## Changing the rules

The rules are the files in `skills/`. They're short on purpose, because your agent reads them every time.

1. Say which real mistake your change is for, with a small example.
2. Run the three clean-up projects before and after, and put both results into the pull request:

   ```sh
   python3 evals/cleanup/bench.py lay /tmp/cleanup      # then let your agent do each ask.md
   python3 evals/cleanup/bench.py check /tmp/cleanup
   ```

Please don't read the `truth.json` files before you write a rule. The projects only tell us something as long
as nobody writes rules for them.

Shorter rules are as welcome as new ones.

## Changing what the watching sees

`slop.py`, `least.py`, `cheat.py` and `calls.py` speak to an agent in the middle of its work, so a false alarm costs more than a miss. A new check needs
a pair in `tests/test_slop.py`, `test_cheat.py` or `test_calls.py`: the slop, and code that looks like it and is right. Try it on a few big projects
before you send it, and say how often it was wrong. `python3 evals/watch/run.py` runs the cases from
[How we measured](docs/WATCH.md#how-often-its-right). We have seen them, so they only show whether something got worse.

## Changing the program

It lives in `skills/review/scripts/`:

| File | What it does |
|---|---|
| `watchdawg.py` | the commands, and the review |
| `plan.py` | holds a plan against the project, and works out the next step from there to the last repair |
| `prove.py` | runs old and new and compares them |
| `facts.py` | checks what a text says against the project |
| `look.py` | finds copies next to a change |
| `slop.py` | what stands out in new lines, and in a change as a whole |
| `least.py` | new code that the language, a package or a single question to the database makes needless |
| `cheat.py` | changes that only look as if they had passed: a lower bar, tests that can't fail, code that knows it's tested |
| `calls.py` | calls that can't work, errors that are dropped, answers that are made up |
| `popular.py` | names of well-known packages, to notice one that is almost the same |
| `watch.py` | called by the hooks in `hooks/` while an agent writes |
| `row.py` | what the row above the prompt says |
| `checks.py` | which commands are checks, what they cover, and what is known after them |
| `guard.py` | commands before which the user is asked |
| `hosts.py` | turns what Codex and Cursor say into the words of Claude Code, and back |

One thing isn't Python: `hooks/row/register.tsx` draws the row above the prompt, because Claude Code takes only that.
What the row says is worked out in `row.py`. After a change to either, also run `claude plugin test .`, which our
pipeline can't do. Claude Code may put a `tsconfig.json` and `.claude-plugin/types/` beside it. They aren't ours.

It has to keep working with nothing but Python 3.9 and git. It must not send anything anywhere, and only
`prove` and `run` may run the project's code. Run the tests with `./tests/all.sh`: it leaves out those of the row's drawing. A bug fix needs a test
that fails without it.
