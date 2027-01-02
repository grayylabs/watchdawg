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
SHAPE = 5  # of what is remembered. Notes that another version of Watchdawg made in the middle of a session are begun anew
READERS = ("Explore", "Plan", "web-fetch", "claude-code-guide", "watchdawg:reader", "watchdawg:runner")  # helpers that write no code of the project
SLOW = 8  # seconds for one call of git. In a project where that isn't enough only the rules apply
MOST_FILES, MOST_TEXT, MOST_CODE = 150, 600_000, 4_000_000  # changed files that are looked at, characters in them after which no other one is, and bytes of code in which copies are searched
CORRECTS = re.compile(r"^\W*(no|nope|stop|don'?t|never|again|wrong)\b[,.! ]|\b(i|we) (already |have |just )*(said|told you|asked you)\b|\byou (still|again|keep|always) \w+|\bwe (never|always|don'?t) \w+ (\w+ )*(here|in this)\b|\bhow (many times|often)\b", re.I)
CHECKS = r"\b(pytest|unittest|tox|nox|jest|vitest|mocha|ava|playwright|cypress|rspec|phpunit|pest|ctest|tsc|vue-tsc|mypy|pyright|ruff|eslint|biome|xcodebuild|gradlew?|mvnw?)\b|\b(npm|pnpm|yarn|bun|deno|cargo|go|dotnet|swift|mix|make|just|rake|composer|flutter|dart|zig|bazel|sbt)\s+(run\s+)?[\w:.-]*(test|check|lint|build|vet|clippy|typecheck|verify|ci|spec|analyze)"
RAN = re.compile(CHECKS + r"|\b(python[\d.]*|node|ruby|php|perl|deno|bun|tsx|ts-node|go run|cargo run|java|bash|sh)\s+(?!-V|--version)\S|(^|[;&|]\s*)\./\S|\bwatchdawg(\.py)?\W+(run|prove)\b|\bcurl\b.*\blocalhost\b")
NO = re.compile(r"(?<!-)\b(no|nope|not|never|nobody|without|avoid|stop|cannot|(do|does|did|ca|could|should|wo|would|must|is|are)n['’]?t)\b(?!-)", re.I)
CLEANS = re.compile(r"\b(refactor\w*|clean(ing|ed)?[ -]?up|simplif\w+|tid(y|ied)|restructur\w+|reorgani[sz]\w+|dedup\w*|split (it |this |them )?up)\b", re.I)
THINGS = r"(job|task|script|function|button|command|tool|hook|handler|routine|method|endpoint|step|policy|timer|worker|cron|queue)"
NOT_WANTED = re.compile(r"(?<!why )(\b(do|does|did) not|\b(don|doesn|didn|won|shouldn|mustn)['’]?t|\b(can|couldn)['’]?t(?!\s+(you|we|i)\b)|\b(not|never|without|avoid|no|cannot))\s+((just|even|any|to|do|the|it|you|us|need|want|have|try|trying|going|start|be|time|able)\s+)*$", re.I)  # right before the word: "don't refactor"
TO_BE_BUILT = re.compile(rf"\b(add|write|create|build|make|need|want)\b.*\b{THINGS}\s+(that|which|to|for)\s+(?!be\s)(\w+\s+)?$", re.I)  # "a script to clean up"
A_NEW, THING = re.compile(r"(?<!do )(?<!run )(?<!finish )(?<!start )\b(an?|the|this|that|new|add|write|create|build)\s+$", re.I), re.compile(rf"\s+{THINGS}\b(?!\s+by\b)", re.I)  # "a cleanup job"
WRITTEN_HERE = re.compile(r"^(commit|revert)\b")  # what git's own diary says of a commit that was written in this folder
MADE_HERE = re.compile(r"^(commit|cherry-pick|revert|am)\b|\((pick|reword|edit|squash|fixup|continue)\):|Merge made by")  # and of one that came about here, whoever wrote it
TEXTS = (".md", ".mdx", ".markdown", ".rst", ".adoc", ".txt")
PRESSED = "·"  # stands among the user's words for what a button sent, and is none
# A message that no person wrote: one that begins with a tag of the program, or is nothing but one tag with a name like theirs
PROGRAM = re.compile(r"<(task-notification|system-reminder|local-command-|command-|bash-|ci-monitor-event|side-sessions-event|teammate-message|agent-message)|(?s:<([a-z]\w*-[\w-]*)[\s>](?:(?!</\2>).)*</\2>\s*$)|\[SYSTEM NOTIFICATION|Another Claude session sent")
FAILED = re.compile(r"\b[1-9]\d* (failed|failing|failures?|errors?)\b(?! \(\d+ fixed, 0 remaining\))|^(FAILED|FAIL)\b|\bfailures=[1-9]|\berror TS\d+:|^error\[", re.M)


# ---------------------------------------------------------------- what it remembers


