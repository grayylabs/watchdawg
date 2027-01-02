"""What the row above the prompt says (hooks/row draws it): what changed since the session began, and how far one can trust it.

What changed is worked out anew each time, from how the project was then and how it is now. What only the past can tell is kept: which checks ran on
which code (the hooks saw them), which versions were read (the books of the review), what was compared (the receipts of the proof), and what was settled."""

import contextlib
import difflib
import functools
import json
import os
import re
import subprocess
import time
from collections import Counter
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import checks
import look
import slop
import watch
import watchdawg

MOST_POINTS = 30  # that one press of Fix names
BIG_LINES, BIG_FILES = 300, 10  # more than a person reads in passing
WAIT = 4  # seconds for one call of git. The next prompt waits while the row is worked out, so it gives up early
LEAVE = "Leave as is"
SIGNS = {"good": "x", "bad": " ", "open": " ", "idle": " "}


def count(n, what):
    return f"{n} {what}{'s' * (n != 1)}"


def rows(text):
    """The lines of a file. The end of the last line begins no further one."""
    return (text[:-1] if text.endswith("\n") else text).split("\n") if text else []


def apart(old, new):
    """(numbers of the lines that are gone from the old text, numbers of those that are new in the new one)"""
    gone, came = set(), set()
    for tag, i, i2, j, j2 in difflib.SequenceMatcher(None, rows(old), rows(new)).get_opcodes():
        if tag != "equal":
            gone |= set(range(i, i2))
            came |= set(range(j, j2))
    return gone, came


def size(old, new):
    """(new lines, lines that went away)"""
    return tuple(map(len, reversed(apart(old, new))))


def board(event, memory):
    """All that the row and its details show."""
    data = memory.data
    cwd, memory.blind = event.get("cwd") or os.getcwd(), []
    here = data["here"] if data["here"] is not None else watch.root_of(cwd)
    home = here or watch.root_of(cwd)
    if data["hidden"] and event["hook_event_name"] == "Row" and not (event.get("ended") and data["answering"]):  # what was read, and why something may stay, is noted all the same
        return {"hidden": True}
    seen = {root: project(event, memory, root, here) for root in list(data["since"])} if data["level"] != "off" else {}
    if event.get("ended") and (data["answering"] or [""])[0] not in memory.blind:  # else nobody could look yet at what it left
        data["answering"] = None
    if data["hidden"]:
        return {"hidden": True}
    level = data["level"] or watch.held_to(data, home, [*watch.settings(watch.Folder(home or cwd), None)[:2], False])[0]
    projects = sorted((x for x in seen.values() if x), key=lambda x: (x["step"] is None, x["step"] or 0, bool(x["name"])))
    prompts = {watch.mark(watch.one(gate["prompt"])): x.pop("fix") for x in projects for gate in x["gates"] if gate["title"] == "Points" and gate.get("prompt")}
    data["fixes"] = dict([*data["fixes"].items(), *prompts.items()][-50:])
    sent = [watch.one(gate.get("prompt") or gate.get("args") or "") for x in projects for gate in x["gates"]]
    data["sent"] = list(dict.fromkeys([*data["sent"], *(watch.mark(x) for x in sent if x)]))[-300:]
    caught = [x["caught"] if x else (sum(told(data, root).values()), 0) for root, x in seen.items() if x or root not in memory.blind]  # also what was named and then undone. Not where nobody could look
    named, still = (sum(x[n] for x in caught) for n in (0, 1))
    for x in projects:
        x.pop("fix", None)
        x.pop("caught")
    idle = "Watching. Nothing has changed yet"
    if level == "off":
        idle = "Off. It looks at nothing"
    elif not home:
        idle = "This folder isn't under git, so only the rules apply here"
    elif home in data["slow"]:
        idle = "Git takes too long here, so only the rules apply"
    elif memory.blind:
        idle = f"Git can't read {look.clean(Path(memory.blind[0]).name, 40)} at the moment"
    return {
        "level": level, "projects": projects, "text": idle,
        "caught": f"{count(named, 'thing')} pointed out to the agent, {named - still or 'none'} put right" if named else "",
        "more": [{"button": "Review", "command": "watchdawg:review"}] * (not any(gate["title"] == "Review" for x in projects for gate in x["gates"])) + [{"button": "Improve", "command": "watchdawg:improve"}] if home and level != "off" else [],
    }


