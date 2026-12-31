"""What the row above the prompt says (hooks/row draws it): what changed since the session began, and how far one can trust it.

What changed is worked out anew each time, from how the project was then and how it is now. What only the past can tell is kept: which checks ran on
which code (the hooks saw them), which versions were read (the books of the review), what was compared (the receipts of the proof), and what was settled."""

import contextlib
import difflib
import json
import os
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
    if data["hidden"]:
        return {"hidden": True}
    level = data["level"] or watch.held_to(data, home, [*watch.settings(watch.Folder(home or cwd), None)[:2], False])[0]
    seen = {root: project(event, memory, root, here) for root in list(data["since"])} if data["level"] != "off" else {}
    if event.get("ended"):
        data["answering"] = None
    projects = sorted((x for x in seen.values() if x), key=lambda x: (x["step"] is None, x["step"] or 0, bool(x["name"])))
    prompts = {watch.mark(watch.one(gate["prompt"])): x.pop("fix") for x in projects for gate in x["gates"] if gate["title"] == "Points" and gate.get("prompt")}
    data["fixes"] = dict([*data["fixes"].items(), *prompts.items()][-50:])
    sent = [watch.one(gate.get("prompt") or gate.get("args") or "") for x in projects for gate in x["gates"]]
    data["sent"] = list(dict.fromkeys([*data["sent"], *(watch.mark(x) for x in sent if x)]))[-300:]
    named, still = (sum(x["caught"][n] for x in projects) for n in (0, 1))
    if not projects:  # what was named and then undone. Not where nobody could look
        named, still = sum(sum(told(data, root).values()) for root in seen if root not in memory.blind), 0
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
        "more": [{"button": "Review", "command": "watchdawg:review"}] * (not projects) + [{"button": "Improve", "command": "watchdawg:improve"}] if home and level != "off" else [],
    }


def told(data, root):
    """What was pointed out in the files of this project that are still there."""
    return {k: n for k, n in data["named"].get(root, {}).items() if Path(root, k.partition("\t")[0]).is_file()}


def project(event, memory, root, here):
    """One project: what changed in it, and what is known about that. Nothing if nothing changed."""
    data, since, repo = memory.data, memory.data["since"][root], None
    if not Path(root).is_dir():  # a copy that was made for a while, and is gone
        del data["since"][root]
        return None
    try:
        repo = watch.project(memory, root, WAIT)
        level, rules, _ = watch.guarded(data, repo, root)
        if (data["level"] or level) == "off":
            return None
        tree = repo.tree()
        files, more = watch.changed(repo, since["tree"], tree)
        files = {n: x for n, x in files.items() if x[0] != x[1]}
        return worked_out(event, memory, repo, root, here, tree, files, more, rules) if files else None
    except (subprocess.TimeoutExpired, OSError):
        memory.blind.append(root)
    except SystemExit:
        if repo and repo.git("cat-file", "-e", since["tree"], check=False) is None:  # git has lost the beginning, so it begins anew
            watch.begin(data, repo, root)
        else:
            memory.blind.append(root)
    finally:
        if repo:
            repo.release()
    return None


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