def home():
    """A folder that belongs to this user alone. On a shared computer somebody else could have made it first, and then it isn't used."""
    place = Path(tempfile.gettempdir()) / f"watchdawg-{os.getuid() if hasattr(os, 'getuid') else 'me'}"
    if root_of(place.parent) and str(place.parent) == os.getcwd():  # Python takes the folder where it stands if no other one can be written
        raise OSError("there is no temporary folder")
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
        self.data = {"shape": SHAPE, "asked": [], "roots": {}, "told": [], "ran": [], "slow": [], "mute": [], "warned": [], "edits": 0, "held_up": False, "refused": [], "rule": False, "told_rules": False, "plain": "", "running": {}, "ran_at": [], "wrote": {},
                     # for the row above the prompt (row.py), and kept until the session ends
                     "since": {}, "words": [], "runs": [], "named": {}, "read": {}, "cleaned": {}, "wish": False, "stay": {}, "fixes": {}, "answering": None, "asks": False, "sent": [], "shown": {}, "held": {}, "findings": {}, "agreed": {}, "built": [], "accepted": "", "loosened": [], "seen": {}, "level": "", "here": None, "hidden": False, "drawn": False, "unsaid": ""}
        with contextlib.suppress(OSError, ValueError):
            kept = json.loads(self.file.read_text("utf-8"))
            self.data.update(kept if kept.get("shape") == SHAPE else {})

    def save(self):
        new = self.folder / "session.new"
        new.write_text(json.dumps(self.data, ensure_ascii=False), "utf-8", errors="backslashreplace")
        os.replace(str(new), str(self.file))

    def close(self):
        os.close(self.lock)


def place_of(memory, root):
    return memory.folder / hashlib.sha256(root.encode()).hexdigest()[:16]


def too_slow(memory, root):
    """Git isn't asked here again. What it has written until now is often half a copy of something big, and nobody needs it any more."""
    memory.data["slow"].append(root)
    away(place_of(memory, root))


@contextlib.contextmanager
def project(memory, root, wait=SLOW):
    """The project as the review sees it too, but with everything that git has to write in our own folder. Nobody else may look at it until this one is done."""
    import watchdawg
    place = place_of(memory, root)
    place.mkdir(exist_ok=True)
    os.chdir(root)
    repo = watchdawg.Repo.__new__(watchdawg.Repo)
    try:
        repo.__init__(home=place, wait=wait)
        yield repo
    finally:  # also when git was too slow. Else the next look at this project waits for us, in vain
        repo.release()


def visit(memory, root, act, nothing=None):
    """What `act` finds out about a project, or `nothing` where git can't say. One in which git was too slow isn't asked again: each time would cost the same wait."""
    if root in memory.data["slow"]:
        return nothing
    try:
        with project(memory, root) as repo:
            return act(repo)
    except subprocess.TimeoutExpired:
        too_slow(memory, root)
    except (OSError, SystemExit):  # its folder is gone, or git can't read it. The row says so
        pass
    return nothing


def root_of(path):
    """The project that a file lies in, or none. Only looks for .git, because this is asked before every command."""
    path = Path(os.path.realpath(path))  # two ways to a folder are one project
    return next((str(x) for x in (path, *path.parents) if (x / ".git").exists()), "")


def places(event):
    """The projects that this step may change: that of the file, or of the folder a command runs in and those that it names."""
    given, cwd = event.get("tool_input") or {}, event.get("cwd") or os.getcwd()
    files = event.get("files") or [x for x in (given.get("file_path"), given.get("notebook_path")) if x]
    if files:
        return [x for x in dict.fromkeys(root_of(os.path.join(cwd, f)) for f in files) if x and not for_a_while(x)]
    found = [root_of(cwd)]
    with contextlib.suppress(ValueError):
        words = shlex.split(given.get("command", "")[:4000], comments=True)
        found += [root_of(p) for p in (os.path.join(cwd, os.path.expanduser(w.rstrip(";"))) for w in words[:200] if "/" in w or w.strip(".~")) if os.path.exists(p)]
    return [x for x in dict.fromkeys(found) if x and not for_a_while(x)][:4]


def for_a_while(root):
    """A copy in the system's temporary folder, to try something out. Nobody keeps what is written there, unless the session itself works in it."""
    temp, own = os.path.realpath(tempfile.gettempdir()), os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    return root.startswith(temp + os.sep) and not own.startswith(temp + os.sep)


def remember(memory, root):
    """How the project looks before the first step that may change it."""
    import guard
    data = memory.data
    if root in data["roots"] or root in data["slow"]:
        return
    try:
        with project(memory, root) as repo:
            *said, wrong = settings(repo, None)
            now = [*said, free(repo)]
            if data["held"].get(root) and not same_rules(data["held"][root]["file"], now):  # between two requests only the user changes them
                del data["held"][root]
            level, rules, free_ = held_to(data, root, now)
            level = data["level"] or level
            open_ = [x for some in guard.uncommitted(root, start=repo.start) for x in some] if level != "off" else None
            data["roots"][root] = {"tree": repo.tree() if level != "off" else "", "head": repo.commit("HEAD"), "level": level, "rules": rules, "when": time.time(), "open": open_, "free": free_, "file": now}
            if level != "off" and root not in data["since"]:
                begin(data, repo, root, data["roots"][root]["tree"])
            data["warned"] += [x for x in wrong if x not in data["warned"]]
            data["mute"] = [x for x in data["mute"] if x != root]
    except subprocess.TimeoutExpired:
        too_slow(memory, root)
    except (OSError, SystemExit):  # git can't read it now. At the next step it's asked again
        data["mute"] = [x for x in data["mute"] if x != root] + [root]


def begin(data, repo, root, tree=None):
    """From here on the row above the prompt counts what changes in this project."""
    data["since"][root] = {"tree": tree or repo.tree(), "head": repo.commit("HEAD"), "when": time.time()}


def held_to(data, root, now):
    """[level, rules, no questions?] of a project. What was loosened there while the agent worked doesn't count until the user accepts it."""
    kept = data["held"].get(root)
    return [kept["keep"][0], [tuple(x) for x in kept["keep"][1]], kept["keep"][2]] if kept else now


def same_rules(one_, other):
    return json.dumps(one_) == json.dumps(other)  # kept ones have lists where new ones have tuples