def told(data, root):
    """What was pointed out in the files of this project that are still there."""
    return {k: n for k, n in data["named"].get(root, {}).items() if Path(root, k.partition("\t")[0]).is_file()}


def project(event, memory, root, here):
    """One project: what changed in it, and what is known about that. Nothing if nothing changed."""
    data, since = memory.data, memory.data["since"][root]
    try:
        if root in data["slow"]:
            raise OSError("git is too slow here")
        with watch.project(memory, root, WAIT) as repo:
            if repo.git("cat-file", "-e", since["tree"], check=False) is None:  # git has lost the beginning, so it begins anew
                watch.begin(data, repo, root)
                return None
            level, rules, _ = watch.guarded(data, repo, root)
            if (data["level"] or level) == "off":
                return None
            tree, (start, last) = repo.tree(), watch.begun(repo, since)
            files, _ = watch.changed(repo, start, tree)
            rest = left_out(repo, start, tree, files)
            files = {n: x for n, x in files.items() if x[0] != x[1] and n not in rest}
            return worked_out(event, memory, repo, root, here, tree, files, rest, rules, start, last) if files or root in data["held"] else None
    except (subprocess.TimeoutExpired, OSError, SystemExit):
        memory.blind.append(root)
    return None


def left_out(repo, start, tree, files):
    """What was written by hand too, but nobody looked at it: there are too many files, or this one is too long. Pictures and the like have no lines."""
    names = [n for n in sorted(repo.names(start, tree)) if not n.startswith(".watchdawg/") and not watchdawg.by_name(n) and "\n" not in n]
    odd = [n for n in names[:watch.MOST_FILES] if not (files.get(n) or ("", ""))[1] and not (repo.root / n).is_symlink()]  # a file that is too long comes as an empty one
    text = texts(repo, [f"{x}:{n}" for n in odd for x in (start, tree)])
    return names[watch.MOST_FILES:] + [n for n in odd if (n not in files or text[f"{tree}:{n}"]) and not any("\0" in text[f"{x}:{n}"][:4000] for x in (start, tree))]


def place(root, p, text):
    """What a settled point is known by: its line, and the function around it. In another function the same line is another point."""
    lines, names = (text or "").split("\n"), []
    deep = lambda x: len(x) - len(x.lstrip())  # noqa: E731
    at = deep(lines[p.line - 1]) if 0 < p.line <= len(lines) else 0
    for x in reversed(lines[:max(0, p.line - 1)]):
        if at and x.strip() and deep(x) < at:
            at = deep(x)
            names.append(x.split("(")[0].strip())
    return sha256("\0".join([watch.key(p, root, text), *names]).encode("utf-8", "replace")).hexdigest()[:16]


