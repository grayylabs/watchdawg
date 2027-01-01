# Similar tools

We looked at these in December 2026. If something here is out of date, please tell us.

**Reviews**

- [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill): security audits, of a whole repository or a change. Separate agents check findings, gaps in the reading are reported, and it has a large test bench.
- [alibaba/open-code-review](https://github.com/alibaba/open-code-review): the biggest of them all. A program chooses and groups the files and puts each comment on the right line. It uses a model of your choice, or hands its rules to your agent. By default it leaves out test files and deleted files. Its makers also publish [AACR-Bench](https://github.com/alibaba/aacr-bench), 148 real pull requests with 863 checked remarks to measure reviewers with.
- [The-PR-Agent/pr-agent](https://github.com/The-PR-Agent/pr-agent): reviews every pull request on GitHub, GitLab and others by itself. Watchdawg works where your agent works and posts nothing.
- [obra/superpowers](https://github.com/obra/superpowers) and [garrytan/gstack](https://github.com/garrytan/gstack): a whole way of working, from the plan to the last review.
- [google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model): the closest to `plan`. One agent drafts a design, fresh ones that know nothing of the talk look for what is wrong with it, and a person decides. It goes deeper into the design than Watchdawg and leads you through writing it. It has no program that holds the plan against the code, and nothing that looks on while the code is written.
- [raddue/crucible](https://github.com/raddue/crucible) and [cryskai/crysk](https://github.com/cryskai/crysk): review and repair in rounds, crysk also in your CI.
- [bdfinst/agentic-dev-team](https://github.com/bdfinst/agentic-dev-team): many specialised reviewers, accepted risks with an end date, a well worked out repair loop.
- [adamjgmiller/adamsreview](https://github.com/adamjgmiller/adamsreview), [ng/adversarial-review](https://github.com/ng/adversarial-review) and [spencermarx/open-code-review](https://github.com/spencermarx/open-code-review): several reviewers that check or discuss each other's findings. [YahampathChandika/adv-review](https://github.com/YahampathChandika/adv-review) does too, and has a good public test set with clean changes.
- [voodootikigod/adlc](https://github.com/voodootikigod/adlc) and its [adversarial-review](https://github.com/voodootikigod/adversarial-review): the closest in spirit. A reviewer from another maker's model attacks the whole change again in every round, and a separate command measures the reviewer with planted faults.
- [openai/codex-plugin-cc](https://github.com/openai/codex-plugin-cc): lets Codex review or attack what Claude wrote. A second maker's model doesn't share the first one's blind spots, so Watchdawg's tasks are plain files that you can hand to it.
- [hamelsmu/claude-review-loop](https://github.com/hamelsmu/claude-review-loop): when Claude thinks it is done, Codex reviews the work before Claude may stop. Take it if you want that to happen by itself, every time.
- [tumf/review-gauntlet](https://github.com/tumf/review-gauntlet): makes a table of every file against every rule and isn't done until each field has been checked. Take it if you have to show for each rule who checked it where.

**Slop, while it is being written**

- [ponytail](https://github.com/DietrichGebert/ponytail): the best known one. A prompt that makes the agent look for what exists already and write the least that works. An [independent benchmark](https://github.com/Deepusleepy/ponytail-benchmark) found 44% less code with the same tests passing, and weaker handling of edge cases that nobody had mentioned. That's why Watchdawg's rules name the edges, and why it doesn't leave it at a prompt. The two overlap, so use one of them.
- [andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills): four rules in one file. Think first, keep it simple, touch only what you must, define when it's done.
- [Skylos](https://github.com/duriantaco/skylos): the closest to `watch`. It looks at edits too, blocks `--no-verify`, looks packages up before they're installed, and has a check for "done". It goes deeper into unused code and security than Watchdawg, and it looks things up online, which Watchdawg never does.
- [aislop](https://github.com/scanaislop/aislop): more than 50 rules in 12 languages, a score, and a check for your pipeline. Take it if you want a number for a whole codebase.
- [mattpocock/skills](https://github.com/mattpocock/skills), [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) and [affaan-m/ECC](https://github.com/affaan-m/ECC): collections of good instructions, for planning, testing, debugging and more. No program checks whether the agent keeps to them. They go well with Watchdawg.
- [Canny](https://github.com/qkal/Canny): close to `watch` as well. It keeps a ledger of what the agent ran and doesn't let it finish on a claim. It looks at what was run, Watchdawg also at what was written.
- [tdd-guard](https://github.com/nizos/tdd-guard) and its successor [Probity](https://github.com/nizos/probity): block an edit that comes without a failing test. Take it if you want test-first, every time.
- [Deslop](https://github.com/Nimblesite/Deslop): finds copies by their syntax, also live in the editor, and an agent can ask it before it writes.
- [guard-skills](https://github.com/amElnagdy/guard-skills): checklists for code, tests and documents, to run on a change when it's finished.

**Slop, afterwards**

- [desloppify](https://github.com/peteromallet/desloppify): scans a codebase, gives it a score and works through a list with your agent.
- [deslop-please](https://github.com/deterministic-machines/deslop-please): a linter for how modules are cut.
- [deslop](https://github.com/rohitg00/pro-workflow/tree/main/skills/deslop): a short skill for the slop in your last change.

**Old against new, and clean-ups**

- [code-modernization](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/code-modernization): for moving a whole system to another language or framework. A script decides from result files whether the new one behaves like the old. Take it for a migration.
- [perspica](https://github.com/sshah03/perspica) and [CodeDecay](https://github.com/SubmuxHQ/CodeDecay): run the old and the new version of an ordinary change, like `watchdawg prove same`.
- [Keploy](https://github.com/keploy/keploy): records the traffic of a web service and plays it back.
- [half-fixed](https://github.com/heyzainali/half-fixed): searches the history for repairs that copied code never got.
- [mutahunter](https://github.com/codeintegrity-ai/mutahunter), [Stryker](https://github.com/stryker-mutator/stryker-js), [mutmut](https://github.com/boxed/mutmut) and others: break your code in many places to see whether the tests notice. `watchdawg prove guards` does it for the lines of your change.
- [jscpd](https://github.com/kucherenko/jscpd), [knip](https://github.com/webpro-nl/knip) and [vulture](https://github.com/jendrikseipp/vulture): copies, and code that nobody uses. If your project has one of them, run it before a clean-up, and Watchdawg has a head start.

**What is said about the code**

- Your compiler, your linter and [knip](https://github.com/webpro-nl/knip) check imports and packages. `watchdawg check` also reads documents and reports, which they don't.

**Where ideas in Watchdawg come from**

- Giving somebody who is to give a second opinion only the claim, and not the reasoning: [Jmosier69/refute](https://github.com/Jmosier69/refute) does it too.
- Taking decisions only from before the change, so that a change can't excuse itself: [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill).
- Comparing with a plain request, and on code without faults too: [MatrixFounder/Agentic-development](https://github.com/MatrixFounder/Agentic-development/blob/1918af6795540c00cbe812ad4c57be5f85e6fa33/docs/reviews/ab-experiment-075.md) did it for whole files.
- Running the old version twice before comparing, so that chance isn't taken for a difference: [perspica](https://github.com/sshah03/perspica).
- Facts may stop you, opinions only advise, and "done" needs a run after the last change: [Canny](https://github.com/qkal/Canny).
- Rules at the start of every session, and again for each helper: [ponytail](https://github.com/DietrichGebert/ponytail).
- Stop after three failed attempts and doubt the approach: [superpowers](https://github.com/obra/superpowers). Tests that only meet their own mock are on its list too.
- A question before `--no-verify`, and before a package whose name is almost a known one: [Skylos](https://github.com/duriantaco/skylos).
- Asking of a check whether it can ever say no: [zanadir](https://github.com/MustacheCase/zanadir). Asking after a fault which check should have caught it: [procoder](https://github.com/azrtydxb/procoder).
- The list "looks wrong and is right" in the report of a clean-up: [tech-debt-skill](https://github.com/ksimback/tech-debt-skill).
- A plan is read by somebody who wasn't there when it was made: [elephant-goldfish-model](https://github.com/google/elephant-goldfish-model).
- Trying the smaller ways in a fixed order before writing code of your own: [ponytail](https://github.com/DietrichGebert/ponytail).
- A second reader from another maker: [codex-plugin-cc](https://github.com/openai/codex-plugin-cc) and [claude-review-loop](https://github.com/hamelsmu/claude-review-loop).
- Whoever checks a repair has to read the code around it: gstack found that a reader who sees only the repair [misses what it really breaks](https://github.com/garrytan/gstack/blob/main/docs/evals/pr-round-count-results.md).