def looser(now, before, said=""):
    """What asks for less than before, in words. Left out is what the user named themselves behind /watchdawg:watch (`said`). Whose wish the rest was nobody can tell from here."""
    there, named = {(x[0], x[1]) for x in now[1]}, lambda word: re.search(rf"\b({word}|accept)\b", said, re.I)
    gone = [x for x in before[1] if (x[0], x[1]) not in there and (x[0], "") not in there and not named("rules?") and x[0].replace("\\", "") not in said.replace("\\", "")]
    return [f"`Watch: {now[0]}` instead of `{before[0]}`"] * (LEVELS.index(now[0]) < LEVELS.index(before[0]) and not named(now[0])) + [f"{len(gone)} rule{'s' * (len(gone) != 1)} gone"] * bool(gone) + ["`Ask: off`"] * bool(now[2] and not before[2] and not named("ask"))


def guarded(data, repo, root):
    """What holds in this project now. If its rules were loosened while the agent worked, the old ones hold until the user accepts that."""
    kept, held, now = data["roots"].get(root), data["held"].get(root), [*settings(repo, None)[:2], free(repo)]
    if kept:
        before = held["keep"] if held else kept["file"]
        less = looser(now, before, data["accepted"])
        if less:
            data["held"][root] = {"keep": before, "file": now, "what": less}
            if not held or held["what"] != less:
                data["loosened"] = [*data["loosened"], root]
        else:
            data["held"].pop(root, None)
    elif held and not same_rules(held["file"], now):
        del data["held"][root]
    return held_to(data, root, now)


def accept(data, root):
    """The user wants the rules as they stand in the file now."""
    held, kept = data["held"].pop(root, None), data["roots"].get(root)
    if held and kept:
        kept["file"] = held["file"]
        kept["level"], kept["rules"], kept["free"] = data["level"] or held["file"][0], held["file"][1], held["file"][2]


def settings(repo, given):
    """How closely to look, and the project's own rules. They are read before the work begins, so that nobody can loosen them on the way."""
    file = repo.root / RULES
    text = file.read_text("utf-8", "replace") if file.is_file() and not file.is_symlink() else ""
    said = [x.lower() for x in (given or os.environ.get("CLAUDE_PLUGIN_OPTION_WATCH", ""), *re.findall(r"(?mi)^\W*watch:\s*(\w+)", text[:20000])[:1]) if x.lower() in LEVELS]
    return "off" if "off" in said else "strict" if "strict" in said else "on", *rules_in(text)


def rules_in(text):
    """(the project's own rules, what is wrong with others)"""
    import look
    rules, wrong = [], []
    for row in re.findall(r"(?mi)^\s*[-*]\s+never\s+(`.*)$", text[:20000].replace("\r\n", "\n")):
        m = re.match(r"(`+)(.+?)\1(?:\s+in\s+`([^`]+)`)?\s*(?::\s*(.*))?$", row)
        try:
            re.compile(m[2])
            rules.append((m[2], m[3] or "", m[4] or "the project doesn't want this"))
        except (re.error, TypeError):
            wrong.append(f"{RULES} has a rule that can't be read: {look.clean(row, 80)}")
    return rules, wrong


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
    """{file: (text before, text now)} for what was written by hand since then, None where there is no file, and how many more there are. Code comes first, so that no big file of data hides it."""
    import look
    import slop
    import watchdawg
    names = [n for n in sorted(repo.names(old, new or repo.tree()), key=lambda n: (Path(n).suffix.lower() not in look.CODE, n)) if not n.startswith(".watchdawg/") and not watchdawg.by_name(n) and "\n" not in n]
    out, seen, size = {}, 0, 0
    for n in names[:MOST_FILES]:
        if size > MOST_TEXT:
            break
        before, seen = repo.text(old, n), seen + 1
        now = slop.read(repo, n) if (repo.root / n).is_file() else None
        if now == "" and (repo.root / n).stat().st_size >= 1_000_000:  # it wasn't read, because it's too long. Emptied it isn't
            continue
        if not any(x and ("\0" in x[:4000] or len(x) > 1_000_000) for x in (before, now)):
            out[n] = tuple(x and x.replace("\r\n", "\n") for x in (before, now))
            size += len(before or "") + len(now or "")
    return out, len(names) - seen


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
    """A new session, one that goes on after its history was shortened, or a helper: each begins without the rules. A helper that only reads doesn't need them."""
    if event["hook_event_name"] == "SubagentStart" and event.get("agent_type") in READERS:
        return None
    if event["hook_event_name"] == "SessionStart":
        memory.data["here"] = root_of(event.get("cwd") or os.getcwd())
        for old in home().iterdir():  # what sessions left behind that nobody ended
            with contextlib.suppress(OSError):  # another session may be taking its own away right now
                if old != memory.folder and time.time() - old.stat().st_mtime > 7 * 86400:
                    away(old)
    root = root_of(event.get("cwd") or os.getcwd())
    level = memory.data["level"] or (held_to(memory.data, root, [*settings(Folder(root), None)[:2], False])[0] if root else os.environ.get("CLAUDE_PLUGIN_OPTION_WATCH", "on"))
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
    command = re.match(r"\s*/watchdawg:(\w+)", said)
    words = said[command.end():] if command else said
    if not data["asked"]:
        data.update(wish=False, wrote={}, ran_at=[], running={})
    data["answering"] = None
    if command and command[1] == "watch":  # with this command the user changes the rules
        data["accepted"] = one(words)[:3000]
        for root in [x for x, kept in data["held"].items() if not looser(kept["file"], kept["keep"], data["accepted"])]:
            accept(data, root)
    elif not data["asks"]:  # an answer to a question of the agent still belongs to it
        data["accepted"] = ""
    if not words.strip() or mark(one(words)) in data["sent"]:  # a button was pressed, now or earlier. The names of files and folders in there are no words of the user, and allow nothing
        data["asked"] = [*data["asked"], PRESSED][-6:]
        if not command:
            data["answering"] = data["fixes"].get(mark(one(words)))
        return None
    data["asked"], data["words"] = [*data["asked"], words[:3000]][-6:], [*data["words"], words[:3000]][-40:]
    data["wish"] |= tidying([words[:3000]])
    data["refused"] = [] if NO.search(re.split(r"[.,;:!?\n]", said.strip())[0]) else [[x, True] for x, _ in data["refused"]][-20:]  # the user has spoken since
    if CORRECTS.search(said[:400]) and data["told_rules"] and not data["rule"]:
        data["rule"] = True
        return context(event, "Watchdawg: this may be a correction that holds beyond this request. If it is, do what the user asks first. Then offer in one line to keep it: a line in .watchdawg/RULES.md if a pattern can find it, else in the project's file for agents. Write it only if they say yes. If it isn't, don't mention this.")