def worked_out(event, memory, repo, root, here, tree, files, rest, rules, start, last):
    data, since, more = memory.data, memory.data["since"][root], len(rest)
    grown = {n: size(*x) for n, x in files.items()}
    seen, all_ = reviewed(repo, files, rest, start, tree)
    unread_, known, ids = nobody_read(memory, repo, root, files, seen), data["read"][root], repo.ids(tree, set(rest)) if rest else {}  # whether a reader saw them is asked all the same
    known.update({n: ids.get(n, "") for n in all_})
    unseen = sum(known.get(n) != ids.get(n, "") for n in rest)
    found = watch.everything(repo, files, "\n".join(data["words"]), watch.ready(rules))
    heavy = [(place(root, p, files.get(p.name, ("", ""))[1]), p) for p in found if slop.KINDS[p.kind][0]]
    stay = data["stay"].setdefault(root, [])
    there = Counter(k for k, _ in heavy)
    data["shown"][root] = [k for k, _ in heavy]
    if event.get("ended") == "answer":  # what was put right is forgotten: if it comes again, it is a new one. In the middle of the work a file may only be away for a moment
        stay[:] = (Counter(stay) & there).elements()
    if event.get("ended") == "answer" and not data["asks"] and (data["answering"] or [""])[0] == root:  # Fix was pressed. What it named and is still there, the agent has left with a reason
        stay[:] = ((Counter(stay) + Counter(data["answering"][1])) & there).elements()
    open_, left = Counter(stay), []
    for k, p in heavy:
        if open_[k]:
            open_[k] -= 1
        else:
            left.append((k, p))
    where = Where(root, here)
    light = [p for p in found if not slop.KINDS[p.kind][0]]
    gates = [points([p for _, p in left], light, len(heavy) - len(left), more, where), planned(repo, since, tree, where), ran(data, repo, root, files, tree, where), found_open(data, repo, root, since, where) or read(files, unread_, more, unseen, begun_at(repo, last), where), compared(data, repo, root, files, grown, tree, where, start, last)]
    gates = [x for x in [rules_gate(data["held"].get(root)), *(gates if files else [])] if x]
    at = f", in {where.name}" if files and where.name else ""
    short = f"+{sum(x[0] for x in grown.values())} −{sum(x[1] for x in grown.values())}" if files else "Its rules have changed"
    head = short + (f" in {count(len(files) + more, 'file')}" if files else "") + at
    kinds = sorted(watch.risks(files, {n: sum(x) for n, x in grown.items()}))
    touches = f"touches {' and '.join(kinds)}" if kinds else ""
    known, now = told(data, root), Counter(f"{p.name}\t{p.kind}" for p in found)
    return {
        "root": root, "name": where.name, "text": short + at, "about": f"Since {time.strftime('%H:%M', time.localtime(since['when']))}: {head}" + (f". It {touches}" if touches else ""), "gates": gates,
        "step": next((n for n, x in enumerate(gates) if x["state"] in ("bad", "open") and x.get("button")), None),
        "report": "\n".join([f"**Watchdawg**: {head}" + (f", {touches}" if touches else ""), *(f"- [{SIGNS[x['state']]}] {x['title']}: {x['text']}" for x in gates)]),
        "fix": [root, [k for k, _ in left[:MOST_POINTS]]], "caught": (sum(known.values()), sum(min(n, now[k]) for k, n in known.items())),
    }


def rules_gate(held):
    """The project's rules ask for less than when the agent began. Whose wish that was nobody can tell from here, so the user is asked."""
    return held and {"title": "Rules", "state": "open", "brief": "looser rules", "leave": "Accept", "text": f"{watch.RULES} asks for less than before the agent worked: {', '.join(held['what'])}. The old rules hold until you accept it"}


class Where:
    """How a place is named: a button starts where the session is, and that may be another project."""

    def __init__(self, root, here):
        self.root, self.away = root, root != here
        self.name = look.clean(Path(root).name, 40) if self.away else ""

    def file(self, name):
        return look.clean(os.path.join(self.root, name) if self.away else name, 4096)

    def task(self, *more):
        """What a command of ours is told besides its name."""
        said = [*more, *([f"the project is in {look.clean(self.root, 4096)}, so work in that folder"] if self.away else [])]
        return ". ".join(x[0].upper() + x[1:] for x in said)


def points(left, light, stay, more, where):
    some = [f"{count(stay, 'point')} settled"] * bool(stay) + [f"{count(len(light), 'smaller one')} for you to judge"] * bool(light) + [f"{count(more, 'more file')} weren't looked at" if more > 1 else "1 more file wasn't looked at"] * bool(more)
    lines = lambda some: [look.clean(f"{p.name}:{p.line} {p.what}", 160) for p in some[:5]] + [f"and {len(some) - 5} more"] * (len(some) > 5)  # noqa: E731
    if not left:
        return {"title": "Points", "state": "idle" if more else "good", "brief": "" if more else "no points", "text": ". ".join(["Nothing that has to be put right", *some]), "lines": lines(light)}
    files = "these files" if len({p.name for p in left}) > 1 else "this file"
    # Only places and our own words, nothing out of the code: this is sent as if the user had said it
    todo = [f"- {where.file(p.name)}:{p.line}: {slop.KINDS[p.kind][2]}" for p in left[:MOST_POINTS]] + [f"- and {len(left) - MOST_POINTS} more in {files}"] * (len(left) > MOST_POINTS)
    return {"title": "Points", "state": "bad", "brief": count(len(left), "point"), "text": ". ".join([f"{len(left)} left", *some]), "button": "Fix", "leave": LEAVE, "lines": lines(left),
            "prompt": "Watchdawg still finds something in these places. Put right what is a fault, and tell me in one line why the rest may stay. Then run the project's own checks.\n" + "\n".join(todo)}


