"""Stays beside the agent while it writes. Before the first edit it notes how the project looks, after each edit it looks at the new lines, and at the end at all of them.

Python's standard library and git, nothing else, and no model. It runs nothing of the project, blocks no edit and changes no file.
Its notes lie in a folder of its own in the computer's temporary folder, never in the project.
The agent's program starts it (hooks/claude.json) and hands it what is happening as JSON. If something goes wrong in here, the work goes on without it."""

import contextlib
import hashlib
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
SKILL = Path(__file__).resolve().parent.parent.parent
LEVELS = ("off", "on", "strict")
RULES = ".watchdawg/RULES.md"
OPENING = "Watchdawg looked at"
EDITS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
SLOW = 8  # seconds for one call of git. In a project where that isn't enough only the rules apply
MOST_FILES, MOST_CODE = 150, 4_000_000  # changed files that are looked at, and bytes of code in which copies are searched
CORRECTS = re.compile(r"^\W*(no|nope|stop|don'?t|never|again|wrong)\b[,.! ]|\b(i|we) (already |have |just )*(said|told you|asked you)\b|\byou (still|again|keep|always) \w+|\bwe (never|always|don'?t) \w+ (\w+ )*(here|in this)\b|\bhow (many times|often)\b", re.I)
CHECKS = r"\b(pytest|unittest|tox|nox|jest|vitest|mocha|ava|playwright|cypress|rspec|phpunit|pest|ctest|tsc|vue-tsc|mypy|pyright|ruff|eslint|biome|xcodebuild|gradlew?|mvnw?)\b|\b(npm|pnpm|yarn|bun|deno|cargo|go|dotnet|swift|mix|make|just|rake|composer|flutter|dart|zig|bazel|sbt)\s+(run\s+)?[\w:.-]*(test|check|lint|build|vet|clippy|typecheck|verify|ci|spec|analyze)"
RAN = re.compile(CHECKS + r"|\b(python[\d.]*|node|ruby|php|perl|deno|bun|tsx|ts-node|go run|cargo run|java|bash|sh)\s+(?!-V|--version)\S|(^|[;&|]\s*)\./\S|\bwatchdawg(\.py)?\W+(run|prove)\b|\bcurl\b.*\blocalhost\b")
CLEANS = re.compile(r"\b(refactor\w*|clean(ing|ed)?[ -]?up|simplif\w+|tid(y|ied)|restructur\w+|reorgani[sz]\w+|dedup\w*|split (it |this |them )?up)\b", re.I)
THINGS = r"(job|task|script|function|button|command|tool|hook|handler|routine|method|endpoint|step|policy|timer|worker|cron|queue)"
NOT_WANTED = re.compile(r"(?<!why )(\b(do|does|did) not|\b(don|doesn|didn|won|shouldn|mustn|can|couldn)['’]?t|\b(not|never|without|avoid|no|cannot))\s+((just|even|any|to|do|the|it|you|us|need|want|have|try|trying|going|start|be|time|able)\s+)*$", re.I)  # right before the word: "don't refactor"
TO_BE_BUILT = re.compile(rf"\b(add|write|create|build|make|need|want)\b.*\b{THINGS}\s+(that|which|to|for)\s+(?!be\s)(\w+\s+)?$", re.I)  # "a script to clean up"
A_NEW, THING = re.compile(r"(?<!do )(?<!run )(?<!finish )(?<!start )\b(an?|the|this|that|new|add|write|create|build)\s+$", re.I), re.compile(rf"\s+{THINGS}\b(?!\s+by\b)", re.I)  # "a cleanup job"
TEXTS = (".md", ".mdx", ".markdown", ".rst", ".adoc", ".txt")
PRESSED = "·"  # stands among the user's words for what a button sent, and is none
# A message that no person wrote: one that begins with a tag of the program, or is nothing but one tag with a name like theirs
PROGRAM = re.compile(r"<(task-notification|system-reminder|local-command-|command-|bash-|ci-monitor-event|side-sessions-event|teammate-message|agent-message)|(?s:<([a-z]\w*-[\w-]*)[\s>](?:(?!</\2>).)*</\2>\s*$)|\[SYSTEM NOTIFICATION|Another Claude session sent")
RULED = re.compile(r"\b(rules?|watch\w*|strict)\b", re.I)  # the user speaks about our own settings
# ... and wants less of them. That has to be said plainly: "strict mode", "a rule for discounts" and "watch mode" are about the code
LOOSENED = re.compile(r"\bwatchdawg\b|\bRULES\.md\b|\bwatch(ing)?\b\W{0,3}(is |to )?(off|on)\b|\b(off|stop|disable|end|pause)\b( \w+){0,2} watch(ing|er)?\b(?! mode)|\b(remove|drop|delete|change|loosen|forget|disable|ignore)\b( \w+){0,3} rules?\b", re.I)
FAILED = re.compile(r"\b[1-9]\d* (failed|failing|failures?|errors?)\b(?! \(\d+ fixed, 0 remaining\))|^(FAILED|FAIL)\b|\bfailures=[1-9]|\berror TS\d+:|^error\[", re.M)
MOVES = re.compile(r"\bgit\b.*\b(pull|merge|checkout|switch|rebase|cherry-pick)\b", re.S)


# ---------------------------------------------------------------- what it remembers