def before(event, memory):
    data, base = memory.data, event.get("cwd") or os.getcwd()
    for root in places(event):
        remember(memory, root)
    command = (event.get("tool_input") or {}).get("command")
    if event.get("tool_name") in EDITS or command is None:
        return None
    data["running"][event.get("tool_use_id") or ""] = time.time()
    if off(data, base):
        return None
    import checks
    import guard
    behind = checks.follows(command, base)  # if something, the check may have seen other code than what lies there afterwards. If git put it there and back again, nobody knows which
    seen = trees(memory, {x["root"] for x in checks.found(command, base, root_of)}) if behind == "maybe" else {} if behind else None
    data["seen"] = dict([*data["seen"].items(), (mark(command), [base, seen, data["edits"]])][-20:])  # the folder too: afterwards we are told the one to which a `cd` in the command led
    if data["roots"].get(root_of(base), {}).get("free") or [mark(command), True] in data["refused"] or wanted(command, data["asked"]):
        return None
    why = guard.reason(command, base, {r: x["open"] for r, x in data["roots"].items()}, for_a_while)
    if why:
        data["refused"] = [x for x in data["refused"] if x[0] != mark(command)] + [[mark(command), False]]
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": "Watchdawg: " + why}}


def off(data, base):
    """Is nothing to be looked at in the place where this command runs?"""
    kept = data["roots"].get(root_of(base))
    return (kept["level"] if kept else data["level"] or settings(Folder(base), None)[0]) == "off"


def wanted(command, asked):
    """The user wrote this very command, or named what is special about it. Not if there is a "no" or "don't" beside it: then it may be what they forbid."""
    named = [re.escape(x) for x in ("--no-verify", "--hard", "--force", "git clean", "stash drop", "stash clear") if x in command.lower()] + [r"\bforce\b[^.;\n]*\bpush|\bpush[^.;\n]*\bforce\b"] * ("push" in command)
    if len(command) <= 3000:  # more than that is kept of no request
        named.append(r"\s+".join(map(re.escape, command.split())))
    ends = re.compile(r"[.,;:!?](?=\s|$)|\n")
    return any(not NO.search(ends.split(text[:m.start()])[-1] + m.group() + ends.split(text[m.end():])[0]) for text in asked for x in named if x for m in re.finditer(x, text, re.I))


def after(event, memory):
    """An edit was made: look at the lines that are new in this file. A command was run: note how it ended."""
    data, given, answer = memory.data, event.get("tool_input") or {}, event.get("tool_response")
    base = event.get("cwd") or os.getcwd()
    if event.get("tool_name") not in EDITS:
        raw, call = given.get("command", ""), event.get("tool_use_id") or ""
        began = data["running"].pop(call, 0) if call else data["running"].get("", 0)  # without its name nobody knows which one has ended
        later = given.get("run_in_background") or isinstance(answer, dict) and answer.get("backgroundTaskId")
        data["ran_at"] += [[began, None if later else time.time()]] * bool(began)
        if off(data, base):
            return None
        import checks
        import guard
        command, (from_, before_, edits) = guard.no_texts(raw), data["seen"].pop(mark(raw), None) or (base, None, data["edits"])
        before_ = before_ if edits == data["edits"] else {}  # a helper wrote something while this ran
        if not data["plain"] and began and any(ungoverned(base, x) for x in written(base, command, began)):
            data["plain"] = base
        if re.search(r"\bwatchdawg(\.py)?\b.*\bcover\b", command):  # what was read is noted now: the next review begins new books
            import row
            row.board(event, memory)
        if event.get("is_interrupt"):  # the user stopped it, so it says nothing
            return None
        printed = (str(answer.get("stdout", "")) + str(answer.get("stderr", "")) if isinstance(answer, dict) else "")[-20000:]
        command, well, printed = checks.told(command, event["hook_event_name"] == "PostToolUse", printed)
        found, tool = checks.found(command, from_, root_of), RAN.search(command)
        if found or tool:
            told = event["error"][-20000:] if isinstance(event.get("error"), str) else printed
            says_failed, now = bool(FAILED.search(told)), time.time()
            good, ran_ = well and not says_failed, checks.steps(command, from_)
            roots = {x["root"] for x in found} or {root_of(x["folder"]) for x in ran_}
            what = found[-1]["label"] if found else checks.named_step(ran_, RAN) if ran_ else "a command"
            data["ran"] = [*data["ran"], {"what": what, "tool": mark(tool[0].lower() if tool else found[0]["label"]), "good": good, "when": now, "edits": data["edits"], "roots": sorted(roots)}][-30:]
            # One in the background ends later, and one that isn't installed has checked nothing
            if found and not later and (well and found[-1]["good"] or says_failed or not checks.missing(told)):
                rows, there = [dict(x, ok=checks.verdict(well, says_failed, printed, x, len(found) == 1)) for x in found], trees(memory, {x["root"] for x in found})
                data["runs"] = [*data["runs"], {"when": now, "checks": rows, "trees": {root: [tree] if before_ is None else [before_[root], tree] for root, tree in there.items() if before_ is None or root in before_}}][-100:]
            return None if good else stuck(event, data)
        return None
    if event["hook_event_name"] == "PostToolUseFailure":
        return None
    data["edits"] += 1
    files = event.get("files") or [given.get("file_path") or given.get("notebook_path") or ""]
    for file in (os.path.realpath(os.path.join(base, f)) for f in files if f):
        with contextlib.suppress(OSError):
            data["wrote"][file] = os.path.getmtime(file)  # by its time it's known again after its folder was renamed
    data["plain"] = data["plain"] or data["level"] != "off" and next((base for f in files if ungoverned(base, f)), "") or ""
    notes = [x for x in (edited(memory, base, f) for f in files if f) if x]
    if notes:
        return context(event, "Watchdawg, about the lines you just wrote:\n" + "\n".join(notes) + "\nPut right what is true. What is right as it stands stays, with its reason beside it.")