def planned(repo, since, tree, where):
    """How far the plan has come, if this session follows one."""
    import plan
    kept = watch.followed(repo, since)
    if not kept:
        return None
    rest, all_ = plan.left(repo, kept, tree)
    if not rest:
        return {"title": "Plan", "state": "good", "brief": "planned files done", "text": f"Something happened in all of the {count(all_, 'planned file')}"}
    return {"title": "Plan", "state": "open", "brief": f"plan: {all_ - len(rest)}/{all_} files", "text": f"Nothing has happened yet in {len(rest)} of {count(all_, 'planned file')}", "lines": [look.clean(f"{x.verb} {x.path}", 160) for x in rest[:5]] + [f"and {len(rest) - 5} more"] * (len(rest) > 5),
            "button": "Go on", "prompt": f"Go on with the plan in {where.file(f'.watchdawg/run/{plan.FILE}')}: {len(rest)} of its files {'is' if len(rest) == 1 else 'are'} still as they were. If one isn't needed after all, tell me why and take it out of the plan."}


def found_open(data, repo, root, since, where):
    """What the review found in this session and nobody has repaired or settled yet."""
    run = books_of(repo)
    try:
        books = watchdawg.Repo.load(SimpleNamespace(run=run)) if run else None
        report = books and watchdawg.newest_report(repo, books["codes"])
        text = report.read_text("utf-8", "replace") if report and report.stat().st_mtime >= since["when"] and books["branch"] == (repo.git("symbolic-ref", "-q", "HEAD", check=False) or "").strip() else ""
    except (OSError, ValueError, KeyError, TypeError, AttributeError):  # the books are missing or broken, so they show nothing
        return None
    rest = watchdawg.still_open(text)
    data["findings"][root] = [watch.mark(x) for x in rest]
    rest = [x for x in rest if watch.mark(x) not in data["agreed"].get(root, [])]
    if not rest:
        return None
    return {"title": "Review", "state": "bad", "brief": f"{count(len(rest), 'finding')} open", "text": f"The review found {count(len(rest), 'fault')} that {'is' if len(rest) == 1 else 'are'} still open", "lines": [look.clean(x, 160) for x in rest[:5]] + [f"and {len(rest) - 5} more"] * (len(rest) > 5),
            "button": "Repair", "command": "watchdawg:review", "args": where.task("repair what the report in .watchdawg/reviews found, round after round until `watchdawg next` says DONE or STOP"), "leave": LEAVE}


def unlike(repo, versions, tree):
    """Which of these versions hold other code than `tree`. More than a comment has to differ, or a file with settings or data: one that git knows, that is no text,
    and that isn't for git itself or in the folder of another tool (.github, .vscode). Git is asked once for all of them, because after a long day there are many."""
    known, out = set(repo.git("ls-files", "-z").split("\0")), set()
    text = functools.lru_cache(None)(lambda x: repo.git("cat-file", "blob", x, check=False) if x.strip("0") else None)
    @functools.lru_cache(None)
    def differs(name, old, new):
        if Path(name).suffix.lower() in look.CODE:
            return bool(watch.of_code({name: (text(old), text(new))}))
        return name in known and Path(name).suffix.lower() not in watch.TEXTS and not re.search(r"(^|/)\.(git[^/]*$|[^/]+/)", name)
    _, *said = re.split(r"(?:^|(?<=\0))([0-9a-f]{40,64}) [0-9a-f]{40,64}\n", repo.git("diff-tree", "--stdin", "-r", "-z", "--no-renames", given="".join(f"{x} {tree}\n" for x in sorted(versions - {tree}))))
    for version, rows_ in zip(said[::2], said[1::2]):
        fields = rows_.split("\0")
        if any(differs(name, *about.split()[2:4]) for about, name in zip(fields[::2], fields[1::2]) if not (name.startswith(".watchdawg/") or watchdawg.by_name(name))):
            out.add(version)
    return out