def home():
    """A folder that belongs to this user alone. On a shared computer somebody else could have made it first, and then it isn't used."""
    place = Path(tempfile.gettempdir()) / f"watchdawg-{os.getuid() if hasattr(os, 'getuid') else 'me'}"
    with contextlib.suppress(FileExistsError):
        place.mkdir(mode=0o700)
    found = place.lstat()
    if not stat.S_ISDIR(found.st_mode) or hasattr(os, "getuid") and (found.st_uid != os.getuid() or found.st_mode & 0o077):
        raise OSError(f"{place} belongs to somebody else")
    return place


class Memory:
    """What this session has seen. One at a time: an agent may make several edits at once."""

    def __init__(self, session):
        import watchdawg
        self.folder = home() / hashlib.sha256(session.encode()).hexdigest()[:16]
        self.folder.mkdir(mode=0o700, exist_ok=True)
        if watchdawg.fcntl:
            self.lock = os.open(str(self.folder), os.O_RDONLY)
            watchdawg.fcntl.flock(self.lock, watchdawg.fcntl.LOCK_EX)
        else:
            self.lock = watchdawg.Repo.wait_for_lock(self.folder / "lock")
        self.file = self.folder / "session.json"
        self.data = {"asked": [], "roots": {}, "told": [], "ran": [], "slow": [], "warned": [], "edits": 0, "held_up": False, "refused": [], "rule": False, "told_rules": False, "plain": "", "began": 0,
                     # for the row above the prompt (row.py), and kept until the session ends
                     "since": {}, "words": [], "runs": [], "named": {}, "read": {}, "cleaned": {}, "wish": False, "stay": {}, "fixes": {}, "answering": None, "asks": False, "sent": [], "held": {}, "moving": {}, "level": "", "here": None, "hidden": False, "drawn": False}
        with contextlib.suppress(OSError, ValueError):
            self.data.update(json.loads(self.file.read_text("utf-8")))

    def save(self):
        new = self.folder / "session.new"
        new.write_text(json.dumps(self.data, ensure_ascii=False), "utf-8", errors="backslashreplace")
        os.replace(str(new), str(self.file))

    def close(self):
        os.close(self.lock)


def project(memory, root, wait=SLOW):
    """The project as the review sees it too, but with everything that git has to write in our own folder."""
    import watchdawg
    place = memory.folder / hashlib.sha256(root.encode()).hexdigest()[:16]
    place.mkdir(exist_ok=True)
    os.chdir(root)
    return watchdawg.Repo(home=place, wait=wait)


def root_of(path):
    """The project that a file lies in, or none. Only looks for .git, because this is asked before every command."""
    path = Path(os.path.realpath(path))  # two ways to a folder are one project
    return next((str(x) for x in (path, *path.parents) if (x / ".git").exists()), "")


def places(event):
    """The projects that this step may change: that of the file, or of the folder a command runs in and those that it names."""
    given, cwd = event.get("tool_input") or {}, event.get("cwd") or os.getcwd()
    files = event.get("files") or [x for x in (given.get("file_path"), given.get("notebook_path")) if x]
    if files:
        return [x for x in dict.fromkeys(root_of(os.path.join(cwd, f)) for f in files) if x]
    found = [root_of(cwd)]
    with contextlib.suppress(ValueError):
        words = shlex.split(given.get("command", "")[:4000], comments=True)
        found += [root_of(p) for p in (os.path.join(cwd, os.path.expanduser(w.rstrip(";"))) for w in words[:200] if "/" in w or w in os.listdir(cwd)) if os.path.exists(p)]
    return list(dict.fromkeys(x for x in found if x))[:4]


def remember(memory, root):
    """How the project looks before the first step that may change it."""
    import guard
    data = memory.data
    if root in data["roots"] or root in data["slow"]:
        return
    try:
        repo = project(memory, root)
        *said, wrong = settings(repo, None)
        level, rules, free_ = held_to(data, root, [*said, free(repo)])
        level = data["level"] or level
        known, unknown = guard.uncommitted(root) if level != "off" else ([], [])
        data["roots"][root] = {"tree": repo.tree() if level != "off" else "", "level": level, "rules": rules, "said": said, "when": time.time(), "open": known + unknown, "free": free_, "freed": free(repo)}
        if level != "off" and root not in data["since"]:
            begin(data, repo, root, data["roots"][root]["tree"])
        data["warned"] += [x for x in wrong if x not in data["warned"]]
        repo.release()
    except (subprocess.TimeoutExpired, OSError, SystemExit):
        data["slow"].append(root)


def begin(data, repo, root, tree=None):
    """From here on the row above the prompt counts what changes in this project."""
    data["since"][root] = {"tree": tree or repo.tree(), "head": repo.commit("HEAD"), "when": time.time()}


def held_to(data, root, said):
    """[level, rules, no questions?] of a project. What the agent loosened there unasked doesn't count, until the user says so."""
    kept = data["held"].get(root)
    return [kept[0], [tuple(x) for x in kept[1]], kept[2]] if kept else said


def guarded(data, repo, root):
    """What holds in this project now. If the agent changed its rules without being asked, the user hears of it, and what it loosened stays."""
    kept, now = data["roots"].get(root), [*settings(repo, None)[:2], free(repo)]
    if kept and kept["level"]:
        level, rules = kept.get("said") or (kept["level"], kept["rules"])
        before, asked = [level, [tuple(x) for x in rules], kept.get("freed", now[2])], "\n".join(data["asked"])
        looser = LEVELS.index(now[0]) < LEVELS.index(before[0]) or not set(before[1]) <= set(now[1]) or now[2] and not before[2]
        if now != before and not (LOOSENED if looser else RULED).search(asked):
            said = f"{RULES} was changed, and you didn't ask for that"
            data["warned"] += [said] * (said not in data["warned"])
            if looser:
                data["held"].setdefault(root, before)
    return held_to(data, root, now)


