"""Runs the old and the new version of a project against each other, and breaks things on purpose to see who notices.

Python's standard library and git, nothing else. Both versions are laid out in a temporary folder. Your files, your index and your history stay as they are.
The project's own code runs here, with your rights, so only for code that you trust. It gets none of your environment variables but the plain ones, and no .env file.
Installed packages are shared with your project through links."""

import datetime
import difflib
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import look
import windows
from windows import is_link, link, rights

PLAIN = re.compile(r"^(PATH|HOME|USER|LOGNAME|SHELL|TERM|LANG|LC_\w+|TZ|TMPDIR|TEMP|TMP|CI|SYSTEMROOT|SYSTEMDRIVE|WINDIR|COMSPEC|PATHEXT|USERPROFILE|USERNAME|HOMEDRIVE|HOMEPATH|APPDATA|LOCALAPPDATA|(COMMON)?PROGRAM\w*(\(X86\))?|OS|NUMBER_OF_PROCESSORS|PROCESSOR_\w+|"
                   r"JAVA_HOME|ANDROID_HOME|GO(PATH|ROOT|CACHE|MODCACHE|FLAGS)|CARGO_HOME|RUSTUP_\w+|NVM_\w+|VOLTA_HOME|PYENV_\w+|RBENV_\w+|GEM_(HOME|PATH)|BUNDLE_PATH|DOTNET_ROOT|DEVELOPER_DIR|SDKROOT)$", re.I)
LEFT_BEHIND = re.compile(r"(^|/)(__pycache__|\.pytest_cache|\.mypy_cache|\.ruff_cache|node_modules|\.venv|venv|\.cache|\.next|target|coverage|\.nyc_output|\.gradle)(/|$)|\.pyc$|(^|/)\.coverage")
CACHE = re.compile(r"(^|/)(__pycache__|\.\w+_cache|\.cache|node_modules|\.venv|venv|\.gradle)(/|$)|\.pyc$|(^|/)\.coverage")
LOCKS = re.compile(r"(^|/)(package\.json|package-lock\.json|yarn\.lock|pnpm-lock\.yaml|bun\.lockb?|pyproject\.toml|setup\.(py|cfg)|requirements[^/]*\.txt|uv\.lock|poetry\.lock|Pipfile\.lock)$")
TIME = re.compile(r"\d+(?:\.\d+)?(?:e-\d+)?\s?(?:ns|ms|µs|us|secs?|seconds?|s|mins?|minutes?)\b|\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:[.,]\d+)?)?(?:Z|[+-]\d\d:?\d\d)?|\b\d\d?:\d\d:\d\d(?:[.,]\d+)?|\b1[6-9]\d{8}(?:\.\d+|\d{3,9})?\b|\bduration_ms \d+(?:\.\d+)?")
MOST = 3_000_000  # of an output, what is compared
SECRET = re.compile(r"(^|/)\.env(rc|\.(?!example$|sample$|template$|dist$|defaults?$)[^/]*)?$")
INSTALLERS = {"uv": "sync add remove lock pip", "pip": "install uninstall", "npm": "i ci install add update up upgrade uninstall remove rm link", "yarn": "install add remove up upgrade",
              "poetry": "install add update remove sync", "pipenv": "install update sync uninstall", "bundle": "install add update remove", "composer": "install require update remove"}
INSTALLERS.update(pnpm=INSTALLERS["npm"], bun=INSTALLERS["npm"])
TIMED = re.compile(r"^(\s*(?:[\u2713\u2714\u221a\u2715\u2716\u00d7\u25cf]|PASS\b|FAIL\b|(?:not )?ok \d+|--- (?:PASS|FAIL)).*?)\s*\(\d+(?:\.\d+)?\s?m?s\)$")  # a test runner's own time behind a name, often left out when it is short
SWAPS = {"==": "!=", "!=": "==", "===": "!==", "!==": "===", "<": "<=", "<=": "<", ">": ">=", ">=": ">", "&&": "||", "||": "&&", "and": "or", "or": "and", "+": "-", "-": "+", "*": "+", "/": "*", "//": "/",
         "true": "false", "false": "true", "True": "False", "False": "True", "is not": "is", "not in": "in", "??": "||", "min": "max", "max": "min", "any": "all", "all": "any", "+=": "-=", "-=": "+=",
         "floor": "ceil", "ceil": "floor", "asc": "desc", "continue": "break", "break": "continue", "some": "every", "every": "some"}
TEST = re.compile(r"(^|/)(tests?|specs?|__tests__|e2e|testdata|fixtures?)/|(^|/)(test_[^/]*|conftest\.py)$|[._-](test|spec)\.\w+$", re.I)  # a script called verify-x may be anything, so it counts as code here
SIGNS = re.compile(r"is not\b|not in\b|===|!==|==|!=|<=|>=|=>|->|<<|>>|\+\+|--|&&|\|\||\?\?|\+=|-=|\*\*|//|[<>+*/-]|\b[A-Za-z_]\w*\b|(?<![\w.])\d+(?:\.\d+)?(?![\w.])")


class Stop(Exception):
    """It can't be told, and why."""


# ---------------------------------------------------------------- laying a version out