def trees(memory, roots):
    """How these projects look at this moment. One that can't be read is left out: then nobody knows which code a check saw."""
    out = {root: visit(memory, root, lambda repo: repo.tree()) for root in roots if root in memory.data["since"] and memory.data["roots"].get(root, {}).get("level") != "off"}
    return {root: tree for root, tree in out.items() if tree}


def begun(repo, start):
    """The beginning, with what came from others since: (version, the commit on which this session's own work stands, "" without one).

    `git pull`, a merge or another branch bring commits that weren't made here: they are older than the session, or somebody else wrote them. What they did
    to a file belongs to the beginning. Git's history tells which they are, however they came. It is asked anew only when it has grown.
    What came as text and was committed here (a squash) counts as this session's: nobody can tell it from its own."""
    now, more = repo.commit("HEAD"), (repo.git("rev-parse", "-q", "--verify", "MERGE_HEAD", check=False) or "").strip()  # a merge that waits for somebody to solve its conflicts
    if not now or now == start["head"] and not more:
        return start["tree"], start["head"]
    if start.get("moved", [])[:2] != [now, more]:
        start["moved"] = [now, more, *moved(repo, start, now, more)]
    return tuple(start["moved"][2:])


def moved(repo, start, now, more):
    import watchdawg
    from concurrent.futures import ThreadPoolExecutor
    old = start["head"]
    diary = [x.split(" ", 2) for x in (repo.git("log", "-g", "-n", "1000", "--format=%H %ct %gs", "HEAD", "--", check=False) or "").split("\n") if x]
    for (id_, when, what), before in reversed(list(zip(diary, diary[1:]))):
        if before[0] == old and what.startswith("commit (amend)") and int(when) >= int(start["when"]):
            old = id_  # the commit of the beginning itself was written anew, and whatever isn't in it any more was taken out here
    base = (repo.git("merge-base", old, now, check=False) or "").strip() if old else ""
    since = [now, *[more] * bool(more), *[f"^{old}"] * bool(old)]
    said = repo.git("log", "-c", "--raw", "--no-abbrev", "--no-renames", "--topo-order", "-z", "--format=%x01%H %ct%x02%ae%x02%ce%x02", *since, "--", check=False)
    if said is None:  # git has lost the commit of the beginning
        return start["tree"], old
    written_, here = ({id_ for id_, _, what in diary if wanted_.search(what)} for wanted_ in (WRITTEN_HERE, MADE_HERE))
    me = re.search(r"<(.*)>", repo.git("var", "GIT_COMMITTER_IDENT", check=False) or "")
    own, others, theirs = [], [], {}
    for row in said.split("\x01")[1:]:
        about, wrote, brought, files = row.split("\x02", 3)
        id_, when = about.split()
        # git counts in whole seconds. A commit that was only carried here (a rebase, a cherry-pick) belongs to whoever wrote it
        if int(when) >= int(start["when"]) and (id_ in written_ or wrote.lower() == brought.lower() and (id_ in here or me and me[1].lower() == wrote.lower())):
            own.append(id_)
            continue
        others.append(id_)
        fields = files.strip("\n\0").split("\0")
        for kind, name in zip(fields[::2], fields[1::2]):
            kind = kind.strip("\n").lstrip(":").split()
            half = len(kind) // 2  # first the modes of the old files and of the new one, then their ids
            theirs.setdefault(name, []).append([(mode, x) if x.strip("0") else None for mode, x in ((kind[0], kind[half]), (kind[half - 1], kind[-2]))])
    last = others[0] if others else base if old == start["head"] else (repo.git("rev-parse", "-q", "--verify", f"{old}^", check=False) or "").strip()
    if own and others and set(own) & set(repo.git("rev-list", *[last if x == now else x for x in since if x != more]).split()):
        last = (repo.git("rev-parse", "-q", "--verify", f"{own[-1]}^", check=False) or "").strip()  # somebody went on from this session's work. So the commit before all of it
    none = repo.git("mktree").strip()
    names = set(theirs) | (repo.names(base or none, old) if old and base != old else set())  # on another branch, what only the old one had is gone, and nobody took it away
    names = {n for n in names if not watchdawg.by_name(n)}  # nobody looks at those anyway, and they are long
    was, left, there, folder = (repo.entries_of(x or none, names) for x in (old, base, start["tree"], repo.tree()))
    def without_theirs(n):
        # Did the commits from before come along (a rebase, an amended commit), or were they left behind (another branch)? That one is right which is nearer to what is there now
        both = [there.get(n)] + [onto(repo, there.get(n), was.get(n), left.get(n))] * (was.get(n) != left.get(n))
        for before_, came in reversed(theirs.get(n, [])):  # the newest one comes first
            both = [onto(repo, x, before_, came) for x in both]
        return both[0] if len(both) < 2 or both[0] == both[1] else folder.get(n) if folder.get(n) in both else min(both, key=lambda x: distance(repo, x, folder.get(n)))
    with ThreadPoolExecutor(8) as several:  # for a file that both sides changed git is started five times, and there may be hundreds
        new = dict(zip(names, several.map(without_theirs, names)))
    return repo.mixed(start["tree"], new) if new else start["tree"], last