def settings(repo, given):
    """How closely to look, and the project's own rules. They are read before the work begins, so that nobody can loosen them on the way."""
    file, wrong, rules = repo.root / RULES, [], []
    text = file.read_text("utf-8", "replace")[:20000] if file.is_file() and not file.is_symlink() else ""
    said = [x.lower() for x in (given or os.environ.get("CLAUDE_PLUGIN_OPTION_WATCH", ""), *re.findall(r"(?mi)^\W*watch:\s*(\w+)", text)[:1]) if x.lower() in LEVELS]
    for row in re.findall(r"(?mi)^\s*[-*]\s+never\s+(`.*)$", text):
        m = re.match(r"(`+)(.+?)\1(?:\s+in\s+`([^`]+)`)?\s*(?::\s*(.*))?$", row)
        try:
            re.compile(m[2])
            rules.append((m[2], m[3] or "", m[4] or "the project doesn't want this"))
        except (re.error, TypeError):
            wrong.append(f"{RULES} has a rule that can't be read: {row[:80]}")
    return "off" if "off" in said else "strict" if "strict" in said else "on", rules, wrong


def free(repo):
    """`Ask: off`: no question before commands that can't be taken back."""
    file = repo.root / RULES
    return bool(file.is_file() and not file.is_symlink() and re.search(r"(?mi)^\W*ask:\s*off\b", file.read_text("utf-8", "replace")[:20000]))