def lay(repo, version, home, notes):
    """All files of a version, as git has them. No filter and no hook runs."""
    home.mkdir(parents=True)
    entries = [(meta.split(" "), name) for meta, _, name in (x.partition("\t") for x in repo.git("ls-tree", "-r", "-z", version).split("\0") if x)]
    wanted = [(mode, sha, name) for (mode, _, sha), name in entries if mode in ("100644", "100755", "120000")]
    inner = [name for (mode, _, _), name in entries if mode == "160000"]
    if inner:
        notes.add(f"{', '.join(inner[:3])}: a repository of its own, left out in both versions")
    keys = [name for _, _, name in wanted if SECRET.search(name)]
    if keys:
        notes.add("left out of both versions, because keys may stand in there: .env files that git knows or would take. What the command needs from them, give it with --env NAME")
        wanted = [x for x in wanted if x[2] not in keys]
    links = []
    with subprocess.Popen([*repo.start, "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=repo.root, env=repo.env) as run:
        for mode, sha, name in wanted:
            run.stdin.write(sha.encode() + b"\n")
            run.stdin.flush()
            answer = run.stdout.readline().split()
            if len(answer) < 3:
                raise Stop(f"git no longer has {name} of that version (its store was tidied up since). Mark or commit again")
            size = int(answer[2])
            content, file = run.stdout.read(size + 1)[:-1], home / name
            file.parent.mkdir(parents=True, exist_ok=True)
            if mode == "120000":
                links.append((os.fsdecode(content), file))
                continue
            try:
                file.write_bytes(content)
            except OSError as why:
                raise Stop(f"{name} can't be laid out on this computer: {why.strerror}") from why
            file.chmod(0o755 if mode == "100755" else 0o644)
        run.stdin.close()
    for goal, file in links:  # last, because Windows wants to know what they lead to
        link(goal, file, as_git=True)
    return {name for _, _, name in wanted}


def packages(repo, home, names, notes):
    """What was installed for the project is used by both versions. Packages of the project itself have to come from the copy, or both runs would try the code in your folder.
    Gives back what had to be copied, because this computer allows no links, and from where."""
    root, copied = repo.root.resolve(), {}
    for folder in sorted({str(Path(n).parent) for n in names if LOCKS.search(n)} | {"."}):
        for kind in ("node_modules", ".venv", "venv"):
            real, here = repo.root / folder / kind, home / folder / kind
            if not real.is_dir() or here.exists() or not here.parent.is_dir():
                continue
            if kind != "node_modules":
                link(real.resolve(), here)
                continue
            here.mkdir()
            for entry in real.iterdir():
                if entry.name == ".bin" and entry.is_dir() and not is_link(entry):  # its links are taken over as they are, so those to your own packages lead into the copy
                    (here / ".bin").mkdir()
                    for tool in entry.iterdir():
                        if link(os.readlink(str(tool)) if tool.is_symlink() else tool.resolve(), here / ".bin" / tool.name):
                            copied[(here / ".bin" / tool.name).relative_to(home).as_posix()] = tool.resolve()
                    continue
                if entry.name.startswith(".") and entry.name not in (".pnpm",):
                    continue  # caches, and they would be written into yours
                many = [entry] if not entry.name.startswith("@") else list(entry.iterdir())
                for one in many:
                    goal, at = one.resolve(), here / one.relative_to(real)
                    at.parent.mkdir(exist_ok=True)
                    if is_link(one) and root in goal.parents and "node_modules" not in goal.relative_to(root).parts:
                        goal = home / goal.relative_to(root)
                    if link(goal, at):
                        copied[at.relative_to(home).as_posix()] = goal
    if any((repo.root / f / ".env").exists() for f in (".", *{n.split("/")[0] for n in names if "/" in n})):
        notes.add("your .env files aren't there in the copies, so nothing here reaches your databases or services through them")
    return copied


def surroundings(repo, home, names, more):
    env = {k: v for k, v in os.environ.items() if PLAIN.match(k)}
    for name in more:
        if name in os.environ:
            env[name] = os.environ[name]
    own, root = [home, home / "src"], repo.root.resolve()
    for venv in [home / f / kind for f in sorted({str(Path(n).parent) for n in names if LOCKS.search(n)} | {"."}) for kind in (".venv", "venv")]:  # packages that were installed "editable" point at your folder, so the copy has to come first
        for tools in (venv / "bin", venv / "Scripts"):
            if tools.is_dir():
                env["PATH"] = f"{tools}{os.pathsep}{env.get('PATH', '')}"
        for pth in list(venv.glob("lib/python*/site-packages/*.pth")) + list(venv.glob("Lib/site-packages/*.pth")):
            for line in pth.read_text("utf-8", "replace").splitlines():
                if root == Path(line.strip()) or root in Path(line.strip()).parents:
                    own.append(home / Path(line.strip()).relative_to(root))
    env["PYTHONPATH"] = os.pathsep.join(dict.fromkeys(str(x) for x in own if x.is_dir()))
    env.update({"PYTHONIOENCODING": "utf-8"} if windows.NT else {}, PYTHONDONTWRITEBYTECODE="1", PYTHONHASHSEED="0", NO_COLOR="1", UV_NO_SYNC="1", CI=env.get("CI", "1"))
    return env


# ---------------------------------------------------------------- running and comparing


class Run:
    def __init__(self, code, lines, seconds, real=False, cut=False):
        self.code, self.lines, self.seconds, self.real, self.cut = code, lines, seconds, real, cut


JOBS, OVER = set(), threading.Event()  # what runs now, and whether everything has to end


def run(command, bench, side, wait, seed="0"):
    """The command in this copy: its exit code, what it printed, and what it wrote or took away."""
    home, known, begun, out = bench.home[side], bench.known[side], time.time(), bench.folder / side / "out"
    with open(str(out), "wb") as file:
        shell = bench.repo.shell(command, home.parent)
        job = windows.start(shell or command, shell=not shell, cwd=str(home / bench.sub), env=dict(bench.env[side], PYTHONHASHSEED=seed), stdin=subprocess.DEVNULL, stdout=file, stderr=subprocess.STDOUT)
        JOBS.add(job)
        try:
            code = windows.wait(job, wait)
        except subprocess.TimeoutExpired:
            code = None
        finally:
            end(job)
    seconds, size = time.time() - begun, out.stat().st_size
    with open(str(out), "rb") as file:
        file.seek(max(0, size - MOST))
        text = readable(file.read())
    if windows.NT:
        text = text.replace("\r\n", "\n")
    places = [(windows.spellings(home, bench.folder.parent), "."), (windows.spellings(home.parent, bench.folder.parent), "..")]
    bare = lambda x: named(named(x, *places[0]), *places[1])  # noqa: E731
    real = windows.spellings(bench.repo.root.resolve())
    seen = named(named(text, *places[0]), real, "\0").count("\0") > text.count("\0")
    lines, now = [TIMED.sub(r"\1", x) for x in bare(text).split("\n")], state(home)
    if size > MOST:  # too long to hold side by side, so of its beginning only a fingerprint is compared
        lines[0] = f"(what came before, {size - MOST} bytes: {fingerprint(out, size - MOST)})"
    for name in sorted(set(now) | set(known)):
        a, b = known.get(name), now.get(name)
        if LEFT_BEHIND.search(name) and a != b and not CACHE.search(name):
            bench.notes.add(f"what the command writes into {LEFT_BEHIND.search(name).group(2)}/ isn't compared")
        if LEFT_BEHIND.search(name) or a == b:
            continue
        if not b:
            lines.append(f"(deleted {name})")
            continue
        if b[0] not in ("file", "folder"):
            lines.append(f"(made {name}: {b})")
            continue
        if b[0] == "folder" and (not a or a[0] != "folder"):
            lines.append(f"(made the folder {name})")
        mode = stat.S_IMODE(b[-1])
        if a and a[0] == b[0] and a[-1] != b[-1] or (not a or a[0] != b[0]) and mode != (0o644 if b[0] == "file" else 0o755):
            lines.append(f"(rights of {name}: {mode:o})")
        if b[0] == "file" and (not a or a[:3] != b[:3]):
            try:
                content = (home / name).read_bytes()
            except OSError:
                content = b"\0"
            text = f"{len(content)} bytes, {hashlib.sha256(content).hexdigest()[:12]}" if b"\0" in content or len(content) > MOST else bare(readable(content))
            lines += [f"(wrote {name}) {x}" for x in text.split("\n")]
    return Run(code, lines, seconds, seen, size > MOST)


def readable(content):
    """Bytes that aren't UTF-8 are written out. With the usual question mark an old ä would look like an old ö, and a difference would be gone."""
    return content.decode("utf-8", "backslashreplace")


def named(text, ways, short):
    """A short word for a place, in whichever way it is written. On Windows capitals don't matter."""
    if windows.NT:
        return re.sub("|".join(re.escape(x) for x in ways), lambda _: short, text, flags=re.I)
    return text.replace(ways[0], short)


def fingerprint(file, size):
    out = hashlib.sha256()
    with open(str(file), "rb") as f:
        while size > 0:
            piece = f.read(min(size, 1 << 20))
            out.update(piece)
            size -= len(piece) or size
    return out.hexdigest()[:12]


def end(job):
    windows.kill(job)
    job.wait()
    JOBS.discard(job)


def state(home):
    """Everything in a copy: folders, files with size and time, links with their goal. Nothing behind a link."""
    out = {}
    for at, folders, files in os.walk(str(home)):
        inside = Path(at).relative_to(home).as_posix()
        for f in [*folders, *files]:
            file = os.path.join(at, f)
            s = os.lstat(file)
            out[f if inside == "." else f"{inside}/{f}"] = (("link", os.readlink(file)) if is_link(file) else ("folder", rights(s)) if stat.S_ISDIR(s.st_mode)
                                                             else ("file", s.st_size, s.st_mtime_ns, rights(s)) if stat.S_ISREG(s.st_mode) else ("something else",))
        folders[:] = [f for f in folders if not is_link(os.path.join(at, f))]
    return out


PIECES = re.compile(TIME.pattern + r"|[0-9A-Za-z_]+(?:\.\d+)?|\s+|.")
NUMBER = re.compile(r"\d+(?:\.\d+)?")


def kind(piece):
    return "time" if TIME.fullmatch(piece) else "number" if NUMBER.fullmatch(piece) else "word" if re.match(r"\w", piece) else ""


def signature(line, loose, strict=False):
    """A line without what may change in it. loose: for some of its pieces, what kind of thing stands there. strict: times say nothing either."""
    if not loose:
        return TIME.sub("#time", line) if strict else line
    out = PIECES.findall(line)
    for n, of in loose.items():
        if n < len(out):
            out[n] = f"#{of}" if of in ("any", kind(out[n])) and kind(out[n]) else out[n]
    return "".join(out) if not strict else "".join("#time" if x == "#time" or kind(x) == "time" else x for x in out)


def shape(line):
    return re.sub(r"[0-9a-f]*\d[0-9a-f]*", "#", line)


class Chance:
    """What differs between runs of one and the same version, and so says nothing. It is held for each line by its place: the pieces that change (loose), and the lines that turn up in another order (moved).
    Whatever else differs makes the version unsteady (odd)."""

    def __init__(self, runs):
        self.lines, self.loose, self.moved, self.odd, self.codes = runs[0].lines, {}, set(), [], sorted({str(r.code) for r in runs})
        for other in runs[1:]:
            self.learn(self.lines, other.lines)
        for n in list(self.moved):  # its neighbours of the same kind may move as well, even if they didn't yet
            for step in (-1, 1):
                k = n + step
                while 0 <= k < len(self.lines) and k not in self.moved and shape(self.lines[k]) == shape(self.lines[n]):
                    self.moved.add(k)
                    k += step
        twins = {self.lines[n] for n in self.moved}
        self.moved |= {n for n, x in enumerate(self.lines) if x in twins} if twins else set()

    def learn(self, a, b):
        first, last = 0, 0
        while first < min(len(a), len(b)) and a[first] == b[first]:
            first += 1
        while last < min(len(a), len(b)) - first and a[-1 - last] == b[-1 - last]:
            last += 1
        a, b = {n: a[n] for n in range(first, len(a) - last)}, {n: b[n] for n in range(first, len(b) - last)}
        apart = [n for n in a if n not in b or a[n] != b[n]]
        if len(a) == len(b) and not {a[n] for n in apart} & {b[n] for n in apart} and all(self.pair(n, a[n], b[n], try_=True) for n in apart):
            for n in apart:
                self.pair(n, a[n], b[n])
            return
        x, y = list(a), list(b)
        for tag, i, i2, j, j2 in difflib.SequenceMatcher(None, list(a.values()), list(b.values()), autojunk=len(a) * len(b) > 4_000_000).get_opcodes():
            for n, m in zip(x[i:i2], y[j:j2]) if tag == "equal" else ():
                del a[n], b[m]
        where = {}
        for m, line in b.items():
            where.setdefault(line, []).append(m)
        for n in list(a):
            if where.get(a[n]):
                del b[where[a[n]].pop()], a[n]
                self.moved.add(n)
        rest = sorted(b, key=lambda m: (shape(b[m]), m))
        for n, m in zip(sorted(a, key=lambda n: (shape(a[n]), n)), rest) if len(a) == len(b) else ():
            if not self.pair(n, a[n], b[m]):
                self.odd.append(a[n])
            elif sorted(a).index(n) != sorted(b).index(m) if len(a) < 500 else n != m:
                self.moved.add(n)
        if len(a) != len(b):
            self.odd += [(a or b)[n] for n in list(a or b)[:3]]

    def pair(self, n, x, y, try_=False):
        """Whether the two are one line in which some pieces change. They are remembered."""
        a, b = PIECES.findall(x), PIECES.findall(y)
        apart = [k for k, (p, q) in enumerate(zip(a, b)) if p != q]
        if len(a) != len(b) or any(not kind(a[k]) or not kind(b[k]) for k in apart) or len([k for k in apart if kind(a[k]) != "time"]) * 2 > sum(bool(kind(p)) for p in a) + 1:
            return False
        for k in apart if not try_ else ():
            of = kind(a[k]) if kind(a[k]) == kind(b[k]) else "any"
            known = self.loose.setdefault(n, {})
            known[k] = of if known.get(k, of) == of else "any"
        return True

    def shown(self, n):
        return signature(self.lines[n], self.loose.get(n)).strip()

    def apart(self, lines, strict=False):
        """What these lines have otherwise: pairs of a line of this version (or nothing) and one of theirs (or nothing)."""
        theirs, gone, spare = list(lines), [], {}
        if self.moved:
            groups = {}
            for n in sorted(self.moved):
                groups.setdefault(tuple(sorted(self.loose.get(n, {}).items())), []).append(n)
            left = dict(enumerate(theirs))
            for loose, mine in sorted(groups.items(), key=lambda x: len(x[0])):
                spare = {}
                for m in sorted(left, reverse=True):
                    spare.setdefault(signature(left[m], dict(loose), strict), []).append(m)
                for n in mine:
                    found = spare.get(signature(self.lines[n], dict(loose), strict))
                    if found:
                        del left[found.pop()]
                    else:
                        gone.append((self.shown(n), None))
            theirs = [left[m] for m in sorted(left)]
        mine = [n for n in range(len(self.lines)) if n not in self.moved]
        if len(mine) == len(theirs):
            return gone + [(self.shown(n), x) for n, x in zip(mine, theirs) if self.lines[n] != x and signature(self.lines[n], self.loose.get(n), strict) != signature(x, self.loose.get(n), strict)]
        a, b, known = [signature(self.lines[n], self.loose.get(n)) for n in mine], list(theirs), {}
        for n in mine:
            if self.loose.get(n):
                known.setdefault(tuple(sorted(self.loose[n].items())), set()).add(signature(self.lines[n], self.loose[n]))
        for loose, texts in list(known.items())[:50]:
            b = [y if (y := signature(x, dict(loose))) in texts else x for x in b]
        out = []
        for tag, i, i2, j, j2 in difflib.SequenceMatcher(None, a, b, autojunk=len(a) * len(b) > 4_000_000).get_opcodes():
            out += [(x, None) for x in a[i:i2]] + [(None, x) for x in b[j:j2]] if tag != "equal" else []
        return gone + out or [(f"{len(mine)} lines", f"{len(theirs)} lines")]


class Judge:
    """Holds the runs of two versions against each other. Only what already differs between runs of the OLD version is chance. What only the new one does by chance is a difference."""

    def __init__(self, old, new):
        self.old, self.new, self.all = Chance(old), Chance(new), new
        self.many = len(old)

    def same(self, one, strict=False):
        """Whether this run, of either version, gives what the old version gives."""
        return str(one.code) == self.old.codes[0] and not self.old.apart(one.lines, strict)

    def unsteady(self):
        """Why the old version can't be compared with anything, or nothing."""
        if len(self.old.codes) > 1:
            return f"the old version doesn't always end the same way (exit codes {', '.join(self.old.codes)})"
        if self.old.odd:
            return f"the old version differs from itself from run to run, for example in: {self.old.odd[0].strip()[:160]!r}. Make the command steady (a fixed seed, a fixed date), or let it print less"
        return ""

    def verdict(self, strict=False, most=14):
        """The differences in words, nothing if there are none."""
        off = [r for r in self.all if not self.same(r, strict)]
        if not off:
            return []
        out = [] if len(off) == len(self.all) else [f"the new version differs in {len(off)} of {len(self.all)} runs. In {self.many} runs of the old version there was nothing like it:"]
        if str(off[0].code) != self.old.codes[0]:
            out.append(f"exit code {said(self.old.codes[0])} before, {said(off[0].code)} now")
        if self.new.moved and not self.old.moved:
            out.append("the order of the lines changes from run to run now, it never did before")
        elif self.new.odd or any(n not in self.old.loose for n in self.new.loose):
            out.append("something changes from run to run now that never did before, like:")
        apart = [x for pair in self.old.apart(off[0].lines, strict) for x in zip("-+", pair) if x[1] is not None]
        out += [sign + x[:200] for sign, x in apart]
        return out[:most] + ([f"and {len(out) - most} more"] if len(out) > most else [])


def said(code):
    return "none, it ran out of time" if code in (None, "None") else str(code)


# ---------------------------------------------------------------- breaking on purpose


class Break:
    """One small fault in one place of a version. side: old or new."""

    def __init__(self, side, name, line, was, now, text):
        self.side, self.name, self.line, self.was, self.now, self.text = side, name, line, was, now, text

    def __str__(self):
        return f"{self.name}:{self.line}" + (" (old version)" if self.side == "old" else "") + f"  {self.was} -> {self.now}"


def hidden(text, name):
    """The same text with nothing but blanks where strings and comments are, so that only code gets broken."""
    out = list(text)
    for m in look.WORDS[Path(name).suffix.lower() in look.HASH].finditer(text):
        if m.lastgroup in ("c", "s"):
            for i in range(m.start(), m.end()):
                if out[i] != "\n":
                    out[i] = " "
    return "".join(out)


def breaks(side, name, text, lines, valid):
    """Small faults for these lines, the telling ones first: at most two for each line."""
    code, whole, start, out = hidden(text, name).split("\n"), text.split("\n"), 0, []
    for n, row in enumerate(whole, 1):
        if n in lines and n <= len(code) and not re.match(r"\s*(import|from|export \*|export \{|use|package|#include|@)\b", row):
            found = []
            for m in SIGNS.finditer(code[n - 1]):
                word, new = m.group(), None
                if word in SWAPS:
                    spaced = code[n - 1][max(0, m.start() - 1):m.start()] + code[n - 1][m.end():m.end() + 1]
                    if word in "<>*/+-" and spaced.strip():
                        continue  # a generic type, a pointer, a sign, a piece of markup
                    if word in ("min", "max", "any", "all", "some", "every", "floor", "ceil") and not code[n - 1][m.end():].startswith("("):
                        continue
                    new = SWAPS[word]
                elif re.fullmatch(r"\d+(\.\d+)?", word):
                    new = str(int(word) + 1) if word.isdigit() else str(float(word) + 1)
                if new:
                    found.append((2 if word[0].isdigit() else 0 if word in ("==", "!=", "===", "!==", "<", "<=", ">", ">=", "&&", "||", "and", "or", "is not", "not in", "??") else 1, m.start(), word, new))
            m = re.search(r"\breturn[ \t]+(?=\S)(.*)$", code[n - 1])
            if m and not found and row.rstrip()[-1] not in "([{,\\" and Path(name).suffix in (".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".rb"):
                empty = {".py": "None", ".rb": "nil"}.get(Path(name).suffix, "null")
                body = row[m.start(1):].rstrip().rstrip(";")
                if body.strip() not in (empty, "undefined") and all(body.count(x) == body.count(y) for x, y in ("()", "[]", "{}")):
                    found.append((3, m.start(1), body, empty))
            call = re.match(r"(\s*)((?:await )?[\w.$]+\(.*\));?\s*$", code[n - 1])
            if call and not found and Path(name).suffix in (".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".rb") and not re.search(r"\b(log\w*|print\w*|console|debug|warn\w*|puts|super)\b", call.group(2), re.I):
                body = row[call.start(2):].rstrip().rstrip(";")
                if all(body.count(x) == body.count(y) for x, y in ("()", "[]", "{}")):
                    found.append((3, call.start(2), body, {".py": "pass", ".rb": "nil"}.get(Path(name).suffix, "void 0")))
            for _, at, word, new in sorted(found)[:2]:
                changed = text[:start + at] + new + text[start + at + len(word):]
                if valid(name, changed, text):
                    out.append(Break(side, name, n, word if len(word) < 40 else word[:37] + "...", new, changed))
        start += len(row) + 1
    return out


def valid(name, text, was=""):
    """A fault that anybody would notice because the file no longer reads shows nothing. Python can be asked; elsewhere the brackets have to come out as they did before."""
    if not name.endswith(".py"):
        count = lambda x: [x.count(a) - x.count(b) for a, b in ("()", "[]", "{}")]  # noqa: E731
        return not was or count(hidden(text, name)) == count(hidden(was, name))
    try:
        compile(text, name, "exec", dont_inherit=True)
        return True
    except (SyntaxError, ValueError):
        return False


def changed(repo, old, new, keep, notes):
    """For each file of code that differs: its lines that are gone and its lines that came. No tests, nothing generated, and it says what is left out."""
    out, left = {}, []
    for name in sorted(repo.names(old, new)):
        if any(name == k or name.startswith(k + "/") for k in keep) or TEST.search(name) or SECRET.search(name):
            continue
        a, b = (repo.text(v, name) for v in (old, new))
        if Path(name).suffix.lower() not in look.CODE or look.MADE.search(name) or "\ufffd" in (a or "") + (b or ""):
            left += [name] if not re.search(r"\.(md|txt|rst|adoc)$|(^|/)(LICENSE|\.gitignore)$", name) else []
            continue
        gone, came = set(), set()
        same = [] if name.endswith((".py", ".pyi", ".yaml", ".yml", ".sass")) else ["-w"]  # where blanks have a meaning they count
        for head in re.findall(r"(?m)^@@ -(\S+) \+(\S+) @@", repo.git("diff", "--no-ext-diff", "--no-textconv", "--no-renames", *same, "-U0", old, new, "--", ":(top,literal)" + name)):
            for part, lines in zip(head, (gone, came)):
                first, _, many = part.partition(",")
                lines.update(range(int(first), int(first) + int(many or 1)))
        out[name] = (a, b, gone, came)
    if left:
        notes.add(f"changed too, but no faults were put in there (no code, generated, or not UTF-8): {', '.join(left[:5])}{f' and {len(left) - 5} more' if len(left) > 5 else ''}")
    return out, left


def places(found, texts):
    """The functions, or loose stretches, that the faults lie in."""
    out = {}
    for b in found:
        out.setdefault((b.side, b.name, head(texts[b.side, b.name], b.line - 1)), []).append(b)
    return out


def head(lines, n):
    """The line that the function around this one begins with, or 0."""
    while n > 0 and not (n < len(lines) and HEAD.match(lines[n])):
        n -= 1
    return n


def touched(parts):
    """Every function that has changed lines of code in it, with its first line."""
    out = {}
    for name, (_, new, _, came) in parts.items():
        lines, code = (new or "").split("\n"), hidden(new or "", name).split("\n")
        for n in came:
            if n <= len(code) and re.search(r"\w", code[n - 1]):
                at = head(lines, n - 1)
                if HEAD.match(lines[at]) and at != n - 1:
                    out["new", name, at] = f"{name}:{at + 1}  {lines[at].strip()[:80]}"
    return out


HEAD = re.compile(r"\s*(export |default |public |private |protected |static |async |pub(\([^)]*\))? |inline |final |override )*((def|class|function\*?|func|fn|interface|struct|impl|sub)\b|const \w+ = (async )?(\(|function))")


def spread(found, most, texts):
    """Some from every function, instead of all from the first."""
    groups, out = list(places(found, texts).values()), []
    while len(out) < most and any(groups):
        for g in groups:
            if g and len(out) < most:
                out.append(g.pop(len(g) // 2))
    return sorted(out, key=lambda b: (b.side != "new", b.name, b.line))


# ---------------------------------------------------------------- the two questions


class Bench:
    """The two copies, and one way to run the command in them."""

    def __init__(self, repo, args, versions, notes=None):
        self.repo, self.args, self.notes, self.versions, self.sub = repo, args, set() if notes is None else notes, versions, args.sub
        self.folder = Path(tempfile.mkdtemp(prefix="watchdawg-")).resolve()
        self.home, self.env, self.known, self.copied = {}, {}, {}, {}
        try:
            for side, version in versions.items():
                home = self.folder / side / repo.root.resolve().name  # both are called like the project, because a program may print or use that name
                names = lay(repo, version, home, self.notes)
                self.copied[side] = packages(repo, home, names, self.notes)
                self.home[side] = home
                self.env[side] = surroundings(repo, home, names, args.env or [])
            for path in args.keep:  # both versions get the old one, for example the tests
                there, here = (self.home[s] / path for s in ("old", "new"))
                if here.is_dir() and not here.is_symlink():
                    shutil.rmtree(str(here))
                elif here.exists() or here.is_symlink():
                    here.unlink()
                if there.is_dir():
                    shutil.copytree(str(there), str(here), symlinks=True)
                elif there.exists():
                    here.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(str(there), str(here))
            for home in self.home.values():
                (home / self.sub).mkdir(parents=True, exist_ok=True)
                for probe in args.probe:
                    if (home / self.sub / probe.name).exists():
                        raise Stop(f"the project has a {probe.name} of its own where the probe would lie. Give the probe another name")
                    shutil.copy2(str(probe), str(home / self.sub / probe.name))
            for side, home in self.home.items():
                self.known[side] = state(home)
        except BaseException:
            self.close()
            raise

    def run(self, side, wait=None, seed="0"):
        if OVER.is_set():
            raise KeyboardInterrupt
        r = run(self.args.run_, self, side, wait or self.args.wait, seed)
        if r.real:
            self.notes.add("the output names your real folder, so a part of this command may run there and not in the copies. Then it compares your folder with itself")
        if r.cut:
            self.notes.add("the output is longer than 3 MB. Of its beginning only a fingerprint is compared")
        self.tidy(side)
        return r

    def tidy(self, side):
        """What a run wrote or took away is put back, so the next one begins like the first."""
        home, known = self.home[side], self.known[side]
        folders = sorted(n for n, was in known.items() if was[0] == "folder")
        for name in ["", *folders]:  # from the top down, so that nothing is closed to us
            file = home / name
            if file.is_dir() and not is_link(file):
                file.chmod(0o700)
        now = state(home)
        for name in sorted(set(now) - set(known), key=lambda x: x.count("/")):  # a folder goes with all that is in it
            if os.path.lexists(str(home / name)):
                remove(home / name)
        for name in sorted(known):
            was, there = known[name], now.get(name)
            if was == there or was[0] == "something else":
                continue
            if there and there[0] != was[0]:
                remove(home / name)
            if was[0] == "folder":
                (home / name).mkdir(exist_ok=True)
            elif was[0] == "link":
                if there and there[0] == "link":
                    remove(home / name)
                link(was[1], home / name)
            else:
                self.put(side, name, self.first(side, name), was[3])
        for name in reversed(folders):
            (home / name).chmod(stat.S_IMODE(known[name][1]))
        home.chmod(0o755)

    def first(self, side, name):
        for probe in self.args.probe:
            if (Path(self.sub) / probe.name).as_posix() == name:
                return probe.read_bytes()
        if name in self.copied[side]:
            return self.copied[side][name].read_bytes()
        version = self.versions["old" if any(name == k or name.startswith(k + "/") for k in self.args.keep) else side]
        return subprocess.run([*self.repo.start, "cat-file", "blob", f"{version}:{name}"], cwd=self.repo.root, env=self.repo.env, stdout=subprocess.PIPE, check=True).stdout

    def put(self, side, name, content, mode=None):
        """A new file in place of the old one. Writing into the old one would reach whatever else it is linked with."""
        file = self.home[side] / name
        fresh = file.parent / f".{os.urandom(6).hex()}"
        fresh.write_bytes(content)
        fresh.chmod(stat.S_IMODE(mode or file.stat().st_mode))
        if windows.NT and file.exists():
            file.chmod(0o600)  # there nobody can replace a file that is read-only
        windows.patiently(lambda: os.replace(str(fresh), str(file)))
        s = file.stat()
        self.known[side][name] = ("file", s.st_size, s.st_mtime_ns, rights(s))

    def with_break(self, b, wait):
        real = (self.home[b.side] / b.name).read_bytes()
        self.put(b.side, b.name, b.text.encode("utf-8", "replace"))
        try:
            return self.run(b.side, wait)
        finally:
            self.put(b.side, b.name, real)

    def close(self):
        remove(self.folder)


def remove(path):
    """Takes a copy's file or folder away, also when a run has closed it."""
    if not path.is_dir() or is_link(path):
        if windows.NT and not is_link(path):
            path.chmod(0o600)
        windows.patiently(path.unlink)
        return
    path.chmod(0o700)
    for at, folders, files in os.walk(str(path)):
        folders[:] = [f for f in folders if not is_link(os.path.join(at, f))]
        for f in folders + (files if windows.NT else []):  # there nobody can delete a file that is read-only
            if not is_link(os.path.join(at, f)):
                os.chmod(os.path.join(at, f), 0o700)
    for _ in range(40 if windows.NT else 1):  # and what has just been ended still holds its files for a moment
        shutil.rmtree(str(path), ignore_errors=True)
        if not path.exists():
            break
        time.sleep(0.05)


def installs(command):
    """Whether a part of the command is a known program that installs packages."""
    try:
        words = shlex.shlex(command.replace("\n", ";"), posix=True, punctuation_chars=True)
        words.whitespace_split = True
        words = list(words)
    except ValueError:
        return False
    parts = [[]]
    for w in words:
        if set(w) <= set("();<>|&"):
            parts.append([])
        else:
            parts[-1].append(w)
    for part in parts:
        while part and (re.match(r"\w+=", part[0]) or part[0] in ("env", "sudo", "time", "exec", "command", "nice", "nohup", "corepack")):
            part = part[1:]
        if len(part) > 2 and re.fullmatch(r"python[\d.]*", Path(part[0]).name) and part[1] == "-m":
            part = part[2:]
        if not part:
            continue
        name = re.sub(r"\.(exe|cmd|bat)$", "", Path(part[0]).name)
        if re.fullmatch(r"(ba|z|da)?sh", name) and "-c" in part[1:-1] and installs(part[part.index("-c") + 1]):
            return True
        verbs, words = INSTALLERS.get("pip" if re.fullmatch(r"pip[\d.]*", name) else name, "").split(), [w for w in part[1:] if not w.startswith("-")]
        if words and words[0] in verbs or len(words) > 1 and part[1].startswith("-") and words[1] in verbs and words[0] not in ("run", "exec", "test", "start") or name == "yarn" and not words:
            return True
    return False


def inside(repo, given, notes, versions):
    """A path that was named, as git writes it. Nothing outside the project, because what is named here gets replaced in the copies."""
    path = Path(os.path.normpath(os.path.join(repo.root.resolve(), "" if os.path.isabs(given) else repo.sub, given)))
    root = repo.root.resolve()
    if root not in path.parents:
        raise Stop(f"--keep {given}: that isn't inside the project")
    name = path.relative_to(root).as_posix()
    if not any(repo.git("ls-tree", v, "--", name) for v in versions):
        raise Stop(f"--keep {given}: neither version has that")
    return name


def begin(repo, args):
    if installs(args.run_):
        raise Stop("this command installs packages, and the copies share the ones of your project through links. Install first, then give the command that runs")
    args.probe = [Path(p).resolve() for p in args.probe or []]
    for p in args.probe:
        if not p.is_file():
            raise Stop(f"there is no file {p}")
    args.sub, new = repo.sub, repo.tree()
    if args.old == "mark":
        old, note = repo.marked(), ""
        if not old:
            raise Stop("nothing is marked yet: `prove mark` notes how the project is now")
    else:
        old, note = repo.meant(args.old or "HEAD")
        if not old:
            raise Stop(f"git knows no version called {args.old or 'HEAD'}")
        branch = [f"refs/{kind}/{args.old}" for kind in ("heads", "remotes")]
        base = (repo.git("merge-base", old, "HEAD", check=False) or "").strip() if args.old and set((repo.git("for-each-ref", "--format=%(refname)", *branch, check=False) or "").split()) & set(branch) else ""
        if base and base != old and repo.names(base, new):  # a branch goes on by itself. A commit that was named is meant as it is
            note = f"compared with {base[:10]}, where this branch left {args.old}, and not with what came to {args.old} since"
            old = base
    names = repo.names(old, new)
    if not names:
        raise Stop(f"nothing differs from {args.old or 'the last commit'}. Name the version to compare with: --old REF")
    args.keep = [inside(repo, k, None, (old, new)) for k in args.keep or []]
    repo.release()  # both versions are fixed now, so others may go on
    bench = Bench(repo, args, {"old": old, "new": new})
    if note:
        bench.notes.add(note)
    return bench, old, new


def twice(bench, *sides):
    """Each version twice and by turns, so that a machine that gets slower or a file left behind can't pass for a difference. The second time Python stirs its sets another way."""
    runs = {s: [] for s in sides}
    for seed in "01":
        more(bench, runs, seed)
    return runs


def more(bench, runs, seed):
    for s in runs:
        runs[s].append(bench.run(s, seed=seed))
        if runs[s][-1].code in (126, 127):
            raise Stop(f"the command can't be started in the copy ({s} version): " + " / ".join(x for x in runs[s][-1].lines if x)[-300:])
        if runs[s][-1].code is None:
            raise Stop(f"the {s} version wasn't done after {bench.args.wait} seconds. A shorter command, or --wait")


def try_breaks(bench, found, noticed, plain, seconds):
    """Which faults are noticed. Stops when the time is up. With --at-once, copies of the copies work side by side."""
    result, others = {}, []

    def work(place):
        while True:
            with guard:
                if not todo or time.time() - begun + plain[todo[0][1].side].seconds > seconds:
                    return
                n, b = todo.pop(0)
            result[n] = noticed(b.side, place.with_break(b, min(bench.args.wait, 10 + 5 * plain[b.side].seconds)))

    try:
        others += [Bench(bench.repo, bench.args, bench.versions, bench.notes) for _ in range(min(bench.args.at_once, len(found)) - 1)]
        if others:  # do they get along with each other?
            side = found[0].side
            with ThreadPoolExecutor(len(others) + 1) as pool:
                if any(noticed(side, r) for r in pool.map(lambda x: x.run(side), [bench, *others])):
                    bench.notes.add("side by side the runs got in each other's way, so the faults were tried one after the other")
                    for x in others:
                        x.close()
                    others.clear()
        begun, todo, guard = time.time(), list(enumerate(found)), threading.Lock()
        if not others:
            work(bench)
        else:
            with ThreadPoolExecutor(len(others) + 1) as pool:
                jobs = [pool.submit(work, x) for x in [bench, *others]]
                try:
                    for job in jobs:
                        while not job.done():  # one long wait couldn't be interrupted on Windows
                            time.sleep(0.05)
                        job.result()
                except BaseException:
                    stop_all()
                    raise
    finally:
        for x in others:
            x.close()
    return [found[n] for n in sorted(result) if result[n]], [found[n] for n in sorted(result) if not result[n]], len(found) - len(result)


def stop_all(*_):
    OVER.set()
    for job in list(JOBS):
        windows.kill(job)


def only_remarks(repo, old, new):
    """Whether nothing but remarks, blank lines and documents differs."""
    for name in repo.names(old, new):
        if re.search(r"\.(md|txt|rst|adoc)$", name):
            continue
        a, b = (repo.text(v, name) for v in (old, new))
        if a is None or b is None or Path(name).suffix.lower() not in look.CODE:
            return False
        bare = []
        for text in (a, b):
            out = list(text)
            for m in look.WORDS[Path(name).suffix.lower() in look.HASH].finditer(text):
                if m.lastgroup == "c":
                    out[m.start():m.end()] = [""] * (m.end() - m.start())
            bare.append([x.rstrip() for x in "".join(out).split("\n") if x.strip()])
        if bare[0] != bare[1]:
            return False
    return True


def same(repo, args):
    """Do both versions do the same, as far as this command can see? And how far can it see?"""
    bench, old, new = begin(repo, args)
    try:
        moved = [n for n in repo.names(old, new) if TEST.search(n) and repo.text(old, n) is not None and not any(n == k or n.startswith(k + "/") for k in args.keep)]
        if moved:
            bench.notes.add(f"this change also edits tests ({', '.join(moved[:3])}{' and more' if len(moved) > 3 else ''}). To hold the new code against the old tests: --keep {moved[0]}")
        runs = twice(bench, "old", "new")
        judge = Judge(runs["old"], runs["new"])
        for seeds, limit in (("23", 5), ("4567", 1)):  # two runs that happen to agree are no proof of steadiness
            if judge.verdict() and not judge.unsteady() and (runs["old"][0].seconds < limit or limit == 5 and not judge.verdict(strict=True)):
                for seed in seeds:
                    more(bench, runs, seed)
                judge = Judge(runs["old"], runs["new"])
        plain = {s: r[0] for s, r in runs.items()}
        record = {"asked": "same", "old": old, "new": new, "exit": [plain["old"].code, plain["new"].code]}

        def reached(names):
            """For the row above the prompt: the files that this result is about, as they were and as they are now."""
            was, now = repo.ids(old, names), repo.ids(new, names)
            record["files"] = {n: [was.get(n, ""), now.get(n, "")] for n in names}

        def answer(word, code, *lines):
            say(word, args.run_, plain["old"].seconds)
            for line in lines:
                print("  " + line)
            aside(bench, judge)
            return finish(repo, args, record, word, code)

        if judge.unsteady():
            return answer("CAN'T TELL", 2, judge.unsteady())
        apart = judge.verdict()
        if apart:
            reached(repo.names(old, new))
            return answer("DIFFERENT", 1, *apart)
        if only_remarks(repo, old, new):
            reached(repo.names(old, new))
            return answer("SAME", 0, "Only remarks, blank lines and documents differ between the versions.")
        parts, _ = changed(repo, old, new, args.keep, bench.notes)
        texts = {(s, n): (x[i] or "").split("\n") for n, x in parts.items() for i, s in enumerate(("old", "new"))}
        came = [b for n, (a, b_, gone, new_) in parts.items() if b_ for b in breaks("new", n, b_, new_, valid)]
        gone = [b for n, (a, b_, old_, _) in parts.items() if a for b in breaks("old", n, a, old_, valid)]
        half = args.breaks // 2
        found = spread(came, max(half, args.breaks - len(gone)), texts) + spread(gone, max(args.breaks - half, args.breaks - len(came)), texts)
        caught, quiet, left = try_breaks(bench, found[:args.breaks], lambda side, r: not judge.same(r, strict=True), plain, args.minutes * 60)
        if caught and not all(judge.same(bench.run(s), strict=True) for s in plain):
            return answer("CAN'T TELL", 2, "Both versions gave the same at first, but by now the command gives something else without any fault. It seems to leave something behind outside of the copies, so nobody can say what it notices.")
        record.update(noticed=len(caught), quiet=[str(b) for b in quiet])
        reached({b.name for b in caught})  # of a file in which it noticed no fault it says nothing
        failed = [f"NOTE  the command fails in both versions, exit code {plain['old'].code}: " + " / ".join(x for x in plain["old"].lines if x)[-240:]] if plain["old"].code else []
        if not caught and not quiet:
            why = "no time was left to try whether it would notice a fault (--minutes)" if found else "there is nothing in the changed lines that could be broken in a small way, so nobody can say whether this command reaches them"
            return answer("CAN'T TELL", 2, f"Both versions give the same, but {why}.", *failed)
        listed = ["It doesn't notice these. A line of the old version here means: what it did may be lost, and this command wouldn't show it. Aim a probe at it.", *(f"  {b}" for b in quiet)] if quiet else []
        listed += [f"{left} more weren't tried, the time was up (--minutes)"] if left else []
        if not caught:
            return answer("BLIND", 2, f"Both versions give the same, but this command didn't notice one of {len(quiet)} faults that were put into the changed lines either. So it says nothing about this change.", *failed, *listed)
        return answer("SAME", 0, f"And it can tell: it noticed {len(caught)} of {len(caught) + len(quiet)} faults that were put into the changed lines.", *failed, *listed)
    finally:
        bench.close()


def guards(repo, args):
    """Would the tests notice if the change were wrong, or missing?"""
    bench, old, new = begin(repo, args)
    try:
        runs = twice(bench, "new")
        good = runs["new"][0]
        if good.code != 0 or runs["new"][1].code != 0:
            raise Stop(f"the tests have to pass before anything can be broken. Exit code {said(good.code or runs['new'][1].code)}: " + " / ".join(x for x in (good if good.code else runs["new"][1]).lines if x)[-400:])
        record = {"asked": "guards", "old": old, "new": new, "exit": [0]}
        untried = []
        if args.break_:
            quiet, caught, left = [], [], 0
            for patch in args.break_:
                before = bench.known["new"]
                try:
                    patched(bench, patch)
                    bench.known["new"] = state(bench.home["new"])
                    ok = bench.run("new", min(args.wait, 10 + 5 * good.seconds)).code == 0
                finally:
                    bench.known["new"] = before
                    bench.tidy("new")
                (quiet if ok else caught).append(patch)
        else:
            parts, _ = changed(repo, old, new, args.keep, bench.notes)
            texts = {("new", n): (b_ or "").split("\n") for n, (_, b_, _, _) in parts.items()}
            out = [b for n, (a, b_, _, _) in parts.items() if a and b_ for b in without(n, a, b_)]
            small = [b for n, (_, b_, _, came) in parts.items() if b_ for b in breaks("new", n, b_, came, valid)]
            most = args.breaks
            found = spread(out, max(most // 2, most - len(small)), texts)
            found += spread(small, most - len(found), texts)
            if not found:
                raise Stop("there is nothing in the changed code that could be taken out or broken")
            caught, quiet, left = try_breaks(bench, found, lambda side, r: r.code != 0, {"new": good}, args.minutes * 60)
            tried = places(caught + quiet, texts)
            where = {**touched(parts), **{k: f"{k[1]}:{k[2] + 1}" for k in places(out + small, texts)}}
            untried = sorted({**where, **touched(parts)}[k] for k in set(where) - set(tried))
            away = [n for n, (a, b_, _, _) in parts.items() if a and not b_]
            if away:
                bench.notes.add(f"taken out by this change, and no fault can be put in there: {', '.join(away[:5])}")
        if caught and bench.run("new").code != 0:
            raise Stop("by now the tests fail without any fault. They seem to leave something behind outside of the copies, so nobody can say what they notice")
        verdict = "NOT GUARDED" if quiet else "CAN'T TELL" if not caught else "PARTLY" if left or untried else "GUARDED"
        say(verdict, args.run_, good.seconds)
        print(f"  The tests noticed {len(caught)} of {len(caught) + len(quiet)} faults that were put into the change.")
        if quiet:
            print("  With each of these, every test still passes:")
            print("\n".join(f"    {b}" for b in quiet))
        if left:
            print(f"  {left} more weren't tried, the time was up (--minutes)")
        if untried:
            print(f"  In {len(untried)} more changed places nothing was tried, there was no room for it or nothing to break in a small way. For more: --breaks {args.breaks * 4} --minutes {max(4, round(args.minutes * 4))}")
            print("\n".join(f"    {x}" for x in untried[:5]) + (f"\n    and {len(untried) - 5} more" if len(untried) > 5 else ""))
        for n in sorted(bench.notes):
            print(f"  NOTE  {n}")
        record.update(noticed=len(caught), quiet=[str(b) for b in quiet], untried=len(untried) + left)
        return finish(repo, args, record, verdict, {"GUARDED": 0, "NOT GUARDED": 1}.get(verdict, 2))
    finally:
        bench.close()


def without(name, old, new):
    """The new version with one changed piece as it was before. If no piece can be taken out alone, the whole file."""
    a, b, out, some = old.split("\n"), new.split("\n"), [], False
    for tag, i, i2, j, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal" or not "".join(hidden("\n".join(a[i:i2] + b[j:j2]), name)).strip():
            continue
        some, text = True, "\n".join(b[:j] + a[i:i2] + b[j2:])
        if valid(name, text, new):
            out.append(Break("new", name, j + 1, f"lines {j + 1}-{j2}" if j2 > j else "what is gone here", "as it was before", text))
    return out if out or not some else [Break("new", name, 1, "the whole file", "as it was before", old)]


def patched(bench, patch):
    """Lays a written fault into the new copy."""
    home, file = bench.home["new"], Path(patch).resolve()
    if not file.is_file():
        raise Stop(f"there is no file {patch}")
    lay_on = lambda x: subprocess.run([*bench.repo.start, "-c", "core.autocrlf=false", "apply", "--whitespace=nowarn", "-p1", str(x)], cwd=str(home), env=dict(bench.repo.env, GIT_CEILING_DIRECTORIES=str(home.parent)), capture_output=True)  # noqa: E731
    r, text = lay_on(file), file.read_bytes()
    if r.returncode and b"\r\n" in text:  # written with the line ends of Windows, and the copies have those of git
        plain = bench.folder / "plain.patch"
        plain.write_bytes(text.replace(b"\r\n", b"\n"))
        r = lay_on(plain)
    if r.returncode or state(home) == bench.known["new"]:
        raise Stop(f"{patch} doesn't fit this version: {r.stderr.decode('utf-8', 'replace').strip()[-300:]}")


def say(verdict, command, seconds):
    print(f"{verdict}  {command}  ({seconds:.1f} s a run)")


def aside(bench, judge):
    old = judge.old
    if old.loose:
        print(f"  Set aside, because the old version itself gives something else there each time: pieces of {len(old.loose)} line(s), like {old.shown(min(old.loose))[:90]!r}")
    if old.moved:
        print(f"  Set aside: the order of {len(old.moved)} line(s) that change their places in the old version too, like {old.shown(min(old.moved))[:90]!r}")
    for n in sorted(bench.notes):
        print(f"  NOTE  {n}")


def finish(repo, args, record, verdict, code):
    record.update(keep=args.keep, probe=[p.name for p in args.probe], probes=[hashlib.sha256(p.read_bytes()).hexdigest()[:16] for p in args.probe], when=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), run=args.run_, verdict=verdict)
    with open(str(repo.run / "receipts.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return code


def stopped(*_):
    raise KeyboardInterrupt


def prove(repo, args):
    for sign in ("SIGTERM", "SIGHUP", "SIGBREAK"):  # whoever ends it from outside doesn't leave copies and runs behind
        if hasattr(signal, sign):
            signal.signal(getattr(signal, sign), stopped)
    try:
        if args.question == "mark":
            repo.mark()
            print("Marked how the project is now. `prove same --old mark` compares with this")
            return 0
        if not args.run_:
            raise Stop("which command? --run CMD")
        for left in repo.run.glob("proving-*"):  # from a run that was ended by force
            if time.time() - left.stat().st_mtime > 86400:
                repo.clear(left)
        repo.store(f"proving-{os.urandom(8).hex()}")  # for the versions that are fixed here. A folder of its own, taken away at the end
        try:
            return (same if args.question == "same" else guards)(repo, args)
        finally:
            repo.clear(repo.run / repo.objects)
    except Stop as why:
        print(f"CAN'T TELL  {why}")
        return 2
    except KeyboardInterrupt:
        stop_all()
        print("Stopped. Nothing is shown, and nothing was left behind")
        return 130