def onto(repo, mine, was, came):
    """A file with what somebody did to it: {mine: as it is without that, was: what they began with, came: what they made of it}. All are (mode, id) or None."""
    if mine == was or mine == came:
        return came
    if came == was or was and not mine:  # without the file at the beginning it is this session's, whoever went on with it
        return mine
    return (came[0], repo.both(mine[1], was[1], came[1])) if mine and was and came else came


def distance(repo, one_, other):
    """How many lines lie between two files."""
    import row
    text = lambda x: repo.git("cat-file", "blob", x[1], check=False) or "" if x else ""  # noqa: E731
    return 0 if one_ == other else 1 + sum(row.size(text(one_), text(other)))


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
    import watchdawg
    data, file = memory.data, Path(os.path.realpath(os.path.join(base, name)))
    root = root_of(file)
    kept = data["roots"].get(root)
    if not kept or kept["level"] == "off" or not file.is_file():
        return None
    name = file.relative_to(root).as_posix()
    if name.startswith(".watchdawg/") or watchdawg.by_name(name):
        return None
    return visit(memory, root, lambda repo: look_at(memory, repo, root, name, kept) if repo.git("check-ignore", "-q", "--", name, check=False) is None else None)


def look_at(memory, repo, root, name, kept):
    """The points in one file, as far as the agent hasn't heard of them."""
    import slop
    data = memory.data
    text, old = slop.read(repo, name).replace("\r\n", "\n"), (repo.text(begun(repo, kept)[0], name) or "").replace("\r\n", "\n")
    new = slop.fresh(old, text)[0]
    found = slop.points(name, text, old, ready(kept["rules"]), new) + slop.twins(repo, name, text, old, new) + slop.bar(name, old, text, "\n".join(data["asked"]))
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
        guarded(data, Folder(root), root)  # what was loosened now is held, and the user hears of it, when somebody switches it on again
        data["loosened"], data["held"].get(root, {})["what"] = [x for x in data["loosened"] if x != root], []
        return {}, []
    try:
        with project(memory, root) as repo:
            files = {n: x for n, x in changed(repo, begun(repo, kept)[0])[0].items() if ours(data, root, n)}
            guarded(data, repo, root)
            found = everything(repo, files, "\n".join(data["asked"]), ready(kept["rules"])) + unproven(repo, root, files, data, event.get("last_assistant_message") or "") + beside_the_plan(repo, root, files, data) if files else []
            return files, found + (unseen(files, data["ran"]) if kept["level"] == "strict" else [])
    except subprocess.TimeoutExpired:
        too_slow(memory, root)
    except (OSError, SystemExit):
        data["mute"] = [x for x in data["mute"] if x != root] + [root]
    return {}, []


def ours(data, root, name):
    """Did this session write the file? By an edit, or while a command of it ran. Else the user did it meanwhile, or another session in the same project, and the agent is to leave it alone.
    What is gone, or was put there with an older time, can't be told apart. So it counts."""
    file = os.path.normpath(os.path.join(root, name))  # git says src/a.py on Windows too
    try:
        times = os.lstat(file).st_mtime, os.lstat(file).st_ctime  # the second one tells when a file was moved there, but on Windows when it was made
    except OSError:
        return True
    ran = [*data["ran_at"], *([x, None] for x in data["running"].values())]  # some disks count in whole seconds
    return file in data["wrote"] or times[0] in data["wrote"].values() or max(times) < data["roots"][root]["when"] - 1 or any(begin_ - 1 <= x and (end is None or x <= end + 1) for begin_, end in ran for x in times)


def gone(data):
    """Drops the projects whose folder isn't there any more: a copy that was made for a while."""
    for name in ("roots", "since", "held"):
        for root in [x for x in data[name] if not Path(x).is_dir()]:
            del data[name][root]


def only_asks(said, named):
    """A turn that ends with a question is no answer yet, unless it named one of the files before that: then it said why something there may stay."""
    first, _, last = said.strip().rpartition("\n\n")
    return (last or first).rstrip(" *_)\n").endswith("?") and not any(Path(k.partition("\t")[0]).name in first for there in named.values() for k in there)