def ready(rules):
    """`src/**/*.ts` means what it means in .gitignore. No places: everywhere."""
    def places_(glob):
        out = "".join({"**/": "(.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}.get(x, re.escape(x)) for x in re.split(r"(\*\*/|\*\*|\*|\?)", glob))
        return re.compile(rf"^{'' if '/' in glob else '(.*/)?'}{out}(/.*)?$")
    return [(re.compile(wanted), places_(glob) if glob else re.compile(""), why) for wanted, glob, why in rules]


# ---------------------------------------------------------------- looking


def changed(repo, old, new=None):
    """{file: (text before, text now)} for what was written by hand since then, None where there is no file, and how many more there are."""
    import slop
    import watchdawg
    names = [n for n in sorted(repo.names(old, new or repo.tree())) if not n.startswith(".watchdawg/") and not watchdawg.by_name(n) and "\n" not in n]
    out = {}
    for n in names[:MOST_FILES]:
        before = repo.text(old, n)
        now = slop.read(repo, n) if (repo.root / n).is_file() else None
        if not any(x and ("\0" in x[:4000] or len(x) > 1_000_000) for x in (before, now)):
            out[n] = tuple(x and x.replace("\r\n", "\n") for x in (before, now))
    return out, max(0, len(names) - MOST_FILES)


def everything(repo, files, request, rules):
    """All points for a change: in each file, across them, and beside them."""
    import facts
    import look
    import slop
    found, added, gone = [], {}, {}
    for n, (old, text) in files.items():
        came, lost = slop.fresh(old or "", text or "")
        added[n], gone[n] = (came if text else set()), lost
        if text:
            found += slop.points(n, text, old or "", rules, came) + slop.twins(repo, n, text, old or "", came)
    found += slop.change(repo, files, request, facts.Project(repo))
    code = [n for n in files if Path(n).suffix.lower() in look.CODE]
    if code and sum(map(len, added.values())) >= 5:
        names = [n for n in repo.git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0") if Path(n).suffix.lower() in look.CODE and not look.MADE.search(n)]
        if sum(os.path.getsize(str(repo.root / n)) for n in names if (repo.root / n).is_file()) <= MOST_CODE:
            twice = {(p.name, p.line) for p in found if p.kind == "exists"}
            for kind, leads in zip(("copy", "drifted"), look.beside(repo.root, added, 6, gone, git=repo.start, env=repo.env)):
                for text in leads:
                    m = re.match(r"(.+?):(\d+)-(\d+) (.*)$", text)
                    if m and not any(name == m[1] and int(m[2]) <= line <= int(m[3]) for name, line in twice):
                        found.append(slop.Point(kind, m[1], int(m[2]), f"to line {m[3]}: it {m[4]}"))
    return found


def key(point, root, text):
    """A point stays the same one when lines are put in above it."""
    lines = (text or "").split("\n")
    row = lines[point.line - 1].strip() if 0 < point.line <= len(lines) else ""
    return hashlib.sha256("\0".join((root, point.kind, point.name, row or point.what)).encode("utf-8", "replace")).hexdigest()[:16]


# ---------------------------------------------------------------- what happens


def rules_text():
    """The part of the skill that holds while code is written."""
    text = (SKILL / "watch" / "SKILL.md").read_text("utf-8")
    return re.search(r"(?ms)^## While you write\n(.*?)(?=^## |\Z)", text)[1].strip()


def on_start(event, memory):
    """A new session, one that goes on after its history was shortened, or a helper: each begins without the rules."""
    if event["hook_event_name"] == "SessionStart":
        memory.data["here"] = root_of(event.get("cwd") or os.getcwd())
        for old in home().iterdir():  # what sessions left behind that nobody ended
            if old != memory.folder and time.time() - old.stat().st_mtime > 7 * 86400:
                away(old)
    root = root_of(event.get("cwd") or os.getcwd())
    level = memory.data["level"] or (settings(Folder(root), None)[0] if root else os.environ.get("CLAUDE_PLUGIN_OPTION_WATCH", "on"))
    if level != "off":
        memory.data["told_rules"] = True
        return context(event, "Watchdawg is beside you while you write code. These rules hold for all code in this session:\n\n" + rules_text())


class Folder:
    def __init__(self, root):
        self.root = Path(root)


def one(text):
    """The same words, however the lines are broken."""
    return " ".join(text.split())


def on_prompt(event, memory):
    said = event.get("prompt") or ""
    if not said.strip() or PROGRAM.match(said.lstrip()) or said.lstrip().startswith(OPENING):
        return None
    data = memory.data
    command = re.match(r"\s*/watchdawg:(?!watch\b)\w+", said)  # its name is no word about our own rules. That of `watch` is one
    words = said[command.end():] if command else said
    if not data["asked"]:
        data["wish"] = False
    data["answering"] = None
    if not words.strip() or mark(one(words)) in data["sent"]:  # a button was pressed, now or earlier. The names of files and folders in there are no words of the user, and allow nothing
        data["asked"] = [*data["asked"], PRESSED][-6:]
        if not command:
            data["answering"] = data["fixes"].get(mark(one(words)))
        return None
    data["asked"], data["words"] = [*data["asked"], words[:3000]][-6:], [*data["words"], words[:3000]][-40:]
    data["wish"] |= tidying([words[:3000]])
    data["refused"] = [[command, True] for command, _ in data["refused"]][-20:]  # the user has spoken since
    if LOOSENED.search(words):
        data["held"] = {}
    if CORRECTS.search(said[:400]) and data["told_rules"] and not data["rule"]:
        data["rule"] = True
        return context(event, "Watchdawg: this may be a correction that holds beyond this request. If it is, do what the user asks first. Then offer in one line to keep it: a line in .watchdawg/RULES.md if a pattern can find it, else in the project's file for agents. Write it only if they say yes. If it isn't, don't mention this.")


def before(event, memory):
    data = memory.data
    for root in places(event):
        remember(memory, root)
    command = (event.get("tool_input") or {}).get("command")
    if event.get("tool_name") in EDITS or not isinstance(command, str):
        return None
    import guard
    data["began"] = time.time()
    if MOVES.search(command):
        come(memory, [x for x in places(event) if x in data["since"]])
    root = root_of(event.get("cwd") or os.getcwd())
    kept = data["roots"].get(root) or {}
    if kept.get("level") == "off" or kept.get("free") or [command, True] in data["refused"] or wanted(command, data["asked"]):
        return None
    why = guard.reason(command, event.get("cwd") or os.getcwd(), {r: x.get("open", []) for r, x in data["roots"].items()})
    if why:
        data["refused"] = [x for x in data["refused"] if x[0] != command] + [[command, False]]
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": "Watchdawg: " + why}}


def wanted(command, asked):
    """The user wrote this very command, or named what is special about it."""
    said = " ".join(" ".join(asked).split()).lower()
    return " ".join(command.split()).lower() in said or any(x in command.lower() and x in said for x in ("--no-verify", "--hard", "--force", "git clean", "stash drop", "stash clear")) or "force" in said and "push" in said and "push" in command


def after(event, memory):
    """An edit was made: look at the lines that are new in this file. A command was run: note how it ended."""
    data, given, answer = memory.data, event.get("tool_input") or {}, event.get("tool_response")
    base = event.get("cwd") or ""
    if event.get("tool_name") not in EDITS:
        import checks
        import guard
        command = guard.no_texts(given.get("command", ""))
        if not data["plain"] and data["began"] and data["level"] != "off" and any(ungoverned(base, x) for x in written(base, command, data["began"])):
            data["plain"] = base
        if data["moving"]:
            came(memory)
        if re.search(r"\bwatchdawg(\.py)?\b.*\bcover\b", command):  # what was read is noted now: the next review begins new books
            import row
            row.board(event, memory)
        if event.get("is_interrupt"):  # the user stopped it, so it says nothing
            return None
        found = checks.found(command, base, root_of)
        if found or RAN.search(command):
            printed = str(answer.get("stdout", "")) + str(answer.get("stderr", "")) if isinstance(answer, dict) else ""
            well = event["hook_event_name"] == "PostToolUse"
            good, tool = well and not FAILED.search(printed[-20000:]), RAN.search(command)
            told = event.get("error") if isinstance(event.get("error"), str) else ""
            roots = {x["root"] for x in found} or {root_of(x[0]) for x in checks.steps(command, base)}
            run = {"what": given["command"][:200], "tool": tool[0].lower() if tool else found[0]["label"], "good": good, "when": time.time(), "edits": data["edits"], "roots": sorted(roots)}
            data["ran"] = [*data["ran"], run][-30:]
            # One in the background ends later, and one that isn't installed has checked nothing
            if found and not given.get("run_in_background") and (well or not checks.NOT_THERE.search(printed + told)):
                rows = [dict(x, good=checks.verdict(good, printed, command, x)) for x in found]
                data["runs"] = [*data["runs"], {"good": good, "when": run["when"], "checks": rows, "trees": trees(memory, {x["root"] for x in found})}][-100:]
            return None if good else stuck(event, data)
        return None
    if event["hook_event_name"] == "PostToolUseFailure":
        return None
    data["edits"] += 1
    files = event.get("files") or [given.get("file_path") or given.get("notebook_path") or ""]
    data["plain"] = data["plain"] or data["level"] != "off" and next((base for f in files if ungoverned(base, f)), "") or ""
    notes = [x for x in (edited(memory, base, f) for f in files if f) if x]
    if notes:
        return context(event, "Watchdawg, about the lines you just wrote:\n" + "\n".join(notes) + "\nPut right what is true. What is right as it stands stays, with its reason beside it.")


def trees(memory, roots):
    """How these projects look at this moment."""
    out = {}
    for root in roots:
        if root in memory.data["since"]:
            with contextlib.suppress(subprocess.TimeoutExpired, OSError, SystemExit):  # then nobody knows which code that check saw, and it doesn't count
                repo = project(memory, root)
                out[root] = repo.tree()
                repo.release()
    return out


def come(memory, roots):
    """Before git brings other versions of the files: how do they look?"""
    data = memory.data
    data["moving"] = {root: [tree, project(memory, root).commit("HEAD")] for root, tree in trees(memory, roots).items()}


def came(memory):
    """After `git pull` and the like: what came from commits that are older than our beginning is nobody's work of today. There, the beginning moves along."""
    data, moving = memory.data, memory.data["moving"]
    data["moving"] = {}
    for root, (old, head) in moving.items():
        with contextlib.suppress(subprocess.TimeoutExpired, OSError, SystemExit):  # then it counts as changed, as before
            repo = project(memory, root)
            new, now = repo.tree(), repo.commit("HEAD")
            changed_ = repo.names(old, new) if head and now != head else ()
            for start in (data["since"].get(root), data["roots"].get(root)) if changed_ else ():
                if start and start["tree"]:
                    rows = repo.git("log", "--no-renames", "--no-merges", "--name-only", "-z", "--format=%x01%ct", f"{head}...{now}").split("\x01")[1:]
                    late, all_ = set(), set()
                    for when, names in ((x.partition("\0")[0].strip(), x.partition("\0")[2].strip("\n\0")) for x in rows):
                        names = {n.lstrip("\n") for n in names.split("\0") if n.strip()}
                        all_ |= names
                        late |= names if int(when) >= int(start["when"]) else set()  # git counts in whole seconds
                    theirs = (changed_ & all_) - late - repo.names(start["tree"], old)  # and nobody had touched it here
                    if theirs == repo.names(start["tree"], new) and "head" in start:
                        start["head"] = now
                    start["tree"] = repo.mixed(start["tree"], new, theirs)
            repo.release()


def written(base, command, since):
    """Code that a command wrote, as far as it names the file or left it right in its folder."""
    import look
    if not base or root_of(base):
        return []
    words = [x.lstrip("<>").rstrip(";") for x in command[:4000].split()[:200]]
    with contextlib.suppress(OSError):
        words += os.listdir(base)[:2000]
    out = []
    for x in dict.fromkeys(words):
        with contextlib.suppress(OSError, ValueError):
            if Path(x).suffix.lower() in look.CODE and os.path.getmtime(os.path.join(base, x)) >= since - 0.05:  # some clocks for files run a little behind
                out.append(x)
    return out


def ungoverned(base, name):
    """Code in the user's own folder, and no git there: nothing can be compared, and somebody who waits for a word from us should know why."""
    import look
    file = Path(os.path.realpath(os.path.join(base, name)))
    return bool(base and name) and file.suffix.lower() in look.CODE and Path(os.path.realpath(base)) in file.parents and not root_of(file) and settings(Folder(base), None)[0] != "off"


def stuck(event, data):
    """The same check failed again and again, with edits in between. Then the next guess helps less than a look at the cause."""
    fails, last = 0, None
    for x in reversed(data["ran"]):
        if x.get("tool") != data["ran"][-1].get("tool"):
            continue
        if x["good"]:
            break
        if x["edits"] != last:
            fails, last = fails + 1, x["edits"]
    if fails in (3, 6) and data["ran"][-1]["edits"] != (data["ran"][-2]["edits"] if len(data["ran"]) > 1 else None):
        return context(event, f"Watchdawg: this has failed {fails} times now, with a new change each time. Don't try another one yet. Write down what you know for sure and what you only assume. Find the smallest case that fails, and follow the wrong value back to where it begins. Take back the attempts that didn't help. "
                       + ("If the cause still isn't clear, or if each repair breaks something else, the approach may be wrong: tell the user what you found, and ask." if fails == 3 else "Stop here and tell the user: what fails, what you tried, and what you would need to know."))


def edited(memory, base, name):
    """What stands out in the new lines of one file."""
    import slop
    import watchdawg
    data, file = memory.data, Path(os.path.realpath(os.path.join(base, name)))
    root = root_of(file)
    kept = data["roots"].get(root)
    if not kept or kept["level"] == "off" or not file.is_file():
        return None
    name = file.relative_to(root).as_posix()
    if name.startswith(".watchdawg/") or watchdawg.by_name(name):
        return None
    repo = project(memory, root)
    if repo.git("check-ignore", "-q", "--", name, check=False) is not None:
        return None
    text, old = slop.read(repo, name).replace("\r\n", "\n"), (repo.text(kept["tree"], name) or "").replace("\r\n", "\n")
    new = slop.fresh(old, text)[0]
    found = slop.points(name, text, old, ready(kept["rules"]), new) + slop.twins(repo, name, text, old, new) + slop.bar(name, old, text, "\n".join(data["asked"]))
    repo.release()
    fresh = [p for p in found if slop.KINDS[p.kind][1] and key(p, root, text) not in data["told"]]
    if fresh:
        data["told"] += [key(p, root, text) for p in fresh]
        note(data, root, [p for p in found if slop.KINDS[p.kind][1]])
        return slop.shown(fresh, 8)


def note(data, root, points):
    """How many points of each kind were named in each file, at most at once. So one that was only reworded counts once."""
    there, now = data["named"].setdefault(root, {}), {}
    for p in points:
        now[f"{p.name}\t{p.kind}"] = now.get(f"{p.name}\t{p.kind}", 0) + 1
    there.update({k: max(n, there.get(k, 0)) for k, n in now.items()})


def gather(event, memory, root):
    """What changed in one project since the request, and all that stands out in it: (files, points)."""
    kept, data = memory.data["roots"][root], memory.data
    if kept["level"] == "off":
        return {}, []
    try:
        repo = project(memory, root)
        files, _ = changed(repo, kept["tree"])
        guarded(data, repo, root)
        found = everything(repo, files, "\n".join(data["asked"]), ready(kept["rules"])) + unproven(repo, root, files, data, event.get("last_assistant_message") or "") if files else []
        found += unseen(files, data["ran"]) if kept["level"] == "strict" else []
        repo.release()
        return files, found
    except (subprocess.TimeoutExpired, OSError, SystemExit):
        data["slow"].append(root)
        return {}, []


def at_end(event, memory):
    """The agent says that it's done. Look at everything once more, and hold it up once if something is there."""
    import row
    import slop
    data, points, files, strict, grown = memory.data, [], 0, False, {}
    cwd = event.get("cwd") or os.getcwd()
    data["asks"] = (event.get("last_assistant_message") or "").rstrip(" *_\n").endswith("?")  # then it hasn't answered yet
    data["here"] = root_of(cwd) if root_of(cwd) == root_of(os.environ.get("CLAUDE_PROJECT_DIR") or cwd) else ""  # the shell went elsewhere: then each project is named
    all_ = {root: gather(event, memory, root) for root in list(data["roots"])}
    for root, (changes, found) in all_.items():
        points += [(key(p, root, (changes.get(p.name) or ("", ""))[1]), p, root) for p in found]
        files += len(changes)
        grown[root] = {n: row.size(old, new) for n, (old, new) in changes.items()}
        strict |= data["roots"][root]["level"] == "strict"
    heavy = [x for x in points if slop.KINDS[x[1].kind][0]]
    lines = sum(new for each in grown.values() for new, _ in each.values())
    changed_ = {root: changes for root, (changes, _) in all_.items()}
    if event.get("status") not in (None, "completed"):  # the user stopped it, or it broke
        return None
    if event.get("stop_hook_active") or data["held_up"] and "loop_count" in event:  # it was held up once, and that is enough
        return settle(memory, heavy, (), changed_, grown)  # also what came after that: the agent won't hear of it any more, so the user does
    raised = heavy + [x for x in points if x not in heavy and x[0] not in data["told"]]
    strict = strict and any(x != PRESSED for x in data["asked"]) and (lines >= 30 or files >= 3)
    if not raised and not strict:
        return settle(memory, [], set().union(*(risky(memory, root, changes, grown[root]) for root, changes in changed_.items())), changed_, grown)
    data["held_up"], data["told"] = True, [*data["told"], *(k for k, _, _ in raised)][-2000:]
    for root in all_:
        note(data, root, [p for _, p, r in raised if r == root and p.kind != "claim"])
    say = [f"{OPENING} what changed since the request ({files} file{'s' * (files != 1)}, {lines} new lines). Before you finish:"]
    for root in dict.fromkeys(root for _, _, root in raised):
        say += [f"In {root}:"] * (len(all_) > 1) + [slop.shown([p for _, p, r in raised if r == root])]
    if strict:
        say.append("Go back to what was asked, and hold the change against it. Is every part of it there, is each rule kept, and is anything in the change that nobody asked for?\n" + "\n".join("> " + x for x in "\n".join(x for x in data["asked"] if x != PRESSED)[-2500:].split("\n")))
    say.append("Put right what is true. What is right as it stands stays: tell the user in one line why. Then finish. You are held up only once.")
    return {"decision": "block", "reason": "\n".join(say)[:9500]}


def of_code(files):
    """The files of code among them in which more than a comment changed."""
    import look
    import slop
    bare = lambda text, n: "".join(slop.blank(text or "", n, "c").split())  # noqa: E731
    return [n for n, (old, text) in files.items() if Path(n).suffix.lower() in look.CODE and bare(old, n) != bare(text, n)]


def has_tests(repo):
    import look
    return any(look.TEST.search(n) for n in repo.git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0") if Path(n).suffix.lower() in look.CODE)


def unproven(repo, root, files, data, said):
    """What the agent says about its checks, beside what was really run after the last change."""
    import checks
    import facts
    import look
    import slop
    code = [n for n in of_code(files) if files[n][1] is not None]
    if not code:
        return []
    last = max(code, key=lambda n: os.path.getmtime(str(repo.root / n)))
    since = [x for x in data["ran"] if x["when"] >= os.path.getmtime(str(repo.root / last)) and root in x.get("roots", [root])]
    claim, failed = facts.said(said), checks.labels(checks.state(data["runs"], root, bool)["failed"])
    if since and since[-1]["good"]:
        what = f"`{look.clean(failed[-1], 80)}` failed, and nothing that covers it has passed since" if claim and failed else ""
    elif since:
        what = f"the last run after the change failed: `{look.clean(since[-1]['what'], 80)}`" if claim else ""
    elif claim:
        what = f"you say `{look.clean(claim[0][1], 80)}`, and nothing was run since this file was changed"
    else:
        what = "the project has tests, and nothing was run since this file was changed" if has_tests(repo) else ""
    own = own_checks(repo) if what else []
    if own:
        what += f". Its own checks: {', '.join(f'`{x}`' for x in own)}"
    return [slop.Point("claim", last, 1, what)] if what else []


def own_checks(repo):
    """The commands with which this project checks itself, as far as it says so in the usual places."""
    import facts
    import slop
    out, there = [], lambda n: (repo.root / n).is_file()  # noqa: E731
    if there("package.json"):
        tool = "pnpm" if there("pnpm-lock.yaml") else "yarn" if there("yarn.lock") else "bun" if there("bun.lock") or there("bun.lockb") else "npm"
        out += [f"{tool} run {k}" for k in facts.table(facts.package(slop.read(repo, "package.json")), "scripts") if re.fullmatch(r"test|lint|type-?check|check(-types)?|tsc", k)]
    out += [f"make {x}" for x in re.findall(r"(?m)^(test|check|lint)\s*:", slop.read(repo, "Makefile"))]
    if not out:
        out = [x for n, x in (("Cargo.toml", "cargo test"), ("go.mod", "go test ./..."), ("pytest.ini", "pytest"), ("tox.ini", "tox")) if there(n)] or ["pytest"] * ("[tool.pytest" in slop.read(repo, "pyproject.toml"))
    return out[:4]


def unseen(files, ran):
    """New tests that nobody has seen fail. Whether they notice a fault isn't known then."""
    import slop
    new = [(n, i) for n, (old, text) in files.items() if text and slop.TESTS.search(n) for i in sorted(slop.fresh(old or "", text)[0]) if re.search(r"^\s*(async )?(def test|(it|test)\(|func Test)", text.split("\n")[i - 1])]
    return [slop.Point("unseen", *new[0], f"{len(new)} new test{'s' * (len(new) > 1)}, and no run failed since the request")] if new and all(x["good"] for x in ran) else []


def dangerous(names):
    """Kinds of code where a mistake is expensive, going by the names of the files."""
    import watchdawg
    return {kind for kind, path, _ in watchdawg.SIGNALS if kind in watchdawg.SEVERE for n in names if re.search(path, n, re.I) and not re.search(watchdawg.TESTS, n, re.I)}


def risks(files, grown):
    """The kinds of sensitive code in which 20 new lines or more were written. A text about money moves none."""
    sore = [n for n in files if Path(n).suffix.lower() not in TEXTS and dangerous([n])]
    return dangerous(sore) if sum(grown[n][0] for n in sore) >= 20 else set()


def mark(text):
    return "" if text is None else hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]


def risky(memory, root, files, grown):
    """The kinds of sensitive code in this change that nobody has reviewed."""
    kinds = risks(files, grown)
    if kinds and Path(root, ".watchdawg/run/scope.json").is_file():
        import row
        with contextlib.suppress(subprocess.TimeoutExpired, OSError, SystemExit):
            repo = project(memory, root)
            kinds = risks(files, row.new(row.nobody_read(memory, repo, root, files, grown), grown))
            repo.release()
    return kinds


def tidying(asked):
    """Does the user want a clean-up? "Don't refactor anything" and "add a cleanup job" ask for none. In doubt they do, because it's only an offer."""
    for text in asked:
        for m in CLEANS.finditer(text):
            before = re.split(r"[.,;:!?\n]", text[:m.start()])[-1]
            if not (NOT_WANTED.search(before) or TO_BE_BUILT.search(before) or A_NEW.search(before) and THING.match(text[m.end():])):
                return True
    return False


def on_row(event, memory):
    """hooks/row asks what to show: at the start, after each turn, and when one of its own buttons was pressed. `do` is that button, and `root` the project it belongs to."""
    import row
    data, do, root = memory.data, event.get("do"), event.get("root")
    data["drawn"] = bool(event.get("drawn"))
    if do in LEVELS:
        relevel(memory, do, event.get("cwd") or os.getcwd())
    elif do == "fresh" and root in data["since"]:
        for name in ("named", "stay", "cleaned", "read"):
            data[name].pop(root, None)
        data["runs"] = [x for x in data["runs"] if all(c["root"] != root for c in x["checks"])]
        repo = project(memory, root)
        begin(data, repo, root)
        repo.release()
    elif do in ("hide", "show"):
        data["hidden"] = do == "hide"
    if event.get("ended") not in (None, "answer"):
        data["answering"] = None  # it was stopped, so it explained nothing
    return row.board(event, memory)


def relevel(memory, level, cwd):
    """How closely to look from now on, in this session, also when the agent is in the middle of its work. The project's own level is no choice of the user's."""
    data, here = memory.data, root_of(cwd)
    data["level"] = "" if level == held_to(data, here, [*settings(Folder(here or cwd), None)[:2], False])[0] else level
    for root, kept in data["roots"].items():
        repo = project(memory, root)
        kept["level"] = data["level"] or held_to(data, root, [*settings(repo, None)[:2], False])[0]
        if kept["level"] != "off":
            kept["tree"] = kept["tree"] or repo.tree()
            if root not in data["since"]:
                begin(data, repo, root, kept["tree"])
        repo.release()


def settle(memory, left, risky, changes, grown):
    """The work ends here. The user hears what is still there, and the next request begins from what lies in the folder then."""
    data, said = memory.data, []
    if left:
        said.append("Watchdawg: the agent is done, and this is still there. " + "; ".join(f"{p.name}:{p.line} {p.what}" for _, p, _ in left[:4]) + (f"; and {len(left) - 4} more" if len(left) > 4 else ""))
    new = sorted(set(risky) - set(data["warned"]))
    if new and (data["hidden"] or not data["drawn"]):  # else the row says so
        said.append(f"Watchdawg: this change touches {' and '.join(new)}. Before you merge it, /watchdawg:review reads every line.")
        data["warned"] += new
    slow = [x for x in data["slow"] if x not in data["warned"]]
    if slow:
        said.append(f"Watchdawg: git takes too long in {slow[0]}, so there only the rules apply and nothing is checked.")
        data["warned"] += slow
    if data["plain"] and root_of(data["plain"]):  # it was put under git on the way
        data["plain"] = ""
    if data["plain"] and data["plain"] not in data["warned"]:
        said.append(f"Watchdawg: {Path(data['plain']).name} isn't under git, so there only the rules apply and nothing is checked. In a project with git it looks at each change.")
        data["warned"].append(data["plain"])
    odd = [x for x in data["warned"] if x.startswith(RULES)]
    if odd:
        said.append("Watchdawg: " + odd[0])
        data["warned"] = [x for x in data["warned"] if x not in odd]
    if data["wish"]:  # the row asks for a proof until each of these was compared
        for root, files in changes.items():
            data["cleaned"][root] = sorted({*data["cleaned"].get(root, ()), *(n for n in of_code(files) if any(grown[root][n]))})
    data.update(roots={}, asked=[], ran=[], edits=0, held_up=False, refused=[])
    return {"systemMessage": "\n".join(said)[:2000]} if said else None


def over(event, memory):
    memory.close()  # Windows takes no file away that is still open
    away(memory.folder)


def away(folder):
    """Git writes files that are read-only, and Windows deletes none of those until that is changed."""
    import prove
    try:
        prove.remove(folder)
    except OSError:  # another session was quicker, or it goes with the next one that starts after a week
        pass


def context(event, text):
    return {"hookSpecificOutput": {"hookEventName": event["hook_event_name"], "additionalContext": text[:9500]}}


STEPS = {"SessionStart": on_start, "SubagentStart": on_start, "UserPromptSubmit": on_prompt, "PreToolUse": before, "PostToolUse": after, "PostToolUseFailure": after, "Stop": at_end, "SessionEnd": over, "Row": on_row}


def by_hand(repo, args):
    """`watchdawg watch`: the same look at uncommitted work, for agents that can't be watched, and for people."""
    import slop
    old, _ = repo.meant(args.old or "HEAD")
    if args.old and old:  # what others did there in the meantime is no part of this work
        old = (repo.git("merge-base", old, "HEAD", check=False) or old).strip()
    if args.old and not old:
        print(f"can't find {args.old}")
        return 2
    level, rules, wrong = settings(repo, "on")
    files, more = changed(repo, old or repo.git("mktree").strip())
    found = everything(repo, files, args.request or "", ready(rules)) if files else []
    if args.json:
        print(json.dumps([dict(p._asdict(), heavy=slop.KINDS[p.kind][0], do=slop.KINDS[p.kind][2]) for p in found], indent=1))
        return 1 if any(slop.KINDS[p.kind][0] for p in found) else 0
    if args.github:  # notes that GitHub shows beside the lines of a pull request
        tidy = lambda x: x.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")  # noqa: E731
        for p in found:
            print(f"::{'error' if slop.KINDS[p.kind][0] else 'warning'} file={tidy(p.name).replace(',', '%2C').replace(':', '%3A')},line={p.line},title=Watchdawg%3A {p.kind}::{tidy(p.what)}. {tidy(slop.KINDS[p.kind][2])}")
    for text in wrong + ([slop.shown(found, 60)] if found and not args.github else []):
        print(text)
    print(f"Looked at {len(files)} changed file{'s' * (len(files) != 1)}. {len(found)} point{'s' * (len(found) != 1)}" + (f". {more} more files weren't looked at" if more else "") if files else "Nothing has changed")
    return 1 if any(slop.KINDS[p.kind][0] for p in found) else 0


def main():
    """Nothing that goes wrong in here may stop the agent's work or fill its context. But the user hears of it, once in a session."""
    raw, answer, memory = {}, None, None
    try:
        raw = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
        import hosts
        event = hosts.read(raw)
        sys.pycache_prefix = str(home() / "python")  # so that each start is quick, and nothing is written beside the program
        memory = Memory(str(event.get("session_id") or "none"))
        sys.dont_write_bytecode = False
        with open(os.devnull, "w") as nothing, contextlib.redirect_stdout(nothing):
            step = STEPS.get(event.get("hook_event_name"))
            answer = step and step(event, memory)
            if event.get("hook_event_name") != "SessionEnd":
                memory.save()
    except (Exception, SystemExit) as why:
        print(f"watchdawg: {type(why).__name__}: {why}", file=sys.stderr)
        if os.environ.get("WATCHDAWG_DEBUG"):
            raise
        answer = broken(memory, why)
    with contextlib.suppress(Exception):  # whatever happened: an answer that Cursor waits for has to come
        import hosts
        answer = hosts.write(raw, answer)
    if answer:
        print(json.dumps(answer))
    return 0


def broken(memory, why):
    """A guard that has stopped working and says nothing is worse than none."""
    with contextlib.suppress(Exception):
        mark = memory.folder / "broken"
        if not mark.exists():
            mark.touch()
            at = why.__traceback__
            while at.tb_next:
                at = at.tb_next
            return {"systemMessage": f"Watchdawg stumbled ({type(why).__name__} in {Path(at.tb_frame.f_code.co_filename).name}:{at.tb_lineno}), so it may have missed something in this session. Your work goes on. Please report it: https://github.com/grayylabs/watchdawg/issues"}
    return None


if __name__ == "__main__":
    sys.modules["watch"] = sys.modules["__main__"]  # row.py asks for it by this name
    sys.exit(main())