def ran(data, repo, root, files, tree, where):
    """The project's own checks, as far as the hooks saw them run."""
    if not watch.of_code(files):
        return None
    other = unlike(repo, {x for run in data["runs"] for x in run["trees"].get(root, [])}, tree)
    def still(run):
        """Is this the code that the check saw? Two versions are known where the same line did more than the check: that from before it, and that from after it.
        The last check of a line saw the one from after it, whatever was changed before."""
        saw = {then not in other for then in run["trees"].get(root, [])[-1 if run["checks"][0].get("last") else 0:]}
        return saw.pop() if len(saw) == 1 else None
    known, tests = checks.state(data["runs"], root, still), watch.has_tests(repo)
    names = lambda some: ", ".join(checks.places(some)[-3:])  # noqa: E731
    passed, failed = names(known["passed"]), known["failed"][-3:]
    again = ". Among them, with the same words as then: " + ", ".join(checks.places(y for x in failed for y in x)) if failed else ""
    gate = {"title": "Checks", "button": "Run checks", "prompt": f"Run the project's own checks{f' in {look.clean(root, 4096)}' if where.away else ''} on the code as it is now, and tell me what they say{again}. If one fails, find the cause and put it right."}
    if failed:
        last = checks.labels(failed[-1])
        return dict(gate, state="bad", brief=f"{last[0][:30]} failed" if len(last) == 1 else "a check failed", leave=LEAVE, text=f"{', '.join(look.clean(checks.named(x), 200) for x in failed)} failed, and hasn't passed since")
    if passed and (not tests or any(x["tests"] for x in known["passed"])):
        return dict(gate, state="good", brief=f"{checks.labels(known['passed'])[-1][:30]} passed", text=f"{passed} passed after the last change")
    if known["unclear"]:
        return dict(gate, state="open", brief="not checked", text=f"{names(known['unclear'])} ran, but nobody could see how it ended, or on which code")
    if known["stale"]:
        return dict(gate, state="open", brief="not checked", text=f"{names(known['stale'])} passed, but the code has changed since")
    if passed:
        return dict(gate, state="open", brief="no test ran", text=f"{passed} passed after the last change, but no test was seen to run")
    if tests or watch.own_checks(repo):
        return dict(gate, state="open", brief="not checked", text="No check was seen to pass since the change")
    return dict(gate, state="idle", brief="", text="None were run, and this project has none that Watchdawg knows of")


def books_of(repo):
    """The folder with the books of the review and the receipts of the proof, unless a branch brought them along: with those a change could vouch for itself."""
    run = repo.root / ".watchdawg" / "run"
    if not run.is_dir() or run.is_symlink() or run.parent.is_symlink() or any(watchdawg.in_our_place(x) for x in repo.git("ls-files", "-z", "--", ":(top,icase).watchdawg").split("\0") if x):
        return None
    return run


def texts(repo, names):
    """{name: what git has under it, or nothing}, for ids and for `version:file`. Git is asked once for all of them: there may be hundreds."""
    names, out, at = list(dict.fromkeys(names)), {}, 0
    said = subprocess.run([*repo.start, "cat-file", "--batch"], input=os.fsencode("".join(x + "\n" for x in names)), capture_output=True, cwd=repo.root, env=repo.env, timeout=repo.wait, check=False).stdout if names else b""
    for x in names:
        head, _, _ = said[at:at + 9000].partition(b"\n")
        there = re.fullmatch(rb"[0-9a-f]+ (\w+) (\d+)", head)  # else it is missing
        at += len(head) + 1
        out[x] = said[at:at + int(there[2])].decode("utf-8", "replace").replace("\r\n", "\n") if there and there[1] == b"blob" else ""
        at += int(there[2]) + 1 if there else 0
    return out


def nobody_read(memory, repo, root, files, seen=None):
    """{file: (how many of its changed lines no reader has seen, how many there are to read)}"""
    known, seen = memory.data["read"].setdefault(root, {}), reviewed(repo, files)[0] if seen is None else seen
    out, text = {}, texts(repo, [known[n] for n in files if n in known])
    for n, (old, now) in files.items():
        kept = text[known[n]] if n in known else None
        if n in seen and kept != seen[n][1] and not unread(old, seen[n][1], kept, *seen[n])[0]:
            kept = seen[n][1]  # up to here all is read, and the next review begins new books
            known[n] = repo.git("hash-object", "-w", "--stdin", given=kept).strip()
        out[n] = unread(old, now, kept, *seen.get(n, ()))
    return out


