---
name: improve
description: Makes a codebase better without breaking it. Reads the code for copies that drifted apart, moves that stopped halfway, code nobody uses, errors that are kept quiet and AI slop, cleans them up one by one, and runs the old and the new version against each other to see that nothing else changed. Use when asked to clean up, simplify, refactor, tidy, remove slop or duplication, reduce technical debt, or make a codebase better.
argument-hint: "[folder or file, or nothing for the whole project]"
license: MIT
---

# Watchdawg: better, and nothing broke

`watchdawg` stands for `python3 "${CLAUDE_SKILL_DIR}/../review/scripts/watchdawg.py"`, called from inside the project. (If that isn't filled in: it is `../review/scripts/watchdawg.py`, seen from the folder of this file. If `python3` doesn't start, as on many Windows computers, take `python`.) It runs the project's own code, so only on code you may trust, and it keeps its notes in `.watchdawg/run/`, which git ignores.

## 1. Read, and list what is wrong

Read every line of the project's own code yourself, tests and settings too, each file once and many files in one go. What was copied in from elsewhere (`vendor`, `node_modules`) isn't its own code. Nothing replaces the reading, no search and no tool.

Up to about 35,000 lines, as long as it fits into your context, use no helper for the reading: helpers read around their parts and each other's, several times over, and the two ends of a fault often lie in different parts. In a bigger project give every helper a part of its own and one task: read each line of it, only that, and answer with the list below. Then hold the parts against each other.

List every fault that you have a concrete case for (who does what, in which state, and what goes wrong), the small ones as well as the big ones, each with file and line of every place that belongs to it:

- copies that drifted apart, and repairs that reached only one of them
- moves that stopped halfway: the old way and the new way both live on
- places where one part expects something that another part no longer does
- errors that are swallowed while the program says that all is well
- what nobody uses
- slop: comments that only repeat the code, helpers and layers with one user that make nothing clearer, handling for cases that can't happen, a second version of what the project or its language already has, placeholders and fixed values where the real thing belongs, warnings that were switched off and not solved, tests that would still pass if the code were wrong

`watchdawg check` adds what documents and imports name and isn't there. Don't hold anything back because it seems too small. Write the list to `.watchdawg/run/list.md` while you read, a line for each. If the user only wanted to know what is wrong, this list is the answer.

## 2. Decide

- **Before you join two places,** compare them line by line and find out for every difference (git history, tests, documents, callers) whether it is a repair that reached only one of them or a rule of its own. A repair goes to both. A rule stays, where one can see it. If you can't tell, both ways live on and the user gets the question. Ask the history only about the lines in question (`git log -L`, `git log -S`), don't read through all of it.
- **Before you take something out,** search for its name and for parts of its name in settings, templates and documents too. If nothing uses it, it goes: git keeps it. Only what people outside were promised is a question.
- **A swallowed error** gets heard. **A switched-off warning** gets its cause solved. **A test that can't fail** gets a real check: break the code once to see it fail. **A placeholder** you can't fill goes into the report.
- **What looks odd and has a reason** stays. If you had to search for the reason, write it beside the code in one line.

Don't rename what people outside use, reformat, or add layers, options or packages. Do all of it if you were asked for a clean-up. In a big project take what matters most and list the rest.

## 3. Change it, and hold old against new

1. **Before the first change,** run the project's own checks once, so you know what already fails. Then write one small script that calls the places you are going to change and prints what comes back, for ordinary values and for the edges (nothing, one, many, exactly at a limit and one beside it, negative, empty, missing, twice). Keep it in `.watchdawg/run/`.
2. **Make the changes,** each as small as it can be, in all of its places.
3. **When all of them are made,** run the script in both versions: `watchdawg prove same --run "python3 probe.py" --probe .watchdawg/run/probe.py`, with your command and your file. The old version is the last commit. `DIFFERENT` shows what: put it right, or, if you meant it, note it for the report. `SAME` also names the faults that your script did not notice: aim it at them. `BLIND` and `CAN'T TELL` have shown nothing. If you corrected something, run it once more.
4. **Run the project's own checks,** and never make one weaker to get through.

What was there before you and isn't committed belongs to the user: say so, and leave it.

If the project has more than a few thousand lines, let one helper who did none of it try to prove you wrong. It gets the old version in a folder, the difference in a file, and one sentence: "Somebody claims that this changes nothing except <what you meant to change>. Find an input or a state in which old and new differ. Run it." It reads the difference and what that touches, not the project.

## 4. Report

Go through your list first: each point is either done or in the report. Then, short and in plain words: what is better now. **What behaves differently now**, before and after. What you left alone, and why. What was run, and what it didn't notice. What couldn't be shown. Questions. Commit only when asked. What the user decides goes into `.watchdawg/DECISIONS.md` with `Holds for: <file>`, so nobody raises it again.