def at_end(event, memory):
    """The agent says that it's done. Look at everything once more, and hold it up once if something is there."""
    import row
    import slop
    data, points, files, strict, grown = memory.data, [], 0, False, {}
    cwd = event.get("cwd") or os.getcwd()
    data["asks"] = only_asks(event.get("last_assistant_message") or "", data["named"])
    gone(data)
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
    claim, failed = facts.said(said), checks.state(data["runs"], root, bool)["failed"]
    if since and since[-1]["good"]:
        what = f"{checks.named(failed[-1])} failed, and hasn't passed since" if claim and failed else ""
    elif since:
        what = f"the last run after the change failed: `{look.clean(since[-1]['what'], 100)}`" if claim else ""
    elif claim:
        what = f"you say `{look.clean(claim[0][1], 80)}`, and nothing was run since this file was changed"
    else:
        what = "the project has tests, and nothing was run since this file was changed" if has_tests(repo) else ""
    own = own_checks(repo) if what else []
    if own:
        what += f". Its own checks: {', '.join(f'`{x}`' for x in own)}"
    return [slop.Point("claim", last, 1, what)] if what else []


def own_checks(repo, most=4):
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
    return out[:most]


def followed(repo, since):
    """The plan that this session follows, or none. One from an earlier session says nothing about what is done today."""
    import plan
    import row
    run = row.books_of(repo)
    kept = plan.noted(run) if run else None
    return kept if kept and since and kept["when"] >= since["when"] and plan.follows(repo, kept) else None


def beside_the_plan(repo, root, files, data):
    """What was planned and isn't done, and what was done and isn't planned."""
    import plan
    import slop
    kept = followed(repo, data["since"].get(root))
    named = [x.path for x in plan.parse(kept["text"]).changes] if kept else []
    planned = lambda n: any(plan.holds(x, n) for x in named)  # noqa: E731
    if not kept or mark(kept["text"]) in data["built"] or not any(map(planned, files)):  # this request was about something else
        return []
    rest = plan.left(repo, kept, repo.tree())[0]
    if not rest:
        data["built"] = [*data["built"], mark(kept["text"])]  # what is asked for from now on isn't held against it
    if data["asks"]:  # whoever ends with a question may only be halfway
        return []
    other = [n for n in of_code(files) if not slop.TESTS.search(n) and not planned(n)]
    return [slop.Point("planned", x.path, 1, f"the plan says {x.verb}, and nothing has happened there") for x in rest] + [slop.Point("unplanned", n, 1, "the plan doesn't name this file") for n in other]


def unseen(files, ran):
    """New tests that nobody has seen fail. Whether they notice a fault isn't known then."""
    import slop
    new = [(n, i) for n, (old, text) in files.items() if text and slop.TESTS.search(n) for i in sorted(slop.fresh(old or "", text)[0]) if re.search(r"^\s*(async )?(def test|(it|test)\(|func Test)", text.split("\n")[i - 1])]
    return [slop.Point("unseen", *new[0], f"{len(new)} new test{'s' * (len(new) > 1)}, and no run failed since the request")] if new and all(x["good"] for x in ran) else []


def dangerous(names):
    """Kinds of code where a mistake is expensive, going by the names of the files."""
    import watchdawg
    return {kind for kind, path, _ in watchdawg.SIGNALS if kind in watchdawg.SEVERE for n in names if re.search(path, n, re.I) and not re.search(watchdawg.TESTS, n, re.I)}


def risks(files, lines):
    """The kinds of sensitive code in which 20 lines or more were written or taken out. lines: how many in each file. A text about money moves none."""
    sore = [n for n in files if Path(n).suffix.lower() not in TEXTS and dangerous([n])]
    return dangerous([n for n in sore if lines[n]]) if sum(lines[n] for n in sore) >= 20 else set()


def mark(text):
    return "" if text is None else hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]


def risky(memory, root, files, grown):
    """The kinds of sensitive code in this change that nobody has reviewed."""
    kinds = risks(files, {n: sum(x) for n, x in grown.items()})
    if kinds and Path(root, ".watchdawg/run/scope.json").is_file():
        import row
        return visit(memory, root, lambda repo: risks(files, {n: left for n, (left, _) in row.nobody_read(memory, repo, root, files).items()}), kinds)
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
    if event.get("watch") in LEVELS:
        os.environ["CLAUDE_PLUGIN_OPTION_WATCH"] = event["watch"]  # Claude Code gives it to hooks only, and the row is none
    gone(data)
    if do in LEVELS:
        relevel(memory, do, event.get("cwd") or os.getcwd())
    elif do == "fresh" and root in data["since"]:
        for name in ("named", "stay", "shown", "cleaned", "read", "findings", "agreed"):
            data[name].pop(root, None)
        forget(data, root)
        visit(memory, root, lambda repo: begin(data, repo, root))
    elif do in ("hide", "show"):
        data["hidden"] = do == "hide"
    elif do == "leave" and event.get("gate") == "Rules":
        accept(data, root)
    elif do == "leave" and event.get("gate") == "Review":
        data["agreed"][root] = data["findings"].get(root, [])
    elif do == "leave" and event.get("gate") == "Points":
        data["stay"][root] = data["shown"].get(root, [])
    elif do == "leave" and event.get("gate") == "Checks":
        forget(data, root, lambda x: not x["ok"])
    elif do == "leave" and event.get("gate") == "Behaviour":
        data["cleaned"].pop(root, None)
    if do:
        memory.save()  # what the user chose holds, also if the row takes too long now
    if event.get("ended") not in (None, "answer"):
        data["answering"] = None  # it was stopped, so it explained nothing
    return row.board(event, memory)