def unread(old, now, kept, base=None, last=None, new_=(), gone_=0):
    """(changed lines of one file that nobody has read, all that there are to read). kept: a version up to which all is read. base, last: what the review compared,
    and new_, gone_: which new lines and how many old ones in there no reader has answered for.
    A line counts as read only if the review showed it as changed. One that was there before its base was never shown.
    Lines that were read and taken out again are a change of their own that nobody has seen."""
    gone, came = apart(old, now)
    total, again = len(gone) + len(came), 0
    if kept is not None:
        gone, came = gone - apart(old, kept)[0], came & apart(kept, now)[1]
    if last is not None:
        gone -= apart(old, last)[0] - apart(old, base)[0]
        still = {j + k for i, j, n in difflib.SequenceMatcher(None, rows(last), rows(now)).get_matching_blocks() for k in range(n) if i + k in new_}
        came &= apart(last, now)[1] | (set(range(len(rows(now)))) - apart(base, now)[1]) | still
    after = last if last is not None else kept
    if after is not None:
        again = max(0, len((apart(after, now)[0] & apart(old, after)[1]) - set(new_)) - len(came))  # a line that was only reworded is one line, and it is among the new ones
    return min(total, len(gone) + len(came) + gone_) + again, total + again


def reviewed(repo, files, rest=(), start="", tree=""):
    """What the books of the review say: {file: (its text at the base of the review, its text in the last version that was listed, the new lines in there that nobody has read, and how many of the old ones)},
    and those of `rest` in which all was read that differs between start and tree."""
    run = books_of(repo)
    try:
        books = watchdawg.Repo.load(SimpleNamespace(run=run)) if run else None
        if not books or not any(p["done"] for t in books["tasks"] for p in t["pieces"]):
            return {}, set()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):  # they are missing or broken, so they show nothing
        return {}, set()
    before, repo.asked = repo.env["GIT_ALTERNATE_OBJECT_DIRECTORIES"], set(books["asked"])
    objects = str(run / books["objects"])
    repo.env["GIT_ALTERNATE_OBJECT_DIRECTORIES"] += os.pathsep + (json.dumps(objects, ensure_ascii=False) if os.pathsep in objects else objects)
    try:
        new_, gone_, at, last = {}, Counter(), {}, books["versions"][-1]
        for f in watchdawg.changes(repo, books):
            left = [x for n, x in enumerate(f["lines"]) if n not in f["read"]]
            new_.setdefault(f["path"], set()).update(number - 1 for sign, number, _ in left if sign == "+")
            gone_[f["path"]] += sum(x[0] == "-" for x in left) or (not f["lines"] and not f["read"])
        for f in watchdawg.entries(repo, books, lambda path: watchdawg.start(books, path)):
            if not watchdawg.by_name(f["path"]):
                for n in {f["path"], f["was"]}:  # a file that moved is one row with two names
                    at[n] = books["versions"][f["at"]], new_.get(f["path"], ()) if n == f["path"] else (), gone_[f["path"]]
        mine = {n: (f"{base}:{n}", f"{last}:{n}", *left) for n, (base, *left) in at.items() if n in files}
        text = texts(repo, [x for base, now, *_ in mine.values() for x in (base, now)])
        # Of the others only the ids are compared: what was read is exactly what changed here
        ids = functools.lru_cache(None)(lambda version: repo.ids(version, set(rest)))
        all_ = {n for n in rest if n in at and not any(at[n][1:]) and (ids(at[n][0]).get(n), ids(last).get(n)) == (ids(start).get(n), ids(tree).get(n))}
        return {n: (text[base], text[now], *left) for n, (base, now, *left) in mine.items()}, all_
    except SystemExit:  # git lost what the books speak of
        return {}, set()
    finally:
        repo.env["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = before


def read(files, unread_, more, unseen, from_, where):
    """more: files that were left out above. unseen: how many of these no reader has read either."""
    left, total = (sum(x[n] for x in unread_.values()) for n in (0, 1))
    if not total:
        return {"title": "Review", "state": "idle", "brief": "", "text": "There is no changed line to read"}
    if not left and not unseen:
        return {"title": "Review", "state": "good", "brief": "reviewed", "text": f"All changed lines in {len(files) + more} files were read" if more else f"All {count(total, 'changed line')} were read" if total != 1 else "The changed line was read"}
    risky, code = watch.risks(files, {n: x[0] for n, x in unread_.items()}), any(Path(n).suffix.lower() in look.CODE for n in files)
    big = left >= BIG_LINES or sum(x[0] > 0 for x in unread_.values()) + unseen >= BIG_FILES
    wanted, sore = risky or big and code, watch.dangerous([n for n in files if unread_[n][0] and Path(n).suffix.lower() not in watch.TEXTS])
    kinds = " and ".join(sorted(risky or sore))
    why = f". Unread lines touch {kinds}" if risky else "" if wanted else f". A small change, but it touches {kinds}" if sore else ". A small change, and nothing in it that looks sensitive"
    if unseen:
        why += f". {count(unseen, 'more file')} {'was' if unseen == 1 else 'were'} read by nobody"
    return {"title": "Review", "state": "open" if wanted else "idle", "brief": (f"{kinds}: " if risky else "") + (f"{total - left}/{total} reviewed" if left else f"{count(unseen, 'file')} not reviewed") if wanted or left < total else "",
            "text": f"{total - left} of {count(total, 'changed line')} read by a reviewer{why}", "button": "Review", "command": "watchdawg:review",
            "args": where.task(*[f"review what changed since commit {from_}" if from_ != "nothing" else "review all of this project with `scope --all .`, because it had no commit when this began"] * bool(from_))}


def begun_at(repo, last):
    """The commit on which the session's own work begins, if some of it is committed. That would be left out otherwise."""
    return "" if last == repo.commit("HEAD") else last[:10] or "nothing"


def compared(data, repo, root, files, grown, tree, where, start, last):
    """Was the behaviour of the old version held against that of the new one? Asked for after a clean-up, and offered whenever old code changed."""
    code = watch.of_code(files)
    old = [n for n in code if files[n][0] is not None]
    cleaned = [n for n in code if n in data["cleaned"].get(root, ())]
    wanted = sum(sum(grown[n]) for n in cleaned) >= 20
    if not old and not wanted:
        return None
    asked, same, differs = cleaned if wanted else old, set(), {}
    first, before = repo.ids(start, asked), [repo.ids(x, asked) for x in (start, last) if x]  # `prove` compares with a commit. What lay there uncommitted when the session began is in there as new
    now, run = repo.ids(tree, asked), books_of(repo)
    said = []
    if run:
        with contextlib.suppress(OSError):
            said = (run / "receipts.jsonl").read_text("utf-8", "replace").splitlines()[-50:]
    for line in said:
        with contextlib.suppress(ValueError):
            told_ = json.loads(line)
            if not isinstance(told_, dict) or told_.get("asked") != "same":
                continue
            there = told_.get("files")
            about = {n for n in asked if there.get(n) in [[was.get(n, ""), now.get(n, "")] for was in before]} if isinstance(there, dict) else set()
            how = json.dumps([told_.get(x) for x in ("run", "probe", "probes", "keep")])
            if about and told_.get("verdict") == "SAME":
                same |= about
                differs[how] = differs.get(how, set()) - about  # what another command saw stands
            elif about:
                differs[how] = about
    differs = set().union(*differs.values())
    from_ = begun_at(repo, last)
    gate = {"title": "Behaviour", "button": "Prove", "command": "watchdawg:prove", "args": where.task(*[f"the version from before is commit {from_}"] * (from_ not in ("", "nothing")))}
    if differs:
        gate.pop("button")
        open_ = any(first.get(n) != before[-1].get(n) for n in differs)
        return dict(gate, state="open" if wanted else "idle", brief="works differently", leave=LEAVE if wanted else "", text=f"Compared with before, and something works differently{' in ' + count(len(differs), 'file') if len(asked) > 1 else ''}. " + ("That may also come from what wasn't committed yet when this began. " if open_ else "") + "Is that meant?")
    if same.issuperset(asked):
        return dict(gate, state="good", brief="compared", text="Compared with before, and it works the same")
    some = f"Compared with before in {len(same)} of {count(len(asked), 'file')}. In the others the command noticed no fault" if same else "Cleaned up, but not compared with how it worked before" if wanted else "Not compared with how it worked before"
    return dict(gate, state="open" if wanted else "idle", brief="not compared" if wanted else "", leave=LEAVE if wanted else "", text=some)
