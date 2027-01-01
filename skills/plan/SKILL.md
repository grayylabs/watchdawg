---
name: plan
description: Checks a change before any of it is written. Turns a request into a short plan, and a program holds that against the project - files and names that aren't there, functions that exist already, callers nobody thought of, points that can't be checked. For something big or risky a fresh reader attacks it too. Use before building a feature or a bigger change, when asked to plan something, or to check a plan or design that is already there.
argument-hint: "[what you want built, or the file of a plan you have]"
license: MIT
---

# Watchdawg: check it before it's written

`watchdawg` stands for `python3 "${CLAUDE_SKILL_DIR}/../review/scripts/watchdawg.py"`, called from inside the project. (If that isn't filled in: it is `../review/scripts/watchdawg.py`, seen from the folder of this file. If `python3` doesn't start, as on many Windows computers, take `python`.)

A change of one or two files that touches nothing expensive needs no plan. Say so, and build it.

## 1. Read

Read the code that the change will touch, who calls it, and how the project does such things elsewhere. Search for what exists already. What you believe about the code and haven't looked up is the most common fault of a plan.

## 2. Write

Write `.watchdawg/run/plan.md`. If the user gave you a plan of their own, put it into this form and lose nothing: what doesn't fit goes to `Open`.

```
# <what people have when it's done, in one sentence>

Asked: <the user's own words, unchanged, with each rule they gave>

## Done when
1. <one thing that is true then>. Check: <the command, or what to do and what one sees>

## Changes
- change `src/orders.py`: `refund(order, amount)` also takes part of the amount
- create `tests/test_refund.py`: the cases below
- delete `src/old_refund.py`: nobody calls it any more

## Uses
- `src/money.py:round_cents` instead of rounding of our own

## Edges
- <a state, and what happens in it>

## Left out
- <what one might expect and doesn't get>

## Open
- <a question that only the user can answer, with the answer you would give>
```

Take the smallest way that makes each point of `Done when` true: leave it out, use what the project has, then the language or platform, then an installed package, and only then write something. Each file that changes gets a line of its own, with what happens there behind the colon. Name functions in backticks, so that the program can look them up. A page is enough. No code in it, and no section just to fill it: leave out `Edges`, `Left out` or `Open` if there is nothing to say.

## 3. Let it be checked

`watchdawg plan` holds it against the project.

- `WRONG` is a fact: put it right, and ask yourself what else you believed because of it.
- `LOOK` is a place that the plan should have thought of. Look there. Then change the plan, or keep it and be able to say why.
- `ASK` is for the user. Ask it now, all questions at once and with the answer you propose, not when half of it is built.

If it says that a reader is worth it, run `watchdawg brief plan` and give the line that it prints to a helper, and nothing else: `watchdawg:reader` if there is one, otherwise any, told to only read. They weren't there when you made the plan. Check each fault they name in the code. Put right what is true, and run `watchdawg plan` once more. One such reader is enough.

## 4. Show it, and go on

Tell the user in a few lines what will be true when it's done, which files change, what you leave out, and what the check changed in the plan. If they asked for the work and not only for a plan, and nothing is open, go on and build it. If they only asked for a plan, stop here.

While you build, the plan stays. If the work shows that it was wrong, change the plan first, run `watchdawg plan` again and tell the user what fell away. At the end Watchdawg names the files that were planned and not touched, and those that were touched and not planned, and the readers of the review get the plan to hold the work against. `watchdawg plan --drop` ends it when the user wants something else.