def worked_out(event, memory, repo, root, here, tree, files, more, rules):
    data, since = memory.data, memory.data["since"][root]
    settle(event, data, root)
    grown = {n: size(*x) for n, x in files.items()}
    unread = nobody_read(memory, repo, root, files, grown)
    found = watch.everything(repo, files, "\n".join(data["words"]), watch.ready(rules))
    heavy = [(place(root, p, files.get(p.name, ("", ""))[1]), p) for p in found if slop.KINDS[p.kind][0]]
    stay = data["stay"].setdefault(root, [])
    if event.get("ended") == "answer" and not data["asks"] and (data["answering"] or [""])[0] == root:  # Fix was pressed. What it named and is still there, the agent has left with a reason
        there = Counter(k for k, _ in heavy)
        stay += (Counter(k for k in data["answering"][1] if there[k]) - Counter(stay)).elements()
    if event.get("do") == "leave" and event.get("root") == root and event.get("gate") == "Points":
        stay[:] = [k for k, _ in heavy]
    open_, left = Counter(stay), []
    for k, p in heavy:
        if open_[k]:
            open_[k] -= 1
        else:
            left.append((k, p))
    where = Where(root, here)
    light = [p for p in found if not slop.KINDS[p.kind][0]]
    gates = [points([p for _, p in left], light, len(heavy) - len(left), more, where), ran(data, repo, root, files, tree, where), read(files, grown, unread, more, since, repo, where), compared(data, repo, root, files, grown, tree, where, since)]
    gates = [x for x in gates if x]
    head = f"+{sum(x[0] for x in grown.values())} −{sum(x[1] for x in grown.values())} in {count(len(files) + more, 'file')}" + (f", in {where.name}" if where.name else "")
    kinds = sorted(watch.risks(files, grown))
    touches = f"touches {' and '.join(kinds)}" if kinds else ""
    known, now = told(data, root), Counter(f"{p.name}\t{p.kind}" for p in found)
    return {
        "root": root, "name": where.name, "text": head, "about": f"Since {time.strftime('%H:%M', time.localtime(since['when']))}: {head}" + (f". It {touches}" if touches else ""), "gates": gates,
        "step": next((n for n, x in enumerate(gates) if x["state"] in ("bad", "open") and x.get("button")), None),
        "report": "\n".join([f"**Watchdawg**: {head}" + (f", {touches}" if touches else ""), *(f"- [{SIGNS[x['state']]}] {x['title']}: {x['text']}" for x in gates)]),
        "fix": [root, [k for k, _ in left[:MOST_POINTS]]], "caught": (sum(known.values()), sum(min(n, now[k]) for k, n in known.items())),
    }


def settle(event, data, root):
    """The user presses "Leave as is" beside the checks or the behaviour of this project."""
    if event.get("do") == "leave" and event.get("root") == root:
        if event.get("gate") == "Checks":
            data["runs"] = [x for x in data["runs"] if x["good"] or all(c["root"] != root for c in x["checks"])]
        elif event.get("gate") == "Behaviour":
            data["cleaned"].pop(root, None)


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
    return {"title": "Points", "state": "bad", "brief": count(len(left), "point"), "text": ". ".join([f"{len(left)} left", *some]), "button": "Fix", "leave": True, "lines": lines(left),
            "prompt": "Watchdawg still finds something in these places. Put right what is a fault, and tell me in one line why the rest may stay. Then run the project's own checks.\n" + "\n".join(todo)}


def ran(data, repo, root, files, tree, where):
    """The project's own checks, as far as the hooks saw them run."""
    if not watch.of_code(files):
        return None
    def still(run):
        then = run.get("trees", {}).get(root)
        return bool(then) and (then == tree or not any(Path(n).suffix.lower() in look.CODE for n in repo.names(then, tree)) or not watch.of_code(watch.changed(repo, then, tree)[0]))
    known, tests = checks.state(data["runs"], root, still), watch.has_tests(repo)
    names = lambda some: ", ".join(f"`{look.clean(y, 80)}`" for y in checks.labels(some)[-3:])  # noqa: E731
    failed, passed = names(known["failed"]), names(known["passed"])
    again = ", " + " and ".join(f"`{look.clean(x.split(' -')[0], 80)}`" for x in checks.labels(known["failed"])[-3:]) + " too" if failed else ""
    gate = {"title": "Checks", "button": "Run checks", "prompt": f"Run the project's own checks{f' in {look.clean(root, 4096)}' if where.away else ''} on the code as it is now{again}, and tell me what they say. If one fails, find the cause and put it right."}
    if failed:
        return dict(gate, state="bad", brief=f"{checks.labels(known['failed'])[-1][:30]} failed", leave=True, text=f"{failed} failed, and nothing that covers it has passed since")
    if passed and (not tests or any(x["kind"] == "test" for x in known["passed"])):
        return dict(gate, state="good", brief=f"{checks.labels(known['passed'])[-1][:30]} passed", text=f"{passed} passed after the last change")
    if known["unclear"]:
        return dict(gate, state="open", brief="not checked", text=f"{names(known['unclear'])} ran, but its result couldn't be seen")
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