def forget(data, root, some=lambda x: True):
    """Checks of this project, and of no other one that ran in the same line."""
    for run in data["runs"]:
        run["checks"] = [x for x in run["checks"] if x["root"] != root or not some(x)]
    data["runs"] = [x for x in data["runs"] if x["checks"]]


def relevel(memory, level, cwd):
    """How closely to look from now on, in this session, also when the agent is in the middle of its work. The project's own level is no choice of the user's."""
    data, here = memory.data, root_of(cwd)
    data["level"] = "" if level == held_to(data, here, [*settings(Folder(here or cwd), None)[:2], False])[0] else level
    def look(repo, root, kept):
        kept["level"] = data["level"] or held_to(data, root, [*settings(repo, None)[:2], False])[0]
        if kept["level"] != "off":
            kept["tree"] = kept["tree"] or repo.tree()
            if root not in data["since"]:
                begin(data, repo, root, kept["tree"])
    for root, kept in data["roots"].items():
        visit(memory, root, lambda repo, root=root, kept=kept: look(repo, root, kept))


def settle(memory, left, risky, changes, grown):
    """The work ends here. The user hears what is still there, and the next request begins from what lies in the folder then."""
    import look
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
    mute = [x for x in data["mute"] if x not in data["warned"] and Path(x).is_dir()]
    if mute:
        said.append(f"Watchdawg: git can't read {mute[0]}, so nothing was checked there.")
        data["warned"] += mute
    if data["plain"] and root_of(data["plain"]):  # it was put under git on the way
        data["plain"] = ""
    if data["plain"] and data["plain"] not in data["warned"]:
        said.append(f"Watchdawg: {Path(data['plain']).name} isn't under git, so there only the rules apply and nothing is checked. In a project with git it looks at each change.")
        data["warned"].append(data["plain"])
    for root in dict.fromkeys(x for x in data["loosened"] if x in data["held"]):
        how = "press More and then Accept in the row above the prompt" if data["drawn"] and not data["hidden"] else "use `/watchdawg:watch accept`, or begin a new session"
        said.append(f"Watchdawg: {RULES} in {Path(root).name} asks for less than before the agent worked: {', '.join(data['held'][root]['what'])}. The old rules hold until you accept it. For that, {how}.")
    data["loosened"] = []
    odd = [x for x in data["warned"] if x.startswith(RULES)]
    if odd:
        said.append("Watchdawg: " + odd[0])
        data["warned"] = [x for x in data["warned"] if x not in odd]
    if data["wish"]:  # the row asks for a proof until each of these was compared
        for root, files in changes.items():
            data["cleaned"][root] = sorted({*data["cleaned"].get(root, ()), *(n for n in of_code(files) if any(grown[root][n]))})
    data.update(roots={}, asked=[], ran=[], edits=0, held_up=False, refused=[], mute=[])
    return {"systemMessage": "\n".join(look.clean(x, 2000) for x in said)[:2000]} if said else None  # names of files and folders are in there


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
    _, rules, wrong = settings(repo, "on")
    if args.old:  # a change can't take away the rules by which it is looked at
        rules += [x for x in rules_in(repo.text(old, RULES) or "")[0] if x[:2] not in [y[:2] for y in rules]]
    files, more = changed(repo, old or repo.git("mktree").strip())
    index = os.environ.get("GIT_INDEX_FILE")
    if index and not args.old:  # git calls us before a commit. What else lies in the folder stays there, and is no reason to stop it
        inside = repo.git("diff", "--cached", "--name-only", "-z", "--no-renames", env=dict(repo.env, GIT_INDEX_FILE=os.path.abspath(index))).split("\0")
        files = {n: x for n, x in files.items() if n in inside}
    found = everything(repo, files, args.request or "", ready(rules)) if files else []
    if args.json:
        print(json.dumps([dict(p._asdict(), heavy=slop.KINDS[p.kind][0], do=slop.KINDS[p.kind][2]) for p in found], indent=1))
        return 1 if any(slop.KINDS[p.kind][0] for p in found) else 0
    tidy = lambda x: x.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")  # noqa: E731
    if args.github:  # notes that GitHub shows beside the lines of a pull request
        for p in found:
            print(f"::{'error' if slop.KINDS[p.kind][0] else 'warning'} file={tidy(p.name).replace(',', '%2C').replace(':', '%3A')},line={p.line},title=Watchdawg%3A {p.kind}::{tidy(p.what)}. {tidy(slop.KINDS[p.kind][2])}")
    for text in wrong + ([slop.shown(found, 60)] if found and not args.github else []):
        print(f"::warning title=Watchdawg::{tidy(text)}" if args.github else text)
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
            step, waiting = STEPS.get(event.get("hook_event_name")), memory.data["refused"]
            answer = step and step(event, memory)
            if event.get("hook_event_name") == "Stop" and hosts.host(raw) != "claude":  # there the agent asks, and the answer comes only after its turn has ended
                memory.data["refused"] = memory.data["refused"] or [x for x in waiting if not x[1]]
            if hosts.host(raw) == "cursor":
                answer = passed_on(event, memory.data, answer)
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


def passed_on(event, data, answer):
    """Cursor shows the user nothing of ours. So the agent is told at its next step, and passes it on."""
    unsaid = "\n".join(x for x in (data["unsaid"], (answer or {}).get("systemMessage")) if x)
    data["unsaid"] = "" if event["hook_event_name"] == "PostToolUse" else unsaid
    if data["unsaid"] or not unsaid:
        return answer
    return context(event, f"Tell the user this in your answer, because Watchdawg can't do it here itself:\n{unsaid}\n\n" + ((answer or {}).get("hookSpecificOutput") or {}).get("additionalContext", ""))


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
