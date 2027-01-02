---
name: build
description: Takes a change the whole way - a checked plan, the smallest code that does it, the project's own checks, a review by somebody who didn't write it, and repairs round after round until nothing that matters is open. Use when asked to build or change something properly from start to finish, to keep fixing until it's clean, or to take a change that is already there through review and repairs.
argument-hint: "[what you want built, or nothing to finish the change that is there]"
license: MIT
---

# Watchdawg: from the idea to done

`watchdawg` stands for `python3 "${CLAUDE_SKILL_DIR}/../review/scripts/watchdawg.py"`, called from inside the project. (If that isn't filled in: it is `../review/scripts/watchdawg.py`, seen from the folder of this file. If `python3` doesn't start, as on many Windows computers, take `python`.) This runs the project's code, so it's only for code you may trust.

With a request, begin at the top. Without one, take the change that is there and begin at step 3.

**After each step run `watchdawg next`.** It works out from the files, the runs and the report what comes next, and prints one word with what to do. Go by that, not by your memory of where you were. It goes on until it says `DONE`, or `STOP`, and then the user decides.

1. **`PLAN`.** Follow the skill `plan`. For one or two files that touch nothing expensive, leave the plan out and say so.
2. **`BUILD`.** Write it under the seven rules of the skill `watch` (Watchdawg's hooks may have given them to you already, then don't open it), the smallest whole change first. Take the plan in steps that can each be checked, and check each before the next.
3. **`CHECK`.** Run each of the project's own checks with `watchdawg run '<command>'`, so that it's noted for which version they ran. Put nothing behind the command, no `|| true` and no `; echo`: then nobody sees how it ended, and it doesn't count. Before that find out what they reach: some empty the database they find. One that failed before your change too, or can't run here, is left out with `watchdawg next --without '<command>'`, each time, and the user hears of it.
4. **`REVIEW`.** Follow the skill `review` to its report. A helper reads it who wrote none of it. You sort, and you don't go easy on your own work. `REPORT` says what the report still lacks.
5. **`REPAIR`.** One cause at a time: show that it fails, look for the same fault in every other place, make the smallest change that removes the cause, and keep the test that failed before. Take the minor findings along if their repair is as small as they are, but give them no round of their own: once only minor ones are left, they stay in the report. In the report, write `fixed` in place of `open` only once you have seen it work, and behind the place of a minor one. No tidying on the way. If round after round finds something in the same place, the repairs are the fault: look for a simpler way, or take one back.
6. **`ATTACK`.** A repair is new code, and the newest code is the least read. Bring the report up to date first, because the helper is told from it what was repaired and what is known. Then `watchdawg scope --again`, `watchdawg brief attack --may-run`, and a helper who wrote none of it tries to break the repairs. If you can go on with the helper of the round before, do: they know the code already. Sort what they find into the same report, with the new version and code in its second line, and run `next` again.

`ASK` means that something waits for the user: a question in the plan, or a first commit in a project that has none. Ask it, with the answer you would give. If the user said that they can't be asked, take that answer for a question in the plan, write it there, and say so at the end.

`STOP` comes after four rounds of repairs, or when the repairs go on bringing as many new faults as they solve. Then another one is no help: say which idea seems to be wrong, and ask. If the user names another limit, `watchdawg next --rounds N` keeps to that one alone.

A finding that the user should decide (a rule of the business, something people would lose, a new package, a change to stored data) isn't repaired on the quiet. Ask, and go on with the others.

Commit and push nothing unless the user asked for it.

## At the end

Say in a few lines: what people have now, what was found and repaired and in how many rounds, which minor findings and questions stay open, which checks ran and with which result, what fell out of the plan, and what nobody checked. Name the report. If a screen changed and nobody used it, say that too.