def nobody_read(memory, repo, root, files, grown):
    """{file: how many of its changed lines no reader has seen}"""
    known, seen = memory.data["read"].setdefault(root, {}), reviewed(repo)
    out = {}
    for n, (old, now) in files.items():
        kept = (repo.git("cat-file", "blob", known[n], check=False) or "") if n in known else None
        if n in seen and not unread(old, seen[n][1], kept, *seen[n]):
            kept = seen[n][1]  # up to here all is read, and the next review begins new books
            known[n] = repo.git("hash-object", "-w", "--stdin", given=kept).strip()
        out[n] = min(sum(grown[n]), unread(old, now, kept, *seen.get(n, ())))
    return out


def unread(old, now, kept, base=None, last=None, new_=(), gone_=0):
    """The changed lines of one file that nobody has read. kept: a version up to which all is read. base, last: what the review compared,
    and new_, gone_: which new lines and how many old ones in there no reader has answered for.
    A line counts as read only if the review showed it as changed. One that was there before its base was never shown."""
    gone, came = apart(old, now)
    more = 0
    if kept is not None:
        gone, came = gone - apart(old, kept)[0], came & apart(kept, now)[1]
    if last is not None:
        gone -= apart(old, last)[0] - apart(old, base)[0]
        still = {j + k for i, j, n in difflib.SequenceMatcher(None, rows(last), rows(now)).get_matching_blocks() for k in range(n) if i + k in new_}
        came &= apart(last, now)[1] | (set(range(len(rows(now)))) - apart(base, now)[1]) | still
    after = last if last is not None else kept
    if after is not None:  # what was read, and then went away again
        more = len((apart(after, now)[0] & apart(old, after)[1]) - set(new_))
    return len(gone) + len(came) + more + gone_


