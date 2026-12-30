---
name: prove
description: Shows whether a change kept everything else as it was, by running the old and the new version against each other, and whether the tests would notice if the change were wrong, by breaking it on purpose. Use after a refactoring, a clean-up, an upgrade or a bug fix, when asked whether something still works the same, whether the tests are any good, or whether "done" is true.
argument-hint: "[what to show]"
license: MIT
---

# Watchdawg: show it

"All tests pass" says that the tests pass. This shows two other things: that old and new do the same, and that somebody would notice if they didn't.

`watchdawg` stands for `python3 "${CLAUDE_SKILL_DIR}/../review/scripts/watchdawg.py"`, called from inside the project. (If that isn't filled in: it is `../review/scripts/watchdawg.py`, seen from the folder of this file. If `python3` doesn't start, as on many Windows computers, take `python`.) It lays both versions out in a temporary folder and runs the project's code there, so only for code you may trust. The runs get no `.env` file and none of the user's environment variables but plain ones like PATH. The copies are thrown away afterwards, but the installed packages (`node_modules`, `.venv`) are shared with the project through links, so don't give it a command that installs, updates or writes into them.

## Does it still do the same?

`watchdawg prove same --run "<command>" [--old REF] [--probe FILE]`

The command runs in both versions, in the folder you call it from. It is compared with the last commit; `--old main` means the place where your branch left main.

The best command isn't the test suite but a **probe**: a small script that calls what was changed and prints what comes back, for ordinary input and for the edges (nothing, one, many, exactly at a limit and one beside it, negative, empty, missing, twice). Errors with their text, the order, what gets written. For a web service, the answers to a list of requests; for a program, its output for a list of arguments.

- **DIFFERENT:** the lines that differ. Was each of them meant?
- **SAME:** as far as this command can see. It then breaks the changed lines on purpose and lists the breaks that the command did not notice. A line of the *old* version in that list is where a lost rule would hide. Aim the probe at it and run it again.
- **BLIND:** the same, but the command noticed none of the breaks either, so it says nothing.
- **CAN'T TELL:** it didn't run, the old version isn't steady from run to run, or there was nothing in the change that could be broken to test the command. It says which.

If the change also edits tests, hold the new code against the old ones: `--keep tests`.

## Would anybody notice if it were wrong?

`watchdawg prove guards --run "<the tests>"`

It takes each piece of the change out again and puts small faults into the changed lines. **NOT GUARDED** lists what still passes then: it is guarded by nothing. **PARTLY** means that all it tried was noticed, and some places weren't tried. For each that isn't guarded: write the test that fails without that piece, or say why it needs none. A test for a repair has to fail without the repair.

Each fault costs one run of the command, so name only the tests that belong to the change, not the whole suite. After a minute it stops trying and says how many are left (`--minutes`). If a run takes longer than a few seconds and the runs can't meet at a port, a database or a file elsewhere: `--at-once 4`.

A fault that matters more than the small ones (a permission that isn't asked for, a payment that is taken twice) you write yourself, as a patch: `--break fault.patch`.

## Say it as it is

Report the verdict with the command, what it doesn't notice, and what wasn't run. "Works" without a run isn't one of the answers.
