---
name: watch
description: Keeps slop from being written in the first place. Rules that hold while code is written or changed, and a program that looks at the new lines for swallowed errors, stand-ins, tests that check nothing, code that exists already and claims that nobody ran. Use when writing, fixing or changing code, when asked to keep slop out, and to turn the watching on, off or up, or to add a rule of the project's own.
argument-hint: "[on, off, strict, or a rule like: never console.log in src]"
license: MIT
---

# Watchdawg: no slop to begin with

Slop is code that looks finished and that nobody has checked. The cheapest moment to stop it is while it's being written.

## While you write

1. **Read first.** Before you change a function, look at who calls it and at how the code around it does such things. Search for what you need by what it does and by name: a helper, a component, a constant, the language's own library, an installed package. If it's there, use it. That goes for what you wrote yourself an hour ago too.
2. **All that was asked, and only that.** Hold on to each part of the request and each rule the user gave. No extra features, options, files, packages, documents or tidying. If you notice something else, say so and leave it. If two readings lead to different code, ask.
3. **The smallest whole change.** Repair a fault where it begins, not where it shows, and in every copy that has it. Change its callers along. No helper, layer or setting for a single use.
4. **The edges belong to it:** nothing, one, many, exactly at a limit, missing, twice, stopped halfway. Handle what can happen, and check what comes from outside. Leave out what can't happen.
5. **Let faults be heard.** Never catch an error only to drop it, switch off a warning, or loosen a test to get through. If one of these is right for once, write the reason beside it.
6. **Nothing that only looks finished.** No stand-ins, made-up values or "for now". If you can't do a part, say so. A comment says why, never what the line does or what you changed.
7. **Show it.** New logic gets a test that fails when the logic is wrong. After the last change run the project's checks, and report what ran, what failed and what nobody ran. Look up a library in the version that is installed here, not in your memory.

Where the code around you does otherwise, keep its style, but not its faults.

If Watchdawg's hooks are on, it looks at each edit and once more when you're done. It sees facts and no reasons: put right what is true, and where the code is right as it stands, keep it and say why.

## Before something bigger

If the request takes more than one file or one sitting, write down four things first, in a few lines and in your answer, not in a file: what will be true when it's done, which files change, which edges there are, and what you leave out. If one question decides between two ways, ask that one. Then build it in steps that can each be checked, and check each.

## When it doesn't want to work

Reproduce the fault before you change anything. Change one thing at a time, and take back what didn't help. After three failed attempts stop guessing: follow the wrong value back to where it begins. If each repair breaks something else, the approach is wrong, and the user should hear that.

## Without the hooks

`watchdawg` stands for `python3 "${CLAUDE_SKILL_DIR}/../review/scripts/watchdawg.py"`, called from inside the project. (If that isn't filled in: it is `../review/scripts/watchdawg.py`, seen from the folder of this file. If `python3` doesn't start, as on many Windows computers, take `python`.)

Unless you were given notes by Watchdawg in this session, run `watchdawg watch` before you say that you're done. It looks at everything that isn't committed yet, or with `--old main` at the whole branch, and runs none of the project's code.

## If the user wants to set it

All of it stands in `.watchdawg/RULES.md`, which belongs to the project and can be committed. Write it only when the user asks. It holds from their next request on. If it asks for less than before, the user has to say so with this command (`/watchdawg:watch`), press Accept in the row, or begin a new session: until then the old rules go on. Tell them that. With the command, what they name themselves counts at once (`off`, a rule, `Ask: off`), and `/watchdawg:watch accept` takes everything as it stands in the file, without a change by you.

```
Watch: strict

- never `console\.log` in `src/**`: use the logger
- never `\bfloat\b` in `billing/**/*.py`: money is counted in cents
```

- `Watch: off` ends the notes in this project, `on` is how it begins. With `strict` you're also held up once after every bigger change, to go through the request again.
- A rule is `never`, a regular expression in backticks, the files it holds for, and what to do instead. Each new line is held against it, and lines that were there before are left alone. Try the expression on the code before you write it down, and tell the user which lines it finds today.
- `Ask: off` ends the questions before commands that can't be taken back. That is for the user to decide: never propose it because a question was in your way.
- When the user corrects you and it holds beyond this request ("we never do that here"), offer to keep it as a rule. Write it only after they say yes.
- For the user alone and all of their projects: the plugin's own setting `watch`, in `/plugin`.