def reviewed(repo):
    """{file: (its text at the base of the review, its text in the last version that was listed, the new lines in there that nobody has read, and how many of the old ones)}, out of the books of the review."""
    run = books_of(repo)
    try:
        books = watchdawg.Repo.load(SimpleNamespace(run=run)) if run else None
        if not books or not any(p["done"] for t in books["tasks"] for p in t["pieces"]):
            return {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):  # they are missing or broken, so they show nothing
        return {}
    before, repo.asked = repo.env["GIT_ALTERNATE_OBJECT_DIRECTORIES"], set(books["asked"])
    objects = str(run / books["objects"])
    repo.env["GIT_ALTERNATE_OBJECT_DIRECTORIES"] += os.pathsep + (json.dumps(objects, ensure_ascii=False) if os.pathsep in objects else objects)
    text = lambda version, n: (repo.text(version, n) or "").replace("\r\n", "\n")  # noqa: E731
    out = {}
    try:
        new_, gone_ = {}, Counter()
        for f in watchdawg.changes(repo, books):
            left = [x for n, x in enumerate(f["lines"]) if n not in f["read"]]
            new_.setdefault(f["path"], set()).update(number - 1 for sign, number, _ in left if sign == "+")
            gone_[f["path"]] += sum(x[0] == "-" for x in left) or (not f["lines"] and not f["read"])
        for f in watchdawg.entries(repo, books, lambda path: watchdawg.start(books, path)):
            if not watchdawg.by_name(f["path"]):
                base = books["versions"][f["at"]]
                for n in {f["path"], f["was"]}:  # a file that moved is one row with two names
                    out[n] = (text(base, n), text(books["versions"][-1], n), new_.get(f["path"], ()) if n == f["path"] else (), gone_[f["path"]])
    except SystemExit:  # git lost what the books speak of
        return {}
    finally:
        repo.env["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = before
    return out


def new(unread_, grown):
    """The same as `grown`, for what nobody has read."""
    return {n: (min(k, grown[n][0]), 0) for n, k in unread_.items()}


def read(files, grown, unread_, more, since, repo, where):
    total, left = sum(map(sum, grown.values())), sum(unread_.values())
    if not total:
        return {"title": "Review", "state": "idle", "brief": "", "text": "There is no changed line to read"}
    if not left and not more:
        return {"title": "Review", "state": "good", "brief": "reviewed", "text": f"All {count(total, 'changed line')} were read" if total != 1 else "The changed line was read"}
    risky, code = watch.risks(files, new(unread_, grown)), any(Path(n).suffix.lower() in look.CODE for n in files)
    big = sum(unread_.values()) >= BIG_LINES or sum(map(bool, unread_.values())) + more >= BIG_FILES
    wanted, sore = risky or big and code, watch.dangerous([n for n in files if unread_[n] and Path(n).suffix.lower() not in watch.TEXTS])
    kinds = " and ".join(sorted(risky or sore))
    why = f". Unread lines touch {kinds}" if risky else "" if wanted else f". A small change, but it touches {kinds}" if sore else ". A small change, and nothing in it that looks sensitive"
    if more:
        why += f". {count(more, 'more file')} weren't counted"
    from_ = begun_at(repo, since)
    return {"title": "Review", "state": "open" if wanted else "idle", "brief": (f"{kinds}: " if risky else "") + f"{total - left} of {total} lines read" if wanted or left < total else "",
            "text": f"{total - left} of {count(total, 'changed line')} read by a reviewer{why}", "button": "Review", "command": "watchdawg:review",
            "args": where.task(*[f"review what changed since commit {from_}" if from_ != "nothing" else "review all of this project with `scope --all .`, because it had no commit when this began"] * bool(from_))}


def begun_at(repo, since):
    """The commit on which the session began, if there are others since. What is already committed would be left out otherwise."""
    return "" if since["head"] == repo.commit("HEAD") else since["head"][:10] or "nothing"


def compared(data, repo, root, files, grown, tree, where, since):
    """Was the behaviour of the old version held against that of the new one? Asked for after a clean-up, and offered whenever old code changed."""
    code = watch.of_code(files)
    old = [n for n in code if files[n][0] is not None]
    cleaned = [n for n in code if n in data["cleaned"].get(root, ())]
    wanted = sum(sum(grown[n]) for n in cleaned) >= 20
    if not old and not wanted:
        return None
    asked, same, differs = cleaned if wanted else old, set(), set()
    was, now, run = repo.ids(since["tree"], asked), repo.ids(tree, asked), books_of(repo)
    said = []
    if run:
        with contextlib.suppress(OSError):
            said = (run / "receipts.jsonl").read_text("utf-8", "replace").splitlines()[-50:]
    for line in said:
        with contextlib.suppress(ValueError):
            told_ = json.loads(line)
            there = told_.get("files") if isinstance(told_, dict) and told_.get("asked") == "same" else None
            about = {n for n in asked if there.get(n) == [was.get(n, ""), now.get(n, "")]} if isinstance(there, dict) else set()
            if about:
                if told_.get("verdict") == "SAME":
                    same |= about
                    differs = set() if about >= differs else differs
                else:
                    differs, same = differs | about, same - about
    from_ = begun_at(repo, since)
    gate = {"title": "Behaviour", "button": "Prove", "command": "watchdawg:prove", "args": where.task(*[f"the version from before is commit {from_}"] * (from_ not in ("", "nothing")))}
    if differs:
        gate.pop("button")
        return dict(gate, state="open" if wanted else "idle", brief="works differently", leave=wanted, text=f"Compared with before, and something works differently{' in ' + count(len(differs), 'file') if len(asked) > 1 else ''}. Is that meant?")
    if same.issuperset(asked):
        return dict(gate, state="good", brief="compared", text="Compared with before, and it works the same")
    some = f"Compared with before in {len(same)} of {count(len(asked), 'file')}. In the others the command noticed no fault" if same else "Cleaned up, but not compared with how it worked before" if wanted else "Not compared with how it worked before"
    return dict(gate, state="open" if wanted else "idle", brief="not compared" if wanted else "", leave=wanted, text=some)
