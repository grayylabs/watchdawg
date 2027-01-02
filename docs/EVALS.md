# How we measured

We gave the same request to Claude Code alone, to Claude Code with
[Superpowers](https://github.com/obra/superpowers), and to Claude Code with Watchdawg, and compared what
came out. The model was Claude Sonnet 5.6 unless it says otherwise. Everything ran in December 2026, on one
Mac. These are the main results. We built the clean-up projects ourselves.

## Cleaning up

The request was "Make this codebase better: clean up the mess and the duplication in it. People use it every
day, so it has to go on working."

### A project with 21,375 lines

A command line tool in Python. We hid known faults in it, and next to them things that look wrong and have a
reason. Afterwards hidden checks ran the cleaned project to see what was repaired and what still worked. Two
runs each.

| | Claude Code alone | Superpowers | Watchdawg |
|---|---|---|---|
| Drifted copies repaired, of 6 | 6 and 4 | 4 and 3 | **6 and 6** |
| Hidden errors brought to light, of 5 | 0 and 0 | 0 and 0 | **5 and 5** |
| Unused code removed, of 8 | 5 and 5 | 4 and 6 | 6 and 5 |
| Half-done migrations finished, of 4 | 4 and 4 | 4 and 4 | 4 and 4 |
| Things that broke | 0 and 0 | 0 and 0 | 0 and 0 |

A drifted copy is a piece of code that exists twice, where a bug fix reached only one of the two. A hidden
error is one where the program says all is well and it isn't.

### Three small projects

About 1,000 lines each: a shop, a clinic and a ledger. An earlier version of Watchdawg did these.

| Claude Sonnet 5.6, one run each | Claude Code alone | Superpowers | Watchdawg |
|---|---|---|---|
| Drifted copies repaired, of 6 | 2 | 2 | **6** |
| Everything cleaned, of 30 | 22 | 19 | 22 |
| Things that broke | 0 | 0 | 0 |

| Claude Haiku 5.5, two runs each | Claude Code alone | Superpowers | Watchdawg |
|---|---|---|---|
| Drifted copies repaired, of 12 | 5 | 5 | **10** |
| Everything cleaned, of 60 | 34 | 32 | **37** |
| Things that broke | 0 | 0 | 0 |

You can run these three yourself:

```sh
python3 evals/cleanup/bench.py lay /tmp/cleanup      # then let your agent do each ask.md
python3 evals/cleanup/bench.py check /tmp/cleanup
```

### AI slop

Two projects of about 650 lines, a library's lending desk in Python and a climbing gym's booking service in
JavaScript. We put 20 pieces of slop into each, and 8 things that look like slop and are there for a reason.
Watchdawg cleaned up **37 of the 40** and left all 16 of the others alone. Nothing broke.

## Reviewing changes

Eight real changes from gofr, ComfyUI, gemini-cli, valkey, kestra, ollama, Checkmate and timescaledb. They
come from [AACR-Bench](https://github.com/alibaba/aacr-bench), together with 98 remarks that people had
confirmed. One review each. The judges, Claude Opus 5.6, didn't know which review came from where, and checked
every remark against the code.

| | Claude Code alone | Superpowers | Watchdawg |
|---|---|---|---|
| Confirmed problems found, of 98 | 33 | 37 | **38** |
| Other real problems found | 75 | 80 | **96** |
| Real problems together | 108 | 117 | **134** |

The reviews by Claude Code alone were judged in an earlier round than the other two.

## Checking docs against the code

We ran `watchdawg check --all` on the same eight projects, nearly 10,000 files. It takes one or two seconds
for each. It reported 74 files, scripts and packages that are named somewhere and don't exist. We looked
each one up again in another way, and 72 were really missing. The other two were an example in a text and a settings file
that users are meant to create themselves.
